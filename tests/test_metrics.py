"""US2 white box testleri: kod metrikleri."""
import pytest

from core.datasets import get_humaneval, load_humaneval
from metrics import METRIC_DESCRIPTIONS, MetricsError, compute_metrics

SAMPLE = '''\
class Hesap:
    def islem(self, x, *args, **kwargs):
        # bir yorum
        if x:
            for a in args:
                while a:
                    a -= 1
        return x


def bos():
    pass
'''


def test_at_least_ten_metrics_with_descriptions():
    summary = compute_metrics(SAMPLE).summary()
    assert len(summary) >= 10
    assert set(summary) <= set(METRIC_DESCRIPTIONS)


def test_raw_line_counts():
    m = compute_metrics(SAMPLE)
    assert m.loc == 12
    assert m.comments == 1
    assert m.blank == 2
    assert m.classes == 1
    assert m.functions == 2


def test_complexity_nesting_and_params():
    m = compute_metrics(SAMPLE)
    islem = next(f for f in m.per_function if f.name == "islem")
    assert islem.classname == "Hesap"
    assert islem.cc == 4           # if + for + while + 1
    assert islem.max_nesting == 3  # if > for > while
    assert islem.params == 3       # self sayılmaz: x, *args, **kwargs
    assert m.cc_max == 4 and m.cc_total == 5
    assert m.max_nesting == 3
    assert [f.name for f in m.per_function] == ["islem", "bos"]


def test_humaneval_0_values():
    m = compute_metrics(get_humaneval(0).source)
    assert (m.loc, m.sloc, m.cc_max) == (19, 9, 5)
    assert 0 <= m.mi <= 100 and m.mi_rank == "A"


def test_syntax_error_is_reported():
    with pytest.raises(MetricsError, match="satır 1"):
        compute_metrics("def f(:\n    pass\n")


def test_all_humaneval_metrics():
    for sample in load_humaneval():
        assert compute_metrics(sample.source).functions >= 1, sample.task_id
