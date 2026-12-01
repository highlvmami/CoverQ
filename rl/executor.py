"""Aday girdileri ayrı bir süreçte çalıştırıp her birinin kapsadığı satır ve dalları ölçer.

Her aday bir kez çalıştırılır; sonuçlar RL ortamında tablo olarak kullanılır.
Böylece eğitim sırasında kod tekrar tekrar çalıştırılmaz ve eğitim hızlı olur.

Sonsuz döngüye karşı iki koruma vardır: tek çağrıdaki satır olayı sınırı
(``trace_line_limit``) ve tüm süreç için zaman aşımı.
"""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core.config import Config
from core.logger import get_logger
from core.resumable import run_resumable
from rl.candidates import Candidate, find_function, is_instance_method, method_init

log = get_logger("rl.executor")

# Ayrı süreçte çalışan yardımcı betik. Yalnızca standart kütüphane kullanır.
_HARNESS = r'''
import importlib.util, json, sys, time

target_path, func_name, cands_path, out_path, limit, n_init, start = sys.argv[1:8]
limit, start, n_init = int(limit), int(start), int(n_init)
sys.setrecursionlimit(3000)


def _resolve(namespace, name, n_init):
    """Hedefi çağıran fonksiyon. Örnek metotlarında nesne ilk n_init argümanla kurulur."""
    parts = name.split(".")
    if n_init < 0:
        obj = namespace[parts[0]]
        for part in parts[1:]:
            obj = getattr(obj, part)
        return lambda args: obj(*args)
    cls = namespace[parts[0]]
    return lambda args: getattr(cls(*args[:n_init]), parts[1])(*args[n_init:])


class _Budget(BaseException):
    pass


spec = importlib.util.spec_from_file_location("coverq_target", target_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
func = _resolve(vars(module), func_name, n_init)
code_file = module.__file__

with open(cands_path, encoding="utf-8") as fh:
    candidates = json.load(fh)


def _json_value(value):
    try:
        text = json.dumps(value)
    except (TypeError, ValueError):
        return False, None
    return True, json.loads(text)


out = open(out_path, "w", encoding="utf-8")
for raw in candidates[start:]:
    lines, arcs, last, count = set(), set(), {}, [0]
    deadline = time.perf_counter() + 1.0  # tek çağrı için en fazla 1 sn

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != code_file:
            return None
        key = id(frame)
        if event == "call":
            last[key] = -frame.f_code.co_firstlineno
        elif event == "line":
            count[0] += 1
            if count[0] > limit or (count[0] % 256 == 0 and time.perf_counter() > deadline):
                raise _Budget()
            line = frame.f_lineno
            lines.add(line)
            arcs.add((last.get(key, 0), line))
            last[key] = line
        elif event == "return":
            arcs.add((last.pop(key, 0), -frame.f_code.co_firstlineno))
        return tracer

    entry = {"returned": None, "json_ok": False, "repr": "", "raised": None, "budget": False}
    args = json.loads(json.dumps(raw))
    sys.settrace(tracer)
    try:
        value = func(args)
    except _Budget:
        entry["budget"] = True
    except BaseException as exc:  # noqa: BLE001 - kullanıcı kodu her şeyi fırlatabilir
        entry["raised"] = type(exc).__name__
    finally:
        sys.settrace(None)
    if not entry["budget"] and entry["raised"] is None:
        try:
            text = repr(value)
        except BaseException:  # noqa: BLE001 - ör. çok büyük tam sayılar
            text = "<repr alınamadı>"
        if len(text) <= 300:  # uzun sonuçlar testte sabit olarak yazılmaz
            entry["repr"] = text
            entry["json_ok"], entry["returned"] = _json_value(value)
    entry["lines"] = sorted(lines)
    entry["arcs"] = sorted(arcs)
    out.write(json.dumps(entry) + "\n")
    out.flush()
'''


