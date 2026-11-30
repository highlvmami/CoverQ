"""US5: Mutation testing.

Kaynak koda küçük hatalar (mutant) eklenir ve testlerin bu hataları yakalayıp
yakalamadığı ölçülür:

    mutation score = öldürülen mutant / toplam mutant

Operatörler mutmut'taki temel operatörlerle aynı mantıktadır (aritmetik,
karşılaştırma, mantıksal, sabit, return). Mutmut 3 Windows'ta çalışmadığı için
CoverQ kendi AST tabanlı motorunu kullanır; böylece her işletim sisteminde
aynı sonuç alınır.

Tüm mutantlar tek bir alt süreçte çalıştırılır: her mutant için mutasyonlu
modül yeniden oluşturulur ve test dosyasındaki ``test_*`` fonksiyonları
çağrılır. Sonsuz döngüye giren mutantlar satır olayı sınırıyla kesilir ve
"zaman aşımı" sayılır.
"""
from __future__ import annotations

import ast
import copy
import json
import sys
import tempfile
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from core.config import Config
from core.logger import get_logger
from core.resumable import run_resumable

log = get_logger("mutation")

# ---------------------------------------------------------------------------
# Mutasyon operatörleri
# ---------------------------------------------------------------------------
_BINOP_SWAP = {
    ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
    ast.FloorDiv: ast.Div, ast.Mod: ast.Mult, ast.Pow: ast.Mult,
    ast.LShift: ast.RShift, ast.RShift: ast.LShift,
    ast.BitAnd: ast.BitOr, ast.BitOr: ast.BitAnd,
}
_CMP_SWAP = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}
_OP_SYMBOL = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//",
    ast.Mod: "%", ast.Pow: "**", ast.LShift: "<<", ast.RShift: ">>", ast.BitAnd: "&",
    ast.BitOr: "|", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==",
    ast.NotEq: "!=", ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in",
    ast.And: "and", ast.Or: "or",
}

OPERATOR_NAMES = {
    "AOR": "Aritmetik operatör",
    "ROR": "Karşılaştırma operatörü",
    "LCR": "Mantıksal bağlaç",
    "UOD": "Tekli operatör silme",
    "CRP": "Sabit değiştirme",
    "RET": "Return değeri",
    "ASR": "Atamalı operatör",
}


@dataclass(frozen=True)
class Mutant:
    id: int
    operator: str       # AOR, ROR, ...
    lineno: int
    description: str    # ör. "< -> <="
    source: str         # mutasyonlu modülün tam kaynağı


class _Site:
    """Ağaçta mutasyona uğratılabilecek tek bir nokta."""

    def __init__(self, path: list, operator: str, lineno: int, description: str, apply):
        self.path, self.operator, self.lineno = path, operator, lineno
        self.description, self.apply = description, apply


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def _sites(tree: ast.AST) -> list[_Site]:
    """Mutasyon noktalarını, ağaçtaki yollarıyla birlikte toplar."""
    skip = _docstring_nodes(tree)
    sites: list[_Site] = []

    def walk(node: ast.AST, path: list, in_annotation: bool = False) -> None:
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAP:
            new = _BINOP_SWAP[type(node.op)]
            sites.append(_Site(path, "AOR", line, f"{_OP_SYMBOL[type(node.op)]} → {_OP_SYMBOL[new]}",
                               lambda n, new=new: setattr(n, "op", new())))
        elif isinstance(node, ast.AugAssign) and type(node.op) in _BINOP_SWAP:
            new = _BINOP_SWAP[type(node.op)]
            sites.append(_Site(path, "ASR", line,
                               f"{_OP_SYMBOL[type(node.op)]}= → {_OP_SYMBOL[new]}=",
                               lambda n, new=new: setattr(n, "op", new())))
        elif isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in _CMP_SWAP:
                    new = _CMP_SWAP[type(op)]

                    def apply(n, i=i, new=new):
                        n.ops[i] = new()
                    sites.append(_Site(path, "ROR", line,
                                       f"{_OP_SYMBOL[type(op)]} → {_OP_SYMBOL[new]}", apply))
        elif isinstance(node, ast.BoolOp):
            new = ast.Or if isinstance(node.op, ast.And) else ast.And
            sites.append(_Site(path, "LCR", line, f"{_OP_SYMBOL[type(node.op)]} → {_OP_SYMBOL[new]}",
                               lambda n, new=new: setattr(n, "op", new())))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub)):
            symbol = "not" if isinstance(node.op, ast.Not) else "-"
            sites.append(_Site(path, "UOD", line, f"{symbol} kaldırıldı", "unwrap"))
        elif isinstance(node, ast.Constant) and id(node) not in skip and not in_annotation:
            value = node.value
            if isinstance(value, bool):
                sites.append(_Site(path, "CRP", line, f"{value} → {not value}",
                                   lambda n: setattr(n, "value", not n.value)))
            elif isinstance(value, int):
                new_value = value + 1
                sites.append(_Site(path, "CRP", line, f"{value} → {new_value}",
                                   lambda n, v=new_value: setattr(n, "value", v)))
            elif isinstance(value, float):
                new_value = value + 1.0
                sites.append(_Site(path, "CRP", line, f"{value} → {new_value}",
                                   lambda n, v=new_value: setattr(n, "value", v)))
            elif isinstance(value, str):
                new_value = "XX" + value + "XX" if value else "XX"
                sites.append(_Site(path, "CRP", line, f"{value!r} → {new_value!r}",
                                   lambda n, v=new_value: setattr(n, "value", v)))
        elif isinstance(node, ast.Return) and node.value is not None \
                and not (isinstance(node.value, ast.Constant) and node.value.value is None):
            sites.append(_Site(path, "RET", line, "return değeri → None",
                               lambda n: setattr(n, "value", ast.Constant(None))))

        for name, value in ast.iter_fields(node):
            annotation = in_annotation or name in ("annotation", "returns")
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if isinstance(item, ast.AST):
                        walk(item, path + [(name, i)], annotation)
            elif isinstance(value, ast.AST):
                walk(value, path + [(name, None)], annotation)

    walk(tree, [])
    return sites


def _resolve(tree: ast.AST, path: list):
    parent, node = None, tree
    step = None
    for step in path:
        parent = node
        name, index = step
        node = getattr(node, name)[index] if index is not None else getattr(node, name)
    return parent, step, node


def generate_mutants(source: str, max_mutants: int | None = None,
                     lines: set[int] | None = None) -> list[Mutant]:
    """Kaynak koddaki her mutasyon noktası için bir mutant üretir.

    ``lines`` verilirse yalnızca bu satırlardaki noktalar mutasyona uğratılır
    (ör. test edilen fonksiyonların satırları).
    """
    tree = ast.parse(source)
    mutants: list[Mutant] = []
    for site in _sites(tree):
        if lines is not None and site.lineno not in lines:
            continue
        clone = copy.deepcopy(tree)
        parent, step, node = _resolve(clone, site.path)
        if site.apply == "unwrap":
            name, index = step
            if index is None:
                setattr(parent, name, node.operand)
            else:
                getattr(parent, name)[index] = node.operand
        else:
            site.apply(node)
        try:
            mutated = ast.unparse(ast.fix_missing_locations(clone))
            compile(mutated, "<mutant>", "exec")
        except (SyntaxError, ValueError):
            continue
        mutants.append(Mutant(len(mutants) + 1, site.operator, site.lineno, site.description,
                              mutated))
        if max_mutants and len(mutants) >= max_mutants:
            break
    return mutants


# ---------------------------------------------------------------------------
# Mutantları çalıştırma
# ---------------------------------------------------------------------------
class MutantStatus(str, Enum):
    KILLED = "killed"        # en az bir test başarısız oldu: testler hatayı yakaladı
    SURVIVED = "survived"    # tüm testler geçti: testler hatayı fark etmedi
    TIMEOUT = "timeout"      # sonsuz döngü / çok uzun sürdü (öldürülmüş sayılır)


STATUS_TEXT = {
    MutantStatus.KILLED: "Öldürüldü",
    MutantStatus.SURVIVED: "Hayatta kaldı",
    MutantStatus.TIMEOUT: "Zaman aşımı",
}


@dataclass
class MutantResult:
    mutant: Mutant
    status: MutantStatus
    killed_by: str = ""


@dataclass
class MutationReport:
    results: list[MutantResult] = field(default_factory=list)
    duration: float = 0.0
    error: str = ""

    def count(self, status: MutantStatus) -> int:
        return sum(r.status is status for r in self.results)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def killed(self) -> int:
        return self.count(MutantStatus.KILLED)

    @property
    def survived(self) -> int:
        return self.count(MutantStatus.SURVIVED)

    @property
    def timeout(self) -> int:
        return self.count(MutantStatus.TIMEOUT)

    @property
    def score(self) -> float:
        """Mutation score (0-1). Zaman aşımına uğrayanlar öldürülmüş sayılır."""
        return (self.killed + self.timeout) / self.total if self.total else 0.0

    def by_operator(self) -> dict[str, tuple[int, int]]:
        """Operatör başına (öldürülen, toplam)."""
        out: dict[str, list[int]] = {}
        for r in self.results:
            pair = out.setdefault(r.mutant.operator, [0, 0])
            pair[1] += 1
            if r.status is not MutantStatus.SURVIVED:
                pair[0] += 1
        return {k: (v[0], v[1]) for k, v in out.items()}


_HARNESS = r'''
import json, sys, time, types

module_name, tests_path, mutants_path, out_path, limit, start = sys.argv[1:7]
limit, start = int(limit), int(start)
sys.setrecursionlimit(3000)
test_source = open(tests_path, encoding="utf-8").read()
mutants = json.load(open(mutants_path, encoding="utf-8"))


class _Budget(BaseException):
    pass


own_files = {module_name + ".py", "test_" + module_name + ".py"}


def run_suite(module_source):
    """Modülü yükler, testleri çalıştırır. (durum, ilk başarısız test) döndürür."""
    count = [0]
    deadline = time.perf_counter() + 2.0  # mutant başına en fazla 2 sn

    def tracer(frame, event, arg):
        # Yalnızca kullanıcı modülü ve test dosyası izlenir (pytest vb. kütüphaneler değil)
        if frame.f_code.co_filename not in own_files:
            return None
        if event == "line":
            count[0] += 1
            if count[0] > limit or (count[0] % 64 == 0 and time.perf_counter() > deadline):
                raise _Budget()
        return tracer

    for name in list(sys.modules):
        if name == module_name:
            del sys.modules[name]
    module = types.ModuleType(module_name)
    module.__file__ = module_name + ".py"
    sys.settrace(tracer)
    try:
        try:
            exec(compile(module_source, module_name + ".py", "exec"), module.__dict__)
        except _Budget:
            return "timeout", "<modül yükleme>"
        except BaseException as exc:
            return "killed", "<modül yüklenemedi: %s>" % type(exc).__name__
        sys.modules[module_name] = module
        namespace = {"__name__": "coverq_tests"}
        try:
            exec(compile(test_source, "test_" + module_name + ".py", "exec"), namespace)
        except _Budget:
            return "timeout", "<test dosyası>"
        except BaseException as exc:
            return "killed", "<test dosyası yüklenemedi: %s>" % type(exc).__name__
        tests = [(n, f) for n, f in namespace.items() if n.startswith("test") and callable(f)]
        if not tests:
            return "error", "<test bulunamadı>"
        for name, func in tests:
            try:
                func()
            except _Budget:
                return "timeout", name
            except BaseException:
                return "killed", name
        return "survived", ""
    finally:
        sys.settrace(None)


out = open(out_path, "w", encoding="utf-8")
for source in mutants[start:]:
    out.write(json.dumps(run_suite(source)) + "\n")
    out.flush()
'''


def run_mutation(source: str, tests: str, module: str = "solution",
                 max_mutants: int | None = 200, timeout: float | None = None,
                 lines: set[int] | None = None) -> MutationReport:
    """Mutantları üretir ve testlerle çalıştırır.

    Args:
        source: test edilen modülün kaynağı (testler ``from <module> import ...`` kullanır).
        tests: pytest tarzı test kodu (``test_*`` fonksiyonları).
        lines: verilirse yalnızca bu satırlardaki mutantlar üretilir.
    """
    cfg = Config()
    timeout = timeout or max(cfg.runner.timeout_seconds, 60)
    started = time.perf_counter()
    try:
        compile(source, f"{module}.py", "exec")
        compile(tests, f"test_{module}.py", "exec")
    except SyntaxError as exc:
        return MutationReport(error=f"Sözdizimi hatası (satır {exc.lineno}): {exc.msg}")

    mutants = generate_mutants(source, max_mutants, lines)
    if not mutants:
        return MutationReport(error="Kodda mutasyona uğratılabilecek ifade bulunamadı.")

    with tempfile.TemporaryDirectory(prefix="coverq_mut_") as tmp:
        work = Path(tmp)
        (work / f"{module}.py").write_text(source, encoding="utf-8")
        (work / "tests_src.py").write_text(tests, encoding="utf-8")
        (work / "harness.py").write_text(_HARNESS, encoding="utf-8")
        (work / "original.json").write_text(json.dumps([source]), encoding="utf-8")
        (work / "mutants.json").write_text(json.dumps([m.source for m in mutants]),
                                           encoding="utf-8")

        def run(items_file: str, count: int, item_timeout: float) -> list:
            cmd = [cfg.runner.python_executable or sys.executable, "harness.py", module,
                   "tests_src.py", items_file, "out.jsonl", str(cfg.rl.trace_line_limit)]
            return run_resumable(cmd, work, work / "out.jsonl", count, item_timeout=item_timeout,
                                 total_timeout=timeout,
                                 timeout_record=lambda i: ["timeout", "<süre aşımı>"])

        try:
            # Önce testler orijinal kodda geçiyor mu, sonra mutantlar
            baseline = run("original.json", 1, item_timeout=max(10.0, timeout / 2))[0]
            status, detail = baseline
            if status != "survived":
                reason = {"error": "test bulunamadı", "timeout": "zaman aşımı"}.get(
                    status, f"başarısız test: {detail}")
                return MutationReport(duration=time.perf_counter() - started,
                                      error=f"Testler orijinal kodda geçmiyor ({reason}). "
                                            "Mutation score için önce tüm testler geçmeli.")
            outcomes = run("mutants.json", len(mutants), item_timeout=3.0)
        except RuntimeError as exc:
            return MutationReport(duration=time.perf_counter() - started, error=str(exc))

    duration = time.perf_counter() - started
    results = [MutantResult(m, MutantStatus(s), killed_by=d)
               for m, (s, d) in zip(mutants, outcomes)]
    report = MutationReport(results, duration)
    log.info("Mutation: %d mutant, %d öldürüldü, %d hayatta, %d zaman aşımı, skor %%%.1f, %.1f sn",
             report.total, report.killed, report.survived, report.timeout, 100 * report.score,
             duration)
    return report
