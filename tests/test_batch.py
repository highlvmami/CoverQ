"""US6: veri seti yükleyicileri, toplu değerlendirme ve rapor."""
import json
import zipfile

import pytest

from batch.datasets import (list_datasets, load_dataset, load_folder_dataset,
                            load_table_dataset, load_xlsx_dataset, sample_tests)
from batch.evaluate import evaluate_dataset, evaluate_sample
from batch.report import save_report, summarize
from core.datasets import CodeSample, get_humaneval

ABS_SRC = "def mutlak(x):\n    if x < 0:\n        return -x\n    return x\n"
ABS_TEST = "from mutlak import mutlak\n\n\ndef test_mutlak():\n    assert mutlak(-2) == 2\n"


def test_list_datasets_has_four_roles():
    infos = {d.name: d for d in list_datasets()}
    assert set(infos) == {"TestGenEvalLite", "TestGenEval", "HumanEval", "67_Python_Code_Small"}
    assert infos["HumanEval"].available
    assert infos["TestGenEval"].role == "main"
    assert infos["TestGenEvalLite"].role == "development"


def test_folder_dataset_pairs_tests(tmp_path):
    (tmp_path / "mutlak.py").write_text(ABS_SRC)
    (tmp_path / "test_mutlak.py").write_text(ABS_TEST)
    (tmp_path / "__init__.py").write_text("")
    samples = load_folder_dataset(tmp_path)
    assert [s.task_id for s in samples] == ["mutlak.py"]
    assert samples[0].test_code == ABS_TEST


def test_zip_dataset(tmp_path):
    archive = tmp_path / "kod.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("kod/mutlak.py", ABS_SRC)
        zf.writestr("__MACOSX/kod/._mutlak.py", "x")
    samples = load_dataset("67_Python_Code_Small", path=archive)
    assert [s.task_id for s in samples] == ["kod/mutlak.py"]


def test_table_dataset_reads_jsonl(tmp_path):
    path = tmp_path / "veri.jsonl"
    rows = [{"instance_id": "a", "code_src": ABS_SRC, "test_src": ABS_TEST},
            {"instance_id": "bos", "code_src": "  "},
            {"id": "b", "source": "def f(x):\n    return x\n"}]
    path.write_text("\n".join(json.dumps(r) for r in rows))
    samples = load_table_dataset(path)
    assert [s.task_id for s in samples] == ["a", "b"]
    assert samples[0].test_code == ABS_TEST and samples[1].test_code is None
    assert len(load_table_dataset(path, limit=1)) == 1


def test_sample_tests_converts_humaneval():
    sample = get_humaneval(0)
    code = sample_tests(sample)
    assert "def test_has_close_elements" in code
    assert sample_tests(CodeSample("x", ABS_SRC)) is None


def test_evaluate_sample_full_pipeline():
    sample = CodeSample("mutlak.py", ABS_SRC, test_code=ABS_TEST)
    res = evaluate_sample("67_Python_Code_Small", sample, episodes=30)
    assert res.status == "ok", res.error
    assert res.cover_rate == 100.0
    assert res.tests_compiled and res.tests_failed == 0
    assert res.mutants > 0 and res.mutation_score > 0
    assert res.own_cover_rate == 75.0  # kendi testi yalnızca negatif dalı çalıştırır


def test_evaluate_sample_reports_errors_per_row():
    broken = evaluate_sample("X", CodeSample("bozuk", "def f(:\n"))
    assert broken.status == "compile_error" and not broken.compiled
    nofunc = evaluate_sample("X", CodeSample("sabit", "A = 1\n"))
    assert nofunc.status == "no_function"


def test_dataset_summary_and_report(tmp_path):
    samples = [CodeSample("mutlak.py", ABS_SRC), CodeSample("bozuk", "def f(:\n")]
    seen = []
    results = evaluate_dataset("67_Python_Code_Small", samples, workers=2, episodes=20,
                               with_mutation=False, callback=lambda d, t, r: seen.append(d))
    assert [r.sample_id for r in results] == ["mutlak.py", "bozuk"]
    assert sorted(seen) == [1, 2]
    summary = summarize(results)
    assert summary["samples"] == 2
    assert summary["compilation_rate"] == pytest.approx(50.0)
    assert summary["cover_rate"] == pytest.approx(100.0)
    paths = save_report(results, tmp_path / "rapor")
    assert "Cover rate" in open(paths["html"], encoding="utf-8").read()
    assert open(paths["csv"], encoding="utf-8-sig").readline().startswith("Veri seti")


