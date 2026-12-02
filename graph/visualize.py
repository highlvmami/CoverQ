"""CFG ve AST grafiklerini matplotlib ile çizer (Graphviz gerektirmez)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # ekransız ortamlarda ve Streamlit içinde güvenli
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402

KIND_COLORS = {
    "entry": "#4C9F70",
    "exit": "#C0504D",
    "block": "#DCE6F2",
    "cond": "#F7C873",
    "loop": "#F4A259",
    "return": "#9BBB59",
    "raise": "#E06666",
    "break": "#B4A7D6",
    "continue": "#B4A7D6",
    "try": "#8DB3E2",
    "except": "#E6B8AF",
    "with": "#A2C4C9",
}


def _layered_layout(graph: nx.DiGraph, root) -> dict:
    """Kökten itibaren katmanlı (yukarıdan aşağı) yerleşim; geri kenarlar yok sayılır."""
    forward = nx.DiGraph()
    forward.add_nodes_from(graph.nodes)
    forward.add_edges_from(
        (u, v) for u, v, d in graph.edges(data=True) if d.get("label") != "back"
    )
    depth: dict = {root: 0}
    for node in nx.topological_sort(forward) if nx.is_directed_acyclic_graph(forward) \
            else nx.bfs_tree(forward, root):
        for succ in forward.successors(node):
            depth[succ] = max(depth.get(succ, 0), depth.get(node, 0) + 1)
    for node in graph.nodes:
        depth.setdefault(node, max(depth.values(), default=0) + 1)
    for node in forward.nodes:
        forward.nodes[node]["layer"] = depth[node]
    # align="horizontal": her katman yatay bir satır; kök en üstte olsun diye y çevrilir
    pos = nx.multipartite_layout(forward, subset_key="layer", align="horizontal")
    return {n: (float(p[0]), -float(p[1])) for n, p in pos.items()}


def draw_cfg(cfg: nx.DiGraph, path: str | Path | None = None, title: str | None = None):
    """CFG'yi çizer. ``path`` verilirse PNG olarak kaydeder; figürü döndürür."""
    entry = cfg.graph.get("entry", next(iter(cfg.nodes)))
    pos = _layered_layout(cfg, entry)

    layers = len({round(p[1], 6) for p in pos.values()})
    width = max(len([1 for p in pos.values() if round(p[1], 6) == y])
                for y in {round(p[1], 6) for p in pos.values()})
    fig, ax = plt.subplots(figsize=(max(6, width * 3.2), max(6, layers * 1.3)))

    colors = [KIND_COLORS.get(cfg.nodes[n].get("kind"), "#DDDDDD") for n in cfg.nodes]
    labels = {n: _node_text(cfg.nodes[n]) for n in cfg.nodes}

    back = [(u, v) for u, v, d in cfg.edges(data=True) if d.get("label") == "back"]
    normal = [e for e in cfg.edges if e not in back]
    nx.draw_networkx_edges(cfg, pos, edgelist=normal, ax=ax, arrows=True,
                           arrowsize=14, node_size=2600, edge_color="#555555")
    nx.draw_networkx_edges(cfg, pos, edgelist=back, ax=ax, arrows=True, arrowsize=14,
                           node_size=2600, style="dashed", edge_color="#999999",
                           connectionstyle="arc3,rad=0.35")
    for node, (x, y) in pos.items():
        ax.text(x, y, labels[node], ha="center", va="center", fontsize=8,
                bbox=dict(boxstyle="round,pad=0.4", fc=colors[list(cfg.nodes).index(node)],
                          ec="#333333", lw=0.8))
    edge_labels = {(u, v): d["label"] for u, v, d in cfg.edges(data=True)
                   if d.get("label") in ("True", "False", "except", "raise")}
    nx.draw_networkx_edge_labels(cfg, pos, edge_labels=edge_labels, ax=ax, font_size=7,
                                 font_color="#1F4E79")

    ax.set_title(title or f"CFG: {cfg.graph.get('name', '')}")
    ax.axis("off")
    ax.margins(0.12)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def _node_text(data: dict) -> str:
    lines = data.get("lines") or []
    head = f"L{lines[0]}" if len(lines) == 1 else (f"L{lines[0]}-{lines[-1]}" if lines else "")
    label = data.get("label", "")
    return f"{head}\n{label}" if head and data.get("kind") not in ("entry",) else label


def _tree_layout(tree: nx.DiGraph, root) -> dict:
    """Ağaç yerleşimi: yapraklar soldan sağa sıralanır, ebeveyn çocuklarının ortasında durur.

    Kenar kesişmesi olmaz ve çocuklar AST'deki sıralarıyla görünür.
    """
    pos: dict = {}
    next_x = 0

    def place(node, depth: int) -> float:
        nonlocal next_x
        children = sorted(tree.successors(node))
        if not children:
            x = float(next_x)
            next_x += 1
        else:
            xs = [place(child, depth + 1) for child in children]
            x = (xs[0] + xs[-1]) / 2
        pos[node] = (x, -float(depth))
        return x

    place(root, 0)
    return pos


def draw_ast(graph: nx.DiGraph, path: str | Path | None = None, title: str = "AST"):
    """AST ağacını çizer."""
    pos = _tree_layout(graph, 0)
    leaves = sum(1 for n in graph if graph.out_degree(n) == 0)
    depth = int(-min(y for _, y in pos.values())) + 1
    # Çok büyük ağaçlarda çizim boyutu sınırlanır (bellek ve süre)
    fig, ax = plt.subplots(figsize=(min(60, max(8, leaves * 0.9)),
                                    min(40, max(5, depth * 0.9))))
    nx.draw_networkx_edges(graph, pos, ax=ax, arrows=False, edge_color="#888888")
    for node, (x, y) in pos.items():
        ax.text(x, y, graph.nodes[node]["label"], ha="center", va="center", fontsize=6,
                bbox=dict(boxstyle="round,pad=0.25", fc="#DCE6F2", ec="#333333", lw=0.5))
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig
