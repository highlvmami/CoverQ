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

import html  # noqa: E402

from core.datasets import CodeSample, humaneval_pytest, load_humaneval  # noqa: E402
from core.runner import STATUS_TEXT, RunResult, RunStatus, run_tests  # noqa: E402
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


def _module_name(sample: CodeSample) -> str:
    return sample.task_id if sample.task_id.endswith(".py") else "solution.py"


def _highlighted_code(source: str, covered: set[int], missing: set[int]) -> str:
    """Kapsanan satırları yeşil, kapsanmayanları kırmızı gösteren HTML."""
    rows = []
    for no, line in enumerate(source.splitlines(), start=1):
        if no in missing:
            bg, mark = "rgba(220, 53, 69, 0.18)", "✗"
        elif no in covered:
            bg, mark = "rgba(40, 167, 69, 0.15)", "✓"
        else:
            bg, mark = "transparent", " "
        rows.append(
            f'<div style="background:{bg};white-space:pre;padding:0 8px">'
            f'<span style="color:#888;display:inline-block;width:3.2em">{no} {mark}</span>'
            f"{html.escape(line) or ' '}</div>"
        )
    return ('<div style="font-family:monospace;font-size:13px;line-height:1.55;'
            'border:1px solid rgba(128,128,128,0.3);border-radius:6px;padding:6px 0;'
            f'overflow-x:auto">{"".join(rows)}</div>')


def _collect_tests(sample: CodeSample, module: str) -> dict[str, str]:
    """Test kaynağını seçtirir: HumanEval testi, dosya yükleme ya da yapıştırma."""
    options = ["Dosya yükle", "Kodu yapıştır"]
    if sample.test_code:
        options.insert(0, "HumanEval testi")
    choice = st.radio("Test kaynağı", options, horizontal=True)
    if choice == "HumanEval testi":
        code = humaneval_pytest(sample, module.removesuffix(".py"))
        with st.expander("Oluşturulan pytest dosyası"):
            st.code(code, language="python")
        return {f"test_{module}": code}
    if choice == "Dosya yükle":
        uploaded = st.file_uploader("pytest test dosyaları (test_*.py)", type=["py"],
                                    accept_multiple_files=True)
        tests = {}
        for f in uploaded or []:
            name = f.name if f.name.startswith("test_") else f"test_{f.name}"
            tests[name] = f.getvalue().decode("utf-8", errors="replace")
        return tests
    st.caption(f"Kaynak kod `{module.removesuffix('.py')}` modülü olarak içe aktarılabilir.")
    code = st.text_area("Test kodu", height=220,
                        placeholder=f"from {module.removesuffix('.py')} import *\n\n"
                                    "def test_ornek():\n    assert ...")
    return {f"test_{module}": code} if code.strip() else {}


def _coverage_tab(sample: CodeSample) -> None:
    module = _module_name(sample)
    tests = _collect_tests(sample, module)
    if not st.button("Testleri çalıştır", type="primary", disabled=not tests):
        result: RunResult | None = st.session_state.get("run_result")
        if result is None or st.session_state.get("run_key") != (sample.task_id, sample.source):
            st.info("Test kaynağını seçip **Testleri çalıştır** düğmesine basın.")
            return
    else:
        with st.spinner("pytest + coverage çalışıyor..."):
            result = run_tests({module: sample.source}, tests)
        st.session_state["run_result"] = result
        st.session_state["run_key"] = (sample.task_id, sample.source)

    text = STATUS_TEXT[result.status]
    if result.status is RunStatus.OK:
        st.success(text)
    elif result.ran:
        st.warning(f"{text}: {result.message}")
    else:
        st.error(f"{text}: {result.message}")
        if result.output:
            with st.expander("pytest çıktısı"):
                st.code(result.output)
        return

    cols = st.columns(5)
    cols[0].metric("Cover rate", f"%{result.cover_rate:.1f}")
    cols[1].metric("Dal kapsamı", f"%{100 * result.branch_rate:.1f}")
    cols[2].metric("Test sayısı", result.tests_total)
    cols[3].metric("Geçen / Kalan", f"{result.passed} / {result.failed + result.errors}")
    cols[4].metric("Süre", f"{result.duration:.2f} sn")

    fc = result.files.get(module)
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Satır kapsamı")
        if fc:
            st.caption(f"{len(fc.covered_lines)} / {fc.statements} satır çalıştı · "
                       f"kapsanmayan satırlar: {', '.join(map(str, fc.missing_lines)) or 'yok'}")
            st.html(_highlighted_code(sample.source, set(fc.covered_lines),
                                      set(fc.missing_lines)))
    with right:
        st.subheader("Testler")
        if result.test_cases:
            st.dataframe(pd.DataFrame([{
                "Test": c.name.split("::")[-1], "Sonuç": c.outcome,
                "Süre (sn)": round(c.duration, 4), "Mesaj": c.message,
            } for c in result.test_cases]), hide_index=True, width="stretch")
        with st.expander("pytest çıktısı"):
            st.code(result.output or "(boş)")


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

    graph_tab, metrics_tab, coverage_tab = st.tabs(
        ["Graph (US1)", "Metrikler (US2)", "Cover rate"])
    with graph_tab:
        _graph_tab(sample)
    with metrics_tab:
        try:
            _metrics_tab(sample)
        except MetricsError as exc:
            st.error(str(exc))
    with coverage_tab:
        _coverage_tab(sample)


main()
