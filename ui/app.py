"""CoverQ Streamlit arayüzü.

Çalıştırma:  streamlit run ui/app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import html  # noqa: E402

from core.datasets import (CodeSample, decode_source, humaneval_pytest,  # noqa: E402
                           load_examples, load_humaneval, module_name)
from core.runner import STATUS_TEXT, RunResult, RunStatus, run_tests  # noqa: E402
from graph.ast_graph import build_ast_graph  # noqa: E402
from graph.cfg_builder import build_cfgs, cyclomatic_complexity  # noqa: E402
from graph.visualize import draw_ast, draw_cfg  # noqa: E402
from metrics import METRIC_DESCRIPTIONS, MetricsError, compute_metrics  # noqa: E402
from evaluation import MutantStatus, compile_check, run_mutation, timing_summary  # noqa: E402
from evaluation.mutation import OPERATOR_NAMES  # noqa: E402
from evaluation.mutation import STATUS_TEXT as MUTANT_TEXT  # noqa: E402
from rl.executor import ExecutionError  # noqa: E402
from rl.candidates import testable_targets  # noqa: E402
from rl.pipeline import RLRun, generate_tests  # noqa: E402
from batch.datasets import (list_datasets, load_dataset, load_folder_dataset,  # noqa: E402
                            load_table_dataset, load_xlsx_dataset)
from batch.evaluate import evaluate_dataset  # noqa: E402
from batch.interpret import interpret  # noqa: E402
from batch.overview import SCORE_TEXT, SCORE_WEIGHTS, FullAnalysis, analyze_sample  # noqa: E402
from batch.report import COLUMN_TEXT, render_html, save_report, summarize, to_frame  # noqa: E402
from core import history, log_view, maintenance, settings  # noqa: E402
from core.export import export_bundle, export_test_file, merge_test_files  # noqa: E402
from batch.sample_report import render_analysis_html, render_analysis_pdf, render_batch_pdf  # noqa: E402
from evaluation.suggest import suggest_tests, suggestion_tests  # noqa: E402
from core.config import Config  # noqa: E402
from core.i18n import tr as T  # noqa: E402
from core.syntax_help import explain  # noqa: E402
from ui.theme import (ACCENT, GREY, WARN, apply_theme, bar_html, header, kpi,  # noqa: E402
                      palette, steps, sync_streamlit_theme)
from ui.settings_panel import settings_button  # noqa: E402

PIE_COLORS = [ACCENT, WARN, GREY, "#0E7C86"]

st.set_page_config(page_title="CoverQ", page_icon="🔍", layout="wide")
PREFS = settings.load()
Config().apply_settings(PREFS)
if sync_streamlit_theme(PREFS["appearance"]["dark"], PREFS["appearance"]["font_size"]):
    st.rerun()  # yeni tema tarayıcıya bir sonraki çalıştırmada gider
apply_theme(PREFS["appearance"]["dark"])


def _clamp(value: int, lo: int, hi: int, step: int = 1) -> int:
    """Ayarlardaki değeri bir kaydırıcının aralığına ve adımına oturtur."""
    value = min(hi, max(lo, int(value)))
    return lo + round((value - lo) / step) * step


@st.cache_data(show_spinner=False)
def _humaneval() -> list[CodeSample]:
    return load_humaneval()


def _example_summary(source: str) -> str:
    """Örnek dosyanın docstring'indeki ilk satır (ne olduğu ve kusursuz mu)."""
    import ast
    try:
        doc = ast.get_docstring(ast.parse(source)) or ""
    except SyntaxError:
        doc = source.split('"""')[1] if source.count('"""') >= 2 else ""
    return doc.strip().splitlines()[0] if doc.strip() else ""


def _select_source() -> CodeSample | None:
    """Kenar çubuğunda kod kaynağını seçtirir."""
    st.sidebar.markdown("### " + T("Kaynak kod"))
    mode = st.sidebar.radio(T("Kaynak"), ["HumanEval", "examples", "upload", "paste"],
                            format_func=lambda m: {"upload": T("Dosya yükle"),
                                                   "paste": T("Kodu yapıştır"),
                                                   "examples": T("Hazır örnekler")}.get(m, m),
                            label_visibility="collapsed")
    if mode == "examples":
        samples = load_examples()
        if not samples:
            st.sidebar.info(T("Hazır örnek bulunamadı."))
            return None
        names = [s.task_id for s in samples]
        name = st.sidebar.selectbox(
            T("Örnek"), names, index=0,
            format_func=lambda n: T("{name} · {lines} satır", name=n.removesuffix(".py"),
                                    lines=samples[names.index(n)].source.count("\n")))
        sample = samples[names.index(name)]
        st.sidebar.caption(_example_summary(sample.source))
        return sample
    if mode == "HumanEval":
        samples = _humaneval()
        ids = [s.task_id for s in samples]
        task_id = st.sidebar.selectbox(T("Problem"), ids, index=0)
        return samples[ids.index(task_id)]
    if mode == "upload":
        uploaded = st.sidebar.file_uploader(T("Python dosyası"), type=["py"])
        if uploaded is None:
            return None
        return CodeSample(task_id=uploaded.name,
                          source=decode_source(uploaded.getvalue()))
    code = st.sidebar.text_area(T("Python kodu"), height=260,
                                placeholder="def topla(a, b):\n    return a + b")
    code = code.removeprefix("\ufeff")
    return CodeSample(task_id=T("yapıştırılan kod"), source=code) if code.strip() else None


AST_MAX_NODES = 400  # bundan büyük modüllerde AST fonksiyon başına çizilir


def _function_source(source: str, cfg) -> str | None:
    """CFG'si verilen fonksiyonun girintisi kaldırılmış kaynağı."""
    import ast
    import textwrap
    line = cfg.nodes[cfg.graph["entry"]]["lines"][0]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno == line:
            segment = ast.get_source_segment(source, node)
            return textwrap.dedent(segment) if segment else None
    return None


def _graph_tab(sample: CodeSample) -> None:
    cfgs = build_cfgs(sample.source)
    if not cfgs:
        st.info(T("Kodda fonksiyon bulunamadı. Kontrol akış grafiği fonksiyon başına çizilir."))
    else:
        names = list(cfgs)
        default = names.index(sample.entry_point) if sample.entry_point in names else 0
        left, right = st.columns([1, 2])
        with left:
            name = st.selectbox(T("Fonksiyon"), names, index=default)
            cfg = cfgs[name]
            c1, c2, c3 = st.columns(3)
            kpi(c1, T("Düğüm"), cfg.number_of_nodes())
            kpi(c2, T("Kenar"), cfg.number_of_edges())
            kpi(c3, "CC (E−N+2)", cyclomatic_complexity(cfg))
            st.code(sample.source, language="python", line_numbers=True)
        with right:
            fig = draw_cfg(cfg, title=f"{sample.task_id} · {name}")
            st.pyplot(fig, width="stretch")
            plt.close(fig)
            st.caption(T("Turuncu: döngü · Sarı: koşul · Yeşil: return · "
                         "Kesikli kenar: döngü başına geri dönüş"))

    with st.expander(T("Soyut sözdizimi ağacı (AST)")):
        graph, title = build_ast_graph(sample.source), f"AST · {sample.task_id}"
        if graph.number_of_nodes() > AST_MAX_NODES and cfgs:
            # Uzun dosyada tüm modülün ağacı okunamaz ve çizimi yavaştır;
            # yalnızca seçilen fonksiyonun ağacı çizilir.
            segment = _function_source(sample.source, cfgs[name])
            if segment:
                graph, title = build_ast_graph(segment), f"AST · {name}"
                st.caption(T("Dosya uzun olduğu için yalnızca seçilen fonksiyonun ağacı "
                             "gösteriliyor."))
        fig = draw_ast(graph, title=title)
        st.pyplot(fig, width="stretch")
        plt.close(fig)


