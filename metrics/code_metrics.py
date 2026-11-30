"""US2: Kod metrikleri.

Modül düzeyinde ve fonksiyon düzeyinde metrik üretir. radon'un raw, Halstead,
cyclomatic complexity ve maintainability index ölçümlerine, AST üzerinden
hesaplanan iç içe geçme derinliği ve parametre sayısı eklenir.
"""
from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field

from radon.complexity import cc_rank, cc_visit
from radon.metrics import h_visit, mi_rank, mi_visit
from radon.raw import analyze

from graph.cfg_builder import iter_functions

# Arayüzde ve raporlarda kullanılan açıklamalar
METRIC_DESCRIPTIONS: dict[str, str] = {
    "loc": "Toplam satır sayısı",
    "lloc": "Mantıksal satır sayısı (ifade sayısı)",
    "sloc": "Kaynak kod satırı (boş ve yorum hariç)",
    "comments": "Yorum satırı sayısı",
    "multi": "Çok satırlı string (docstring) satırları",
    "blank": "Boş satır sayısı",
    "comment_ratio": "(Yorum + docstring) / LOC",
    "functions": "Fonksiyon ve metot sayısı",
    "classes": "Sınıf sayısı",
    "cc_total": "Toplam cyclomatic complexity",
    "cc_avg": "Fonksiyon başına ortalama cyclomatic complexity",
    "cc_max": "En yüksek cyclomatic complexity",
    "max_nesting": "En derin blok iç içe geçme seviyesi",
    "avg_params": "Fonksiyon başına ortalama parametre sayısı",
    "h_distinct_operators": "Halstead n1: farklı operatör sayısı",
    "h_distinct_operands": "Halstead n2: farklı operand sayısı",
    "h_total_operators": "Halstead N1: toplam operatör",
    "h_total_operands": "Halstead N2: toplam operand",
    "h_vocabulary": "Halstead kelime dağarcığı (n1 + n2)",
    "h_length": "Halstead uzunluk (N1 + N2)",
    "h_volume": "Halstead hacim",
    "h_difficulty": "Halstead zorluk",
    "h_effort": "Halstead efor",
    "h_time": "Halstead tahmini yazım süresi (sn)",
    "h_bugs": "Halstead tahmini hata sayısı",
    "mi": "Maintainability index (0-100, yüksek daha iyi)",
    "mi_rank": "Maintainability sınıfı (A iyi, C kötü)",
}

# Derinliği artıran kontrol blokları (def/class tanımları sayılmaz)
_NESTING_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With,
                  ast.AsyncWith)
if hasattr(ast, "Match"):
    _NESTING_NODES += (ast.Match,)


class MetricsError(ValueError):
    """Kod ayrıştırılamadığında fırlatılır."""


@dataclass
class FunctionMetrics:
    name: str
    lineno: int
    endline: int
    classname: str | None
    cc: int
    cc_rank: str
    params: int
    max_nesting: int
    lloc: int
    h_volume: float
    h_bugs: float


@dataclass
class ModuleMetrics:
    loc: int
    lloc: int
    sloc: int
    comments: int
    multi: int
    blank: int
    comment_ratio: float
    functions: int
    classes: int
    cc_total: int
    cc_avg: float
    cc_max: int
    max_nesting: int
    avg_params: float
    h_distinct_operators: int
    h_distinct_operands: int
    h_total_operators: int
    h_total_operands: int
    h_vocabulary: int
    h_length: int
    h_volume: float
    h_difficulty: float
    h_effort: float
    h_time: float
    h_bugs: float
    mi: float
    mi_rank: str
    per_function: list[FunctionMetrics] = field(default_factory=list)

    def summary(self) -> dict:
        """Fonksiyon listesi olmadan, düz sözlük (tablo/CSV için)."""
        data = asdict(self)
        data.pop("per_function")
        return data


def _nesting_depth(node: ast.AST, depth: int = 0) -> int:
    best = depth
    for child in ast.iter_child_nodes(node):
        child_depth = depth + 1 if isinstance(child, _NESTING_NODES) else depth
        best = max(best, _nesting_depth(child, child_depth))
    return best


def _param_count(func: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    a = func.args
    count = len(a.posonlyargs) + len(a.args) + len(a.kwonlyargs)
    count += bool(a.vararg) + bool(a.kwarg)
    if a.args and a.args[0].arg in ("self", "cls"):
        count -= 1
    return count


def compute_metrics(source: str) -> ModuleMetrics:
    """Kaynak kod için tüm metrikleri hesaplar."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise MetricsError(f"Kod ayrıştırılamadı (satır {exc.lineno}): {exc.msg}") from exc

    raw = analyze(source)
    halstead = h_visit(source)
    total = halstead.total
    blocks = sorted((b for b in cc_visit(source) if not hasattr(b, "methods")),  # sınıfları atla
                    key=lambda b: b.lineno)
    func_nodes = {(f.name, f.lineno): f for f in iter_functions(tree)}
    func_halstead = dict(halstead.functions)

    per_function: list[FunctionMetrics] = []
    for block in blocks:
        node = func_nodes.get((block.name, block.lineno))
        h = func_halstead.get(block.name)
        per_function.append(
            FunctionMetrics(
                name=block.name,
                lineno=block.lineno,
                endline=block.endline,
                classname=block.classname,
                cc=block.complexity,
                cc_rank=cc_rank(block.complexity),
                params=_param_count(node) if node else 0,
                max_nesting=_nesting_depth(node) if node else 0,
                lloc=analyze(ast.get_source_segment(source, node) or "").lloc if node else 0,
                h_volume=round(h.volume, 2) if h else 0.0,
                h_bugs=round(h.bugs, 4) if h else 0.0,
            )
        )

    ccs = [f.cc for f in per_function]
    params = [f.params for f in per_function]
    mi = mi_visit(source, multi=True)
    return ModuleMetrics(
        loc=raw.loc,
        lloc=raw.lloc,
        sloc=raw.sloc,
        comments=raw.comments,
        multi=raw.multi,
        blank=raw.blank,
        comment_ratio=round((raw.comments + raw.multi) / raw.loc, 3) if raw.loc else 0.0,
        functions=len(per_function),
        classes=sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree)),
        cc_total=sum(ccs),
        cc_avg=round(sum(ccs) / len(ccs), 2) if ccs else 0.0,
        cc_max=max(ccs, default=0),
        max_nesting=_nesting_depth(tree),
        avg_params=round(sum(params) / len(params), 2) if params else 0.0,
        h_distinct_operators=total.h1,
        h_distinct_operands=total.h2,
        h_total_operators=total.N1,
        h_total_operands=total.N2,
        h_vocabulary=total.vocabulary,
        h_length=total.length,
        h_volume=round(total.volume, 2),
        h_difficulty=round(total.difficulty, 2),
        h_effort=round(total.effort, 2),
        h_time=round(total.time, 2),
        h_bugs=round(total.bugs, 4),
        mi=round(mi, 2),
        mi_rank=mi_rank(mi),
        per_function=per_function,
    )
