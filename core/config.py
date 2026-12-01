"""Uygulama genelindeki ayarlar (Singleton)."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from core.singleton import SingletonMeta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Masaüstü uygulamasında (PyInstaller) kurulum klasörü salt okunur olabilir;
# raporlar, loglar ve indirilen veri setleri kullanıcının klasörüne yazılır.
FROZEN = bool(getattr(sys, "frozen", False))
USER_DIR = Path.home() / "CoverQ" if FROZEN else PROJECT_ROOT


@dataclass
class RLSettings:
    """Q-learning hiperparametreleri."""

    alpha: float = 0.1          # öğrenme oranı
    gamma: float = 0.9          # indirim faktörü
    epsilon: float = 1.0        # başlangıç keşif oranı
    epsilon_min: float = 0.05
    epsilon_decay: float = 0.98       # her episode sonunda epsilon *= decay
    episodes: int = 200
    max_tests_per_episode: int = 20
    new_line_reward: float = 1.0
    full_coverage_bonus: float = 5.0
    test_penalty: float = 0.5         # her ek test için ceza (az testle kapsama)
    new_branch_reward: float = 0.5     # yeni kapsanan her dal (satır geçişi) için
    max_candidates: int = 60           # aday girdi havuzunun en büyük boyutu
    trace_line_limit: int = 200_000    # tek çağrıda izin verilen satır olayı (sonsuz döngü koruması)
    mutation_aware: bool = True        # ödüle "yeni öldürülen mutant" da eklensin mi
    new_mutant_reward: float = 0.5     # yeni öldürülen her mutant için
    max_mutants: int = 200


@dataclass
class RunnerSettings:
    """Kullanıcı kodu ve testlerini çalıştırma ayarları."""

    timeout_seconds: int = 30
    python_executable: str = sys.executable  # uygulamayı çalıştıran yorumlayıcı


@dataclass
class DatasetSettings:
    """Veri seti rolleri (data leakage'i önlemek için en baştan sabit)."""

    development: str = "TestGenEvalLite"
    main_experiment: str = "TestGenEval"
    external_tests: list[str] = field(
        default_factory=lambda: ["HumanEval", "67_Python_Code_Small"]
    )


class Config(metaclass=SingletonMeta):
    """Tüm katmanların ortak kullandığı tek ayar nesnesi.

    Örnek:
        cfg = Config()
        cfg.rl.alpha
    """

    def __init__(self) -> None:
        self.project_root: Path = PROJECT_ROOT
        self.data_dir: Path = PROJECT_ROOT / "data"          # repoyla gelen veri (HumanEval)
        self.raw_dir: Path = USER_DIR / "data" / "raw"       # kullanıcının eklediği veri setleri
        self.reports_dir: Path = USER_DIR / "reports"
        self.log_dir: Path = USER_DIR / "logs"
        self.log_level: str = "INFO"
        self.random_seed: int = 42
        self.rl = RLSettings()
        self.runner = RunnerSettings()
        self.datasets = DatasetSettings()
        self.score_weights: dict[str, float] = {"cover": 0.40, "branch": 0.20,
                                                "mutation": 0.30, "pass": 0.10}
        self.language: str = "tr"
        self.auto_update: bool = True
        self.default_dirs: dict[str, Path] = {"reports": self.reports_dir,
                                              "logs": self.log_dir, "data": self.raw_dir}
        # Kullanıcının Ayarlar panelinde kaydettiği değerler (~/CoverQ/settings.json)
        from core import settings
        self.apply_settings(settings.load())

    def apply_settings(self, data: dict[str, Any]) -> None:
        """Ayarlar panelindeki değerleri bu nesneye uygular."""
        from core.settings import score_fractions
        analysis = data["analysis"]
        self.random_seed = int(analysis["seed"])
        self.runner.timeout_seconds = int(analysis["timeout"])
        self.score_weights = score_fractions(data["weights"])
        self.language = data["appearance"]["language"]
        self.auto_update = bool(data["updates"]["auto"])
        folders = data["folders"]
        self.reports_dir = Path(folders["reports"]).expanduser() if folders["reports"] \
            else self.default_dirs["reports"]
        self.log_dir = Path(folders["logs"]).expanduser() if folders["logs"] \
            else self.default_dirs["logs"]
        self.raw_dir = Path(folders["data"]).expanduser() if folders["data"] \
            else self.default_dirs["data"]

    def load_json(self, path: str | Path) -> None:
        """JSON dosyasındaki değerlerle ayarları günceller."""
        data: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
        for section in ("rl", "runner", "datasets"):
            for key, value in data.get(section, {}).items():
                target = getattr(self, section)
                if hasattr(target, key):
                    setattr(target, key, value)
        for key in ("log_level", "random_seed"):
            if key in data:
                setattr(self, key, data[key])

    def to_dict(self) -> dict[str, Any]:
        return {
            "log_level": self.log_level,
            "random_seed": self.random_seed,
            "rl": asdict(self.rl),
            "runner": asdict(self.runner),
            "datasets": asdict(self.datasets),
        }
