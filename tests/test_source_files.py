"""Kullanıcı dosyaları: içe aktarılamayan dosya adları ve UTF-8 BOM."""
import ast
import codecs
import zipfile

import pytest

from batch.datasets import load_folder_dataset
from batch.evaluate import evaluate_sample
from batch.overview import analyze_sample
from core.datasets import CodeSample, decode_source, load_source_file, module_name

SOURCE = "def isaret(n: int) -> str:\n    if n < 0:\n        return 'eksi'\n    return 'artı'\n"


@pytest.mark.parametrize("file_name, expected", [
    ("sepet.py", "sepet"),
    ("ölçüm.py", "ölçüm"),
    ("benim dosyam-1.py", "benim_dosyam_1"),
    ("odev (2).py", "odev__2_"),
    ("v1.2.py", "v1_2"),
    ("01_giris.py", "_01_giris"),
    ("class.py", "class_"),
    ("klasor/alt-dosya.py", "alt_dosya"),
    (".py", "solution"),
])
def test_module_name_is_importable(file_name, expected):
    name = module_name(file_name)
    assert name == expected
    ast.parse(f"from {name} import *")


def test_decode_source_drops_bom():
    data = codecs.BOM_UTF8 + SOURCE.encode("utf-8")
    assert decode_source(data) == SOURCE
    assert decode_source(SOURCE.encode("utf-8")) == SOURCE


@pytest.mark.parametrize("file_name", ["benim dosyam-1.py", "01 giriş.py", "class.py"])
def test_full_analysis_with_unusual_file_name(file_name):
    result = analyze_sample(CodeSample(file_name, SOURCE), episodes=20)
    assert [s.status for s in result.steps[:5]] == ["tamam"] * 5
    assert result.cover_rate == 100.0
    assert result.mutation_score > 0


def test_decode_source_normalizes_line_endings():
    assert decode_source(SOURCE.replace("\n", "\r\n").encode("utf-8")) == SOURCE
    assert decode_source(SOURCE.replace("\n", "\r").encode("utf-8")) == SOURCE


def test_loaders_accept_bom(tmp_path):
    data = codecs.BOM_UTF8 + SOURCE.encode("utf-8")
    file = tmp_path / "bomlu dosya.py"
    file.write_bytes(data)
    assert load_source_file(file).source == SOURCE
    assert load_folder_dataset(tmp_path)[0].source == SOURCE
    archive = tmp_path / "kod.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("bomlu dosya.py", data)
    sample = load_folder_dataset(archive)[0]
    result = evaluate_sample("67_Python_Code_Small", sample, episodes=20)
    assert (result.status, result.cover_rate) == ("ok", 100.0)
