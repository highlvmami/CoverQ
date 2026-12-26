"""US6: Veri seti yükleyicileri.

Desteklenen kaynaklar:

* **HumanEval**: repoyla gelir (``data/humaneval``).
* **TestGenEval / TestGenEvalLite**: Hugging Face'ten indirilen ``.parquet``,
  ``.jsonl`` ya da ``.json`` dosyası. Kaynak kod ``code_src``, test kodu ``test_src``
  alanından okunur (``source``/``code`` ve ``tests``/``test`` adları da kabul edilir).
* **67_Python_Code_Small**: her hücresinde bir fonksiyon bulunan ``.xlsx`` dosyası ya da
  ``.py`` dosyalarından oluşan klasör (.zip de olur). Klasörde ``test_<ad>.py`` dosyaları
  o dosyanın testi kabul edilir.

Dosyalar varsayılan olarak ``data/raw/<VeriSetiAdı>/`` altında aranır.
"""
from __future__ import annotations

import ast
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from core.safe_path import safe_path
from core.config import Config
from core.datasets import CodeSample, humaneval_pytest, load_humaneval

_SOURCE_KEYS = ("code_src", "source", "code", "src")
_TEST_KEYS = ("test_src", "tests", "test", "test_code")
_PATH_KEYS = ("code_file", "path", "file")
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
    return Config().raw_dir / name


def _first_file(folder: Path, patterns: tuple[str, ...]) -> Path | None:
    if not folder.exists():
        return None
    for pattern in patterns:
        # Hugging Face dosyalarında asıl veri "test" bölümüdür; "dev"/"train" yedekte kalır.
        found = sorted(folder.rglob(pattern), key=lambda f: ("test" not in f.name, f.name))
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
                _first_file(folder, ("*.xlsx", "*.zip"))
            hint = f".xlsx dosyasını (ya da .py dosyalarını / .zip) {folder} klasörüne koyun."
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
    path = safe_path(path)
    if path.suffix == ".parquet":
        import pandas as pd
        return pd.read_parquet(path).to_dict(orient="records")
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    data = json.loads(text)
    return data if isinstance(data, list) else data.get("data", data.get("rows", []))


_DEF_NAME = re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+(\w+)", re.MULTILINE)


def _cell_source(value) -> str | None:
    """Hücredeki kodu döndürür; kod değilse ``None``. Kodu saran tek tırnaklar atılır."""
    if not isinstance(value, str) or not _DEF_NAME.search(value.lstrip("'")):
        return None
    text = value.replace("\r\n", "\n")
    if text.startswith("'"):
        text = text[1:].rstrip()
        text = text[:-1] if text.endswith("'") else text
    return text.rstrip() + "\n"


def _xlsx_rows(path: Path) -> list[tuple]:
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        return [row for sheet in book for row in sheet.iter_rows(values_only=True)]
    finally:
        book.close()


def load_xlsx_dataset(path: str | Path, limit: int | None = None) -> list[CodeSample]:
    """Excel dosyasını yükler: her satırdaki ilk kod hücresi bir örnektir.

    Başlık satırı ve kod içermeyen hücreler atlanır. Örnek adı sıra numarası ve fonksiyon
    adından oluşur (``01_permutation``).
    """
    samples: list[CodeSample] = []
    for row in _xlsx_rows(safe_path(path)):
        source = next(filter(None, map(_cell_source, row)), None)
        if source is None:
            continue
        name = _DEF_NAME.search(source).group(1)
        samples.append(CodeSample(task_id=f"{len(samples) + 1:02d}_{name}", source=source))
        if limit and len(samples) >= limit:
            break
    return samples


def _unique_id_keys(rows: list[dict]) -> tuple[str, ...]:
    """Satırları tekil ayıran ilk kimlik alanını öne alır.

    TestGenEval'de aynı ``instance_id`` birden çok dosyada geçer (1210 satır, 1155
    instance); o durumda tekil olan ``id`` alanı kullanılır.
    """
    for key in _ID_KEYS:
        values = [r.get(key) for r in rows]
        if all(isinstance(v, str) and v for v in values) and len(set(values)) == len(values):
            return (key, *[k for k in _ID_KEYS if k != key])
    return _ID_KEYS


def same_instance(sample_id: str, other_id: str) -> bool:
    """``django__django-17087-15`` ile ``django__django-17087`` aynı instance'tır."""
    return sample_id == other_id or sample_id.startswith(other_id + "-") \
        or other_id.startswith(sample_id + "-")


def load_table_dataset(path: str | Path, limit: int | None = None) -> list[CodeSample]:
    """TestGenEval biçimli (kaynak + test alanlı) tablo dosyasını yükler."""
    rows = _rows_from_file(Path(path))
    id_keys = _unique_id_keys(rows)
    samples: list[CodeSample] = []
    for i, row in enumerate(rows):
        source = _pick(row, _SOURCE_KEYS)
        if not source:
            continue
        sample_id = _pick(row, id_keys) or f"satir_{i}"
        samples.append(CodeSample(task_id=str(sample_id), source=source,
                                  test_code=_pick(row, _TEST_KEYS),
                                  module_path=_pick(row, _PATH_KEYS)))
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
    if path.suffix.lower() == ".xlsx":
        return load_xlsx_dataset(path, limit)
    return load_table_dataset(path, limit)


def sample_tests(sample: CodeSample, module: str = "solution") -> str | None:
    """Örneğin kendi testini pytest dosyası olarak döndürür (HumanEval ise dönüştürür)."""
    if not sample.test_code:
        return None
    if sample.entry_point and "def check(" in sample.test_code:
        return humaneval_pytest(sample, module)
    return sample.test_code


def absolutize_imports(source: str, module_path: str | None) -> str:
    """Göreli importları (``from ..utils import x``) dosyanın paket yoluna göre mutlak yapar.

    Gerçek projelerden alınan dosyalar tek başına çalıştırıldığında göreli importlar
    "no known parent package" hatası verir; mutlak yazılınca kurulu paketten yüklenir.
    """
    if not module_path:
        return source
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    package = list(Path(module_path).with_suffix("").parts[:-1])
    if Path(module_path).name == "__init__.py":
        package = list(Path(module_path).parts[:-1])
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level > 0]
    if not nodes:
        return source
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    out = source
    for node in sorted(nodes, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        base = package[:len(package) - (node.level - 1)] if node.level > 1 else package
        if node.level - 1 > len(package):
            continue
        name = ".".join([*base, *([node.module] if node.module else [])])
        if not name:
            continue
        new = ast.unparse(ast.ImportFrom(module=name, names=node.names, level=0))
        end = offsets[node.end_lineno - 1] + _char_col(lines[node.end_lineno - 1],
                                                        node.end_col_offset)
        start = offsets[node.lineno - 1] + _char_col(lines[node.lineno - 1], node.col_offset)
        out = out[:start] + new + out[end:]
    return out


def _char_col(line: str, byte_col: int) -> int:
    """ast sütunları UTF-8 bayt cinsindendir; karakter indeksine çevirir."""
    return len(line.encode("utf-8")[:byte_col].decode("utf-8", errors="ignore"))