def test_absolutize_relative_imports():
    from batch.datasets import absolutize_imports
    src = ("x = 'ş'\nfrom ..utils import (a,\n    b)\nfrom . import c\n"
           "def f():\n    from .base import d as e\n")
    out = absolutize_imports(src, "sklearn/preprocessing/label.py")
    assert "from sklearn.utils import a, b" in out
    assert "from sklearn.preprocessing import c" in out
    assert "    from sklearn.preprocessing.base import d as e" in out
    assert out.startswith("x = 'ş'\n")
    assert absolutize_imports(src, None) == src


def test_table_dataset_keeps_module_path(tmp_path):
    path = tmp_path / "veri.jsonl"
    path.write_text(json.dumps({"instance_id": "a", "code_src": ABS_SRC,
                                "code_file": "paket/mutlak.py"}))
    assert load_table_dataset(path)[0].module_path == "paket/mutlak.py"


def test_import_failure_is_env_error():
    sample = CodeSample("x", "from olmayan_paket import y\n\ndef f(a):\n    return y(a)\n")
    res = evaluate_sample("X", sample, episodes=10, with_mutation=False)
    assert res.status == "env_error" and "olmayan_paket" in res.error


def test_table_dataset_falls_back_to_unique_id(tmp_path):
    from batch.datasets import same_instance
    path = tmp_path / "veri.jsonl"
    rows = [{"instance_id": "a__a-1", "id": "a__a-1-7", "code_src": ABS_SRC},
            {"instance_id": "a__a-1", "id": "a__a-1-8", "code_src": ABS_SRC}]
    path.write_text("\n".join(json.dumps(r) for r in rows))
    assert [s.task_id for s in load_table_dataset(path)] == ["a__a-1-7", "a__a-1-8"]
    assert same_instance("a__a-1-7", "a__a-1") and not same_instance("a__a-12-7", "a__a-1")


def test_full_analysis_steps_and_score():
    from batch.overview import STEPS, analyze_sample
    seen = []
    a = analyze_sample(CodeSample("mutlak.py", ABS_SRC, test_code=ABS_TEST), episodes=30,
                       callback=lambda i, n, t: seen.append(i))
    assert [s.status for s in a.steps] == ["tamam"] * len(STEPS)
    assert a.cover_rate == 100.0 and a.score >= 70
    assert sorted(set(seen)) == list(range(len(STEPS)))
    assert a.summary()["own_cover_rate"] == 75.0
    broken = analyze_sample(CodeSample("bozuk", "def f(:\n"))
    assert broken.steps[0].status == "hata" and broken.score == 0


def test_results_are_interpreted_in_paragraphs():
    from batch.interpret import interpret
    from batch.overview import analyze_sample
    a = analyze_sample(CodeSample("mutlak.py", ABS_SRC, test_code=ABS_TEST), episodes=30)
    sections = dict(interpret(a))
    assert "Genel değerlendirme" in sections and "Mutation score" in sections
    assert "/ 100" in sections["Genel değerlendirme"]
    assert "%100" in sections["Cover rate ve dal kapsamı"]
    assert "Kendi testi" in sections
    broken = dict(interpret(analyze_sample(CodeSample("bozuk", "def f(:\n"))))
    assert list(broken) == ["Genel değerlendirme", "Derleme"]
    assert "derlenemedi" in broken["Derleme"]


def _xlsx(path, rows):
    from openpyxl import Workbook
    book = Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    return path


def test_xlsx_dataset_reads_one_function_per_row(tmp_path):
    path = _xlsx(tmp_path / "kod.xlsx", [
        ["Kod"],                                   # başlık satırı atlanır
        ["'" + ABS_SRC + "'"],                     # hücreyi saran tırnaklar atılır
        [1, "def selam():\n    return 'merhaba'"],  # kendi tırnağı korunur
        [None],
        ["'def bozuk(:\n    pass\n'"],
    ])
    samples = load_xlsx_dataset(path)
    assert [s.task_id for s in samples] == ["01_mutlak", "02_selam", "03_bozuk"]
    assert samples[0].source == ABS_SRC
    assert samples[1].source.endswith("return 'merhaba'\n")
    assert len(load_dataset("67_Python_Code_Small", path, limit=2)) == 2


def test_estimates_in_results_and_report(tmp_path):
    sample = CodeSample(task_id="mutlak.py", source=ABS_SRC)
    results = evaluate_dataset("67_Python_Code_Small", [sample], workers=1, episodes=30)
    res = results[0]
    assert res.optimum_tests == 2
    assert res.est_bugs > 0
    assert res.est_bugs_left == pytest.approx(
        res.est_bugs * (1 - res.mutation_score / 100), abs=1e-3)
    s = summarize(results)
    assert s["optimum_tests_avg"] == 2
    paths = save_report(results, tmp_path / "rapor")
    with open(paths["html"], encoding="utf-8") as fh:
        assert "Optimum test" in fh.read()
