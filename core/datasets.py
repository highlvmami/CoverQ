"""Veri seti ve kaynak kod yükleyicileri."""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from pathlib import Path

from core.config import Config


@dataclass(frozen=True)
class CodeSample:
    """Analiz edilecek tek bir kod örneği."""

    task_id: str
    source: str
    entry_point: str | None = None
    test_code: str | None = None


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
    path = Path(path)
    return CodeSample(task_id=path.name, source=path.read_text(encoding="utf-8"))
