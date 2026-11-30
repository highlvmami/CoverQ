"""US1 white box testleri: CFG ve AST üretimi."""
import pytest

from core.datasets import get_humaneval, load_humaneval
from graph.ast_graph import build_ast_graph
from graph.cfg_builder import build_cfgs, cyclomatic_complexity


def _kinds(cfg):
    return [d["kind"] for _, d in cfg.nodes(data=True)]


def test_sequential_code_single_path():
    cfg = build_cfgs("def f(a):\n    b = a + 1\n    c = b * 2\n    return c\n")["f"]
    assert cyclomatic_complexity(cfg) == 1
    block = [d for _, d in cfg.nodes(data=True) if d["kind"] == "block"]
    assert len(block) == 1 and block[0]["lines"] == [2, 3]


def test_if_else_has_true_false_edges():
    src = "def f(x):\n    if x > 0:\n        return 1\n    else:\n        return -1\n"
    cfg = build_cfgs(src)["f"]
    labels = {d["label"] for _, _, d in cfg.edges(data=True)}
    assert {"True", "False"} <= labels
    assert cyclomatic_complexity(cfg) == 2


def test_loop_has_back_edge_and_break_exits_loop():
    src = (
        "def f(xs):\n"
        "    for x in xs:\n"
        "        if x:\n"
        "            break\n"
        "    return 0\n"
    )
    cfg = build_cfgs(src)["f"]
    assert any(d["label"] == "back" for _, _, d in cfg.edges(data=True))
    brk = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "break")
    ret = next(n for n, d in cfg.nodes(data=True) if d["kind"] == "return")
    assert cfg.has_edge(brk, ret)
    assert cyclomatic_complexity(cfg) == 3


def test_try_except_and_unreachable_code():
    src = (
        "def f(x):\n"
        "    try:\n"
        "        return int(x)\n"
        "        print('ulaşılamaz')\n"
        "    except ValueError:\n"
        "        return None\n"
    )
    cfg = build_cfgs(src)["f"]
    assert "except" in _kinds(cfg)
    all_lines = {ln for _, d in cfg.nodes(data=True) for ln in d["lines"]}
    assert 4 not in all_lines


def test_every_node_reaches_exit_humaneval_0():
    cfg = build_cfgs(get_humaneval(0).source)["has_close_elements"]
    exit_node = cfg.graph["exit"]
    import networkx as nx
    assert all(nx.has_path(cfg, n, exit_node) for n in cfg.nodes)
    assert cyclomatic_complexity(cfg) == 5


def test_all_humaneval_problems_parse():
    samples = load_humaneval()
    assert len(samples) == 164
    for sample in samples:
        cfgs = build_cfgs(sample.source)
        assert sample.entry_point in cfgs, sample.task_id


def test_ast_graph_is_tree():
    g = build_ast_graph("def f(a):\n    return a + 1\n")
    assert g.number_of_edges() == g.number_of_nodes() - 1
    assert any(d["type"] == "FunctionDef" for _, d in g.nodes(data=True))


def test_get_humaneval_unknown_id():
    with pytest.raises(KeyError):
        get_humaneval(9999)
