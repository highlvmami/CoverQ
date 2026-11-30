"""Kullanıcı kodu ve testlerini pytest + coverage.py ile çalıştırıp cover rate hesaplar.

Kod, ana uygulamayı etkilememesi için geçici bir klasörde **ayrı bir süreçte**
çalıştırılır. Sonsuz döngü gibi durumlar zaman aşımıyla kesilir.

Kullanım:
    result = run_tests({"hesap.py": kaynak}, {"test_hesap.py": test_kodu})
    result.line_rate, result.tests_total
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from core.config import Config
from core.logger import get_logger

log = get_logger("runner")

_OUTPUT_TAIL = 4000  # arayüzde gösterilecek çıktı uzunluğu (karakter)


class RunStatus(str, Enum):
    OK = "ok"                              # tüm testler geçti
    TESTS_FAILED = "tests_failed"          # testler çalıştı, bazıları kaldı
    SYNTAX_ERROR = "syntax_error"          # kod derlenemedi
    COLLECTION_ERROR = "collection_error"  # import hatası vb., testler toplanamadı
    NO_TESTS = "no_tests"                  # hiç test bulunamadı
    TIMEOUT = "timeout"                    # zaman aşımı (ör. sonsuz döngü)
    ERROR = "error"                        # beklenmeyen hata


STATUS_TEXT = {
    RunStatus.OK: "Tüm testler geçti",
    RunStatus.TESTS_FAILED: "Bazı testler başarısız",
    RunStatus.SYNTAX_ERROR: "Sözdizimi hatası",
    RunStatus.COLLECTION_ERROR: "Testler yüklenemedi (import hatası vb.)",
    RunStatus.NO_TESTS: "Test bulunamadı",
    RunStatus.TIMEOUT: "Zaman aşımı",
    RunStatus.ERROR: "Beklenmeyen hata",
}


@dataclass
class FileCoverage:
    """Tek bir kaynak dosyanın kapsamı."""

    statements: int = 0
    covered_lines: list[int] = field(default_factory=list)
    missing_lines: list[int] = field(default_factory=list)
    branches: int = 0
    covered_branches: int = 0
    missing_branches: list[tuple[int, int]] = field(default_factory=list)

    @property
    def line_rate(self) -> float:
        return len(self.covered_lines) / self.statements if self.statements else 0.0


@dataclass
class TestCaseResult:
    name: str
    outcome: str  # passed, failed, error, skipped
    duration: float
    message: str = ""


@dataclass
class RunResult:
    status: RunStatus
    message: str = ""
    tests_total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    duration: float = 0.0
    files: dict[str, FileCoverage] = field(default_factory=dict)
    test_cases: list[TestCaseResult] = field(default_factory=list)
    output: str = ""

    # ---- toplam kapsam değerleri -------------------------------------
    @property
    def statements(self) -> int:
        return sum(f.statements for f in self.files.values())

    @property
    def covered_statements(self) -> int:
        return sum(len(f.covered_lines) for f in self.files.values())

    @property
    def line_rate(self) -> float:
        """Satır kapsamı (0-1)."""
        return self.covered_statements / self.statements if self.statements else 0.0

    @property
    def branch_rate(self) -> float:
        """Dal kapsamı (0-1). Dal yoksa 1 kabul edilir."""
        total = sum(f.branches for f in self.files.values())
        covered = sum(f.covered_branches for f in self.files.values())
        return covered / total if total else 1.0

    @property
    def cover_rate(self) -> float:
        """Raporlarda kullanılan ana değer: yüzde olarak satır kapsamı."""
        return round(100 * self.line_rate, 2)

    @property
    def ran(self) -> bool:
        return self.status in (RunStatus.OK, RunStatus.TESTS_FAILED)


# ---------------------------------------------------------------------------
def _check_syntax(files: dict[str, str]) -> str | None:
    for name, code in files.items():
        try:
            compile(code, name, "exec")
        except SyntaxError as exc:
            return f"{name}, satır {exc.lineno}: {exc.msg}"
    return None


def _validate_names(files: dict[str, str]) -> None:
    for name in files:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts or path.suffix != ".py":
            raise ValueError(f"Geçersiz dosya adı: {name}")


def _parse_junit(path: Path) -> list[TestCaseResult]:
    if not path.exists():
        return []
    cases = []
    for case in ET.parse(path).getroot().iter("testcase"):
        outcome, message = "passed", ""
        for tag in ("failure", "error", "skipped"):
            child = case.find(tag)
            if child is not None:
                outcome = {"failure": "failed"}.get(tag, tag)
                message = (child.get("message") or "")[:300]
                break
        name = f"{case.get('classname', '')}::{case.get('name', '')}".lstrip(":")
        cases.append(TestCaseResult(name, outcome, float(case.get("time") or 0), message))
    return cases


def _parse_coverage(path: Path, sources: list[str]) -> dict[str, FileCoverage]:
    result = {name: FileCoverage() for name in sources}
    if not path.exists():
        return result
    data = json.loads(path.read_text(encoding="utf-8"))
    for fname, info in data.get("files", {}).items():
        key = Path(fname).as_posix()
        if key not in result:
            continue
        summary = info["summary"]
        result[key] = FileCoverage(
            statements=summary["num_statements"],
            covered_lines=sorted(info["executed_lines"]),
            missing_lines=sorted(info["missing_lines"]),
            branches=summary.get("num_branches", 0),
            covered_branches=summary.get("covered_branches", 0),
            missing_branches=[tuple(b) for b in info.get("missing_branches", [])],
        )
    return result


def _first_error_line(output: str) -> str:
    match = re.search(r"^E\s+(\w*(Error|Exception)\b.*)$", output, re.MULTILINE)
    if match:
        return match.group(1).strip()
    match = re.search(r"^(\w*(Error|Exception)\b.*)$", output, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _run(cmd: list[str], cwd: Path, timeout: float) -> tuple[int | None, str]:
    """Komutu çalıştırır; zaman aşımında süreci öldürüp ``None`` döndürür."""
    env = {**os.environ, "PYTHONPATH": str(cwd), "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        return None, out.decode("utf-8", errors="replace")


def run_tests(
    sources: dict[str, str],
    tests: dict[str, str],
    timeout: float | None = None,
) -> RunResult:
    """Kaynak ve test dosyalarını çalıştırır, kapsam ve test sonuçlarını döndürür.

    Args:
        sources: {"dosya.py": kod} biçiminde test edilecek kod.
        tests: {"test_dosya.py": kod} biçiminde pytest testleri.
        timeout: saniye; verilmezse ``Config().runner.timeout_seconds``.
    """
    cfg = Config()
    timeout = timeout or cfg.runner.timeout_seconds
    _validate_names({**sources, **tests})

    if not sources:
        return RunResult(RunStatus.ERROR, "Test edilecek kaynak kod verilmedi.")
    if not tests:
        return RunResult(RunStatus.NO_TESTS, "Test dosyası verilmedi.")
    syntax = _check_syntax({**sources, **tests})
    if syntax:
        return RunResult(RunStatus.SYNTAX_ERROR, syntax)

    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="coverq_") as tmp:
        work = Path(tmp)
        for name, code in {**sources, **tests}.items():
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(code, encoding="utf-8")

        py = cfg.runner.python_executable
        junit = work / ".junit.xml"
        cov_data = work / ".coverage"
        cov_json = work / ".coverage.json"
        # --source: hiç import edilmeyen kaynak dosyalar da %0 olarak raporlanır
        # Masaüstü paketinin (PyInstaller) önyükleme modülleri göreli adlarla görünür;
        # çalışma klasöründeymiş gibi algılanmamaları için dışarıda bırakılır.
        omit = ",".join([*(str(work / name) for name in tests), "*pyimod0*", "*pyi_rth_*"])
        run_cmd = [
            py, "-m", "coverage", "run", "--branch", f"--data-file={cov_data}",
            f"--source={work}", f"--omit={omit}", "-m", "pytest", "-q", "-p", "no:cacheprovider",
            f"--junitxml={junit}", *tests,
        ]
        code, output = _run(run_cmd, work, timeout)
        duration = time.perf_counter() - started

        if code is None:
            log.warning("Zaman aşımı: %.1f sn", timeout)
            return RunResult(RunStatus.TIMEOUT,
                             f"Testler {timeout:g} saniyede bitmedi (sonsuz döngü olabilir).",
                             duration=duration, output=output[-_OUTPUT_TAIL:])

        if cov_data.exists():
            _run([py, "-m", "coverage", "json", f"--data-file={cov_data}", "-o",
                  str(cov_json), "--quiet"], work, timeout)
        files = _parse_coverage(cov_json, list(sources))
        cases = _parse_junit(junit)

    result = RunResult(
        status=RunStatus.ERROR,
        tests_total=len(cases),
        passed=sum(c.outcome == "passed" for c in cases),
        failed=sum(c.outcome == "failed" for c in cases),
        errors=sum(c.outcome == "error" for c in cases),
        skipped=sum(c.outcome == "skipped" for c in cases),
        duration=duration,
        files=files,
        test_cases=cases,
        output=output[-_OUTPUT_TAIL:],
    )
    # pytest çıkış kodları: 0 geçti, 1 kalan var, 2 kesildi/toplama hatası, 5 test yok
    if code == 0:
        result.status = RunStatus.OK
    elif code == 1:
        result.status = RunStatus.TESTS_FAILED
    elif code == 5:
        result.status, result.message = RunStatus.NO_TESTS, "pytest hiç test bulamadı."
    elif code == 2 or result.errors:
        result.status = RunStatus.COLLECTION_ERROR
        result.tests_total = result.passed + result.failed + result.skipped
        result.message = _first_error_line(output) or "Testler toplanırken hata oluştu."
    else:
        result.message = _first_error_line(output) or f"pytest çıkış kodu {code}"
    if result.status is RunStatus.TESTS_FAILED:
        result.message = f"{result.failed + result.errors} / {result.tests_total} test başarısız"

    log.info("Çalıştırma: %s, %d test, cover rate %%%.2f, %.2f sn",
             result.status.value, result.tests_total, result.cover_rate, duration)
    return result


def run_code_and_tests(source: str, tests: str, module: str = "solution",
                       timeout: float | None = None) -> RunResult:
    """Tek kaynak dosya + tek test dosyası için kısayol.

    Test kodu kaynağı ``from solution import ...`` ile kullanabilir.
    """
    return run_tests({f"{module}.py": source}, {f"test_{module}.py": tests}, timeout)
