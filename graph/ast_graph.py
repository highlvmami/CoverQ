"""Python AST ağacını networkx yönlü grafiğine çevirir."""
from __future__ import annotations

import ast

import networkx as nx

# Grafikte gösterilmeyecek, gürültü yaratan düğüm türleri
_SKIP = (ast.Load, ast.Store, ast.Del, ast.expr_context, ast.operator,
         ast.boolop, ast.cmpop, ast.unaryop)


def _label(node: ast.AST) -> str:
    name = type(node).__name__
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return f"{name}\n{node.name}"
    if isinstance(node, ast.Name):
        return f"Name\n{node.id}"
    if isinstance(node, ast.arg):
        return f"arg\n{node.arg}"
    if isinstance(node, ast.Constant):
        text = repr(node.value)
        return f"Constant\n{text[:15] + '…' if len(text) > 15 else text}"
    if isinstance(node, ast.Attribute):
        return f"Attribute\n.{node.attr}"
    if isinstance(node, (ast.BinOp, ast.AugAssign)):
        return f"{name}\n{type(node.op).__name__}"
    if isinstance(node, ast.Compare):
        return f"Compare\n{' '.join(type(op).__name__ for op in node.ops)}"
    return name


def build_ast_graph(source: str | ast.AST) -> nx.DiGraph:
    """Kaynak koddan (veya hazır AST'den) ebeveyn -> çocuk kenarlı bir ağaç grafiği üretir.

    Düğüm öznitelikleri: ``label``, ``type``, ``lineno`` (varsa).
    """
    tree = ast.parse(source) if isinstance(source, str) else source
    graph = nx.DiGraph()
    counter = 0

    def visit(node: ast.AST, parent: int | None) -> None:
        nonlocal counter
        node_id = counter
        counter += 1
        graph.add_node(
            node_id,
            label=_label(node),
            type=type(node).__name__,
            lineno=getattr(node, "lineno", None),
        )
        if parent is not None:
            graph.add_edge(parent, node_id)
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, _SKIP):
                visit(child, node_id)

    visit(tree, None)
    return graph
