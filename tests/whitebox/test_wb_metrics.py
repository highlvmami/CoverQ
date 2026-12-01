"""White box testleri: metrics/code_metrics.py (WB-MET-xx)."""
import ast

import pytest

from metrics.code_metrics import MetricsError, _nesting_depth, _param_count, compute_metrics


def _func(src):
    return ast.parse(src).body[0]


@pytest.mark.parametrize("src, expected", [
    ("def f(): pass", 0),                                   # argüman yok
    ("def f(a, b): pass", 2),                               # args
    ("def f(self, a): pass", 1),                            # self düşülür
    ("def f(cls): pass", 0),                                # cls düşülür
    ("def f(a, /, b, *c, d, **e): pass", 5),                # posonly + vararg + kwonly + kwarg
    ("def f(other, a): pass", 2),                           # ilk arg self/cls değil
])
def test_wb_met_01_parametre_sayisi_dallari(src, expected):
    """Koşul: a.args dolu mu VE ilk ad self/cls mi; vararg/kwarg bool sayımı."""
    assert _param_count(_func(src)) == expected


def test_wb_met_02_ic_ice_derinlik():
    """Dal: _nesting_depth -> düğüm _NESTING_NODES içinde (True) / değil (False)."""
    src = ("def f(x):\n    if x:\n        for i in x:\n            while i:\n"
           "                def g():\n                    pass\n")
    assert _nesting_depth(_func(src)) == 3
    assert _nesting_depth(_func("def f():\n    return 1\n")) == 0


def test_wb_met_03_sozdizimi_hatasi():
    """Dal: compute_metrics -> SyntaxError yakalanır, MetricsError fırlatılır."""
    with pytest.raises(MetricsError, match="satır 1"):
        compute_metrics("def f(:\n")


def test_wb_met_04_bos_kaynak_sifira_bolme_yok():
    """Dallar: raw.loc 0, ccs boş, params boş -> 0.0 kolları."""
    m = compute_metrics("")
    assert (m.functions, m.cc_avg, m.cc_max, m.avg_params, m.comment_ratio) == (0, 0.0, 0, 0.0, 0.0)


def test_wb_met_05_sinif_metotlari_ve_ozet():
    """Yol: sınıf blokları atlanır, metotlar fonksiyon sayılır; summary() per_function içermez."""
    m = compute_metrics("class A:\n    def a(self, x):\n        if x:\n            return 1\n"
                        "        return 2\n")
    assert m.classes == 1 and m.functions == 1
    fm = m.per_function[0]
    assert (fm.classname, fm.cc, fm.params, fm.max_nesting) == ("A", 2, 1, 1)
    assert "per_function" not in m.summary()
