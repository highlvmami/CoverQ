"""US5 white box testleri: mutant üretimi, mutation score, compilation rate."""
from core.runner import run_code_and_tests
from evaluation import MutantStatus, compile_check, generate_mutants, run_mutation, timing_summary
from rl.pipeline import generate_tests

NOT = '''def not_hesapla(puan):
    """Puanı harf notuna çevirir."""
    if puan < 0 or puan > 100:
        raise ValueError("Puan 0-100 arasında olmalı")
    if puan >= 85:
        return "AA"
    if puan >= 70:
        return "BB"
    return "FF"
'''
STRONG = '''import pytest
from solution import not_hesapla

def test_sinirlar():
    assert not_hesapla(85) == "AA"
    assert not_hesapla(84) == "BB"
    assert not_hesapla(70) == "BB"
    assert not_hesapla(69) == "FF"
    assert not_hesapla(0) == "FF"
    assert not_hesapla(100) == "AA"

def test_hatalar():
    with pytest.raises(ValueError):
        not_hesapla(-1)
    with pytest.raises(ValueError):
        not_hesapla(101)
'''


def test_mutant_operators_and_docstring_skipped():
    mutants = generate_mutants(NOT)
    ops = {m.operator for m in mutants}
    assert {"ROR", "LCR", "CRP", "RET"} <= ops
    assert not any("Puanı harf" in m.description for m in mutants)  # docstring değişmez
    for m in mutants:
        compile(m.source, "m.py", "exec")
        assert m.source != NOT


def test_strong_tests_kill_all_relevant_mutants():
    report = run_mutation(NOT, STRONG)
    assert not report.error
    survived = [r.mutant.description for r in report.results if r.status is MutantStatus.SURVIVED]
    # Yalnızca hata mesajı metni değişen mutant hayatta kalabilir (testler mesajı kontrol etmiyor)
    assert all("Puan 0-100" in d for d in survived)
    assert report.score >= 0.9


def test_weak_tests_low_score():
    weak = "from solution import not_hesapla\ndef test_a():\n    assert not_hesapla(90) == 'AA'\n"
    assert run_mutation(NOT, weak).score < 0.3


def test_failing_baseline_is_reported():
    bad = "from solution import not_hesapla\ndef test_a():\n    assert not_hesapla(90) == 'BB'\n"
    report = run_mutation(NOT, bad)
    assert "orijinal kodda geçmiyor" in report.error


def test_infinite_loop_mutant_is_timeout():
    src = "def f(n):\n    i = 0\n    while i < n:\n        i += 1\n    return i\n"
    report = run_mutation(src, "from solution import f\ndef test_f():\n    assert f(3) == 3\n")
    statuses = {r.mutant.description: r.status for r in report.results}
    assert statuses["+= → -="] is MutantStatus.TIMEOUT


def test_mutation_aware_reward_raises_score():
    plain = generate_tests(NOT, verify=False, mutation_aware=False, episodes=150)
    aware = generate_tests(NOT, verify=False, mutation_aware=True, episodes=150)
    assert aware.coverage == 1.0
    assert run_mutation(NOT, aware.test_code).score > run_mutation(NOT, plain.test_code).score


def test_compilation_rate_and_timing():
    comp = compile_check({"a.py": "x = 1\n", "b.py": "def f(:\n", "c.py": "y = 2\n"})
    assert comp.total == 3 and comp.compiled == 2
    assert abs(comp.rate - 2 / 3) < 1e-9
    assert comp.errors[0].file == "b.py" and comp.errors[0].line == 1
    run = run_code_and_tests(NOT, STRONG)
    timing = timing_summary(run)
    assert timing.total > 0 and timing.slowest in ("test_sinirlar", "test_hatalar")
