"""White box testleri: core/syntax_help.py (WB-SYN-xx)."""
from core.syntax_help import _code_part, explain


def _err(src):
    try:
        compile(src, "<t>", "exec")
    except SyntaxError as exc:
        return exc
    raise AssertionError("hata bekleniyordu")


def test_wb_syn_01_kural_eslesir():
    """Dal: _RULES döngüsünde eşleşme (break)."""
    src = "def f():\nreturn 1\n"
    h = explain(src, _err(src))
    assert "girinti" in h.problem.lower() and h.line == 2 and h.line_text == "return 1"


def test_wb_syn_02_hicbir_kural_eslesmez():
    """Dal: _RULES döngüsü eşleşmeden biter -> varsayılan sorun/çözüm."""
    h = explain("x", SyntaxError("tamamen bilinmeyen", ("<t>", 1, 1, "x", 1, 1)))
    assert h.problem == "Python bu satırı anlayamadı."


def test_wb_syn_03_satir_araligi_disinda():
    """Koşul: line var VE 0 < line <= len(lines) -> False kolu: exc.text kullanılır."""
    exc = SyntaxError("invalid syntax", ("<t>", 9, 1, "yedek metin\n", 9, 2))
    assert explain("x = 1", exc).line_text == "yedek metin"
    exc = SyntaxError("invalid syntax")
    assert explain("x = 1", exc).line_text == ""


def test_wb_syn_04_ipucu_baska_satirda():
    """Dallar: ipucu bulundu ve hit != line -> '(satır n)' eklenir; hit == line -> eklenmez."""
    src = "// yorum\nx = 1;\nif a && b:\n    pass\n"
    h = explain(src, _err(src))
    assert any("(satır 2)" in t for t in h.hints)
    assert any("`#`" in t and "satır" not in t.split("`#`")[1] for t in h.hints)


def test_wb_syn_05_metin_icindeki_isaretler_ipucu_uretmez():
    """Dal: smart False -> _code_part metin ve yorumları temizler."""
    assert _code_part('x = "a && b"  # //') == "x = ''  "
    src = 'x = "a; b //"\ny = (\n'
    assert explain(src, _err(src)).hints == []


def test_wb_syn_06_akilli_tirnak_ham_metinde_aranir():
    """Dal: smart True -> satır temizlenmeden aranır."""
    src = "x = “a”\n"
    assert any("akıllı" in t for t in explain(src, _err(src)).hints)
