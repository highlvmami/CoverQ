"""Aday test girdisi havuzu.

RL ajanının aksiyonları bu havuzdaki girdilerden birini seçmektir. Havuz;
parametrelerin tip ipuçlarından, varsayılan değerlerden, parametre adlarından
ve fonksiyon gövdesindeki sabitlerden (sınır değerler: c-1, c, c+1) üretilir.
Tüm değerler JSON ile taşınabilir olmalıdır (ayrı süreçte çalıştırma için).
"""
from __future__ import annotations

import ast
import json
import random
from dataclasses import dataclass

from core.config import Config

# Girdi türleri (arayüzdeki dağılım grafiği için)
KIND_BOUNDARY = "Sınır değer"
KIND_NEGATIVE = "Negatif"
KIND_EMPTY = "Boş / sıfır"
KIND_TYPICAL = "Tipik"

_BASE: dict[str, list] = {
    "int": [0, 1, -1, 2, 3, 7, 10, -10, 100],
    "float": [0.0, 1.0, -1.0, 0.5, 2.5, -3.7, 100.0],
    "bool": [True, False],
    "str": ["", "a", "abc", "Hello World", "aBc", "12", " ", "racecar", "(()())", "a,b c"],
    "list[int]": [[], [1], [1, 2, 3], [3, 1, 2], [-1, 0, 1], [5, 5, 5], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], [0]],
    "list[float]": [[], [1.0], [1.0, 2.0, 3.0], [1.0, 2.8, 3.0, 4.0, 5.0, 2.0], [-1.5, 0.0, 2.5]],
    "list[str]": [[], ["a"], ["abc", "bcd", "cde"], ["", "x"], ["apple", "Banana", "cherry"]],
    "list": [[], [1, 2, 3], ["a", "b"], [1.5, -2.0], [[1], [2, 3]]],
    "dict": [{}, {"a": 1}, {"a": 1, "B": 2}, {"1": "x"}],
    "any": [0, 1, -1, 2.5, "", "abc", [], [1, 2, 3], None, True],
}

_NAME_HINTS = [
    (("numbers", "nums", "arr", "lst", "values", "xs", "list", "l"), "list[int]"),
    (("strings", "words", "names"), "list[str]"),
    (("string", "s", "text", "word", "txt", "sentence", "name", "a_str"), "str"),
    (("n", "k", "x", "y", "num", "number", "i", "m", "base", "count", "a", "b", "c"), "int"),
    (("flag", "reverse", "strict"), "bool"),
    (("threshold", "ratio", "rate"), "float"),
]


@dataclass(frozen=True)
class Candidate:
    """Tek bir test girdisi: fonksiyona verilecek konumsal argümanlar."""

    args: tuple
    kind: str

    def call(self, func_name: str) -> str:
        return f"{func_name}({', '.join(repr(a) for a in self.args)})"


def _annotation_type(node: ast.expr | None) -> str | None:
    if node is None:
        return None
    text = ast.unparse(node).replace("typing.", "").replace(" ", "")
    text = text.replace("List[", "list[").replace("Tuple[", "list[").replace("tuple[", "list[")
    if text.startswith("Optional["):
        text = text[len("Optional["):-1]
    if text in _BASE:
        return text
    if text.startswith("list["):
        inner = text[5:-1]
        return f"list[{inner}]" if f"list[{inner}]" in _BASE else "list"
    if text.startswith(("dict", "Dict")):
        return "dict"
    if text == "List":
        return "list"
    return None


def _guess_from_usage(func: ast.FunctionDef, name: str) -> str | None:
    for node in ast.walk(func):
        if isinstance(node, (ast.For, ast.comprehension)) and isinstance(node.iter, ast.Name) \
                and node.iter.id == name:
            return "list"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == name:
            if node.func.attr in ("lower", "upper", "split", "strip", "startswith", "endswith",
                                  "replace", "isdigit", "isalpha"):
                return "str"
            if node.func.attr in ("append", "sort", "pop", "index"):
                return "list"
    # Sayısal sabitle karşılaştırılan ya da işleme giren parametre sayıdır: puan >= 85, n % 2
    for node in ast.walk(func):
        operands: list[ast.expr] = []
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
        elif isinstance(node, ast.BinOp):
            operands = [node.left, node.right]
        if any(isinstance(o, ast.Name) and o.id == name for o in operands):
            consts = [o.value for o in operands if isinstance(o, ast.Constant)
                      and isinstance(o.value, (int, float)) and not isinstance(o.value, bool)]
            if consts:
                return "float" if any(isinstance(c, float) for c in consts) else "int"
    for names, kind in _NAME_HINTS:
        if name in names:
            return kind
    return None


