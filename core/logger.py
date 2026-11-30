"""Merkezi log yönetimi (Singleton)."""
from __future__ import annotations

import logging
import sys

from core.config import Config
from core.singleton import SingletonMeta

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


class LogManager(metaclass=SingletonMeta):
    """Kök logger'ı bir kez yapılandırır; konsola ve logs/coverq.log dosyasına yazar."""

    def __init__(self) -> None:
        cfg = Config()
        self.root = logging.getLogger("coverq")
        self.root.setLevel(cfg.log_level)
        self.root.propagate = False

        formatter = logging.Formatter(LOG_FORMAT)

        console = logging.StreamHandler(sys.stdout)
        console.setFormatter(formatter)
        self.root.addHandler(console)

        try:
            cfg.log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(cfg.log_dir / "coverq.log", encoding="utf-8")
            file_handler.setFormatter(formatter)
            self.root.addHandler(file_handler)
        except OSError:
            self.root.warning("Log dosyası oluşturulamadı, yalnızca konsola yazılacak.")

    def get(self, name: str) -> logging.Logger:
        return self.root.getChild(name)


def get_logger(name: str) -> logging.Logger:
    """Katmanlar için kısayol: get_logger(__name__)."""
    return LogManager().get(name)
