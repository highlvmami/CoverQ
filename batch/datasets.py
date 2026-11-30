"""US6: Veri seti yükleyicileri.

Desteklenen kaynaklar:

* **HumanEval**: repoyla gelir (``data/humaneval``).
* **TestGenEval / TestGenEvalLite**: Hugging Face'ten indirilen ``.parquet``,
  ``.jsonl`` ya da ``.json`` dosyası. Kaynak kod ``code_src``, test kodu ``test_src``
  alanından okunur (``source``/``code`` ve ``tests``/``test`` adları da kabul edilir).
* **67_Python_Code_Small**: ``.py`` dosyalarından oluşan klasör (ya da .zip).
  Aynı klasördeki ``test_<ad>.py`` dosyaları o dosyanın testi kabul edilir.

Dosyalar varsayılan olarak ``data/raw/<VeriSetiAdı>/`` altında aranır.
"""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from core.config import Config
from core.datasets import CodeSample, humaneval_pytest, load_humaneval

_SOURCE_KEYS = ("code_src", "source", "code", "src")
_TEST_KEYS = ("test_src", "tests", "test", "test_code")
_ID_KEYS = ("instance_id", "task_id", "id", "name", "code_file")

ROLE_TEXT = {
    "development": "Geliştirme ve ödül ayarı",
    "main": "Ana deney",
    "external": "Bağımsız dış test",
}


@dataclass(frozen=True)
class DatasetInfo:
    name: str
    role: str          # development, main, external
    available: bool
    location: str
    hint: str = ""

    @property
    def role_text(self) -> str:
        return ROLE_TEXT[self.role]


def dataset_role(name: str) -> str:
    ds = Config().datasets
    if name == ds.development:
        return "development"
    if name == ds.main_experiment:
        return "main"
    return "external"


def raw_dir(name: str) -> Path:
    return Config().data_dir / "raw" / name


def _first_file(folder: Path, patterns: tuple[str, ...]) -> Path | None:
    if not folder.exists():
        return None
    for pattern in patterns:
        found = sorted(folder.rglob(pattern))
        if found:
            return found[0]
    return None


def list_datasets() -> list[DatasetInfo]:
    """Projede tanımlı dört veri setini ve bulunup bulunmadıklarını listeler."""
    cfg = Config().datasets
    names = [cfg.development, cfg.main_experiment, *cfg.external_tests]
    out = []
    for name in names:
        if name == "HumanEval":
            path = Config().data_dir / "humaneval" / "HumanEval.jsonl.gz"
            out.append(DatasetInfo(name, dataset_role(name), path.exists(), str(path)))
            continue
        folder = raw_dir(name)
        if name.startswith("TestGenEval"):
            found = _first_file(folder, ("*.parquet", "*.jsonl", "*.json"))
            hint = (f"Hugging Face'ten indirilen .parquet/.jsonl dosyasını {folder} "
                    "klasörüne koyun.")
        else:
            found = folder if folder.exists() and any(folder.rglob("*.py")) else \
                _first_file(folder, ("*.zip",))
            hint = f".py dosyalarını (veya .zip) {folder} klasörüne koyun."
        out.append(DatasetInfo(name, dataset_role(name), found is not None,
                               str(found or folder), hint))
    return out


# ---------------------------------------------------------------------------
def _pick(row: dict, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _rows_from_file(path: Path) -> list[dict]:
    if path.suffix == ".parquet":
        import pandas as pd
        return pd.read_parquet(path).to_dict(orient="records")
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    return data if isinstance(data, list) else data.get("data", data.get("rows", []))


def load_table_dataset(path: str | Path, limit: int | None = None) -> list[CodeSample]:
    """TestGenEval biçimli (kaynak + test alanlı) tablo dosyasını yükler."""
    rows = _rows_from_file(Path(path))
    samples: list[CodeSample] = []
    for i, row in enumerate(rows):
        source = _pick(row, _SOURCE_KEYS)
        if not source:
            continue
        sample_id = _pick(row, _ID_KEYS) or f"satir_{i}"
        samples.append(CodeSample(task_id=str(sample_id), source=source,
                                  test_code=_pick(row, _TEST_KEYS)))
        if limit and len(samples) >= limit:
            break
    return samples


def load_folder_dataset(path: str | Path, limit: int | None = None) -> list[CodeSample]:
    """``.py`` dosyalarından oluşan klasörü (ya da .zip arşivini) yükler."""
    path = Path(path)
    files: dict[str, str] = {}
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            for name in zf.namelist():
                if name.endswith(".py") and "__MACOSX" not in name:
                    files[name] = zf.read(name).decode("utf-8", errors="replace")
    else:
        for file in sorted(path.rglob("*.py")):
            files[file.relative_to(path).as_posix()] = file.read_text(encoding="utf-8",
                                                                       errors="replace")
    samples: list[CodeSample] = []
    for name, source in sorted(files.items()):
        stem = Path(name).name
        if stem.startswith("test_") or stem == "__init__.py" or stem == "conftest.py":
            continue
        test_name = str(Path(name).with_name(f"test_{stem}").as_posix())
        samples.append(CodeSample(task_id=name, source=source, test_code=files.get(test_name)))
        if limit and len(samples) >= limit:
            break
    return samples


def load_dataset(name: str, path: str | Path | None = None,
                 limit: int | None = None) -> list[CodeSample]:
    """Veri setini adına göre yükler. ``path`` verilmezse varsayılan konuma bakılır."""
    if name == "HumanEval" and path is None:
        samples = load_humaneval()
        return samples[:limit] if limit else samples
    if path is None:
        info = next((d for d in list_datasets() if d.name == name), None)
        if info is None or not info.available:
            raise FileNotFoundError(info.hint if info else f"Bilinmeyen veri seti: {name}")
        path = info.location
    path = Path(path)
    if path.is_dir() or path.suffix == ".zip":
        return load_folder_dataset(path, limit)
    return load_table_dataset(path, limit)


def sample_tests(sample: CodeSample, module: str = "solution") -> str | None:
    """Örneğin kendi testini pytest dosyası olarak döndürür (HumanEval ise dönüştürür)."""
    if not sample.test_code:
        return None
    if sample.entry_point and "def check(" in sample.test_code:
        return humaneval_pytest(sample, module)
    return sample.test_code
