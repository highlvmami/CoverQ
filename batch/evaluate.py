"""US6: Veri setindeki her örnek için tüm ölçümleri çalıştıran toplu değerlendirme.

Her örnek için:
1. Kod metrikleri (US2) ve compilation rate (US5)
2. Modül düzeyindeki her fonksiyon için RL ile test seçimi (US3), testler tek dosyada birleşir
3. Üretilen testlerle cover rate, dal kapsamı ve test süresi (pytest + coverage)
4. Üretilen testlerle mutation score (US5)
5. Örneğin kendi testi varsa onun cover rate'i (karşılaştırma için)

Bir örnekte oluşan hata yalnızca o satıra yazılır, koşu devam eder.
"""
from __future__ import annotations

import os
import time
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from batch.datasets import absolutize_imports, sample_tests
from core.datasets import CodeSample
from core.logger import get_logger
from core.runner import run_tests
from evaluation.compilation import compile_check
from evaluation.mutation import run_mutation
from metrics.code_metrics import MetricsError, compute_metrics
from metrics.estimate import estimate_tests, remaining_bugs
from rl.candidates import find_function, is_instance_method, method_init, testable_targets
from rl.executor import ExecutionError
from rl.pipeline import generate_tests

log = get_logger("batch")

MAX_FUNCTIONS = 8  # örnek başına RL ile test üretilecek en fazla fonksiyon/metot


@dataclass
class SampleResult:
    dataset: str
    sample_id: str
    status: str = "ok"            # ok, compile_error, no_function, env_error, error
    error: str = ""
    compiled: bool = True
    functions: int = 0
    loc: int = 0
    sloc: int = 0
    cc_avg: float = 0.0
    cc_max: int = 0
    mi: float = 0.0
    rl_functions: int = 0         # RL'in test üretebildiği fonksiyon sayısı
    rl_tests: int = 0
    random_tests: float = 0.0     # rastgele seçimin aynı kapsama ulaşmak için gereken test sayısı
    optimum_tests: int = 0        # koddan tahmin edilen en az test sayısı (test üretilenler için)
    est_bugs: float = 0.0         # Halstead tahmini hata sayısı
    est_bugs_left: float | None = None  # üretilen testlerden sonra kalması beklenen hata sayısı
    tests_compiled: bool = False
    cover_rate: float = 0.0       # üretilen testlerle satır kapsamı (%)
    branch_rate: float = 0.0      # üretilen testlerle dal kapsamı (%)
    tests_passed: int = 0
    tests_failed: int = 0
    test_time_ms: float = 0.0
    mutation_score: float = 0.0   # %
    mutants: int = 0
    own_cover_rate: float | None = None  # örneğin kendi testiyle satır kapsamı (%)
    duration: float = 0.0

    def as_row(self) -> dict:
        return asdict(self)


def _module_name(sample: CodeSample) -> str:
    return Path(sample.task_id).stem if sample.task_id.endswith(".py") else "solution"


def _target_functions(sample: CodeSample) -> list[str]:
    """Modül fonksiyonları önce, ardından sınıf metotları (``Sınıf.metot``)."""
    targets = testable_targets(sample.source)
    if sample.entry_point in targets:
        return [sample.entry_point]
    return targets[:MAX_FUNCTIONS]


def _function_lines(source: str, names: list[str]) -> set[int]:
    """Verilen fonksiyon ve metotların (örnek metotlarında ``__init__`` dahil) satırları."""
    lines: set[int] = set()
    for name in names:
        nodes = [find_function(source, name)]
        if is_instance_method(source, name):
            nodes.append(method_init(source, name))
        for node in filter(None, nodes):
            lines.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    return lines


