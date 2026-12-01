"""Python fonksiyonları için kontrol akış grafiği (CFG) üretimi.

Her fonksiyon için ayrı bir ``networkx.DiGraph`` oluşturulur:

* Düğümler temel bloklardır (art arda çalışan basit ifadeler tek blokta toplanır).
  Öznitelikler: ``kind`` (entry, exit, block, cond, loop, return, raise, break,
  continue, try, except, with), ``label`` ve ``lines`` (kaynak satır numaraları).
* Kenarlar akışı gösterir; koşullu dallarda ``label`` özniteliği ``True``/``False``,
  döngü geri dönüşlerinde ``back`` olur.

Bu grafik ileride RL ortamında dal/satır kapsamını takip etmek için de kullanılır.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

import networkx as nx

# (düğüm id, kenar etiketi) çiftleri: bir sonraki bloğa bağlanacak açık uçlar
Pred = tuple[int, str | None]

_COMPOUND = (
    ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith,
    ast.Return, ast.Raise, ast.Break, ast.Continue,
)
if hasattr(ast, "TryStar"):
    _COMPOUND += (ast.TryStar,)
if hasattr(ast, "Match"):
    _COMPOUND += (ast.Match,)


@dataclass
class _LoopContext:
    header: int
    breaks: list[Pred] = field(default_factory=list)


def _short(node: ast.AST, limit: int = 40) -> str:
    text = ast.unparse(node).replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1] + "…"


class CFGBuilder:
    """Tek bir fonksiyon tanımından CFG kurar."""

    def __init__(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.func = func
        self.graph = nx.DiGraph(name=func.name)
        self._next_id = 0
        self._loops: list[_LoopContext] = []

    # ---- yardımcılar -------------------------------------------------
    def _new(self, kind: str, label: str, lines: list[int] | None = None) -> int:
        node_id = self._next_id
        self._next_id += 1
        self.graph.add_node(node_id, kind=kind, label=label, lines=list(lines or []))
        return node_id

    def _connect(self, preds: list[Pred], target: int) -> None:
        for source, label in preds:
            if self.graph.has_edge(source, target):
                continue
            self.graph.add_edge(source, target, label=label)

    # ---- ana giriş ---------------------------------------------------
    def build(self) -> nx.DiGraph:
        self.entry = self._new("entry", f"def {self.func.name}", [self.func.lineno])
        self.exit = self._new("exit", "exit")
        exits = self._body(self._strip_docstring(self.func.body), [(self.entry, None)])
        self._connect(exits, self.exit)
        self.graph.graph.update(entry=self.entry, exit=self.exit)
        return self.graph

    @staticmethod
    def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            return body[1:]
        return body

    # ---- ifade listeleri ---------------------------------------------
    def _body(self, stmts: list[ast.stmt], preds: list[Pred]) -> list[Pred]:
        block: int | None = None
        for stmt in stmts:
            if not preds:  # return/raise/break sonrası erişilemeyen kod
                break
            if not isinstance(stmt, _COMPOUND):
                if block is None:
                    block = self._new("block", "", [])
                    self._connect(preds, block)
                    preds = [(block, None)]
                data = self.graph.nodes[block]
                data["lines"].append(stmt.lineno)
                data["label"] = (data["label"] + "\n" if data["label"] else "") + _short(stmt)
                continue
            block = None
            preds = self._compound(stmt, preds)
        return preds

    def _compound(self, stmt: ast.stmt, preds: list[Pred]) -> list[Pred]:
        if isinstance(stmt, ast.If):
            return self._if(stmt, preds)
        if isinstance(stmt, (ast.For, ast.AsyncFor, ast.While)):
            return self._loop(stmt, preds)
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            head = self._new("with", f"with {', '.join(_short(i) for i in stmt.items)}",
                             [stmt.lineno])
            self._connect(preds, head)
            return self._body(stmt.body, [(head, None)])
        if isinstance(stmt, ast.Return):
            node = self._new("return", _short(stmt), [stmt.lineno])
            self._connect(preds, node)
            self._connect([(node, None)], self.exit)
            return []
        if isinstance(stmt, ast.Raise):
            node = self._new("raise", _short(stmt), [stmt.lineno])
            self._connect(preds, node)
            self._connect([(node, "raise")], self.exit)
            return []
        if isinstance(stmt, ast.Break):
            node = self._new("break", "break", [stmt.lineno])
            self._connect(preds, node)
            if self._loops:
                self._loops[-1].breaks.append((node, None))
            return []
        if isinstance(stmt, ast.Continue):
            node = self._new("continue", "continue", [stmt.lineno])
            self._connect(preds, node)
            if self._loops:
                self._connect([(node, "back")], self._loops[-1].header)
            return []
        if hasattr(ast, "Match") and isinstance(stmt, ast.Match):
            return self._match(stmt, preds)
        return self._try(stmt, preds)

    # ---- dallanma yapıları -------------------------------------------
    def _if(self, stmt: ast.If, preds: list[Pred]) -> list[Pred]:
        cond = self._new("cond", f"if {_short(stmt.test)}", [stmt.lineno])
        self._connect(preds, cond)
        then_exits = self._body(stmt.body, [(cond, "True")])
        if stmt.orelse:
            else_exits = self._body(stmt.orelse, [(cond, "False")])
        else:
            else_exits = [(cond, "False")]
        return then_exits + else_exits

    def _loop(self, stmt: ast.For | ast.AsyncFor | ast.While, preds: list[Pred]) -> list[Pred]:
        if isinstance(stmt, ast.While):
            label = f"while {_short(stmt.test)}"
        else:
            target = _short(stmt.target)
            if isinstance(stmt.target, ast.Tuple):
                target = target.strip("()")
            label = f"for {target} in {_short(stmt.iter)}"
        header = self._new("loop", label, [stmt.lineno])
        self._connect(preds, header)
        ctx = _LoopContext(header)
        self._loops.append(ctx)
        body_exits = self._body(stmt.body, [(header, "True")])
        self._connect([(n, "back") for n, _ in body_exits], header)
        self._loops.pop()
        if stmt.orelse:
            else_exits = self._body(stmt.orelse, [(header, "False")])
        else:
            else_exits = [(header, "False")]
        return else_exits + ctx.breaks

    def _try(self, stmt: ast.stmt, preds: list[Pred]) -> list[Pred]:
        head = self._new("try", "try", [stmt.lineno])
        self._connect(preds, head)
        body_exits = self._body(stmt.body, [(head, None)])
        exits: list[Pred] = []
        for handler in stmt.handlers:
            kind = _short(handler.type) if handler.type else "Exception"
            node = self._new("except", f"except {kind}", [handler.lineno])
            self._connect([(head, "except")], node)
            exits += self._body(handler.body, [(node, None)])
        exits += self._body(stmt.orelse, body_exits) if stmt.orelse else body_exits
        if stmt.finalbody:
            exits = self._body(stmt.finalbody, exits)
        return exits

    def _match(self, stmt: ast.stmt, preds: list[Pred]) -> list[Pred]:
        head = self._new("cond", f"match {_short(stmt.subject)}", [stmt.lineno])
        self._connect(preds, head)
        exits: list[Pred] = []
        for case in stmt.cases:
            node = self._new("cond", f"case {_short(case.pattern)}", [case.pattern.lineno])
            self._connect([(head, None)], node)
            exits += self._body(case.body, [(node, "True")])
        exits.append((head, "no match"))
        return exits


def iter_functions(tree: ast.AST):
    """Modüldeki tüm fonksiyonları (sınıf metotları ve iç içe olanlar dahil) sırayla verir."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _qualified_names(tree: ast.AST) -> dict[int, str]:
    """Sınıf metotları için ``Sınıf.metot`` biçiminde adlar (id(düğüm) -> ad)."""
    names: dict[int, str] = {}
    for cls in ast.walk(tree):
        if isinstance(cls, ast.ClassDef):
            for node in cls.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    names[id(node)] = f"{cls.name}.{node.name}"
    return names


def build_cfgs(source: str) -> dict[str, nx.DiGraph]:
    """Kaynak koddaki her fonksiyon ve sınıf metodu için CFG üretir.

    Anahtar fonksiyon adıdır; metotlarda ``Sınıf.metot`` kullanılır."""
    tree = ast.parse(source)
    qualified = _qualified_names(tree)
    cfgs: dict[str, nx.DiGraph] = {}
    for func in iter_functions(tree):
        name = qualified.get(id(func), func.name)
        key = name if name not in cfgs else f"{name}@L{func.lineno}"
        cfgs[key] = CFGBuilder(func).build()
    return cfgs


def cyclomatic_complexity(cfg: nx.DiGraph) -> int:
    """McCabe karmaşıklığı: E - N + 2 (tek bağlı bileşen için)."""
    return cfg.number_of_edges() - cfg.number_of_nodes() + 2