def _metrics_tab(sample: CodeSample) -> None:
    m = compute_metrics(sample.source)

    cols = st.columns(6)
    kpi(cols[0], "LOC", m.loc)
    kpi(cols[1], "SLOC", m.sloc)
    kpi(cols[2], "LLOC", m.lloc)
    kpi(cols[3], T("Ort. CC"), m.cc_avg, pct=min(100, 10 * m.cc_avg),
        color=WARN if m.cc_avg > 10 else ACCENT)
    kpi(cols[4], T("Maks. CC"), m.cc_max, pct=min(100, 10 * m.cc_max),
        color=WARN if m.cc_max > 10 else ACCENT)
    kpi(cols[5], "Maintainability", f"{m.mi} ({m.mi_rank})", pct=m.mi,
        color=ACCENT if m.mi >= 20 else WARN)

    st.subheader(T("Tüm metrikler"))
    summary = m.summary()
    value_col = T("Değer")
    table = pd.DataFrame(
        [(key, summary[key], T(METRIC_DESCRIPTIONS.get(key, ""))) for key in summary],
        columns=[T("Metrik"), value_col, T("Açıklama")],
    )
    table[value_col] = table[value_col].astype(str)
    st.dataframe(table, hide_index=True, width="stretch", height=35 * (len(table) + 1) + 3)
    st.caption(T("{n} metrik hesaplandı.", n=len(summary)))

    if m.per_function:
        st.subheader(T("Fonksiyon bazında"))
        funcs = pd.DataFrame([vars(f) for f in m.per_function]).rename(columns={
            "name": T("Fonksiyon"), "lineno": T("Başlangıç"), "endline": T("Bitiş"),
            "classname": T("Sınıf"), "cc": "CC", "cc_rank": T("CC sınıfı"),
            "params": T("Parametre"), "max_nesting": T("Derinlik"), "lloc": "LLOC",
            "h_volume": T("Halstead hacim"), "h_bugs": T("Tahmini hata"),
        })
        st.dataframe(funcs, hide_index=True, width="stretch")
        csv = pd.DataFrame([summary]).to_csv(index=False).encode("utf-8")
        st.download_button(T("Metrikleri CSV olarak indir"), csv,
                           file_name="coverq_metrikler.csv", mime="text/csv")


def _module_name(sample: CodeSample) -> str:
    return f"{module_name(sample.task_id)}.py" if sample.task_id.endswith(".py") else "solution.py"


def _highlighted_code(source: str, covered: set[int], missing: set[int], start: int = 1) -> str:
    """Kapsanan satırları yeşil, kapsanmayanları kırmızı gösteren HTML."""
    rows = []
    for no, line in enumerate(source.splitlines(), start=start):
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


def _rl_tests_for(sample: CodeSample) -> str | None:
    """Bu kaynak için RL sekmesinde üretilmiş test dosyası (varsa)."""
    run = st.session_state.get("rl_run")
    key = st.session_state.get("rl_key")
    if run is not None and key and key[:2] == (sample.task_id, sample.source):
        return run.test_code
    return None


def _collect_tests(sample: CodeSample, module: str, key: str = "cov") -> dict[str, str]:
    """Test kaynağını seçtirir: RL testleri, HumanEval testi, dosya yükleme ya da yapıştırma."""
    labels = {"rl": T("RL'in ürettiği testler"), "humaneval": T("HumanEval testi"),
              "upload": T("Dosya yükle"), "paste": T("Kodu yapıştır")}
    options = ["upload", "paste"]
    if sample.test_code:
        options.insert(0, "humaneval")
    rl_code = _rl_tests_for(sample)
    if rl_code:
        options.insert(0, "rl")
    # Seçenekler değişince (ör. RL testleri oluşunca) varsayılan ilk seçeneğe dönsün
    choice = st.radio(T("Test kaynağı"), options, horizontal=True, format_func=labels.get,
                      key=f"{key}_src_{len(options)}")
    if choice == "rl":
        with st.expander(T("RL'in ürettiği pytest dosyası")):
            st.code(rl_code, language="python")
        return {f"test_{module}": rl_code}
    if choice == "humaneval":
        code = humaneval_pytest(sample, module.removesuffix(".py"))
        with st.expander(T("Oluşturulan pytest dosyası")):
            st.code(code, language="python")
        return {f"test_{module}": code}
    if choice == "upload":
        uploaded = st.file_uploader(T("pytest test dosyaları (test_*.py)"), type=["py"],
                                    accept_multiple_files=True, key=f"{key}_upload")
        tests = {}
        for f in uploaded or []:
            name = f.name if f.name.startswith("test_") else f"test_{f.name}"
            tests[name] = decode_source(f.getvalue())
        return tests
    st.caption(T("Kaynak kod `{module}` modülü olarak içe aktarılabilir.",
                 module=module.removesuffix('.py')))
    code = st.text_area(T("Test kodu"), height=220, key=f"{key}_code",
                        placeholder=f"from {module.removesuffix('.py')} import *\n\n"
                                    "def test_ornek():\n    assert ...")
    return {f"test_{module}": code} if code.strip() else {}


def _coverage_tab(sample: CodeSample) -> None:
    module = _module_name(sample)
    tests = _collect_tests(sample, module)
    if not st.button(T("Testleri çalıştır"), type="primary", disabled=not tests):
        result: RunResult | None = st.session_state.get("run_result")
        if result is None or st.session_state.get("run_key") != (sample.task_id, sample.source):
            st.info(T("Test kaynağını seçip **Testleri çalıştır** düğmesine basın."))
            return
    else:
        with st.spinner(T("pytest + coverage çalışıyor...")):
            result = run_tests({module: sample.source}, tests)
        st.session_state["run_result"] = result
        st.session_state["run_key"] = (sample.task_id, sample.source)

    text = T(STATUS_TEXT[result.status])
    if result.status is RunStatus.OK:
        st.success(text)
    elif result.ran:
        st.warning(f"{text}: {result.message}")
    else:
        st.error(f"{text}: {result.message}")
        if result.output:
            with st.expander(T("pytest çıktısı")):
                st.code(result.output)
        return

    cols = st.columns(5)
    kpi(cols[0], "Cover rate", f"%{result.cover_rate:.1f}", pct=result.cover_rate)
    kpi(cols[1], T("Dal kapsamı"), f"%{100 * result.branch_rate:.1f}",
        pct=100 * result.branch_rate)
    kpi(cols[2], T("Test sayısı"), result.tests_total)
    total = result.passed + result.failed + result.errors
    kpi(cols[3], T("Geçen / Kalan"), f"{result.passed} / {result.failed + result.errors}",
        pct=100 * result.passed / total if total else 0)
    kpi(cols[4], T("Süre"), T("{s} sn", s=f"{result.duration:.2f}"))

    fc = result.files.get(module)
    left, right = st.columns([3, 2])
    with left:
        st.subheader(T("Satır kapsamı"))
        if fc:
            st.caption(T("{done} / {total} satır çalıştı · kapsanmayan satırlar: {missing}",
                         done=len(fc.covered_lines), total=fc.statements,
                         missing=", ".join(map(str, fc.missing_lines)) or T("yok")))
            st.html(_highlighted_code(sample.source, set(fc.covered_lines),
                                      set(fc.missing_lines)))
    with right:
        st.subheader(T("Testler"))
        if result.test_cases:
            st.dataframe(pd.DataFrame([{
                "Test": c.name.split("::")[-1], T("Sonuç"): c.outcome,
                T("Süre (sn)"): round(c.duration, 4), T("Mesaj"): c.message,
            } for c in result.test_cases]), hide_index=True, width="stretch")
        with st.expander(T("pytest çıktısı")):
            st.code(result.output or T("(boş)"))