@dataclass(frozen=True)
class CandidateResult:
    """Bir adayın çalıştırılma sonucu."""

    candidate: Candidate
    lines: frozenset[int]
    arcs: frozenset[tuple[int, int]]
    returned: object = None
    json_ok: bool = False
    repr: str = ""
    raised: str | None = None
    budget_exceeded: bool = False

    @property
    def usable(self) -> bool:
        """Test dosyasına dönüştürülebilir mi (sonsuz döngüye girmeyen)."""
        return not self.budget_exceeded


_TIMEOUT_ENTRY = {"returned": None, "json_ok": False, "repr": "", "raised": None,
                  "budget": True, "lines": [], "arcs": []}


def _init_arg(candidates: list[Candidate]) -> int:
    """Harness için nesne kurma argümanı sayısı (-1: doğrudan çağrı)."""
    n = candidates[0].init_count if candidates else None
    return -1 if n is None else n


class ExecutionError(RuntimeError):
    """Kod içe aktarılamadı ya da çalıştırma zaman aşımına uğradı."""


def target_lines(source: str, func_name: str | None = None) -> frozenset[int]:
    """Fonksiyon gövdesindeki çalıştırılabilir ifade satırları (docstring hariç).

    Örnek metotlarında nesneyi kuran ``__init__`` gövdesi de hedefe dahildir."""
    func = find_function(source, func_name)
    funcs = [func]
    if func_name and is_instance_method(source, func_name):
        init = method_init(source, func_name)
        funcs += [init] if init else []
    stmts = [s for f in funcs for s in (f.body[1:] if ast.get_docstring(f) else f.body)]
    lines: set[int] = set()
    for stmt in stmts:
        for node in ast.walk(stmt):
            if isinstance(node, ast.stmt):
                lines.add(node.lineno)
    return frozenset(lines)


def execute_candidates(source: str, func_name: str, candidates: list[Candidate],
                       timeout: float | None = None) -> list[CandidateResult]:
    """Tüm adayları tek bir alt süreçte çalıştırır."""
    cfg = Config()
    timeout = timeout or cfg.runner.timeout_seconds
    with tempfile.TemporaryDirectory(prefix="coverq_rl_") as tmp:
        work = Path(tmp)
        target = work / "target.py"
        target.write_text(source, encoding="utf-8")
        (work / "harness.py").write_text(_HARNESS, encoding="utf-8")
        (work / "cands.json").write_text(json.dumps([list(c.args) for c in candidates]),
                                         encoding="utf-8")
        cmd = [cfg.runner.python_executable or sys.executable, "harness.py", str(target),
               func_name, "cands.json", "out.jsonl", str(cfg.rl.trace_line_limit),
               str(_init_arg(candidates))]
        try:
            raw = run_resumable(cmd, work, work / "out.jsonl", len(candidates),
                                item_timeout=3.0, total_timeout=timeout,
                                timeout_record=lambda i: dict(_TIMEOUT_ENTRY))
        except RuntimeError as exc:
            raise ExecutionError(str(exc)) from exc

    results = []
    for cand, entry in zip(candidates, raw):
        results.append(CandidateResult(
            candidate=cand,
            lines=frozenset(entry["lines"]),
            arcs=frozenset(tuple(a) for a in entry["arcs"]),
            returned=entry["returned"],
            json_ok=entry["json_ok"],
            repr=entry["repr"],
            raised=entry["raised"],
            budget_exceeded=entry["budget"],
        ))
    log.info("%d aday çalıştırıldı (%d sonsuz döngü sınırına takıldı)", len(results),
             sum(r.budget_exceeded for r in results))
    return results


