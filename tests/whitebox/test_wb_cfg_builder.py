"""White box testleri: graph/cfg_builder.py

Her test, CFGBuilder içindeki belirli bir dalı (if/elif kolu) ya da yolu çalıştırır.
Test kimlikleri (WB-CFG-xx) docs/white-box-testleri.md içindeki tabloyla eşleşir.
"""
import ast

import networkx as nx
import pytest

from graph.cfg_builder import CFGBuilder, _short, build_cfgs, cyclomatic_complexity


def _cfg(source: str, name: str = "f") -> nx.DiGraph:
    return build_cfgs(source)[name]


def _kinds(cfg: nx.DiGraph) -> list[str]:
    return [d["kind"] for _, d in cfg.nodes(data=True)]


def _edge_labels(cfg: nx.DiGraph) -> list:
    return sorted(str(d["label"]) for *_, d in cfg.edges(data=True))


def test_wb_cfg_01_duz_kod_tek_blok_docstring_atlanir():
    """Yol: _strip_docstring True dalı -> _body basit ifade dalı (blok oluştur + blok genişlet)."""
    cfg = _cfg('def f(a):\n    """belge"""\n    x = a\n    y = x\n    return y\n')
    blocks = [d for _, d in cfg.nodes(data=True) if d["kind"] == "block"]
    assert len(blocks) == 1 and blocks[0]["lines"] == [3, 4]
    assert "belge" not in blocks[0]["label"]
    assert cyclomatic_complexity(cfg) == 1


def test_wb_cfg_02_docstring_olmayan_govde_korunur():
    """Yol: _strip_docstring False dalı (ilk ifade string sabiti değil)."""
    cfg = _cfg("def f():\n    1\n")
    assert any(d["kind"] == "block" for _, d in cfg.nodes(data=True))


def test_wb_cfg_03_else_olmayan_if():
    """Dal: _if -> stmt.orelse False; False kenarı doğrudan çıkışa gider."""
    cfg = _cfg("def f(a):\n    if a:\n        a = 1\n")
    cond = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "cond")
    labels = {d["label"] for _, _, d in cfg.out_edges(cond, data=True)}
    assert labels == {"True", "False"}
    assert cfg.has_edge(cond, cfg.graph["exit"])
    assert cyclomatic_complexity(cfg) == 2


def test_wb_cfg_04_else_olan_if():
    """Dal: _if -> stmt.orelse True; iki kol da ayrı bloğa gider."""
    cfg = _cfg("def f(a):\n    if a:\n        b = 1\n    else:\n        b = 2\n    return b\n")
    cond = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "cond")
    assert not cfg.has_edge(cond, cfg.graph["exit"])
    assert cfg.out_degree(cond) == 2


def test_wb_cfg_05_for_dongusu_tuple_hedef_ve_else():
    """Dallar: _loop -> For, hedef Tuple (parantez soyulur), orelse True; geri kenar."""
    cfg = _cfg("def f(d):\n    for k, v in d:\n        x = k\n    else:\n        x = 0\n")
    header = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "loop")
    assert cfg.nodes[header]["label"] == "for k, v in d"
    assert "back" in _edge_labels(cfg)
    assert any(d["label"] == "False" for _, _, d in cfg.out_edges(header, data=True))


def test_wb_cfg_06_while_break_donguden_cikar():
    """Dallar: _loop -> While, orelse False; _compound -> Break (döngü içinde)."""
    cfg = _cfg("def f(n):\n    while n:\n        if n == 3:\n            break\n        n -= 1\n"
               "    return n\n")
    brk = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "break")
    ret = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "return")
    assert cfg.has_edge(brk, ret)
    header = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "loop")
    assert cfg.nodes[header]["label"] == "while n"


def test_wb_cfg_07_continue_basliga_doner():
    """Dal: _compound -> Continue (döngü içinde): geri kenar başlığa bağlanır."""
    cfg = _cfg("def f(xs):\n    for x in xs:\n        continue\n")
    cont = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "continue")
    header = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "loop")
    assert cfg.edges[cont, header]["label"] == "back"


def test_wb_cfg_08_dongu_disinda_break_continue():
    """Dallar: Break ve Continue için self._loops boş (False) kolu: kenar eklenmez."""
    cfg = _cfg("def f():\n    break\n")
    brk = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "break")
    assert cfg.out_degree(brk) == 0
    cfg = _cfg("def f():\n    continue\n")
    cont = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "continue")
    assert cfg.out_degree(cont) == 0