def _top_level_functions(source: str) -> list[str]:
    """Modül fonksiyonları ve sınıf metotları (``Sınıf.metot``)."""
    import ast
    funcs = [n.name for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)]
    return funcs + [t for t in testable_targets(source) if "." in t]


def _kind_pie(counts: dict[str, int]):
    labels = [k for k, v in counts.items() if v]
    values = [counts[k] for k in labels]
    fig, ax = plt.subplots(figsize=(3.6, 3.6))
    ax.pie(values, labels=[f"{k} ({v})" for k, v in zip(labels, values)],
           colors=PIE_COLORS[: len(values)], startangle=90, counterclock=False,
           wedgeprops=dict(width=0.42, edgecolor=palette()["card"]),
           textprops=dict(fontsize=9, color=palette()["ink"]))
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig


def _rl_tab(sample: CodeSample) -> None:
    funcs = _top_level_functions(sample.source)
    if not funcs:
        st.info(T("RL test üretimi için parametre alan bir fonksiyon ya da sınıf metodu gerekiyor."))
        return
    plain = [f for f in funcs if "." not in f]
    default = funcs.index(sample.entry_point) if sample.entry_point in funcs \
        else (len(plain) - 1 if plain else 0)
    c1, c2 = st.columns([2, 1])
    func = c1.selectbox(T("Hedef fonksiyon / metot"), funcs, index=default, key="rl_func")
    episodes = c2.slider("Episode", 20, 500,
                         _clamp(PREFS["analysis"]["episodes"], 20, 500, 10), step=10)
    aware = st.toggle(T("Ödüle mutant öldürmeyi de ekle (mutation score'u artırır)"),
                      value=PREFS["analysis"]["mutation"], key="rl_aware")
    module = _module_name(sample)
    key = (sample.task_id, sample.source, func, episodes, aware)

    if st.button(T("RL ile test üret"), type="primary"):
        bar = st.progress(0.0, text=T("Aday girdiler çalıştırılıyor..."))

        def on_episode(stats) -> None:
            if stats.episode % 10 == 0 or stats.episode == episodes:
                bar.progress(stats.episode / episodes,
                             text=T("Eğitim: episode {i}/{n} · {tests} test · ε={eps}",
                                    i=stats.episode, n=episodes, tests=stats.tests,
                                    eps=f"{stats.epsilon:.2f}"))
        try:
            run = generate_tests(sample.source, func, episodes=episodes,
                                 module=module.removesuffix(".py"), callback=on_episode,
                                 mutation_aware=aware)
        except (ExecutionError, ValueError) as exc:
            bar.empty()
            st.error(T("RL çalıştırılamadı: {err}", err=exc))
            return
        bar.empty()
        st.session_state["rl_run"], st.session_state["rl_key"] = run, key

    run: RLRun | None = st.session_state.get("rl_run")
    if run is None or st.session_state.get("rl_key") != key:
        st.info(T("Q-learning ajanı aday girdi havuzundan en az testle en yüksek kapsamı "
                  "sağlayan girdileri seçmeyi öğrenir. Başlatmak için **RL ile test üret**."))
        return

    b = run.baseline
    cols = st.columns(5)
    kpi(cols[0], T("Seçilen test"), run.tests)
    kpi(cols[1], T("Satır kapsamı"), f"%{100 * run.coverage:.0f}", pct=100 * run.coverage,
        help=T("Aday havuzuyla ulaşılabilen en yüksek: %{v}", v=f"{100 * run.max_coverage:.0f}"))
    kpi(cols[2], T("Rastgele, aynı test sayısı"), f"%{100 * b['coverage_at_k']:.0f}",
        pct=100 * b["coverage_at_k"], color=WARN)
    kpi(cols[3], T("Rastgele, en yüksek kapsam için"),
        T("{n} test", n=f"{b['tests_to_max']:.1f}"))
    if run.verification:
        kpi(cols[4], T("Doğrulanan cover rate"), f"%{run.verification.cover_rate:.0f}",
            pct=run.verification.cover_rate,
            help=T("Üretilen pytest dosyası coverage.py ile çalıştırıldı."))

    left, right = st.columns([2, 1])
    with left:
        st.subheader(T("Eğitim"))
        hist = pd.DataFrame([vars(h) for h in run.history]).set_index("episode")
        st.caption(T("Episode başına seçilen test sayısı (azalması öğrenmeyi gösterir)"))
        st.line_chart(hist[["tests"]].rename(columns={"tests": T("Test sayısı")}), height=180)
        st.caption(T("Episode başına toplam ödül"))
        st.line_chart(hist[["reward"]].rename(columns={"reward": T("Ödül")}), height=180,
                      color="#E8590C")
        extra = (T(" · ödüle mutant öldürme dahil: {k} / {n} mutant öldürüldü",
                   k=run.mutants_killed, n=run.mutants_total) if run.mutation_aware else "")
        st.caption(T("{c} aday girdi · Q-tablosu {s} durum × {a} aksiyon · {d} sn",
                     c=len(run.results), s=run.q_table[0], a=run.q_table[1],
                     d=f"{run.duration:.1f}") + extra)
    with right:
        st.subheader(T("Seçilen girdi türleri"))
        fig = _kind_pie(run.kind_counts)
        st.pyplot(fig, width="stretch")
        plt.close(fig)

    st.subheader(T("Ajanın seçtiği testler"))
    st.dataframe(pd.DataFrame([{
        T("Çağrı"): r.candidate.call(run.func_name),
        T("Sonuç"): T("{e} fırlatır", e=r.raised) if r.raised else r.repr,
        T("Tür"): r.candidate.kind,
        T("Kapsanan satır"): len(r.lines & run.target_lines),
    } for r in run.selected]), hide_index=True, width="stretch")
    with st.expander(T("Üretilen pytest dosyası"), expanded=True):
        st.code(run.test_code, language="python")
    mod = module.removesuffix(".py")
    d1, d2 = st.columns(2)
    d1.download_button(T("pytest dosyasını indir"),
                       export_test_file(run.test_code, sample.task_id, mod),
                       file_name=f"test_{mod}.py", mime="text/x-python", width="stretch")
    d2.download_button(T("Kod + testler (.zip)"),
                       export_bundle(sample.source, run.test_code, sample.task_id, mod),
                       file_name=f"coverq_{mod}.zip", mime="application/zip", width="stretch",
                       help=T("Kaynak kod, test dosyası ve çalıştırma talimatı tek pakette"))


