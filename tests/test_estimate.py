"""Optimum test sayısı ve hata tahmini."""
import pytest

from metrics.estimate import estimate_tests, remaining_bugs


def _one(body: str):
    return next(iter(estimate_tests(body).values()))


@pytest.mark.parametrize("source, optimum, upper", [
    ("def f():\n    return 1\n", 1, 1),
    ('def f():\n    """Yalnızca açıklama."""\n', 1, 1),
    # Art arda iki if iki testle kapsanır, bağımsız yol sayısı 3'tür.
    ("def f(a, b):\n    if a:\n        a = 1\n    if b:\n        b = 1\n    return a\n", 2, 3),
    # if/elif zincirinde her dal ayrı test ister.
    ("def f(a):\n    if a > 2:\n        return 1\n    elif a > 1:\n        return 2\n"
     "    return 3\n", 3, 3),
    # Döngü içindeki dallar tek testte farklı turlarda gezilir.
    ("def f(xs):\n    t = 0\n    for x in xs:\n        if x:\n            t += 1\n"
     "        else:\n            t -= 1\n    return t\n", 1, 3),
    # Döngüden erken dönüş ikinci bir test gerektirir.
    ("def f(xs):\n    for x in xs:\n        if x:\n            return x\n    return 0\n", 2, 3),
])
def test_optimum_and_upper_bound(source, optimum, upper):
    est = _one(source)
    assert (est.optimum, est.upper) == (optimum, upper)


def test_methods_use_class_name():
    est = estimate_tests("class A:\n    def f(self, x):\n        return x if x else 0\n")
    assert list(est) == ["A.f"]


def test_remaining_bugs():
    assert remaining_bugs(0.5, 80) == pytest.approx(0.1)
    assert remaining_bugs(0.5, 100) == 0