def evaluate_sample(dataset: str, sample: CodeSample, episodes: int | None = None,
                    with_mutation: bool = True) -> SampleResult:
    started = time.perf_counter()
    res = SampleResult(dataset, sample.task_id)
    module = _module_name(sample)
    if sample.module_path:
        sample = replace(sample, source=absolutize_imports(sample.source, sample.module_path))
    try:
        comp = compile_check({f"{module}.py": sample.source})
        res.compiled = not comp.errors
        if not res.compiled:
            res.status, res.error = "compile_error", comp.errors[0].message
            return res

        try:
            m = compute_metrics(sample.source)
            res.functions, res.loc, res.sloc = m.functions, m.loc, m.sloc
            res.cc_avg, res.cc_max, res.mi = m.cc_avg, m.cc_max, m.mi
            res.est_bugs = m.h_bugs
        except MetricsError as exc:
            res.error = str(exc)

        own = sample_tests(sample, module)
        # Gerçek projelerden gelen testler modülü kendi paket yolundan import eder;
        # kopyalanan dosyayı ölçmedikleri için karşılaştırma anlamsız olur.
        if own and not sample.module_path:
            own_run = run_tests({f"{module}.py": sample.source}, {f"test_{module}.py": own})
            res.own_cover_rate = own_run.cover_rate if own_run.ran else None

        targets = _target_functions(sample)
        if not targets:
            res.status = "no_function"
            return res

        parts, random_needed, env_errors, tested = [], [], [], []
        for func in targets:
            try:
                run = generate_tests(sample.source, func, episodes=episodes, verify=False,
                                     module=module)
            except ExecutionError as exc:
                # Modül içe aktarılamadı: genelde kurulu kütüphane sürümü örneğin
                # alındığı commit ile uyumsuzdur. Diğer fonksiyonlar da aynı hatayı verir.
                env_errors.append(str(exc))
                break
            except Exception as exc:  # noqa: BLE001 - bir fonksiyonun hatası diğerlerini durdurmasın
                log.warning("%s/%s: RL başarısız: %s", sample.task_id, func, exc)
                continue
            if not run.selected:
                continue
            res.rl_functions += 1
            tested.append(func)
            res.rl_tests += run.tests
            random_needed.append(run.baseline["tests_to_max"])
            parts.append(run.test_code)
        if not parts and env_errors:
            res.status, res.error = "env_error", env_errors[0][:300]
            return res
        if not parts:
            res.status, res.error = "error", "Hiçbir fonksiyon için test üretilemedi."
            return res
        res.random_tests = round(sum(random_needed), 2)
        estimates = estimate_tests(sample.source)
        res.optimum_tests = sum(estimates[f].optimum for f in tested if f in estimates)

        test_code = "\n\n".join(parts)
        tests = {f"test_{module}.py": test_code}
        res.tests_compiled = not compile_check(tests).errors
        run = run_tests({f"{module}.py": sample.source}, tests)
        res.cover_rate = run.cover_rate
        res.branch_rate = round(100 * run.branch_rate, 2)
        res.tests_passed, res.tests_failed = run.passed, run.failed + run.errors
        res.test_time_ms = round(1000 * sum(c.duration for c in run.test_cases), 3)
        if not run.ran:
            res.status, res.error = "error", run.message

        if with_mutation and run.ran:
            # Gerçek projelerden gelen büyük modüllerde mutantlar yalnızca test üretilen
            # fonksiyon ve metotlarda üretilir; testi yazılmamış kısımların mutantları skoru
            # anlamsız biçimde düşürür. Küçük örneklerde (HumanEval) tüm modül kullanılır.
            lines = _function_lines(sample.source, tested) if sample.module_path else None
            report = run_mutation(sample.source, test_code, module=module, lines=lines)
            if report.error:
                res.error = res.error or report.error
            else:
                res.mutation_score = round(100 * report.score, 2)
                res.mutants = report.total
                # Büyük modüllerde mutantlar yalnızca test üretilen kısımdan alınır; o skor
                # modülün tamamındaki hatalara genellenemez.
                if report.total and lines is None:
                    res.est_bugs_left = remaining_bugs(res.est_bugs, res.mutation_score)
    except Exception as exc:  # noqa: BLE001 - toplu koşu tek örnek yüzünden durmamalı
        res.status, res.error = "error", f"{type(exc).__name__}: {exc}"[:300]
    finally:
        res.duration = round(time.perf_counter() - started, 3)
    return res


def _init_worker(level: int) -> None:
    """Alt süreçler ana süreçteki log seviyesini kullanır."""
    import logging
    get_logger("batch")  # log yöneticisini kurar
    logging.getLogger("coverq").setLevel(level)


def evaluate_dataset(dataset: str, samples: list[CodeSample], workers: int = 4,
                     episodes: int | None = None, with_mutation: bool = True,
                     callback=None) -> list[SampleResult]:
    """Tüm örnekleri paralel değerlendirir. ``callback(done, total, result)`` ilerleme için."""
    results: list[SampleResult] = []
    # RL eğitimi saf Python olduğundan iş parçacıkları GIL yüzünden tek çekirdekte kalır;
    # her örnek ayrı süreçte değerlendirilir.
    # Küme sırası süreçten sürece değişmesin: aday çalıştırma, test ve mutation adımları aynı
    # hash tohumunu devralır, koşu aynı sonuçla yeniden üretilebilir.
    os.environ.setdefault("PYTHONHASHSEED", "0")
    ctx = multiprocessing.get_context("spawn")
    workers = max(1, min(workers, len(samples) or 1))
    import logging
    level = logging.getLogger("coverq").getEffectiveLevel()
    with ProcessPoolExecutor(max_workers=workers, mp_context=ctx,
                             initializer=_init_worker, initargs=(level,)) as pool:
        futures = {pool.submit(evaluate_sample, dataset, s, episodes, with_mutation): s
                   for s in samples}
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            if callback:
                callback(len(results), len(samples), result)
    order = {s.task_id: i for i, s in enumerate(samples)}
    results.sort(key=lambda r: order.get(r.sample_id, 0))
    log.info("%s: %d örnek değerlendirildi", dataset, len(results))
    return results