def _donut(values: list[float], colors: list[str], center: str, sub: str):
    fig, ax = plt.subplots(figsize=(3.2, 3.2))
    data = [v for v in values if v > 0] or [1]
    p = palette()
    cols = [c for v, c in zip(values, colors) if v > 0] or [p["empty"]]
    ax.pie(data, colors=cols, startangle=90, counterclock=False,
           wedgeprops=dict(width=0.32, edgecolor=p["card"], linewidth=2))
    ax.text(0, 0.08, center, ha="center", va="center", fontsize=22, fontweight="bold",
            color=p["ink"])
    ax.text(0, -0.22, sub, ha="center", va="center", fontsize=9, color=p["muted"])
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig


def _mutation_tab(sample: CodeSample) -> None:
    module = _module_name(sample)
    tests = _collect_tests(sample, module, key="mut")
    test_code = "\n\n".join(tests.values())
    key = (sample.task_id, sample.source, test_code)
    if st.button(T("Mutation testini çalıştır"), type="primary", disabled=not tests):
        with st.spinner(T("Mutantlar üretiliyor ve testler çalıştırılıyor...")):
            report = run_mutation(sample.source, test_code, module=module.removesuffix(".py"))
            run = run_tests({module: sample.source}, tests)
            comp = compile_check({module: sample.source, **tests})
        st.session_state["mut"] = (key, report, run, comp)
    saved = st.session_state.get("mut")
    if not saved or saved[0] != key:
        st.info(T("Koda küçük hatalar (mutant) eklenir ve testlerin bunları yakalayıp "
                  "yakalamadığı ölçülür. Test kaynağını seçip **Mutation testini çalıştır**."))
        return
    _, report, run, comp = saved
    if report.error:
        st.error(report.error)
        return

    timing = timing_summary(run)
    cols = st.columns(5)
    kpi(cols[0], "Mutation score", f"%{100 * report.score:.0f}", pct=100 * report.score)
    kpi(cols[1], T("Öldürülen"), f"{report.killed + report.timeout} / {report.total}",
        pct=100 * (report.killed + report.timeout) / max(1, report.total))
    kpi(cols[2], T("Hayatta kalan"), report.survived,
        pct=100 * report.survived / max(1, report.total), color=WARN)
    kpi(cols[3], "Compilation rate", f"%{100 * comp.rate:.0f}", pct=100 * comp.rate,
        help=T("Kaynak ve test dosyalarından bytecode'a derlenebilenlerin oranı"))
    kpi(cols[4], T("Test süresi"), f"{timing.tests_total * 1000:.1f} ms",
        help=T("Süreç başlatma dahil toplam: {t} sn · en yavaş test: {s}",
               t=f"{timing.total:.2f}", s=timing.slowest or "-"))

    left, right = st.columns([1, 2])
    with left:
        fig = _donut([report.killed, report.survived, report.timeout],
                     [ACCENT, WARN, GREY], f"%{100 * report.score:.0f}",
                     T("{n} mutant", n=report.total))
        st.pyplot(fig, width="stretch")
        plt.close(fig)
        st.caption(T("Mavi: öldürüldü ({k}) · Turuncu: hayatta kaldı ({s}) · "
                     "Gri: zaman aşımı ({t}) · {d} sn", k=report.killed, s=report.survived,
                     t=report.timeout, d=f"{report.duration:.2f}"))
    with right:
        st.subheader(T("Operatörlere göre"))
        for op, (killed, total) in sorted(report.by_operator().items()):
            st.progress(killed / total,
                        text=T("{name} ({op}): {k} / {n} öldürüldü",
                               name=T(OPERATOR_NAMES.get(op, op)), op=op, k=killed, n=total))
        if comp.errors:
            st.warning(T("Derlenemeyen dosyalar: ") + ", ".join(
                T("{f} (satır {l}: {m})", f=e.file, l=e.line, m=e.message) for e in comp.errors))

    st.subheader(T("Mutantlar"))
    only_survived = st.toggle(T("Yalnızca hayatta kalanları göster"),
                              value=report.survived > 0)
    rows = [{
        "#": r.mutant.id,
        T("Satır"): r.mutant.lineno,
        T("Operatör"): r.mutant.operator,
        T("Değişiklik"): r.mutant.description,
        T("Durum"): T(MUTANT_TEXT[r.status]),
        T("Yakalayan test"): r.killed_by,
    } for r in report.results if not only_survived or r.status is MutantStatus.SURVIVED]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.success(T("Tüm mutantlar öldürüldü."))
    if report.survived:
        st.caption(T("Hayatta kalan mutantlar, testlerin fark etmediği değişikliklerdir. "
                     "Bu satırlar için yeni test girdileri eklemek mutation score'u artırır."))
        _suggestions(sample, report, test_code, "mut")


def _suggestions(sample: CodeSample, report, test_code: str, key: str) -> None:
    """Hayatta kalan mutantlar için "şu teste şunu ekle" önerileri."""
    st.subheader(T("Test önerileri"))
    skey = f"sugg_{key}"
    ident = (sample.task_id, sample.source, test_code, report.total, report.survived)
    saved = st.session_state.get(skey)
    if not saved or saved[0] != ident:
        if st.button(T("Hayatta kalan mutantlar için test öner"), key=f"{skey}_btn",
                     help=T("Aday girdiler hem orijinal kodda hem mutantta çalıştırılır; sonucu "
                            "değiştiren girdi, mutantı öldüren testtir.")):
            with st.spinner(T("Aday girdiler mutantlarda deneniyor...")):
                st.session_state[skey] = (ident, suggest_tests(sample.source, report), None)
            st.rerun()
        return
    _, sugg, rerun = saved
    found = [s for s in sugg if s.found]
    st.caption(T("{f} / {n} hayatta kalan mutant için öldüren test bulundu ({t} test).",
                 f=len(found), n=len(sugg), t=len({s.test_name for s in found})))
    st.dataframe(pd.DataFrame([{
        "#": s.mutant.id, T("Satır"): s.mutant.lineno,
        T("Değişiklik"): f"{s.mutant.operator}: {s.mutant.description}",
        T("Şu testi ekle"): f"assert {s.call} == {s.expected}" if s.found else "-",
        T("Açıklama"): s.hint} for s in sugg]), hide_index=True, width="stretch")
    module = _module_name(sample).removesuffix(".py")
    extra = suggestion_tests(sugg, module)
    if not extra:
        return
    with st.expander(T("Önerilen testler (pytest)")):
        st.code(extra, language="python")
    merged = merge_test_files([test_code, extra])
    c1, c2 = st.columns(2)
    c1.download_button(T("Önerilerle birlikte test dosyası (.py)"),
                       export_test_file(merged, sample.task_id, module),
                       f"test_{module}.py", "text/x-python", key=f"{skey}_dl", width="stretch")
    if c2.button(T("Önerileri ekleyip mutation score'u yeniden ölç"), key=f"{skey}_re",
                 width="stretch"):
        with st.spinner(T("Mutantlar üretiliyor ve testler çalıştırılıyor...")):
            new = run_mutation(sample.source, merged, module=module)
        st.session_state[skey] = (ident, sugg, new)
        rerun = new
    if rerun is not None:
        if rerun.error:
            st.error(rerun.error)
        else:
            st.success(T("Önerilen testlerle mutation score %{a} → %{b}",
                         a=f"{100 * report.score:.0f}", b=f"{100 * rerun.score:.0f}"))