def _constants(func: ast.FunctionDef) -> tuple[list[float], list[str]]:
    nums: set = set()
    strs: set = set()
    body = func.body[1:] if ast.get_docstring(func) else func.body
    for stmt in body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Constant):
                value = node.value
                if isinstance(value, bool):
                    continue
                if isinstance(value, (int, float)) and abs(value) < 1e9:
                    nums.add(value)
                elif isinstance(value, str) and len(value) <= 20:
                    strs.add(value)
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) \
                    and isinstance(node.operand, ast.Constant) \
                    and isinstance(node.operand.value, (int, float)) \
                    and not isinstance(node.operand.value, bool):
                nums.add(-node.operand.value)
    return sorted(nums), sorted(strs)


def _boundaries(nums: list[float], kind: str) -> list:
    out: list = []
    for c in nums:
        if kind == "int" and float(c).is_integer():
            out += [int(c) - 1, int(c), int(c) + 1]
        elif kind == "float":
            out += [float(c) - 0.5, float(c), float(c) + 0.5]
    return out


def _classify(args: tuple, boundary_values: set) -> str:
    def flat(value):
        if isinstance(value, list):
            for item in value:
                yield from flat(item)
        else:
            yield value

    values = list(flat(list(args)))
    if any(not isinstance(a, bool) and a in boundary_values for a in args
           if isinstance(a, (int, float))):
        return KIND_BOUNDARY
    if any(isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0 for v in values):
        return KIND_NEGATIVE
    if any(a in (0, "", None) or a == [] or a == {} for a in args if not isinstance(a, bool)):
        return KIND_EMPTY
    return KIND_TYPICAL


def find_function(source: str, name: str | None = None) -> ast.FunctionDef:
    """Modül düzeyindeki hedef fonksiyonu bulur (ad verilmezse sonuncusu)."""
    tree = ast.parse(source)
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if not funcs:
        raise ValueError("Kodda modül düzeyinde fonksiyon bulunamadı.")
    if name is None:
        return funcs[-1]
    for func in funcs:
        if func.name == name:
            return func
    raise ValueError(f"Fonksiyon bulunamadı: {name}")


def param_types(func: ast.FunctionDef) -> list[tuple[str, str]]:
    """(parametre adı, tahmin edilen tür) listesi. self/cls, *args ve **kwargs atlanır."""
    params = []
    for arg in func.args.posonlyargs + func.args.args:
        if arg.arg in ("self", "cls"):
            continue
        kind = _annotation_type(arg.annotation) or _guess_from_usage(func, arg.arg) or "any"
        params.append((arg.arg, kind))
    return params


def generate_candidates(source: str, func_name: str | None = None,
                        max_candidates: int | None = None,
                        seed: int | None = None) -> list[Candidate]:
    """Hedef fonksiyon için tekrarsız aday girdi listesi üretir."""
    cfg = Config()
    max_candidates = max_candidates or cfg.rl.max_candidates
    rng = random.Random(cfg.random_seed if seed is None else seed)
    func = find_function(source, func_name)
    params = param_types(func)
    nums, strs = _constants(func)

    pools: list[list] = []
    boundary_values: set = set()
    defaults = func.args.defaults
    n_without_default = len(params) - len(defaults)
    for index, (_, kind) in enumerate(params):
        values = list(_BASE.get(kind, _BASE["any"]))
        if kind in ("int", "float"):
            extra = _boundaries(nums, kind)
            boundary_values.update(extra)
            values = extra + values
        elif kind == "str":
            values = strs + values
        elif kind in ("list[int]", "list[float]") and nums:
            typed = int if kind == "list[int]" else float
            values.append([typed(c) for c in nums[:6] if float(c).is_integer() or typed is float])
        if index >= n_without_default:
            default = defaults[index - n_without_default]
            if isinstance(default, ast.Constant):
                values.insert(0, default.value)
        unique: list = []
        seen: set = set()
        for value in values:
            key = json.dumps(value, sort_keys=True)
            if key not in seen:
                seen.add(key)
                unique.append(value)
        pools.append(unique)

    if not pools:  # parametresiz fonksiyon
        return [Candidate((), KIND_TYPICAL)]

    combos: list[tuple] = []
    seen_combo: set = set()

    def add(combo: tuple) -> None:
        key = json.dumps(combo, sort_keys=True)
        if key not in seen_combo:
            seen_combo.add(key)
            combos.append(combo)

    # 1) Her değer en az bir kez görünsün (çapraz tarama)
    for i in range(max(len(p) for p in pools)):
        add(tuple(p[(i + j) % len(p)] for j, p in enumerate(pools)))
    # 2) Kalan yeri rastgele kombinasyonlarla doldur
    attempts = 0
    while len(combos) < max_candidates and attempts < max_candidates * 20:
        attempts += 1
        add(tuple(rng.choice(p) for p in pools))

    return [Candidate(c, _classify(c, boundary_values)) for c in combos[:max_candidates]]