# ---------------------------------------------------------------------------
# Mutant öldürme matrisi (mutasyona duyarlı ödül için)
# ---------------------------------------------------------------------------
_KILL_HARNESS = r'''
import json, sys, time

func_name, mutants_path, cands_path, expected_path, out_path, limit, n_init, start = \
    sys.argv[1:9]
limit, start, n_init = int(limit), int(start), int(n_init)
sys.setrecursionlimit(3000)


def _resolve(namespace, name, n_init):
    """Hedefi çağıran fonksiyon. Örnek metotlarında nesne ilk n_init argümanla kurulur."""
    parts = name.split(".")
    if n_init < 0:
        obj = namespace[parts[0]]
        for part in parts[1:]:
            obj = getattr(obj, part)
        return lambda args: obj(*args)
    cls = namespace[parts[0]]
    return lambda args: getattr(cls(*args[:n_init]), parts[1])(*args[n_init:])
mutants = json.load(open(mutants_path, encoding="utf-8"))
candidates = json.load(open(cands_path, encoding="utf-8"))
expected = json.load(open(expected_path, encoding="utf-8"))


class _Budget(BaseException):
    pass


def outcome(func, args):
    count = [0]
    deadline = time.perf_counter() + 0.5  # tek çağrı için en fazla 0.5 sn

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "<mutant>":
            return None
        if event == "line":
            count[0] += 1
            if count[0] > limit or (count[0] % 64 == 0 and time.perf_counter() > deadline):
                raise _Budget()
        return tracer

    sys.settrace(tracer)
    try:
        value = func(json.loads(json.dumps(args)))
    except _Budget:
        return "budget"
    except BaseException as exc:
        return "raise:" + type(exc).__name__
    finally:
        sys.settrace(None)
    try:
        return "value:" + repr(value)[:300]
    except BaseException:
        return "value:<repr>"


out = open(out_path, "w", encoding="utf-8")
for source in mutants[start:]:
    namespace = {"__name__": "coverq_mutant"}
    killers = []
    try:
        exec(compile(source, "<mutant>", "exec"), namespace)
        func = _resolve(namespace, func_name, n_init)
    except BaseException:
        killers = [i for i in range(len(candidates)) if expected[i] is not None]
    else:
        for c_index, args in enumerate(candidates):
            if expected[c_index] is not None and outcome(func, args) != expected[c_index]:
                killers.append(c_index)
    out.write(json.dumps(killers) + "\n")
    out.flush()
'''


def _expected_outcome(res: CandidateResult) -> str | None:
    if res.budget_exceeded:
        return None
    if res.raised:
        return "raise:" + res.raised
    return "value:" + res.repr if res.repr else None


def mutant_kill_matrix(func_name: str, results: list[CandidateResult],
                       mutant_sources: list[str], timeout: float | None = None
                       ) -> list[frozenset[int]]:
    """Her aday girdinin hangi mutantları öldürdüğünü (sonucu değiştirdiğini) bulur."""
    cfg = Config()
    timeout = timeout or max(cfg.runner.timeout_seconds, 60)
    with tempfile.TemporaryDirectory(prefix="coverq_kill_") as tmp:
        work = Path(tmp)
        (work / "mutants.json").write_text(json.dumps(mutant_sources), encoding="utf-8")
        (work / "cands.json").write_text(json.dumps([list(r.candidate.args) for r in results]),
                                         encoding="utf-8")
        (work / "expected.json").write_text(json.dumps([_expected_outcome(r) for r in results]),
                                            encoding="utf-8")
        (work / "harness.py").write_text(_KILL_HARNESS, encoding="utf-8")
        cmd = [cfg.runner.python_executable or sys.executable, "harness.py", func_name,
               "mutants.json", "cands.json", "expected.json", "out.jsonl",
               str(cfg.rl.trace_line_limit // 10),
               str(_init_arg([r.candidate for r in results]))]
        try:
            # Takılan mutant (ör. dev sayılarla hesap) hiçbir adaya yazılmaz, atlanır
            per_mutant = run_resumable(cmd, work, work / "out.jsonl", len(mutant_sources),
                                       item_timeout=3.0, total_timeout=timeout,
                                       timeout_record=lambda i: [])
        except RuntimeError as exc:
            raise ExecutionError(str(exc)) from exc
    rows: list[set[int]] = [set() for _ in results]
    for m_index, killers in enumerate(per_mutant):
        for c_index in killers:
            rows[c_index].add(m_index)
    return [frozenset(r) for r in rows]