def _upload_dataset(upload, limit: int) -> list[CodeSample]:
    """Yüklenen .xlsx / .zip / .parquet / .jsonl / .json dosyasını geçici klasöre yazıp okur."""
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="coverq_ds_"))
    path = folder / upload.name
    path.write_bytes(upload.getvalue())
    if path.suffix == ".zip":
        return load_folder_dataset(path, limit)
    if path.suffix.lower() == ".xlsx":
        return load_xlsx_dataset(path, limit)
    return load_table_dataset(path, limit)


def _batch_tab() -> None:
    st.subheader(T("Toplu değerlendirme"))
    st.caption(T("Seçilen veri setindeki her örnek için metrikler, RL ile test üretimi, "
                 "cover rate, dal kapsamı, compilation rate ve mutation score ölçülür."))
    infos = {d.name: d for d in list_datasets()}

    def label(name: str) -> str:
        d = infos[name]
        return f"{d.name} ({T(d.role_text)}){'' if d.available else ' - ' + T('bulunamadı')}"

    choice = st.selectbox(T("Veri seti"), list(infos), format_func=label, key="batch_ds")
    info = infos[choice]
    upload = None
    if not info.available:
        st.warning(info.hint or T("Veri seti bulunamadı."))
        upload = st.file_uploader(T("Veri seti dosyası (.xlsx, .zip, .parquet, .jsonl, .json)"),
                                  type=["xlsx", "zip", "parquet", "jsonl", "json"], key="batch_up")
    c1, c2, c3 = st.columns(3)
    limit = c1.number_input(T("Örnek sayısı"), min_value=1, max_value=5000, value=10,
                            key="batch_n")
    a = PREFS["analysis"]
    episodes = c2.slider(T("Bölüm (episode)"), 20, 300, _clamp(a["episodes"], 20, 300, 10),
                         step=10, key="batch_ep")
    workers = c3.slider(T("Paralel iş"), 1, 16, _clamp(a["workers"], 1, 16), key="batch_w")
    with_mutation = st.toggle(T("Mutation score da ölçülsün"), value=a["mutation"],
                              key="batch_mut")

    if st.button(T("Değerlendirmeyi başlat"), type="primary", key="batch_run"):
        try:
            if upload is not None:
                samples = _upload_dataset(upload, int(limit))
            elif info.available:
                samples = load_dataset(info.name, limit=int(limit))
            else:
                st.error(T("Önce veri seti dosyasını yükleyin."))
                return
        except Exception as exc:  # noqa: BLE001 - kullanıcıya göster
            st.error(T("Veri seti okunamadı: {err}", err=exc))
            return
        if not samples:
            st.error(T("Veri setinde değerlendirilecek örnek bulunamadı."))
            return
        bar = st.progress(0.0, text=f"0 / {len(samples)}")

        def progress(done: int, total: int, result) -> None:
            bar.progress(done / total, text=T("{done} / {total}  ·  son: {last}", done=done,
                                              total=total, last=result.sample_id))

        results = evaluate_dataset(info.name, samples, workers=workers, episodes=episodes,
                                   with_mutation=with_mutation, callback=progress)
        bar.empty()
        st.session_state["batch_results"] = results
        st.session_state["batch_paths"] = save_report(results)
        summary = summarize(results)
        history.record(history.KIND_BATCH, info.name, summary,
                       settings={"episodes": episodes, "mutation": with_mutation})

    results = st.session_state.get("batch_results")
    if not results:
        return
    summary = summarize(results)
    df = to_frame(results)
    k = st.columns(4)
    kpi(k[0], "Cover rate", f"%{summary['cover_rate']:.1f}", pct=summary["cover_rate"],
        delta=T("{n} örnek %100", n=summary["full_coverage"]))
    kpi(k[1], T("Dal kapsamı"), f"%{summary['branch_rate']:.1f}", pct=summary["branch_rate"])
    kpi(k[2], "Mutation score", f"%{summary['mutation_score']:.1f}",
        pct=summary["mutation_score"])
    kpi(k[3], "Compilation rate", f"%{summary['compilation_rate']:.1f}",
        pct=summary["compilation_rate"])
    k = st.columns(4)
    kpi(k[0], T("Örnek"), summary["samples"],
        pct=100 * summary["ok"] / max(1, summary["samples"]),
        delta=T("{n} başarılı", n=summary["ok"]))
    rl, rnd = summary["rl_tests_avg"], summary["random_tests_avg"]
    kpi(k[1], T("RL test (ort.)"), rl, pct=100 * rl / rnd if rnd else None,
        delta=T("rastgele {n}", n=rnd), delta_color="off")
    kpi(k[2], T("Test geçme oranı"), f"%{summary['test_pass_rate']:.1f}",
        pct=summary["test_pass_rate"])
    own = summary.get("own_cover_rate")
    kpi(k[3], T("Kendi testi cover"), "-" if own is None else f"%{own:.1f}", pct=own)

    left, right, _ = st.columns([1, 1.3, 0.7])
    with left:
        counts = summary["status_counts"]
        st.pyplot(_donut(list(counts.values()), PIE_COLORS[:len(counts)],
                         str(summary["samples"]), T("örnek")))
        st.caption("  ·  ".join(f"{k}: {v}" for k, v in counts.items()))
    with right:
        fig, ax = plt.subplots(figsize=(4.5, 3))
        ax.hist(df["cover_rate"], bins=10, range=(0, 100), color=PIE_COLORS[0])
        ax.set_xlabel("Cover rate %")
        ax.set_ylabel(T("Örnek"))
        ax.spines[["top", "right"]].set_visible(False)
        st.pyplot(fig)
        plt.close(fig)

    columns = {k: T(v) for k, v in COLUMN_TEXT.items()}
    st.dataframe(df.rename(columns=columns), width="stretch", hide_index=True)
    d1, d2, d4, d3 = st.columns(4)
    d4.download_button(T("Rapor (PDF)"),
                       _cached("pdf_batch", id(results), lambda: render_batch_pdf(summary, df)),
                       "rapor.pdf",
                       "application/pdf")
    d1.download_button(T("Örnekler (CSV)"), df.rename(columns=columns)
                       .to_csv(index=False).encode("utf-8-sig"), "ornekler.csv", "text/csv")
    d2.download_button(T("Rapor (HTML)"), render_html(summary, df).encode("utf-8"),
                       "rapor.html", "text/html")
    paths = st.session_state.get("batch_paths")
    if paths:
        d3.caption(T("Kaydedildi: {path}", path=Path(paths['html']).parent))


def _cached(key: str, ident, build):
    """Pahalı çıktıyı (PDF) aynı sonuç için bir kez üretir."""
    saved = st.session_state.get(key)
    if not saved or saved[0] != ident:
        saved = (ident, build())
        st.session_state[key] = saved
    return saved[1]


