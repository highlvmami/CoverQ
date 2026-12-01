"""Ayarlar: saklama, doğrulama, skor ağırlıkları, dil ve Ayarlar penceresi."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core import maintenance, settings
from core.config import Config
from core.i18n import tr
from core.i18n_en import EN

APP = str(Path(__file__).resolve().parent.parent / "ui" / "app.py")


@pytest.fixture(autouse=True)
def fresh_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("COVERQ_SETTINGS", str(tmp_path / "settings.json"))
    yield
    Config().apply_settings(settings.DEFAULTS)


def test_defaults_when_file_missing():
    assert settings.load() == settings.DEFAULTS


def test_save_load_and_apply_to_config(tmp_path):
    data = settings.load()
    data["analysis"].update(seed=7, timeout=45)
    data["folders"]["reports"] = str(tmp_path / "raporlar")
    settings.save(data)
    assert json.loads(settings.settings_path().read_text(encoding="utf-8"))["analysis"]["seed"] == 7
    cfg = Config()
    assert cfg.random_seed == 7 and cfg.runner.timeout_seconds == 45
    assert cfg.reports_dir == tmp_path / "raporlar"
    settings.reset()
    assert cfg.reports_dir == cfg.default_dirs["reports"] and cfg.random_seed == 42


def test_invalid_values_fall_back_to_defaults():
    settings.settings_path().parent.mkdir(parents=True, exist_ok=True)
    settings.settings_path().write_text(json.dumps({
        "analysis": {"episodes": 99999, "mutation": "evet", "workers": -3},
        "appearance": {"language": "de", "font_size": "dev"},
        "bilinmeyen": 1}))
    data = settings.load()
    assert data["analysis"]["episodes"] == 500 and data["analysis"]["workers"] == 1
    assert data["analysis"]["mutation"] is True
    assert data["appearance"]["language"] == "tr" and data["appearance"]["font_size"] == "normal"
    assert "bilinmeyen" not in data
    settings.settings_path().write_text("{bozuk")
    assert settings.load() == settings.DEFAULTS


def test_weights_always_sum_to_100():
    w = settings.rebalance({"cover": 40, "branch": 20, "mutation": 30, "pass": 10}, "cover", 70)
    assert w["cover"] == 70 and sum(w.values()) == 100
    assert w["mutation"] > w["branch"] > w["pass"]          # oranlar korunur
    w = settings.rebalance({"cover": 100, "branch": 0, "mutation": 0, "pass": 0}, "cover", 40)
    assert w == {"cover": 40, "branch": 20, "mutation": 20, "pass": 20}
    assert sum(settings.normalize_weights({"cover": 1, "branch": 1, "mutation": 1}).values()) == 100


def test_score_uses_configured_weights():
    from batch.overview import FullAnalysis
    a = FullAnalysis("x")
    a.score_parts = lambda: {"cover": 100.0, "branch": 0.0, "mutation": 0.0, "pass": 0.0}
    assert a.score == 40.0
    data = settings.load()
    data["weights"] = {"cover": 100, "branch": 0, "mutation": 0, "pass": 0}
    settings.save(data)
    b = FullAnalysis("y")
    b.score_parts = a.score_parts
    assert b.score == 100.0


def test_export_import_roundtrip():
    data = settings.load()
    data["appearance"]["dark"] = True
    text = settings.export_json(data)
    settings.reset()
    settings.import_json(text)
    assert settings.load()["appearance"]["dark"] is True
    with pytest.raises(ValueError):
        settings.import_json('{"baska": 1}')


def test_language_switch():
    assert tr("Ayarlar") == "Ayarlar"
    data = settings.load()
    data["appearance"]["language"] = "en"
    settings.save(data)
    assert tr("Ayarlar") == "Settings"
    assert tr("{n} mutant", n=3) == "3 mutants"
    assert tr("çevirisi olmayan metin") == "çevirisi olmayan metin"


def test_every_ui_text_has_english_translation():
    import ast
    root = Path(__file__).resolve().parent.parent
    missing = []
    for name in ["ui/app.py", "ui/settings_panel.py", "ui/theme.py", "batch/overview.py",
                 "batch/report.py", "batch/interpret.py", "core/syntax_help.py",
                 "batch/sample_report.py", "core/export.py", "core/history.py",
                 "evaluation/suggest.py"]:
        for node in ast.walk(ast.parse((root / name).read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("T", "tr") and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value not in EN):
                missing.append(node.args[0].value)
    from core.syntax_help import _LINE_HINTS, _RULES
    missing += [t for rule in _RULES for t in rule[1:] if t not in EN]
    missing += [hint for _, hint in _LINE_HINTS if hint not in EN]
    from core.history import KIND_TEXT, METRICS
    from evaluation.suggest import HINTS
    from core.log_view import KIND_TEXT as LOG_KINDS
    missing += [t for t in LOG_KINDS.values() if t not in EN]
    missing += [t for t in [*KIND_TEXT.values(), *HINTS.values(), "Geçmiş", "Loglar"] if t not in EN]
    missing += [label for rows in METRICS.values() for _, label, _ in rows if label not in EN]
    assert not missing


def test_maintenance_clears_temp_and_logs(tmp_path):
    (tmp_path / "coverq_abc").mkdir()
    (tmp_path / "coverq_abc" / "f.txt").write_text("x" * 100)
    (tmp_path / "baska").mkdir()
    assert maintenance.clear_temp(tmp_path) == 100
    assert not (tmp_path / "coverq_abc").exists() and (tmp_path / "baska").exists()
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "coverq.log").write_text("satır\n" * 10, encoding="utf-8")
    assert maintenance.clear_logs(logs) > 0
    assert (logs / "coverq.log").read_text(encoding="utf-8") == ""


def test_auto_update_can_be_disabled():
    from desktop.main import auto_update_enabled
    assert auto_update_enabled()
    data = settings.load()
    data["updates"]["auto"] = False
    settings.save(data)
    assert not auto_update_enabled()


def test_settings_dialog_saves_and_switches_language():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    next(b for b in at.sidebar.button if b.label == "Ayarlar").click().run()
    assert not at.exception
    next(r for r in at.radio if r.key == "cq_lang").set_value("en").run()
    next(s for s in at.slider if s.key == "cq_w_cover").set_value(70).run()
    total = sum(at.slider(key=f"cq_w_{k}").value for k in settings.SCORE_KEYS)
    assert total == 100
    next(b for b in at.button if b.key == "cq_save").click().run()
    assert not at.exception
    saved = settings.load()
    assert saved["appearance"]["language"] == "en" and saved["weights"]["cover"] == 70
    assert any(b.label == "Run all analyses" for b in at.sidebar.button)
    assert "Settings" in [b.label for b in at.sidebar.button]


def _explain(code):
    from core.syntax_help import explain
    try:
        compile(code, "x", "exec")
    except SyntaxError as exc:
        return explain(code, exc)
    raise AssertionError("kod derlendi")


def test_syntax_help_explains_problem_and_fix_in_both_languages():
    info = _explain("def topla(a, b):\n//sdsdsd\nreturn a + b\n")
    assert info.line == 2 and info.line_text == "//sdsdsd"
    assert "girinti" in info.problem and "4 boşluk" in info.fix
    assert any("#" in h for h in info.hints)
    assert info.original.startswith("IndentationError")
    data = settings.load()
    data["appearance"]["language"] = "en"
    settings.save(data)
    info = _explain("def topla(a, b):\n//sdsdsd\nreturn a + b\n")
    assert "indent" in info.problem and "4 spaces" in info.fix
    assert any("`#`" in h for h in info.hints)


def test_syntax_help_common_mistakes():
    assert "`:`" in _explain("if x > 1\n    pass\n").fix
    assert "kapat" in _explain("print('a'\n").problem
    assert "print(" in _explain("print 'x'\n").fix
    hints = _explain("x === 1\n").hints
    assert any("==" in h for h in hints)
    # Metin içindeki işaretler yanlış ipucu üretmez
    assert not _explain("s = 'a && b // c'\nx === 1\n").hints[1:]
