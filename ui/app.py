"""CoverQ Streamlit arayüzü.

Çalıştırma:  streamlit run ui/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from core.datasets import CodeSample, load_humaneval  # noqa: E402
from graph.ast_graph import build_ast_graph  # noqa: E402
from graph.cfg_builder import build_cfgs, cyclomatic_complexity  # noqa: E402
from graph.visualize import draw_ast, draw_cfg  # noqa: E402
from metrics import METRIC_DESCRIPTIONS, MetricsError, compute_metrics  # noqa: E402

st.set_page_config(page_title="CoverQ", page_icon="🧪", layout="wide")


@st.cache_data(show_spinner=False)
def _humaneval() -> list[CodeSample]:
    return load_humaneval()


def _select_source() -> CodeSample | None:
    """Kenar çubuğunda kod kaynağını seçtirir."""
    st.sidebar.header("Kaynak kod")
    mode = st.sidebar.radio("Kaynak", ["HumanEval", "Dosya yükle", "Kodu yapıştır"],
                            label_visibility="collapsed")
    if mode == "HumanEval":
        samples = _humaneval()
        ids = [s.task_id for s in samples]
        task_id = st.sidebar.selectbox("Problem", ids, index=0)
        return samples[ids.index(task_id)]
    if mode == "Dosya yükle":
        uploaded = st.sidebar.file_uploader("Python dosyası", type=["py"])
        if uploaded is None:
            return None
        return CodeSample(task_id=uploaded.name,
                          source=uploaded.getvalue().decode("utf-8", errors="replace"))
    code = st.sidebar.text_area("Python kodu", height=260,
                                placeholder="def topla(a, b):\n    return a + b")
    return CodeSample(task_id="yapıştırılan kod", source=code) if code.strip() else None


def _graph_tab(sample: CodeSample) -> None:
    cfgs = build_cfgs(sample.source)
    if not cfgs:
        st.info("Kodda fonksiyon bulunamadı. Kontrol akış grafiği fonksiyon başına çizilir.")
    else:
        names = list(cfgs)
        default = names.index(sample.entry_point) if sample.entry_point in names else 0
        left, right = st.columns([1, 2])
        with left:
            name = st.selectbox("Fonksiyon", names, index=default)
            cfg = cfgs[name]
            c1, c2, c3 = st.columns(3)
            c1.metric("Düğüm", cfg.number_of_nodes())
            c2.metric("Kenar", cfg.number_of_edges())
            c3.metric("CC (E−N+2)", cyclomatic_complexity(cfg))
            st.code(sample.source, language="python", line_numbers=True)
        with right:
            fig = draw_cfg(cfg, title=f"{sample.task_id} · {name}")
            st.pyplot(fig, width="stretch")
            plt.close(fig)
            st.caption("Turuncu: döngü · Sarı: koşul · Yeşil: return · "
                       "Kesikli kenar: döngü başına geri dönüş")

    with st.expander("Soyut sözdizimi ağacı (AST)"):
        fig = draw_ast(build_ast_graph(sample.source), title=f"AST · {sample.task_id}")
        st.pyplot(fig, width="stretch")
        plt.close(fig)


def _metrics_tab(sample: CodeSample) -> None:
    m = compute_metrics(sample.source)

    cols = st.columns(6)
    cols[0].metric("LOC", m.loc)
    cols[1].metric("SLOC", m.sloc)
    cols[2].metric("LLOC", m.lloc)
    cols[3].metric("Ort. CC", m.cc_avg)
    cols[4].metric("Maks. CC", m.cc_max)
    cols[5].metric("Maintainability", f"{m.mi} ({m.mi_rank})")

    st.subheader("Tüm metrikler")
    summary = m.summary()
    table = pd.DataFrame(
        [(key, summary[key], METRIC_DESCRIPTIONS.get(key, "")) for key in summary],
        columns=["Metrik", "Değer", "Açıklama"],
    )
    table["Değer"] = table["Değer"].astype(str)
    st.dataframe(table, hide_index=True, width="stretch", height=35 * (len(table) + 1) + 3)
    st.caption(f"{len(summary)} metrik hesaplandı.")

    if m.per_function:
        st.subheader("Fonksiyon bazında")
        funcs = pd.DataFrame([vars(f) for f in m.per_function]).rename(columns={
            "name": "Fonksiyon", "lineno": "Başlangıç", "endline": "Bitiş",
            "classname": "Sınıf", "cc": "CC", "cc_rank": "CC sınıfı",
            "params": "Parametre", "max_nesting": "Derinlik", "lloc": "LLOC",
            "h_volume": "Halstead hacim", "h_bugs": "Tahmini hata",
        })
        st.dataframe(funcs, hide_index=True, width="stretch")
        csv = pd.DataFrame([summary]).to_csv(index=False).encode("utf-8")
        st.download_button("Metrikleri CSV olarak indir", csv,
                           file_name="coverq_metrikler.csv", mime="text/csv")


def main() -> None:
    st.title("CoverQ")
    st.caption("Python kodu için kontrol akış grafiği, kod metrikleri ve RL tabanlı test seçimi")

    sample = _select_source()
    if sample is None:
        st.info("Başlamak için kenar çubuğundan bir HumanEval problemi seçin, "
                "bir .py dosyası yükleyin ya da kod yapıştırın.")
        return

    try:
        compile(sample.source, sample.task_id, "exec")
    except SyntaxError as exc:
        st.error(f"Kod ayrıştırılamadı (satır {exc.lineno}): {exc.msg}")
        return

    graph_tab, metrics_tab = st.tabs(["Graph (US1)", "Metrikler (US2)"])
    with graph_tab:
        _graph_tab(sample)
    with metrics_tab:
        try:
            _metrics_tab(sample)
        except MetricsError as exc:
            st.error(str(exc))


main()