def _history_tab(sample: CodeSample | None) -> None:
    """Önceki koşular: skor trendi, karşılaştırma ve kayıt yönetimi."""
    entries = history.load()
    st.subheader(T("Analiz geçmişi"))
    if not history.enabled():
        st.caption(T("Geçmiş kaydı Ayarlar > Analiz'den kapatılmış; yeni koşular kaydedilmiyor."))
    if not entries:
        st.info(T("Henüz kayıt yok. **Tüm analizleri çalıştır** ya da toplu değerlendirme "
                  "her çalıştığında sonuçlar burada saklanır ve karşılaştırılabilir."))
        return
    kinds = [k for k in history.KIND_TEXT if any(e["kind"] == k for e in entries)]
    c1, c2 = st.columns([1, 2])
    kind = c1.radio(T("Tür"), kinds, format_func=lambda k: T(history.KIND_TEXT[k]),
                    horizontal=True, key="hist_kind")
    rows = [e for e in entries if e["kind"] == kind]
    names = list(dict.fromkeys(e["name"] for e in reversed(rows)))
    default = [sample.task_id] if sample and kind == history.KIND_ANALYSIS \
        and sample.task_id in names else names[:1]
    chosen = c2.multiselect(T("Kod / veri seti"), names, default=default, key="hist_names")
    rows = [e for e in rows if not chosen or e["name"] in chosen]
    if not rows:
        st.info(T("Seçime uyan kayıt yok."))
        return
    metrics = {key: T(label) for key, label, _ in history.METRICS[kind]}
    df = history.to_frame(rows)

    st.markdown("**" + T("Skor trendi") + "**")
    shown = [k for k in metrics if k in df.columns]
    metric = st.selectbox(T("Ölçüm"), shown, format_func=metrics.get, key="hist_metric")
    trend = df.pivot_table(index="time", columns="name", values=metric, aggfunc="last")
    if len(trend) >= 2:
        st.line_chart(trend, height=260, y_label=metrics[metric])
    else:
        st.caption(T("Trend için aynı koddan en az iki koşu gerekir."))

    st.markdown("**" + T("İki koşuyu karşılaştır") + "**")
    labels = {e["id"]: f'{e["time"].replace("T", " ")} · {e["name"]}' for e in rows}
    ids = [e["id"] for e in reversed(rows)]
    k1, k2 = st.columns(2)
    new_id = k1.selectbox(T("Yeni koşu"), ids, index=0, format_func=labels.get, key="hist_new")
    old_id = k2.selectbox(T("Eski koşu"), ids, index=min(1, len(ids) - 1),
                          format_func=labels.get, key="hist_old")
    by_id = {e["id"]: e for e in rows}
    diff = history.compare(by_id[old_id], by_id[new_id])
    if new_id == old_id:
        st.caption(T("Karşılaştırmak için iki farklı koşu seçin."))
    elif diff:
        cols = st.columns(min(4, len(diff)))
        for col, d in zip(cols, diff[:4]):
            kpi(col, T(d["label"]), f'{d["new"]:g}', delta=f'{d["delta"]:+g}',
                delta_color="off" if d["better"] is None
                else "normal" if d["better"] == (d["delta"] > 0) else "inverse")
        st.dataframe(pd.DataFrame([{
            T("Ölçüm"): T(d["label"]), T("Eski"): d["old"], T("Yeni"): d["new"],
            T("Değişim"): f'{d["delta"]:+g}',
            T("Sonuç"): {True: "▲ " + T("iyileşti"), False: "▼ " + T("kötüleşti"),
                         None: "= " + T("aynı")}[d["better"]]} for d in diff]),
            hide_index=True, width="stretch")
        same = by_id[old_id].get("source_hash") == by_id[new_id].get("source_hash")
        if kind == history.KIND_ANALYSIS:
            st.caption(T("Kaynak kod iki koşuda aynı.") if same else
                       T("Kaynak kod iki koşu arasında değişmiş."))

    st.markdown("**" + T("Tüm kayıtlar") + "**")
    table = df[["time", "name"] + shown].rename(
        columns={"time": T("Zaman"), "name": T("Kod / veri seti"), **metrics})
    st.dataframe(table.iloc[::-1], hide_index=True, width="stretch")
    e1, e2, e3 = st.columns(3)
    e1.download_button(T("Geçmiş (CSV)"), table.to_csv(index=False).encode("utf-8-sig"),
                       "coverq_gecmis.csv", "text/csv", width="stretch")
    if e2.button(T("Seçili koşuları sil"), key="hist_del", width="stretch",
                 help=T("Filtrede görünen kayıtları siler")):
        history.delete({e["id"] for e in rows})
        st.rerun()
    sure = e3.checkbox(T("Tüm geçmişi sil"), key="hist_sure")
    if sure and e3.button(T("Sil"), key="hist_clear", width="stretch"):
        history.clear()
        st.rerun()


def _log_tab() -> None:
    """Log dosyaları: hatalar kırmızı, uyarılar turuncu, başarılı işler yeşil."""
    files = maintenance.log_files(Config().log_dir)
    st.subheader(T("Loglar"))
    if not files:
        st.info(T("Henüz log kaydı yok. Analiz çalıştıkça kayıtlar burada görünür."))
        return
    c1, c2, c3 = st.columns([1, 2, 1])
    path = c1.selectbox(T("Log dosyası"), files, format_func=lambda p: p.name, key="log_file")
    kinds = c2.multiselect(T("Göster"), list(log_view.KIND_TEXT),
                           default=list(log_view.KIND_TEXT),
                           format_func=lambda k: T(log_view.KIND_TEXT[k]), key="log_kinds")
    limit = c3.number_input(T("Son kayıt"), 50, 5000, 300, step=50, key="log_limit")
    query = st.text_input(T("Ara"), key="log_query", placeholder=T("ör. mutation, HumanEval/0"))
    entries = log_view.read(path)
    n = log_view.counts(entries)
    k = st.columns(4)
    kpi(k[0], T("Hata"), n[log_view.ERROR], color=WARN)
    kpi(k[1], T("Uyarı"), n[log_view.WARNING])
    kpi(k[2], T("Başarılı"), n[log_view.SUCCESS])
    kpi(k[3], T("Toplam kayıt"), len(entries))
    shown = [e for e in entries if e.kind in kinds
             and (not query or query.lower() in f"{e.source} {e.message}".lower())]
    shown = shown[-int(limit):][::-1]   # en yeni üstte
    if not shown:
        st.info(T("Filtreye uyan kayıt yok."))
    else:
        bg = {log_view.ERROR: "rgba(201,42,42,.12)", log_view.WARNING: "rgba(232,89,12,.12)",
              log_view.SUCCESS: "rgba(43,138,62,.12)", log_view.INFO: "transparent"}
        rows = "".join(
            f'<div style="background:{bg[e.kind]};border-left:4px solid '
            f'{log_view.KIND_COLOR[e.kind]};padding:4px 10px;margin:2px 0;border-radius:4px">'
            f'<span style="color:{log_view.KIND_COLOR[e.kind]};font-weight:600">'
            f'{html.escape(T(log_view.KIND_TEXT[e.kind]))}</span> '
            f'<span style="opacity:.65">{html.escape(e.time)} · {html.escape(e.source)}</span>'
            f'<div style="white-space:pre-wrap">{html.escape(e.message)}</div></div>'
            for e in shown)
        st.html('<div style="font-family:ui-monospace,Consolas,monospace;font-size:13px;'
                f'max-height:620px;overflow-y:auto">{rows}</div>')
    d1, d2 = st.columns(2)
    try:
        raw = path.read_bytes()
    except OSError:
        raw = b""
    d1.download_button(T("Log dosyasını indir"), raw, path.name, "text/plain", width="stretch")
    if d2.button(T("Logları temizle"), key="log_clear", width="stretch"):
        maintenance.clear_logs(Config().log_dir)
        st.rerun()


