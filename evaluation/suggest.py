"""Hayatta kalan mutantlar için test önerisi.

Hayatta kalan her mutantın bulunduğu fonksiyon için aday girdiler (RL'in kullandığı
havuz) hem orijinal kodda hem mutantta çalıştırılır. Sonucu değiştiren girdi, o
mutantı öldüren bir testtir. Az testle çok mutant öldürmek için açgözlü seçim yapılır;
tek bir önerilen test birden çok mutantı öldürebilir. Hiçbir girdi sonucu
değiştirmiyorsa mutant büyük olasılıkla eşdeğerdir (davranışı değiştirmiyor) ve
operatöre göre elle eklenebilecek test için ipucu verilir.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

from core.i18n import tr
from evaluation.mutation import Mutant, MutantStatus, MutationReport
from rl.candidates import generate_candidates
from rl.executor import ExecutionError, execute_candidates, mutant_kill_matrix
from rl.testgen import make_test_function

HINTS = {
    "ROR": "Karşılaştırmanın sınırında bir girdi deneyin: karşılaştırılan iki değerin tam "
           "eşit olduğu durum (ör. x == sınır) < ile <= farkını ortaya çıkarır.",
    "AOR": "İşlemin sonucunu doğrudan assert ile denetleyin; 0 ve 1 gibi değerler + / - ya "
           "da * / / farkını gizler, başka değerler deneyin.",
    "ASR": "Döngüde biriken değeri (toplam, sayaç) sonuçta kontrol edin; birden çok adım "
           "çalıştıran bir girdi seçin.",
    "LCR": "Koşulun yalnızca bir tarafının doğru olduğu girdiyi deneyin; and ile or yalnızca "
           "bu durumda farklı sonuç verir.",
    "UOD": "Olumsuzlanan ya da negatiflenen ifadenin iki durumunu da (doğru/yanlış, "
           "pozitif/negatif) deneyen girdiler ekleyin.",
    "CRP": "Sabitin değerine bağlı sonucu denetleyin; sabitin tam üzerindeki ve bir "
           "fazlasındaki değerleri deneyin.",
    "RET": "Fonksiyonu yalnızca çağırmak yetmez; dönen değeri assert ile kontrol edin.",
}


@dataclass
class Suggestion:
    mutant: Mutant
    function: str = ""
    test_name: str = ""
    test_code: str = ""          # önerilen test fonksiyonu ("" ise bulunamadı)
    call: str = ""
    expected: str = ""           # orijinal kodun bu girdideki sonucu
    also_kills: list[int] = field(default_factory=list)  # aynı testin öldürdüğü diğer mutantlar
    hint: str = ""

    @property
    def found(self) -> bool:
        return bool(self.test_code)


def _functions(source: str) -> list[tuple[str, int, int]]:
    tree = ast.parse(source)
    return [(n.name, n.lineno, n.end_lineno) for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _owner(funcs: list[tuple[str, int, int]], line: int) -> str:
    return next((name for name, lo, hi in funcs if lo <= line <= hi), "")


def suggest_tests(source: str, report: MutationReport) -> list[Suggestion]:
    """Hayatta kalan her mutant için bir öneri döndürür (mutant sırasıyla)."""
    survived = [r.mutant for r in report.results if r.status is MutantStatus.SURVIVED]
    if not survived:
        return []
    funcs = _functions(source)
    out = {m.id: Suggestion(m, _owner(funcs, m.lineno), hint=tr(HINTS.get(m.operator, "")))
           for m in survived}
    groups: dict[str, list[Mutant]] = {}
    for m in survived:
        if out[m.id].function:
            groups.setdefault(out[m.id].function, []).append(m)

    for func, mutants in groups.items():
        try:
            results = execute_candidates(source, func, generate_candidates(source, func))
            matrix = mutant_kill_matrix(func, results, [m.source for m in mutants])
        except (ExecutionError, ValueError, SyntaxError):
            continue
        left = set(range(len(mutants)))
        k = 0
        while left:
            best = max(range(len(results)), key=lambda i: (len(matrix[i] & left),
                                                           not results[i].raised, -i))
            killed = matrix[best] & left
            if not killed:
                break
            k += 1
            res = results[best]
            ids = sorted(mutants[i].id for i in killed)
            name = f"test_{func}_mutant_{ids[0]}"
            code = "\n".join(make_test_function(func, res, name))
            for i in killed:
                s = out[mutants[i].id]
                s.test_name, s.test_code = name, code
                s.call = res.candidate.call(func)
                s.expected = tr("{e} fırlatır", e=res.raised) if res.raised else res.repr
                s.also_kills = [x for x in ids if x != mutants[i].id]
            left -= killed

    for s in out.values():
        if not s.found:
            reason = (tr("Aday girdilerin hiçbiri bu mutantın sonucunu değiştirmedi; mutant "
                         "büyük olasılıkla eşdeğer (kodun davranışını değiştirmiyor).")
                      if s.function else
                      tr("Mutant modül düzeyi bir fonksiyonun içinde değil; otomatik girdi "
                         "denenemedi."))
            s.hint = f"{reason} {s.hint}".strip()
    return [out[m.id] for m in survived]


def suggestion_tests(suggestions: list[Suggestion], module: str = "solution") -> str:
    """Önerilen testlerin (tekrarsız) çalıştırılabilir pytest dosyası; öneri yoksa ""."""
    seen: dict[str, str] = {}
    funcs: list[str] = []
    for s in suggestions:
        if s.found and s.test_name not in seen:
            seen[s.test_name] = s.test_code
            if s.function not in funcs:
                funcs.append(s.function)
    if not seen:
        return ""
    head = ["import pytest", "", f"from {module} import {', '.join(funcs)}"]
    return "\n".join(head) + "\n\n\n" + "\n\n\n".join(seen.values()) + "\n"