def test_wb_cfg_09_return_sonrasi_erisilemeyen_kod():
    """Yol: _body -> `not preds` True: return sonrası ifadeler grafiğe eklenmez."""
    cfg = _cfg("def f():\n    return 1\n    x = 2\n")
    assert "block" not in _kinds(cfg)
    assert all(3 not in d["lines"] for _, d in cfg.nodes(data=True))


def test_wb_cfg_10_raise_kenari():
    """Dal: _compound -> Raise: çıkışa 'raise' etiketli kenar."""
    cfg = _cfg("def f():\n    raise ValueError()\n")
    node = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "raise")
    assert cfg.edges[node, cfg.graph["exit"]]["label"] == "raise"


def test_wb_cfg_11_with_blogu():
    """Dal: _compound -> With."""
    cfg = _cfg("def f(p):\n    with open(p) as fh:\n        x = fh.read()\n")
    head = next(d for _, d in cfg.nodes(data=True) if d["kind"] == "with")
    assert head["label"].startswith("with open(p)")


def test_wb_cfg_12_try_tum_parcalar():
    """Dallar: _try -> tipli ve tipsiz handler, orelse True, finalbody True."""
    cfg = _cfg("def f():\n    try:\n        a = 1\n    except ValueError:\n        a = 2\n"
               "    except:\n        a = 3\n    else:\n        a = 4\n    finally:\n"
               "        a = 5\n    return a\n")
    labels = sorted(d["label"] for _, d in cfg.nodes(data=True) if d["kind"] == "except")
    assert labels == ["except Exception", "except ValueError"]
    finally_block = next(n for n, d in cfg.nodes(data=True) if 11 in d["lines"])
    assert cfg.in_degree(finally_block) == 3  # else + iki except gövdesi


def test_wb_cfg_13_try_else_ve_finally_yok():
    """Dallar: _try -> orelse False, finalbody False."""
    cfg = _cfg("def f():\n    try:\n        a = 1\n    except Exception:\n        a = 2\n")
    assert _kinds(cfg).count("except") == 1
    assert nx.has_path(cfg, cfg.graph["entry"], cfg.graph["exit"])


def test_wb_cfg_14_match_case_ve_eslesmeme():
    """Dal: _compound -> Match: her case ayrı düğüm + 'no match' çıkışı."""
    cfg = _cfg("def f(x):\n    match x:\n        case 1:\n            return 'a'\n"
               "        case _:\n            return 'b'\n")
    head = next(n for n, d in cfg.nodes(data=True) if d["label"].startswith("match"))
    cases = [d for _, d in cfg.nodes(data=True) if d["label"].startswith("case")]
    assert len(cases) == 2
    assert cfg.edges[head, cfg.graph["exit"]]["label"] == "no match"


def test_wb_cfg_15_ayni_adli_fonksiyonlar_satirla_ayrilir():
    """Dal: build_cfgs -> ad zaten var (True kolu): anahtar 'ad@L<satır>'."""
    cfgs = build_cfgs("def f():\n    def g():\n        pass\n\n"
                      "def h():\n    def g():\n        pass\n")
    assert set(cfgs) == {"f", "h", "g", "g@L6"}
    # Sınıf metotları Sınıf.metot adıyla ayrılır
    assert set(build_cfgs("def f():\n    pass\n\nclass A:\n    def f(self):\n        pass\n")) \
        == {"f", "A.f"}


def test_wb_cfg_16_connect_var_olan_kenari_atlar():
    """Dal: _connect -> has_edge True: kenar ikinci kez eklenmez, etiketi değişmez."""
    builder = CFGBuilder(ast.parse("def f():\n    pass\n").body[0])
    builder.build()
    entry, exit_ = builder.graph.graph["entry"], builder.graph.graph["exit"]
    builder._connect([(entry, "x")], exit_)
    builder._connect([(entry, "y")], exit_)
    assert builder.graph.edges[entry, exit_]["label"] == "x"


@pytest.mark.parametrize("text, expected_len", [("a" * 40, 40), ("a" * 41, 40)])
def test_wb_cfg_17_short_sinir_degerleri(text, expected_len):
    """Koşul: len(text) <= limit (40 -> True, 41 -> False ve '…' ile kısaltma)."""
    out = _short(ast.parse(text).body[0].value)
    assert len(out) == expected_len
    assert out.endswith("…") == (len(text) > 40)