STEP_ICON = {"tamam": "✅", "atlandı": "➖", "hata": "❌", "bekliyor": "⏳"}


def _run_full(sample: CodeSample) -> None:
    """Kenar çubuğundaki düğme: tüm analizleri sırayla çalıştırır."""
    bar = st.progress(0.0, text=T("Analiz başlıyor..."))

    def progress(i: int, n: int, text: str) -> None:
        bar.progress(i / n, text=f"{i + 1}/{n} · {T(text)}")

    a = PREFS["analysis"]
    analysis = analyze_sample(sample, episodes=st.session_state.get("full_ep", a["episodes"]),
                              with_mutation=st.session_state.get("full_mut", a["mutation"]),
                              callback=progress)
    bar.empty()
    st.session_state["full"] = ((sample.task_id, sample.source), analysis)
    analysis.weights = dict(Config().score_weights)
    history.record(history.KIND_ANALYSIS, sample.task_id, analysis.summary(),
                   source=sample.source,
                   settings={"episodes": st.session_state.get("full_ep", a["episodes"]),
                             "mutation": st.session_state.get("full_mut", a["mutation"])})


def _full_for(sample: CodeSample) -> FullAnalysis | None:
    saved = st.session_state.get("full")
    if saved and saved[0] == (sample.task_id, sample.source):
        return saved[1]
    return None


def _score_donut(score: float):
    color = ACCENT if score >= 60 else WARN
    return _donut([score, 100 - score], [color, palette()["empty"]], f"{score:.0f}",
                  T("CoverQ skoru / 100"))


def _estimate_row(a) -> None:
    """Koddan tahmin edilen optimum test ve hata sayıları."""
    if not a.optimum_tests or a.metrics is None:
        return
    cols = st.columns(3)
    kpi(cols[0], T("Optimum test (tahmin)"), a.optimum_tests,
        help=T("Kontrol akış grafiğindeki bütün dallardan geçmek için gereken en az test "
               "sayısı; kod çalıştırılmadan hesaplanır"))
    kpi(cols[1], T("Tahmini hata"), f"{a.metrics.h_bugs:.2f}",
        help=T("Halstead tahmini: hacim / 3000"))
    left = a.est_bugs_left
    kpi(cols[2], T("Testlerden sonra tahmini hata"), "-" if left is None else f"{left:.2f}",
        help=T("Tahmini hata × (1 − mutation score)"))


def _overview_tab(sample: CodeSample) -> None:
    a = _full_for(sample)
    if a is None:
        st.info(T("Kenar çubuğundaki **Tüm analizleri çalıştır** düğmesi bu koda menüdeki "
                  "bütün ölçümleri sırayla uygular: derleme, kod metrikleri, her fonksiyon için "
                  "RL ile test üretimi, cover rate ve dal kapsamı, mutation score ve varsa "
                  "kendi testi. Sonuçlar burada adım adım ve toplam skor olarak gösterilir."))
        return
    # Skor, Ayarlar'daki güncel ağırlıklarla hesaplanır.
    a.weights = dict(Config().score_weights)

    left, right = st.columns([1, 2])
    with left:
        st.pyplot(_score_donut(a.score))
        plt.close("all")
    with right:
        st.subheader(T("Skor bileşenleri"))
        parts = a.score_parts()
        for key in SCORE_WEIGHTS:
            weight, value = a.weights.get(key, 0.0), parts[key]
            note = T("(ağırlık %{w}, katkı {c} puan)", w=f"{100 * weight:.0f}",
                     c=f"{weight * value:.1f}")
            st.markdown(
                f"**{T(SCORE_TEXT[key])}** · %{value:.1f} "
                f"<span class='cq-muted'>{note}</span>"
                f"{bar_html(value, ACCENT if value >= 60 else WARN)}",
                unsafe_allow_html=True)
        formula = " + ".join(f"{a.weights.get(k, 0.0):.2f} · {T(SCORE_TEXT[k]).lower()}"
                             for k in SCORE_WEIGHTS)
        st.caption(T("CoverQ skoru = {formula}", formula=formula) + "  ·  "
                   + T("Ağırlıklar Ayarlar'dan değiştirilebilir."))

    cols = st.columns(5)
    kpi(cols[0], "Cover rate", f"%{a.cover_rate:.1f}", pct=a.cover_rate)
    kpi(cols[1], T("Dal kapsamı"), f"%{a.branch_rate:.1f}", pct=a.branch_rate)
    kpi(cols[2], "Mutation score", f"%{a.mutation_score:.1f}", pct=a.mutation_score)
    comp = 100 * a.compilation.rate if a.compilation else 0.0
    kpi(cols[3], "Compilation rate", f"%{comp:.0f}", pct=comp)
    kpi(cols[4], T("RL / rastgele test"), f"{a.tests} / {a.random_tests:g}",
        pct=100 * a.tests / a.random_tests if a.random_tests else None,
        help=T("Aynı kapsama ulaşmak için RL ajanının ve rastgele seçimin gerektirdiği "
               "test sayısı"))
    _estimate_row(a)

    st.subheader(T("Adım adım sonuçlar"))
    steps_df = pd.DataFrame([{T("Adım"): T(s.name),
                              T("Durum"): f"{STEP_ICON[s.status]} {T(s.status)}",
                              T("Ayrıntı"): s.detail, T("Süre (sn)"): s.duration}
                             for s in a.steps])
    st.dataframe(steps_df, hide_index=True, width="stretch")

    if a.functions:
        st.subheader(T("Fonksiyon bazında"))
        funcs = pd.DataFrame([{
            T("Fonksiyon"): f.name, T("Aday girdi"): f.candidates, T("RL test"): f.tests,
            T("Rastgele test"): f.random_tests,
            T("Optimum test (tahmin)"): f.optimum_tests, T("Hedef satır kapsamı %"): f.coverage,
            T("Öldürdüğü mutant (modülde)"): f"{f.mutants_killed} / {f.mutants_total}"
            if f.mutants_total else "-", T("Hata"): f.error} for f in a.functions])
        st.dataframe(funcs, hide_index=True, width="stretch")

    if a.mutation and a.mutation.total and not a.mutation.error:
        st.subheader(T("Mutation: operatörlere göre"))
        ops = pd.DataFrame([{T("Operatör"): T(OPERATOR_NAMES.get(op, op)), T("Toplam"): total,
                             T("Öldürülen"): killed, T("Skor %"): round(100 * killed / total, 1)}
                            for op, (killed, total) in sorted(a.mutation.by_operator().items())])
        st.dataframe(ops, hide_index=True, width="stretch")

    summary = a.summary()
    d1, d2, d3 = st.columns(3)
    d1.download_button(T("Özet (JSON)"), json.dumps({**summary, "steps": [vars(s) for s in a.steps],
                                                  "functions": [vars(f) for f in a.functions],
                                                  "interpretation": dict(interpret(a))},
                                                 ensure_ascii=False, indent=2).encode("utf-8"),
                       "coverq_ozet.json", "application/json")
    d2.download_button(T("Özet (CSV)"), pd.DataFrame([summary]).to_csv(index=False)
                       .encode("utf-8-sig"), "coverq_ozet.csv", "text/csv")
    mod = _module_name(sample).removesuffix(".py")
    if a.test_code:
        d3.download_button(T("Üretilen testler (.py)"),
                           export_test_file(a.test_code, sample.task_id, mod).encode("utf-8"),
                           f"test_{mod}.py", "text/x-python")
        st.download_button(T("Kod + testler (.zip)"),
                           export_bundle(sample.source, a.test_code, sample.task_id, mod),
                           f"coverq_{mod}.zip", "application/zip",
                           help=T("Kaynak kod, test dosyası ve çalıştırma talimatı tek pakette"))
    st.caption(T("Toplam süre {d} sn", d=f"{a.duration:.1f}"))

    st.subheader(T("Sonuçların yorumu"))
    for title, text in interpret(a):
        st.markdown(f"**{title}.** {text}")

    if a.mutation and a.mutation.survived and not a.mutation.error:
        _suggestions(sample, a.mutation, a.test_code, "full")

    st.subheader(T("Sunum raporu"))
    st.caption(T("Skor, ölçümler, yorum, hayatta kalan mutantlar, kaynak kod ve üretilen "
                 "testler tek dosyada; hocaya ya da ekibe doğrudan gönderilebilir."))
    saved = st.session_state.get("sugg_full")
    sugg = saved[1] if saved and saved[0][:2] == (sample.task_id, sample.source) else None
    r1, r2 = st.columns(2)
    r1.download_button(T("Rapor (HTML)"),
                       render_analysis_html(a, sample.source, sugg).encode("utf-8"),
                       f"coverq_rapor_{mod}.html", "text/html", width="stretch")
    r2.download_button(T("Rapor (PDF)"),
                       _cached("pdf_full", (sample.task_id, sample.source, a.duration, a.score,
                                            bool(sugg)),
                               lambda: render_analysis_pdf(a, sample.source, sugg)),
                       f"coverq_rapor_{mod}.pdf", "application/pdf", width="stretch")


