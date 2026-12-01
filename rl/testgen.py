"""Ajanın seçtiği girdilerden çalıştırılabilir pytest dosyası üretir.

Beklenen değerler, kodun o girdiyle verdiği gerçek sonuçtur (regresyon testi).
Sonucu Python sabiti olarak yazılamayan durumlarda yalnızca çağrı yapılır.
"""
from __future__ import annotations

import ast
import builtins

from rl.executor import CandidateResult


def _literal(text: str):
    try:
        return True, ast.literal_eval(text)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return False, None


def _contains_float(value) -> bool:
    if isinstance(value, float):
        return True
    if isinstance(value, (list, tuple, set)):
        return any(_contains_float(v) for v in value)
    if isinstance(value, dict):
        return any(_contains_float(v) for v in value.values())
    return False


def make_test_function(func_name: str, res: CandidateResult, name: str) -> list[str]:
    """Tek bir girdi için pytest test fonksiyonunun satırları."""
    call = res.candidate.call(func_name)
    lines = [f"def {name}():"]
    if res.raised:
        exc = res.raised if isinstance(getattr(builtins, res.raised, None), type) \
            else "Exception"
        return lines + [f"    with pytest.raises({exc}):", f"        {call}"]
    ok, value = _literal(res.repr)
    if not ok:
        lines += [f"    {call}  # sonuç sabit olarak yazılamadı, yalnızca çalıştırılır"]
    elif _contains_float(value):
        lines += [f"    assert {call} == pytest.approx({res.repr})"]
    elif value is None or isinstance(value, bool):
        lines += [f"    assert {call} is {res.repr}"]
    else:
        lines += [f"    assert {call} == {res.repr}"]
    return lines


def build_test_file(func_name: str, results: list[CandidateResult],
                    module: str = "solution") -> str:
    """Seçilen her girdi için bir test fonksiyonu yazar."""
    lines = [
        f'"""{func_name} için CoverQ tarafından seçilen test girdileri."""',
        "import pytest",
        "",
        f"from {module} import {func_name.split('.')[0]}",
        "",
    ]
    for i, res in enumerate(results, start=1):
        lines += [""] + make_test_function(func_name, res, f"test_{func_name.replace('.', '_')}_{i}")
    return "\n".join(lines) + "\n"
