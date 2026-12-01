"""Test dışa aktarma, analiz geçmişi, raporlar ve hayatta kalan mutantlar için öneriler."""
import io
import zipfile
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from batch.overview import analyze_sample
from batch.sample_report import render_analysis_html, render_analysis_pdf, render_batch_pdf
from core import history
from core.datasets import CodeSample
from core.export import export_bundle, merge_test_files, count_tests
from evaluation.mutation import run_mutation
from evaluation.suggest import suggest_tests, suggestion_tests

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")
SRC = "def f(x):\n    if x < 10:\n        return x * 2\n    return x + 1\n"
WEAK = "from solution import f\n\n\ndef test_a():\n    assert f(3) == 6\n"


@pytest.fixture(autouse=True)
def temp_history(tmp_path, monkeypatch):
    monkeypatch.setenv("COVERQ_HISTORY", str(tmp_path / "history.jsonl"))


def test_merge_dedupes_imports_and_renames_duplicates():
    a = '"""a"""\nimport pytest\n\nfrom m import f\n\n\ndef test_x():\n    assert f(1) == 2\n'
    b = '"""b"""\nimport pytest\n\nfrom m import g\n\n\ndef test_x():\n    g(1)  # yorum\n'
    merged = merge_test_files([a, b])
    assert merged.count("import pytest") == 1
    assert "def test_x_2():" in merged and "# yorum" in merged
    assert count_tests(merged) == 2
    compile(merged, "t.py", "exec")


def test_bundle_contains_code_tests_and_readme():
    data = export_bundle(SRC, WEAK, "demo.py", "demo")
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert {"demo.py", "test_demo.py", "BENIOKU.txt"} <= set(names)


def test_history_record_compare_delete():
    e1 = history.record(history.KIND_ANALYSIS, "demo", {"coverq_score": 50.0, "cover_rate": 80.0,
                                                        "duration": 2.0}, source=SRC)
    e2 = history.record(history.KIND_ANALYSIS, "demo", {"coverq_score": 70.0, "cover_rate": 80.0,
                                                        "duration": 3.0}, source=SRC + "#")
    assert [e["id"] for e in history.load()] == [e1["id"], e2["id"]]
    diff = {d["key"]: d for d in history.compare(e1, e2)}
    assert diff["coverq_score"]["delta"] == 20 and diff["coverq_score"]["better"] is True
    assert diff["cover_rate"]["better"] is None
    assert diff["duration"]["better"] is False   # süre artışı kötüleşme
    assert e1["source_hash"] != e2["source_hash"]
    assert history.delete({e1["id"]}) == 1 and len(history.load()) == 1
    assert history.clear() == 1 and history.load() == []


def test_suggestions_kill_surviving_mutants():
    report = run_mutation(SRC, WEAK)
    assert report.survived > 0
    sugg = suggest_tests(SRC, report)
    assert len(sugg) == report.survived and all(s.found for s in sugg)
    better = run_mutation(SRC, merge_test_files([WEAK, suggestion_tests(sugg)]))
    assert better.score > report.score and better.survived == 0


def test_analysis_reports_html_and_pdf():
    a = analyze_sample(CodeSample("demo.py", SRC), episodes=30)
    page = render_analysis_html(a, SRC)
    assert "<html" in page and "demo.py" in page and "window.print()" in page
    assert render_analysis_pdf(a, SRC).startswith(b"%PDF")


def test_batch_pdf():
    import pandas as pd
    df = pd.DataFrame([{"sample_id": "x", "status": "ok", "rl_tests": 2, "cover_rate": 90.0,
                        "branch_rate": 80.0, "mutation_score": 70.0, "cc_max": 3}])
    s = {"dataset": "HumanEval", "role": "Bağımsız dış test", "samples": 1, "ok": 1,
         "duration": 1.0, "cover_rate": 90.0, "branch_rate": 80.0, "mutation_score": 70.0,
         "compilation_rate": 100.0, "test_pass_rate": 100.0, "rl_tests_avg": 2.0,
         "random_tests_avg": 4.0}
    assert render_batch_pdf(s, df).startswith(b"%PDF")


def test_history_tab_shows_runs_after_run_all():
    at = AppTest.from_file(APP, default_timeout=180).run()
    next(s for s in at.sidebar.slider if s.label == "RL episode").set_value(30).run()
    for _ in range(2):
        next(b for b in at.sidebar.button if b.label == "Tüm analizleri çalıştır").click().run()
    assert not at.exception
    assert len(history.load()) == 2
    assert any("İki koşuyu karşılaştır" in m.value for m in at.markdown)


def test_overview_suggestions_and_report_buttons():
    at = AppTest.from_file(APP, default_timeout=180).run()
    at.sidebar.radio[0].set_value("paste").run()
    at.sidebar.text_area[0].input(SRC + "\n\ndef g(a, b):\n    return a and b or a\n").run()
    next(s for s in at.sidebar.slider if s.label == "RL episode").set_value(30).run()
    next(b for b in at.sidebar.button if b.label == "Tüm analizleri çalıştır").click().run()
    assert not at.exception
    btn = next((b for b in at.button if b.label == "Hayatta kalan mutantlar için test öner"),
               None)
    if btn is not None:  # RL testleri tüm mutantları öldürmediyse
        btn.click().run()
        assert not at.exception
        assert any("Test önerileri" in h.value for h in at.subheader)
    assert any("Sunum raporu" in h.value for h in at.subheader)


def test_log_lines_are_classified():
    from core import log_view as lv
    text = ("2026-12-01 10:00:00,1 | INFO     | coverq.runner | Çalıştırma: ok, 3 test, cover rate %100.00, 0.7 sn\n"
            "2026-12-01 10:00:01,1 | INFO     | coverq.runner | Çalıştırma: tests_failed, 3 test, cover rate %50.00, 0.7 sn\n"
            "2026-12-01 10:00:02,1 | WARNING  | coverq.runner | Zaman aşımı: 30.0 sn\n"
            "2026-12-01 10:00:03,1 | ERROR    | coverq.analysis | x · Mutation: hata · bozuk\n"
            "Traceback (most recent call last):\n  File \"a.py\"\n"
            "2026-12-01 10:00:04,1 | INFO     | coverq.rl.executor | 60 aday çalıştırıldı\n")
    entries = lv.parse(text)
    assert [e.kind for e in entries] == [lv.SUCCESS, lv.ERROR, lv.WARNING, lv.ERROR, lv.INFO]
    assert "Traceback" in entries[3].message
    assert lv.counts(entries)[lv.ERROR] == 2


def test_log_tab_renders():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any(h.value == "Loglar" for h in at.subheader)
