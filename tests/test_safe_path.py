"""Dışarıdan gelen yolların doğrulanması (path traversal koruması)."""
import pytest

from core.safe_path import UnsafePathError, safe_path


def test_paths_inside_allowed_roots_are_resolved(tmp_path):
    inner = tmp_path / "a" / ".." / "rapor"
    assert safe_path(inner) == (tmp_path / "rapor").resolve()
    assert safe_path("reports/x").is_absolute()


def test_paths_outside_allowed_roots_are_rejected():
    with pytest.raises(UnsafePathError):
        safe_path("/etc/passwd")
