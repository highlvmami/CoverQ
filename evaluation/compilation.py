"""US5: Compilation rate ve test süresi.

Python yorumlanan bir dil olduğu için "derleme", kaynağın bytecode'a
çevrilebilmesi demektir (``py_compile`` ile aynı adım). Compilation rate:

    derlenebilen dosya sayısı / toplam dosya sayısı

Toplu değerlendirmede hem veri setindeki kaynak dosyalar hem de CoverQ'nun
ürettiği test dosyaları için hesaplanır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core.runner import RunResult


@dataclass
class CompileError:
    file: str
    line: int | None
    message: str


@dataclass
class CompilationReport:
    total: int = 0
    compiled: int = 0
    errors: list[CompileError] = field(default_factory=list)

    @property
    def rate(self) -> float:
        """Compilation rate (0-1). Dosya yoksa 0."""
        return self.compiled / self.total if self.total else 0.0

    def merge(self, other: "CompilationReport") -> "CompilationReport":
        return CompilationReport(self.total + other.total, self.compiled + other.compiled,
                                 self.errors + other.errors)


def compile_check(files: dict[str, str]) -> CompilationReport:
    """Her dosyayı bytecode'a derlemeyi dener."""
    report = CompilationReport(total=len(files))
    for name, code in files.items():
        try:
            compile(code, name, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as exc:
            line = getattr(exc, "lineno", None)
            report.errors.append(CompileError(name, line, getattr(exc, "msg", str(exc))))
        else:
            report.compiled += 1
    return report


@dataclass
class TimingSummary:
    total: float           # tüm çalıştırmanın süresi (sn), süreç başlatma dahil
    tests_total: float     # yalnızca test fonksiyonlarının toplam süresi (sn)
    slowest: str
    slowest_time: float
    per_test_avg: float


def timing_summary(run: RunResult) -> TimingSummary:
    """pytest çalıştırmasından test süresi özeti çıkarır."""
    cases = run.test_cases
    tests_total = sum(c.duration for c in cases)
    slowest = max(cases, key=lambda c: c.duration) if cases else None
    return TimingSummary(
        total=round(run.duration, 3),
        tests_total=round(tests_total, 4),
        slowest=slowest.name.split("::")[-1] if slowest else "",
        slowest_time=round(slowest.duration, 4) if slowest else 0.0,
        per_test_avg=round(tests_total / len(cases), 4) if cases else 0.0,
    )
