"""Testler kullanıcının gerçek ayar dosyasına dokunmasın: geçici bir dosya kullanılır."""
import os
import tempfile
from pathlib import Path

# Config() ilk kez kurulmadan önce ayarlanmalı; alt süreçler de bu değişkeni devralır.
os.environ["COVERQ_SETTINGS"] = str(Path(tempfile.mkdtemp(prefix="coverq_test_")) /
                                    "settings.json")
