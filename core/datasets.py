"""Veri seti ve kaynak kod yükleyicileri."""
from __future__ import annotations

import gzip
import json
import keyword
import re
from dataclasses import dataclass
from pathlib import Path

from core.config import Config
from core.safe_path import safe_path


@dataclass(frozen=True)
class CodeSample:
    """Analiz edilecek tek bir kod örneği."""

    task_id: str
    source: str
    entry_point: str | None = None
    test_code: str | None = None
    module_path: str | None = None  # gerçek projedeki yolu (ör. sklearn/utils/x.py)


def decode_source(data: bytes) -> str:
    """Python dosyasının baytlarını metne çevirir.

    Windows'un eklediği UTF-8 BOM atılır, satır sonları ``\\n`` yapılır.
    """
    text = data.decode("utf-8-sig", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def module_name(file_name: str) -> str:
    """Dosya adından içe aktarılabilir modül adı: ``benim dosyam-1.py`` -> ``benim_dosyam_1``.

    Geçerli adlar değişmez; boşluk, tire gibi karakterler alt çizgi olur, rakamla başlayan
    adların ve Python anahtar sözcüklerinin çakışması da alt çizgiyle giderilir.
    """
    name = re.sub(r"\W", "_", Path(file_name).name.removesuffix(".py")) or "solution"
    if name[0].isdigit():
        name = f"_{name}"
    return f"{name}_" if keyword.iskeyword(name) else name


def humaneval_path() -> Path:
    return Config().data_dir / "humaneval" / "HumanEval.jsonl.gz"


def load_humaneval(path: str | Path | None = None) -> list[CodeSample]:
    """HumanEval problemlerini, prompt + kanonik çözüm birleşik kod olacak şekilde yükler."""
    path = Path(path) if path else humaneval_path()
    opener = gzip.open if path.suffix == ".gz" else open
    samples: list[CodeSample] = []
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            samples.append(
                CodeSample(
                    task_id=row["task_id"],
                    source=row["prompt"] + row["canonical_solution"],
                    entry_point=row.get("entry_point"),
                    test_code=row.get("test"),
                )
            )
    return samples


def get_humaneval(task_id: str | int) -> CodeSample:
    """`HumanEval/0` veya sadece `0` ile tek bir problemi döndürür."""
    key = task_id if isinstance(task_id, str) and "/" in task_id else f"HumanEval/{task_id}"
    for sample in load_humaneval():
        if sample.task_id == key:
            return sample
    raise KeyError(f"HumanEval içinde bulunamadı: {key}")


def load_source_file(path: str | Path) -> CodeSample:
    """Kullanıcının yüklediği tek bir .py dosyasını okur."""
    path = safe_path(path)
    return CodeSample(task_id=path.name, source=decode_source(path.read_bytes()))


def humaneval_pytest(sample: CodeSample, module: str = "solution") -> str:
    """HumanEval'in ``check(candidate)`` testini pytest'in çalıştırabileceği dosyaya çevirir."""
    if not sample.test_code or not sample.entry_point:
        raise ValueError(f"{sample.task_id} için test kodu yok.")
    return (
        f"from {module} import *  # noqa: F401,F403\n"
        f"from {module} import {sample.entry_point}\n\n"
        f"{sample.test_code}\n\n"
        f"def test_{sample.entry_point}():\n"
        f"    check({sample.entry_point})\n"
    )


def examples_dir() -> Path:
    return Config().data_dir / "ornekler"


def load_examples() -> list[CodeSample]:
    """Arayüzde hızlı deneme için hazır örnek kodlar (Opython1, Opython2, ...)."""
    files = sorted(examples_dir().glob("Opython*.py"),
                   key=lambda p: int("".join(filter(str.isdigit, p.stem)) or 0))
    return [CodeSample(task_id=p.name, source=p.read_text(encoding="utf-8")) for p in files]