def _syntax_error(sample: CodeSample, exc: SyntaxError) -> None:
    """Sözdizimi hatasını sorun + çözüm olarak, hatalı satırı işaretleyerek gösterir."""
    info = explain(sample.source, exc)
    where = T("satır {n}", n=info.line) if info.line else ""
    st.error(f"**{T('Kod çalıştırılabilir Python değil')}**" + (f" ({where})" if where else ""),
             icon=":material/error:")
    st.markdown(f"**{T('Sorun')}:** {info.problem}\n\n**{T('Ne yapmalı')}:** {info.fix}")
    if info.hints:
        st.markdown(f"**{T('Ayrıca dikkat')}:**\n" + "\n".join(f"- {h}" for h in info.hints))
    if info.line:
        lines = sample.source.splitlines()
        lo, hi = max(1, info.line - 3), min(len(lines), info.line + 3)
        snippet = "\n".join(lines[lo - 1:hi])
        st.html(_highlighted_code(snippet, set(), {info.line}, start=lo))
    with st.expander(T("Python'un orijinal hata mesajı")):
        st.code(info.original)


def _steps(sample: CodeSample | None) -> list[tuple[str, bool]]:
    ss = st.session_state
    sid = sample.task_id if sample else None
    full = bool(sample) and _full_for(sample) is not None
    def ran(key: str) -> bool:
        value = ss.get(key)
        return bool(sample) and isinstance(value, tuple) and value[0] == sid
    return [
        ("Graph", sample is not None),
        (T("Metrikler"), sample is not None),
        ("Cover rate", full or (bool(sample) and ss.get("run_key", (None,))[0] == sid)),
        (T("RL test üretimi"), full or ran("rl_key")),
        ("Mutation", full or (bool(sample) and bool(ss.get("mut")) and ss["mut"][0][0] == sid)),
        (T("Toplu rapor"), bool(ss.get("batch_results"))),
    ]


def main() -> None:
    sample = _select_source()
    st.sidebar.write("")
    run_all = False
    if sample is not None:
        run_all = st.sidebar.button(T("Tüm analizleri çalıştır"), type="primary",
                                    width="stretch",
                                    help=T("Menüdeki bütün ölçümleri bu koda sırayla uygular"))
        a = PREFS["analysis"]
        with st.sidebar.expander(T("Bu çalıştırma için")):
            st.slider(T("RL episode"), 20, 300, _clamp(a["episodes"], 20, 300, 10), step=10,
                      key="full_ep")
            st.toggle(T("Mutation testi"), value=a["mutation"], key="full_mut")
    steps_box = st.sidebar.empty()
    settings_button()
    header(sample.task_id if sample else None,
           T("Python kodu için kontrol akış grafiği, kod metrikleri ve RL tabanlı test seçimi"))

    names = ["Genel bakış", "Graph", "Metrikler", "Cover rate", "RL test üretimi",
             "Mutation", "Toplu rapor", "Geçmiş", "Loglar"]
    tabs = dict(zip(names, st.tabs([T(n) for n in names])))
    with tabs["Toplu rapor"]:
        _batch_tab()

    valid = False
    try:
        if sample is None:
            with tabs["Genel bakış"]:
                st.info(T("Başlamak için kenar çubuğundan bir HumanEval problemi seçin, "
                          "bir .py dosyası yükleyin ya da kod yapıştırın."))
            return
        try:
            compile(sample.source, sample.task_id, "exec")
        except SyntaxError as exc:
            with tabs["Genel bakış"]:
                _syntax_error(sample, exc)
            return
        valid = True

        with tabs["Genel bakış"]:
            if run_all:
                _run_full(sample)
            _overview_tab(sample)
        with tabs["Graph"]:
            _graph_tab(sample)
        with tabs["Metrikler"]:
            try:
                _metrics_tab(sample)
            except MetricsError as exc:
                st.error(str(exc))
        with tabs["Cover rate"]:
            _coverage_tab(sample)
        with tabs["RL test üretimi"]:
            _rl_tab(sample)
        with tabs["Mutation"]:
            _mutation_tab(sample)
    finally:
        # Adım kutusu en son çizilir; böylece bu çalıştırmada biten adımlar da işaretlenir.
        # Geçersiz kodda hiçbir analiz adımı tamamlanmış sayılmaz.
        steps_box.markdown(steps(_steps(sample if valid else None)), unsafe_allow_html=True)
        # Geçmiş en son çizilir; bu çalıştırmada eklenen kayıt da görünür.
        with tabs["Geçmiş"]:
            _history_tab(sample)
        with tabs["Loglar"]:
            _log_tab()


main()
