"""Arayüz duman testi: uygulama hatasız açılır ve hatalı kodu bildirir."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")


def _app():
    return AppTest.from_file(APP, default_timeout=60).run()


def test_app_loads_humaneval_0():
    at = _app()
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["CC (E−N+2)"] == "5"
    assert values["LOC"] == "19"


def test_app_reports_syntax_error():
    at = _app()
    at.sidebar.radio[0].set_value("paste").run()
    at.sidebar.text_area[0].input("def f(:\n    pass\n").run()
    assert not at.exception
    assert any("Python değil" in e.value for e in at.error)
    assert any("Ne yapmalı" in m.value for m in at.markdown)


def test_coverage_tab_runs_humaneval_test():
    at = _app()
    next(b for b in at.button if b.label == "Testleri çalıştır").click().run()
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Cover rate"] == "%100.0"
    assert values["Test sayısı"] == "1"


def test_rl_tab_generates_tests():
    at = _app()
    rl_button = next(b for b in at.button if b.label == "RL ile test üret")
    rl_button.click().run(timeout=120)
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Doğrulanan cover rate"] == "%100"


def test_mutation_tab_with_humaneval_test():
    at = _app()
    btn = next(b for b in at.button if b.label == "Mutation testini çalıştır")
    btn.click().run(timeout=120)
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Compilation rate"] == "%100"
    assert values["Mutation score"].startswith("%")


def test_batch_tab_runs_humaneval():
    at = AppTest.from_file(APP, default_timeout=180).run()
    box = next(s for s in at.selectbox if s.label == "Veri seti")
    box.set_value(next(o for o in box.options if o.startswith("HumanEval"))).run()
    next(n for n in at.number_input if n.label == "Örnek sayısı").set_value(2).run()
    next(t for t in at.toggle if t.label.startswith("Mutation score")).set_value(False).run()
    next(b for b in at.button if b.label == "Değerlendirmeyi başlat").click().run()
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Örnek"] == "2"
    assert values["Cover rate"].startswith("%")


def test_run_all_button_fills_overview():
    at = AppTest.from_file(APP, default_timeout=180).run()
    next(s for s in at.sidebar.slider if s.label == "RL episode").set_value(30).run()
    next(b for b in at.sidebar.button if b.label == "Tüm analizleri çalıştır").click().run()
    assert not at.exception
    values = {m.label: m.value for m in at.metric}
    assert values["Cover rate"] == "%100.0"
    assert values["Mutation score"] == "%100.0"
    assert any("Adım adım" in h.value for h in at.subheader)
    assert any("yorumu" in h.value for h in at.subheader)
    assert any(m.value.startswith("**Mutation score.**") for m in at.markdown)


def test_every_sample_file_opens_without_crash():
    """Hazır örnekler (Opython1..10) listeden seçilip hatasız açılır;
    sözdizimi hatalı örnek hata açıklamasıyla gösterilir."""
    from core.datasets import load_examples
    names = [s.task_id for s in load_examples()]
    assert names == [f"Opython{i}.py" for i in range(1, 11)]
    at = _app()
    at.sidebar.radio[0].set_value("examples").run()
    for name in names:
        at.sidebar.selectbox[0].set_value(name).run()
        assert not at.exception, name
        if name == "Opython6.py":
            assert any("Python değil" in e.value for e in at.error)
        else:
            assert not at.error, name
