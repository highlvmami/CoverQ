"""Cover rate çalıştırıcısı için white box testler."""
from core.datasets import get_humaneval, humaneval_pytest
from core.runner import RunStatus, run_code_and_tests, run_tests

SRC = "def isaret(x):\n    if x > 0:\n        return 'pozitif'\n    return 'negatif'\n"


def test_full_coverage_humaneval_0():
    sample = get_humaneval(0)
    r = run_code_and_tests(sample.source, humaneval_pytest(sample))
    assert r.status is RunStatus.OK
    assert r.tests_total == 1 and r.passed == 1
    assert r.cover_rate == 100.0 and r.branch_rate == 1.0


def test_partial_coverage_and_failed_test():
    tests = (
        "from solution import isaret\n"
        "def test_pozitif():\n    assert isaret(1) == 'pozitif'\n"
        "def test_yanlis():\n    assert isaret(2) == 'sifir'\n"
    )
    r = run_code_and_tests(SRC, tests)
    assert r.status is RunStatus.TESTS_FAILED
    assert (r.tests_total, r.passed, r.failed) == (2, 1, 1)
    assert r.files["solution.py"].missing_lines == [4]
    assert r.cover_rate == 75.0
    assert r.branch_rate == 0.5


def test_import_error_is_reported():
    r = run_code_and_tests(SRC, "from olmayan_modul import f\ndef test_a():\n    pass\n")
    assert r.status is RunStatus.COLLECTION_ERROR
    assert "olmayan_modul" in r.message
    assert r.tests_total == 0


def test_infinite_loop_times_out():
    src = "def sonsuz():\n    while True:\n        pass\n"
    r = run_code_and_tests(src, "from solution import sonsuz\ndef test_a():\n    sonsuz()\n",
                           timeout=3)
    assert r.status is RunStatus.TIMEOUT


def test_syntax_error_and_missing_tests():
    assert run_code_and_tests("def f(:\n", "x = 1\n").status is RunStatus.SYNTAX_ERROR
    assert run_code_and_tests(SRC, "x = 1\n").status is RunStatus.NO_TESTS
    assert run_tests({"a.py": SRC}, {}).status is RunStatus.NO_TESTS


def test_multiple_source_files():
    r = run_tests(
        {"a.py": "def f():\n    return 1\n", "b.py": "def g():\n    return 2\n"},
        {"test_ab.py": "from a import f\ndef test_f():\n    assert f() == 1\n"},
    )
    assert r.status is RunStatus.OK
    assert r.files["a.py"].line_rate == 1.0
    assert r.files["b.py"].missing_lines == [1, 2]  # hiç import edilmedi
    assert r.cover_rate == 50.0


def test_rejects_path_traversal():
    import pytest
    with pytest.raises(ValueError):
        run_tests({"../kotu.py": SRC}, {"test_x.py": "def test_a():\n    pass\n"})
