"""Tek tıkla tüm analizler: bir kod örneğine menüdeki bütün ölçümleri uygular.

Sırasıyla kod metrikleri, her fonksiyon için RL ile test üretimi, üretilen testlerle
cover rate ve dal kapsamı, mutation score, compilation rate ve (varsa) örneğin kendi
testiyle cover rate ölçülür. Her adımın ayrıntılı sonucu ve tek bir toplam skor döner.

CoverQ skoru (0-100) = 0.40 · satır kapsamı + 0.20 · dal kapsamı
                       + 0.30 · mutation score + 0.10 · testlerin geçme oranı

Ağırlıklar Ayarlar panelinden değiştirilebilir (toplamları hep %100); yukarıdakiler
varsayılan değerlerdir.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from batch.datasets import absolutize_imports, sample_tests
from batch.evaluate import _function_lines, _module_name, _target_functions
from core.config import Config
from core.export import merge_test_files
from core.datasets import CodeSample
from core.i18n import tr
from core.logger import get_logger
from core.runner import RunResult, run_tests
from evaluation.compilation import CompilationReport, compile_check
from evaluation.mutation import MutationReport, run_mutation
from metrics.code_metrics import MetricsError, ModuleMetrics, compute_metrics
from metrics.estimate import estimate_tests, remaining_bugs
from rl.executor import ExecutionError
from rl.pipeline import RLRun, generate_tests

log = get_logger("analysis")

SCORE_WEIGHTS = {"cover": 0.40, "branch": 0.20, "mutation": 0.30, "pass": 0.10}  # varsayılan
SCORE_TEXT = {"cover": "Satır kapsamı", "branch": "Dal kapsamı",
              "mutation": "Mutation score", "pass": "Testlerin geçme oranı"}

STEPS = ["Derleme", "Metrikler", "RL test üretimi", "Cover rate", "Mutation", "Kendi testi"]


@dataclass
class StepResult:
    name: str
    status: str = "bekliyor"     # tamam, atlandı, hata
    detail: str = ""
    duration: float = 0.0


@dataclass
class FunctionResult:
    name: str
    tests: int = 0
    coverage: float = 0.0        # hedef satır kapsamı (%)
    random_tests: float = 0.0    # rastgele seçimin aynı kapsam için gereken test sayısı
    optimum_tests: int = 0       # koddan tahmin edilen en az test sayısı
    candidates: int = 0
    mutants_killed: int = 0
    mutants_total: int = 0
    error: str = ""


@dataclass
class FullAnalysis:
    sample_id: str
    steps: list[StepResult] = field(default_factory=list)
    metrics: ModuleMetrics | None = None
    functions: list[FunctionResult] = field(default_factory=list)
    test_code: str = ""
    compilation: CompilationReport | None = None
    run: RunResult | None = None
    mutation: MutationReport | None = None
    own_run: RunResult | None = None
    duration: float = 0.0
    # Skor ağırlıkları (0-1, toplam 1); verilmezse Ayarlar'daki değerler kullanılır.
    weights: dict[str, float] = field(default_factory=lambda: dict(Config().score_weights))

    # --- toplam değerler -------------------------------------------------
    @property
    def tests(self) -> int:
        return sum(f.tests for f in self.functions)

    @property
    def random_tests(self) -> float:
        return round(sum(f.random_tests for f in self.functions if f.tests), 2)

    @property
    def cover_rate(self) -> float:
        return self.run.cover_rate if self.run and self.run.ran else 0.0

    @property
    def branch_rate(self) -> float:
        return round(100 * self.run.branch_rate, 2) if self.run and self.run.ran else 0.0

    @property
    def mutation_score(self) -> float:
        if self.mutation is None or self.mutation.error or not self.mutation.total:
            return 0.0
        return round(100 * self.mutation.score, 2)

    @property
    def pass_rate(self) -> float:
        if not self.run or not self.run.ran:
            return 0.0
        total = self.run.passed + self.run.failed + self.run.errors
        return round(100 * self.run.passed / total, 2) if total else 0.0

    @property
    def optimum_tests(self) -> int:
        return sum(f.optimum_tests for f in self.functions if f.tests)

    @property
    def est_bugs_left(self) -> float | None:
        """Testlerden sonra kalması beklenen hata sayısı; mutation ölçülmediyse ``None``."""
        if self.metrics is None or self.mutation is None or self.mutation.error \
                or not self.mutation.total:
            return None
        return remaining_bugs(self.metrics.h_bugs, self.mutation_score)

    def score_parts(self) -> dict[str, float]:
        """Skor bileşenleri (0-100) ve ağırlıklı katkıları."""
        values = {"cover": self.cover_rate, "branch": self.branch_rate,
                  "mutation": self.mutation_score, "pass": self.pass_rate}
        return {k: round(v, 2) for k, v in values.items()}

    @property
    def score(self) -> float:
        parts = self.score_parts()
        return round(sum(self.weights.get(k, 0.0) * parts[k] for k in SCORE_WEIGHTS), 1)

    def summary(self) -> dict:
        """Düz (CSV/JSON'a yazılabilir) toplam sonuç."""
        m = self.metrics
        return {
            "sample": self.sample_id,
            "coverq_score": self.score,
            "cover_rate": self.cover_rate,
            "branch_rate": self.branch_rate,
            "mutation_score": self.mutation_score,
            "mutants": self.mutation.total if self.mutation else 0,
            "test_pass_rate": self.pass_rate,
            "compilation_rate": round(100 * self.compilation.rate, 2) if self.compilation else 0.0,
            "rl_tests": self.tests,
            "random_tests": self.random_tests,
            "optimum_tests": self.optimum_tests,
            "est_bugs": m.h_bugs if m else None,
            "est_bugs_left": self.est_bugs_left,
            "functions": len(self.functions),
            "own_cover_rate": self.own_run.cover_rate if self.own_run and self.own_run.ran
            else None,
            "loc": m.loc if m else None,
            "cc_avg": m.cc_avg if m else None,
            "mi": m.mi if m else None,
            "duration": round(self.duration, 2),
        }


def analyze_sample(sample: CodeSample, episodes: int | None = None,
                   with_mutation: bool = True, callback=None) -> FullAnalysis:
    """Tüm analizleri sırayla çalıştırır.

    ``callback(step_index, step_count, text)`` her adım başlarken çağrılır.
    Bir adımdaki hata yalnızca o adıma yazılır; diğer adımlar çalışmaya devam eder.
    """
    started = time.perf_counter()
    out = FullAnalysis(sample.task_id, [StepResult(name) for name in STEPS])
    module = _module_name(sample)
    if sample.module_path:
        from dataclasses import replace
        sample = replace(sample, source=absolutize_imports(sample.source, sample.module_path))

    def step(i: int, text: str = ""):
        if callback:
            callback(i, len(STEPS), text or tr(STEPS[i]))
        return out.steps[i], time.perf_counter()

    def finish(s: StepResult, t0: float, status: str, detail: str = "") -> None:
        s.status, s.detail, s.duration = status, detail, round(time.perf_counter() - t0, 2)
        msg = "%s · %s: %s · %s"
        if status == "hata":
            log.error(msg, sample.task_id, s.name, "hata", detail)
        else:
            log.info(msg, sample.task_id, s.name, status, detail)

    # 1. Derleme
    s, t0 = step(0)
    comp = compile_check({f"{module}.py": sample.source})
    if comp.rate < 1.0:
        finish(s, t0, "hata", comp.errors[0].message)
        for rest in out.steps[1:]:
            rest.status, rest.detail = "atlandı", tr("Kod derlenemedi.")
        out.duration = time.perf_counter() - started
        return out
    finish(s, t0, "tamam", tr("Kaynak bytecode'a derlendi."))

    # 2. Metrikler
    s, t0 = step(1)
    try:
        out.metrics = compute_metrics(sample.source)
        m = out.metrics
        finish(s, t0, "tamam", f"LOC {m.loc} · ort. CC {m.cc_avg} · MI {m.mi}")
    except MetricsError as exc:
        finish(s, t0, "hata", str(exc))

    # 3. RL ile test üretimi (her fonksiyon için)
    s, t0 = step(2)
    targets = _target_functions(sample)
    parts: list[str] = []
    tested: list[str] = []
    estimates = estimate_tests(sample.source)
    for k, func in enumerate(targets):
        if callback:
            callback(2, len(STEPS), tr("RL test üretimi: {func} ({k}/{n})", func=func,
                                                k=k + 1, n=len(targets)))
        fr = FunctionResult(func)
        if func in estimates:
            fr.optimum_tests = estimates[func].optimum
        try:
            run: RLRun = generate_tests(sample.source, func, episodes=episodes, verify=False,
                                        module=module)
            fr.tests, fr.coverage = run.tests, round(100 * run.coverage, 2)
            fr.random_tests = round(run.baseline["tests_to_max"], 2)
            fr.candidates = len(run.results)
            fr.mutants_killed, fr.mutants_total = run.mutants_killed, run.mutants_total
            if run.selected:
                parts.append(run.test_code)
                tested.append(func)
        except ExecutionError as exc:
            fr.error = str(exc)[:200]
            out.functions.append(fr)
            break  # modül içe aktarılamıyorsa diğer fonksiyonlar da aynı hatayı verir
        except Exception as exc:  # noqa: BLE001 - bir fonksiyon diğerlerini durdurmasın
            fr.error = f"{type(exc).__name__}: {exc}"[:200]
        out.functions.append(fr)
    if not targets:
        finish(s, t0, "atlandı", tr("Test edilebilir fonksiyon ya da metot yok."))
    elif not parts:
        err = next((f.error for f in out.functions if f.error), tr("Test üretilemedi."))
        finish(s, t0, "hata", err)
    else:
        finish(s, t0, "tamam", tr("{f} fonksiyon · {t} test (rastgele seçim {r} test)",
                                  f=len(tested), t=out.tests, r=out.random_tests))
    out.test_code = merge_test_files(parts) if parts else ""

    # 4. Cover rate
    s, t0 = step(3)
    if parts:
        tests = {f"test_{module}.py": out.test_code}
        out.compilation = compile_check({f"{module}.py": sample.source, **tests})
        out.run = run_tests({f"{module}.py": sample.source}, tests)
        if out.run.ran:
            finish(s, t0, "tamam", tr("satır %{c} · dal %{b} · {p}/{n} test geçti",
                                      c=f"{out.cover_rate:.1f}", b=f"{out.branch_rate:.1f}",
                                      p=out.run.passed, n=out.run.tests_total))
        else:
            finish(s, t0, "hata", out.run.message)
    else:
        out.compilation = comp
        finish(s, t0, "atlandı", tr("Çalıştırılacak test yok."))

    # 5. Mutation
    s, t0 = step(4)
    if not with_mutation:
        finish(s, t0, "atlandı", tr("Mutation testi kapalı."))
    elif out.run is None or not out.run.ran:
        finish(s, t0, "atlandı", tr("Önce testlerin çalışması gerekir."))
    else:
        lines = _function_lines(sample.source, tested) if sample.module_path else None
        out.mutation = run_mutation(sample.source, out.test_code, module=module, lines=lines)
        if out.mutation.error:
            finish(s, t0, "hata", out.mutation.error)
        else:
            r = out.mutation
            finish(s, t0, "tamam", tr("%{s} · {k}/{n} mutant öldürüldü",
                                      s=f"{out.mutation_score:.1f}", k=r.killed + r.timeout,
                                      n=r.total))

    # 6. Kendi testi
    s, t0 = step(5)
    own = sample_tests(sample, module)
    if own and not sample.module_path:
        out.own_run = run_tests({f"{module}.py": sample.source}, {f"test_{module}.py": own})
        if out.own_run.ran:
            finish(s, t0, "tamam", tr("kendi testiyle satır kapsamı %{c}",
                                      c=f"{out.own_run.cover_rate:.1f}"))
        else:
            finish(s, t0, "hata", out.own_run.message)
    else:
        finish(s, t0, "atlandı", tr("Örneğin kendi testi yok."))

    out.duration = time.perf_counter() - started
    return out
