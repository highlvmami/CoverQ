"""White box testleri: evaluation/mutation.py (WB-MUT-xx)."""
import pytest

from evaluation import mutation
from evaluation.mutation import (Mutant, MutantResult, MutantStatus, MutationReport,
                                 generate_mutants, run_mutation)


def _ops(src):
    return sorted((m.operator, m.description) for m in generate_mutants(src))


@pytest.mark.parametrize("src, expected", [
    ("x = a + b", [("AOR", "+ → -")]),
    ("x += 1", [("ASR", "+= → -="), ("CRP", "1 → 2")]),
    ("x = a < b <= c", [("ROR", "< → <="), ("ROR", "<= → <")]),
    ("x = a and b", [("LCR", "and → or")]),
    ("x = not a", [("UOD", "not kaldırıldı")]),
    ("f(-a)", [("UOD", "- kaldırıldı")]),
    ("x = True", [("CRP", "True → False")]),
    ("x = 1.5", [("CRP", "1.5 → 2.5")]),
    ("x = ''", [("CRP", "'' → 'XX'")]),
    ("x = 'a'", [("CRP", "'a' → 'XXaXX'")]),
    ("x = None", []),
    ("x = a @ b", []),                      # takas tablosunda olmayan operatör
    ("global x", []),                       # AST olmayan liste elemanı (ad metinleri)
])
def test_wb_mut_01_operator_dallari(src, expected):
    """Her _sites dalı (AOR, ASR, ROR çoklu, LCR, UOD not/-, CRP bool/int/float/str boş-dolu)."""
    assert _ops(src) == expected


def test_wb_mut_02_return_docstring_ve_annotation():
    """Dallar: RET (değerli return), return None/çıplak return atlanır, docstring ve annotation atlanır."""
    src = ('def f(a: "tip") -> 1:\n    """belge"""\n    if a:\n        return\n'
           '    if a:\n        return None\n    return a\n')
    assert _ops(src) == [("RET", "return değeri → None")]


def test_wb_mut_03_satir_filtresi_ve_ust_sinir():
    """Dallar: lines verildi (satır dışı atlanır); max_mutants doldu (döngü kırılır)."""
    src = "x = 1\ny = 2\nz = 3\n"
    assert [m.lineno for m in generate_mutants(src, lines={2})] == [2]
    assert len(generate_mutants(src, max_mutants=2)) == 2


def test_wb_mut_04_derlenemeyen_mutant_atlanir(monkeypatch):
    """Dal: compile -> SyntaxError/ValueError: mutant listeye eklenmez."""
    def broken(*_a, **_k):
        raise ValueError("bozuk")
    monkeypatch.setattr(mutation, "compile", broken, raising=False)
    assert generate_mutants("x = 1") == []


def _report(*statuses):
    m = Mutant(1, "AOR", 1, "", "")
    return MutationReport([MutantResult(m, s) for s in statuses])


def test_wb_mut_05_skor_dallari():
    """Dallar: score -> total 0 (0.0) / total > 0; zaman aşımı öldürülmüş sayılır."""
    assert MutationReport().score == 0.0
    rep = _report(MutantStatus.KILLED, MutantStatus.TIMEOUT, MutantStatus.SURVIVED,
                  MutantStatus.SURVIVED)
    assert rep.score == 0.5
    assert rep.by_operator() == {"AOR": (2, 4)}


def test_wb_mut_06_sozdizimi_hatasi_erken_donus():
    """Dal: run_mutation -> kaynak/test derlenemez."""
    assert "Sözdizimi" in run_mutation("def f(:", "def test_a(): pass").error


def test_wb_mut_07_mutant_yok_erken_donus():
    """Dal: run_mutation -> not mutants True."""
    assert "bulunamadı" in run_mutation("x = None\n", "def test_a(): pass").error


def test_wb_mut_08_orijinalde_gecmeyen_test():
    """Dal: baseline status != 'survived' -> başarısız test nedeni raporlanır."""
    rep = run_mutation("def f():\n    return 1\n",
                       "from solution import f\ndef test_a():\n    assert f() == 2\n")
    assert "test_a" in rep.error


def test_wb_mut_09_test_bulunamadi():
    """Dal: baseline status == 'error' (test_* fonksiyonu yok)."""
    rep = run_mutation("def f():\n    return 1\n", "from solution import f\n")
    assert "test bulunamadı" in rep.error


def test_wb_mut_10_tam_yol_guclu_test():
    """Yol: baseline geçer -> tüm mutantlar çalışır -> rapor (öldürülen > 0)."""
    rep = run_mutation("def f(a):\n    return a + 1\n",
                       "from solution import f\ndef test_a():\n    assert f(1) == 2\n")
    assert rep.error == "" and rep.total >= 2 and rep.score == 1.0


def test_wb_mut_11_alt_surec_hatasi(monkeypatch):
    """Dal: run_resumable RuntimeError fırlatır -> hata mesajı rapora yazılır."""
    def fail(*_a, **_k):
        raise RuntimeError("alt süreç çöktü")
    monkeypatch.setattr(mutation, "run_resumable", fail)
    rep = run_mutation("def f():\n    return 1\n", "def test_a(): pass")
    assert rep.error == "alt süreç çöktü" and rep.duration > 0
