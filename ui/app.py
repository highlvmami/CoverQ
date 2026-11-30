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

from core.datasets import CodeSample, humaneval_pytest, load_humaneval  # noqa: E402
from core.runner import STATUS_TEXT, RunResult, RunStatus, run_tests  # noqa: E402
from graph.ast_graph import build_ast_graph  # noqa: E402
from graph.cfg_builder import build_cfgs, cyclomatic_complexity  # noqa: E402
from graph.visualize import draw_ast, draw_cfg  # noqa: E402
from metrics import METRIC_DESCRIPTIONS, MetricsError, compute_metrics  # noqa: E402
from evaluation import MutantStatus, compile_check, run_mutation, timing_summary  # noqa: E402
from evaluation.mutation import OPERATOR_NAMES  # noqa: E402
from evaluation.mutation import STATUS_TEXT as MUTANT_TEXT  # noqa: E402
from rl.executor import ExecutionError  # noqa: E402
from rl.pipeline import RLRun, generate_tests  # noqa: E402
from batch.datasets import list_datasets, load_dataset, load_folder_dataset, load_table_dataset  # noqa: E402
from batch.evaluate import evaluate_dataset  # noqa: E402
from batch.overview import SCORE_TEXT, SCORE_WEIGHTS, FullAnalysis, analyze_sample  # noqa: E402
from batch.report import COLUMN_TEXT, render_html, save_report, summarize, to_frame  # noqa: E402
from ui.theme import ACCENT, GREY, WARN, apply_theme, bar_html, header, kpi, steps  # noqa: E402

PIE_COLORS = [ACCENT, WARN, GREY, "#0E7C86"]

st.set_page_config(page_title="CoverQ", page_icon="🔍", layout="wide")
apply_theme()


@st.cache_data(show_spinner=False)
def _humaneval() -> list[CodeSample]:
    return load_humaneval()


def _select_source() -> CodeSample | None:
    """Kenar çubuğunda kod kaynağını seçtirir."""
    st.sidebar.markdown("### Kaynak kod")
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
            kpi(c1, "Düğüm", cfg.number_of_nodes())
            kpi(c2, "Kenar", cfg.number_of_edges())
            kpi(c3, "CC (E−N+2)", cyclomatic_complexity(cfg))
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
    kpi(cols[0], "LOC", m.loc)
    kpi(cols[1], "SLOC", m.sloc)
    kpi(cols[2], "LLOC", m.lloc)
    kpi(cols[3], "Ort. CC", m.cc_avg, pct=min(100, 10 * m.cc_avg),
        color=WARN if m.cc_avg > 10 else ACCENT)
    kpi(cols[4], "Maks. CC", m.cc_max, pct=min(100, 10 * m.cc_max),
        color=WARN if m.cc_max > 10 else ACCENT)
    kpi(cols[5], "Maintainability", f"{m.mi} ({m.mi_rank})", pct=m.mi,
        color=ACCENT if m.mi >= 20 else WARN)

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


def _rl_tests_for(sample: CodeSample) -> str | None:
    """Bu kaynak için RL sekmesinde üretilmiş test dosyası (varsa)."""
    run = st.session_state.get("rl_run")
    key = st.session_state.get("rl_key")
    if run is not None and key and key[:2] == (sample.task_id, sample.source):
        return run.test_code
    return None


def _collect_tests(sample: CodeSample, module: str, key: str = "cov") -> dict[str, str]:
    """Test kaynağını seçtirir: RL testleri, HumanEval testi, dosya yükleme ya da yapıştırma."""
    options = ["Dosya yükle", "Kodu yapıştır"]
    if sample.test_code:
        options.insert(0, "HumanEval testi")
    rl_code = _rl_tests_for(sample)
    if rl_code:
        options.insert(0, "RL'in ürettiği testler")
    # Seçenekler değişince (ör. RL testleri oluşunca) varsayılan ilk seçeneğe dönsün
    choice = st.radio("Test kaynağı", options, horizontal=True,
                      key=f"{key}_src_{len(options)}")
    if choice == "RL'in ürettiği testler":
        with st.expander("RL'in ürettiği pytest dosyası"):
            st.code(rl_code, language="python")
        return {f"test_{module}": rl_code}
    if choice == "HumanEval testi":
        code = humaneval_pytest(sample, module.removesuffix(".py"))
        with st.expander("Oluşturulan pytest dosyası"):
            st.code(code, language="python")
        return {f"test_{module}": code}
    if choice == "Dosya yükle":
        uploaded = st.file_uploader("pytest test dosyaları (test_*.py)", type=["py"],
                                    accept_multiple_files=True, key=f"{key}_upload")
        tests = {}
        for f in uploaded or []:
            name = f.name if f.name.startswith("test_") else f"test_{f.name}"
            tests[name] = f.getvalue().decode("utf-8", errors="replace")
        return tests
    st.caption(f"Kaynak kod `{module.removesuffix('.py')}` modülü olarak içe aktarılabilir.")
    code = st.text_area("Test kodu", height=220, key=f"{key}_code",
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
    kpi(cols[0], "Cover rate", f"%{result.cover_rate:.1f}", pct=result.cover_rate)
    kpi(cols[1], "Dal kapsamı", f"%{100 * result.branch_rate:.1f}", pct=100 * result.branch_rate)
    kpi(cols[2], "Test sayısı", result.tests_total)
    total = result.passed + result.failed + result.errors
    kpi(cols[3], "Geçen / Kalan", f"{result.passed} / {result.failed + result.errors}",
        pct=100 * result.passed / total if total else 0)
    kpi(cols[4], "Süre", f"{result.duration:.2f} sn")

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


def _top_level_functions(source: str) -> list[str]:
    import ast
    return [n.name for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)]


def _kind_pie(counts: dict[str, int]):
    labels = [k for k, v in counts.items() if v]
    values = [counts[k] for k in labels]
    fig, ax = plt.subplots(figsize=(3.6, 3.6))
    ax.pie(values, labels=[f"{k} ({v})" for k, v in zip(labels, values)],
           colors=PIE_COLORS[: len(values)], startangle=90, counterclock=False,
           wedgeprops=dict(width=0.42, edgecolor="white"), textprops=dict(fontsize=9))
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig


def _rl_tab(sample: CodeSample) -> None:
    funcs = _top_level_functions(sample.source)
    if not funcs:
        st.info("RL test üretimi için modül düzeyinde bir fonksiyon gerekiyor.")
        return
    default = funcs.index(sample.entry_point) if sample.entry_point in funcs else len(funcs) - 1
    c1, c2 = st.columns([2, 1])
    func = c1.selectbox("Hedef fonksiyon", funcs, index=default, key="rl_func")
    episodes = c2.slider("Episode", 20, 500, 200, step=20)
    aware = st.toggle("Ödüle mutant öldürmeyi de ekle (mutation score'u artırır)", value=True,
                      key="rl_aware")
    module = _module_name(sample)
    key = (sample.task_id, sample.source, func, episodes, aware)

    if st.button("RL ile test üret", type="primary"):
        bar = st.progress(0.0, text="Aday girdiler çalıştırılıyor...")

        def on_episode(stats) -> None:
            if stats.episode % 10 == 0 or stats.episode == episodes:
                bar.progress(stats.episode / episodes,
                             text=f"Eğitim: episode {stats.episode}/{episodes} · "
                                  f"{stats.tests} test · ε={stats.epsilon:.2f}")
        try:
            run = generate_tests(sample.source, func, episodes=episodes,
                                 module=module.removesuffix(".py"), callback=on_episode,
                                 mutation_aware=aware)
        except (ExecutionError, ValueError) as exc:
            bar.empty()
            st.error(f"RL çalıştırılamadı: {exc}")
            return
        bar.empty()
        st.session_state["rl_run"], st.session_state["rl_key"] = run, key

    run: RLRun | None = st.session_state.get("rl_run")
    if run is None or st.session_state.get("rl_key") != key:
        st.info("Q-learning ajanı aday girdi havuzundan en az testle en yüksek kapsamı "
                "sağlayan girdileri seçmeyi öğrenir. Başlatmak için **RL ile test üret**.")
        return

    b = run.baseline
    cols = st.columns(5)
    kpi(cols[0], "Seçilen test", run.tests)
    kpi(cols[1], "Satır kapsamı", f"%{100 * run.coverage:.0f}", pct=100 * run.coverage,
        help=f"Aday havuzuyla ulaşılabilen en yüksek: %{100 * run.max_coverage:.0f}")
    kpi(cols[2], "Rastgele, aynı test sayısı", f"%{100 * b['coverage_at_k']:.0f}",
        pct=100 * b["coverage_at_k"], color=WARN)
    kpi(cols[3], "Rastgele, en yüksek kapsam için", f"{b['tests_to_max']:.1f} test")
    if run.verification:
        kpi(cols[4], "Doğrulanan cover rate", f"%{run.verification.cover_rate:.0f}",
            pct=run.verification.cover_rate,
            help="Üretilen pytest dosyası coverage.py ile çalıştırıldı.")

    left, right = st.columns([2, 1])
    with left:
        st.subheader("Eğitim")
        hist = pd.DataFrame([vars(h) for h in run.history]).set_index("episode")
        st.caption("Episode başına seçilen test sayısı (azalması öğrenmeyi gösterir)")
        st.line_chart(hist[["tests"]].rename(columns={"tests": "Test sayısı"}), height=180)
        st.caption("Episode başına toplam ödül")
        st.line_chart(hist[["reward"]].rename(columns={"reward": "Ödül"}), height=180,
                      color="#E8590C")
        extra = (f" · ödüle mutant öldürme dahil: {run.mutants_killed} / {run.mutants_total} "
                 "mutant öldürüldü" if run.mutation_aware else "")
        st.caption(f"{len(run.results)} aday girdi · Q-tablosu {run.q_table[0]} durum × "
                   f"{run.q_table[1]} aksiyon · {run.duration:.1f} sn{extra}")
    with right:
        st.subheader("Seçilen girdi türleri")
        fig = _kind_pie(run.kind_counts)
        st.pyplot(fig, width="stretch")
        plt.close(fig)

    st.subheader("Ajanın seçtiği testler")
    st.dataframe(pd.DataFrame([{
        "Çağrı": r.candidate.call(run.func_name),
        "Sonuç": f"{r.raised} fırlatır" if r.raised else r.repr,
        "Tür": r.candidate.kind,
        "Kapsanan satır": len(r.lines & run.target_lines),
    } for r in run.selected]), hide_index=True, width="stretch")
    with st.expander("Üretilen pytest dosyası", expanded=True):
        st.code(run.test_code, language="python")
    st.download_button("pytest dosyasını indir", run.test_code,
                       file_name=f"test_{run.func_name}.py", mime="text/x-python")


def _donut(values: list[float], colors: list[str], center: str, sub: str):
    fig, ax = plt.subplots(figsize=(3.2, 3.2))
    data = [v for v in values if v > 0] or [1]
    cols = [c for v, c in zip(values, colors) if v > 0] or ["#E8EBF3"]
    ax.pie(data, colors=cols, startangle=90, counterclock=False,
           wedgeprops=dict(width=0.32, edgecolor="white", linewidth=2))
    ax.text(0, 0.08, center, ha="center", va="center", fontsize=22, fontweight="bold",
            color="#1B1F2A")
    ax.text(0, -0.22, sub, ha="center", va="center", fontsize=9, color="#5B6272")
    ax.set_aspect("equal")
    fig.tight_layout()
    return fig


def _mutation_tab(sample: CodeSample) -> None:
    module = _module_name(sample)
    tests = _collect_tests(sample, module, key="mut")
    test_code = "\n\n".join(tests.values())
    key = (sample.task_id, sample.source, test_code)
    if st.button("Mutation testini çalıştır", type="primary", disabled=not tests):
        with st.spinner("Mutantlar üretiliyor ve testler çalıştırılıyor..."):
            report = run_mutation(sample.source, test_code, module=module.removesuffix(".py"))
            run = run_tests({module: sample.source}, tests)
            comp = compile_check({module: sample.source, **tests})
        st.session_state["mut"] = (key, report, run, comp)
    saved = st.session_state.get("mut")
    if not saved or saved[0] != key:
        st.info("Koda küçük hatalar (mutant) eklenir ve testlerin bunları yakalayıp "
                "yakalamadığı ölçülür. Test kaynağını seçip **Mutation testini çalıştır**.")
        return
    _, report, run, comp = saved
    if report.error:
        st.error(report.error)
        return

    timing = timing_summary(run)
    cols = st.columns(5)
    kpi(cols[0], "Mutation score", f"%{100 * report.score:.0f}", pct=100 * report.score)
    kpi(cols[1], "Öldürülen", f"{report.killed + report.timeout} / {report.total}",
        pct=100 * (report.killed + report.timeout) / max(1, report.total))
    kpi(cols[2], "Hayatta kalan", report.survived,
        pct=100 * report.survived / max(1, report.total), color=WARN)
    kpi(cols[3], "Compilation rate", f"%{100 * comp.rate:.0f}", pct=100 * comp.rate,
        help="Kaynak ve test dosyalarından bytecode'a derlenebilenlerin oranı")
    kpi(cols[4], "Test süresi", f"{timing.tests_total * 1000:.1f} ms",
        help=f"Süreç başlatma dahil toplam: {timing.total:.2f} sn · "
             f"en yavaş test: {timing.slowest or '-'}")

    left, right = st.columns([1, 2])
    with left:
        fig = _donut([report.killed, report.survived, report.timeout],
                     ["#3B5BDB", "#E8590C", "#8C93A3"], f"%{100 * report.score:.0f}",
                     f"{report.total} mutant")
        st.pyplot(fig, width="stretch")
        plt.close(fig)
        st.caption(f"Mavi: öldürüldü ({report.killed}) · Turuncu: hayatta kaldı "
                   f"({report.survived}) · Gri: zaman aşımı ({report.timeout}) · "
                   f"{report.duration:.2f} sn")
    with right:
        st.subheader("Operatörlere göre")
        for op, (killed, total) in sorted(report.by_operator().items()):
            st.progress(killed / total,
                        text=f"{OPERATOR_NAMES.get(op, op)} ({op}): {killed} / {total} öldürüldü")
        if comp.errors:
            st.warning("Derlenemeyen dosyalar: " + ", ".join(
                f"{e.file} (satır {e.line}: {e.message})" for e in comp.errors))

    st.subheader("Mutantlar")
    only_survived = st.toggle("Yalnızca hayatta kalanları göster", value=report.survived > 0)
    rows = [{
        "#": r.mutant.id,
        "Satır": r.mutant.lineno,
        "Operatör": r.mutant.operator,
        "Değişiklik": r.mutant.description,
        "Durum": MUTANT_TEXT[r.status],
        "Yakalayan test": r.killed_by,
    } for r in report.results if not only_survived or r.status is MutantStatus.SURVIVED]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.success("Tüm mutantlar öldürüldü.")
    if report.survived:
        st.caption("Hayatta kalan mutantlar, testlerin fark etmediği değişikliklerdir. "
                   "Bu satırlar için yeni test girdileri eklemek mutation score'u artırır.")


def _upload_dataset(upload, limit: int) -> list[CodeSample]:
    """Yüklenen .zip / .parquet / .jsonl / .json dosyasını geçici klasöre yazıp okur."""
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="coverq_ds_"))
    path = folder / upload.name
    path.write_bytes(upload.getvalue())
    if path.suffix == ".zip":
        return load_folder_dataset(path, limit)
    return load_table_dataset(path, limit)


def _batch_tab() -> None:
    st.subheader("Toplu değerlendirme")
    st.caption("Seçilen veri setindeki her örnek için metrikler, RL ile test üretimi, "
               "cover rate, dal kapsamı, compilation rate ve mutation score ölçülür.")
    infos = list_datasets()
    labels = {f"{d.name} ({d.role_text}){'' if d.available else ' - bulunamadı'}": d
              for d in infos}
    choice = st.selectbox("Veri seti", list(labels), key="batch_ds")
    info = labels[choice]
    upload = None
    if not info.available:
        st.warning(info.hint or "Veri seti bulunamadı.")
        upload = st.file_uploader("Veri seti dosyası (.zip, .parquet, .jsonl, .json)",
                                  type=["zip", "parquet", "jsonl", "json"], key="batch_up")
    c1, c2, c3 = st.columns(3)
    limit = c1.number_input("Örnek sayısı", min_value=1, max_value=5000, value=10, key="batch_n")
    episodes = c2.slider("Bölüm (episode)", 20, 300, 100, step=10, key="batch_ep")
    workers = c3.slider("Paralel iş", 1, 8, 4, key="batch_w")
    with_mutation = st.toggle("Mutation score da ölçülsün", value=True, key="batch_mut")

    if st.button("Değerlendirmeyi başlat", type="primary", key="batch_run"):
        try:
            if upload is not None:
                samples = _upload_dataset(upload, int(limit))
            elif info.available:
                samples = load_dataset(info.name, limit=int(limit))
            else:
                st.error("Önce veri seti dosyasını yükleyin.")
                return
        except Exception as exc:  # noqa: BLE001 - kullanıcıya göster
            st.error(f"Veri seti okunamadı: {exc}")
            return
        if not samples:
            st.error("Veri setinde değerlendirilecek örnek bulunamadı.")
            return
        bar = st.progress(0.0, text=f"0 / {len(samples)}")

        def progress(done: int, total: int, result) -> None:
            bar.progress(done / total, text=f"{done} / {total}  ·  son: {result.sample_id}")

        results = evaluate_dataset(info.name, samples, workers=workers, episodes=episodes,
                                   with_mutation=with_mutation, callback=progress)
        bar.empty()
        st.session_state["batch_results"] = results
        st.session_state["batch_paths"] = save_report(results)

    results = st.session_state.get("batch_results")
    if not results:
        return
    summary = summarize(results)
    df = to_frame(results)
    k = st.columns(4)
    kpi(k[0], "Cover rate", f"%{summary['cover_rate']:.1f}", pct=summary["cover_rate"],
        delta=f"{summary['full_coverage']} örnek %100")
    kpi(k[1], "Dal kapsamı", f"%{summary['branch_rate']:.1f}", pct=summary["branch_rate"])
    kpi(k[2], "Mutation score", f"%{summary['mutation_score']:.1f}",
        pct=summary["mutation_score"])
    kpi(k[3], "Compilation rate", f"%{summary['compilation_rate']:.1f}",
        pct=summary["compilation_rate"])
    k = st.columns(4)
    kpi(k[0], "Örnek", summary["samples"], pct=100 * summary["ok"] / max(1, summary["samples"]),
        delta=f"{summary['ok']} başarılı")
    rl, rnd = summary["rl_tests_avg"], summary["random_tests_avg"]
    kpi(k[1], "RL test (ort.)", rl, pct=100 * rl / rnd if rnd else None,
        delta=f"rastgele {rnd}", delta_color="off")
    kpi(k[2], "Test geçme oranı", f"%{summary['test_pass_rate']:.1f}",
        pct=summary["test_pass_rate"])
    own = summary.get("own_cover_rate")
    kpi(k[3], "Kendi testi cover", "-" if own is None else f"%{own:.1f}", pct=own)

    left, right, _ = st.columns([1, 1.3, 0.7])
    with left:
        counts = summary["status_counts"]
        st.pyplot(_donut(list(counts.values()), PIE_COLORS[:len(counts)],
                         str(summary["samples"]), "örnek"))
        st.caption("  ·  ".join(f"{k}: {v}" for k, v in counts.items()))
    with right:
        fig, ax = plt.subplots(figsize=(4.5, 3))
        ax.hist(df["cover_rate"], bins=10, range=(0, 100), color=PIE_COLORS[0])
        ax.set_xlabel("Cover rate %")
        ax.set_ylabel("Örnek")
        ax.spines[["top", "right"]].set_visible(False)
        st.pyplot(fig)
        plt.close(fig)

    st.dataframe(df.rename(columns=COLUMN_TEXT), width="stretch", hide_index=True)
    d1, d2, d3 = st.columns(3)
    d1.download_button("Örnekler (CSV)", df.rename(columns=COLUMN_TEXT)
                       .to_csv(index=False).encode("utf-8-sig"), "ornekler.csv", "text/csv")
    d2.download_button("Rapor (HTML)", render_html(summary, df).encode("utf-8"),
                       "rapor.html", "text/html")
    paths = st.session_state.get("batch_paths")
    if paths:
        d3.caption(f"Kaydedildi: {Path(paths['html']).parent}")


STEP_ICON = {"tamam": "✅", "atlandı": "➖", "hata": "❌", "bekliyor": "⏳"}


def _run_full(sample: CodeSample) -> None:
    """Kenar çubuğundaki düğme: tüm analizleri sırayla çalıştırır."""
    bar = st.progress(0.0, text="Analiz başlıyor...")

    def progress(i: int, n: int, text: str) -> None:
        bar.progress(i / n, text=f"{i + 1}/{n} · {text}")

    analysis = analyze_sample(sample, episodes=st.session_state.get("full_ep", 100),
                              with_mutation=st.session_state.get("full_mut", True),
                              callback=progress)
    bar.empty()
    st.session_state["full"] = ((sample.task_id, sample.source), analysis)


def _full_for(sample: CodeSample) -> FullAnalysis | None:
    saved = st.session_state.get("full")
    if saved and saved[0] == (sample.task_id, sample.source):
        return saved[1]
    return None


def _score_donut(score: float):
    color = ACCENT if score >= 60 else WARN
    return _donut([score, 100 - score], [color, "#E8EBF3"], f"{score:.0f}", "CoverQ skoru / 100")


def _overview_tab(sample: CodeSample) -> None:
    a = _full_for(sample)
    if a is None:
        st.info("Kenar çubuğundaki **Tüm analizleri çalıştır** düğmesi bu koda menüdeki bütün "
                "ölçümleri sırayla uygular: derleme, kod metrikleri, her fonksiyon için RL ile "
                "test üretimi, cover rate ve dal kapsamı, mutation score ve varsa kendi testi. "
                "Sonuçlar burada adım adım ve toplam skor olarak gösterilir.")
        return

    left, right = st.columns([1, 2])
    with left:
        st.pyplot(_score_donut(a.score))
        plt.close("all")
    with right:
        st.subheader("Skor bileşenleri")
        parts = a.score_parts()
        for key, weight in SCORE_WEIGHTS.items():
            value = parts[key]
            st.markdown(
                f"**{SCORE_TEXT[key]}** · %{value:.1f} "
                f"<span style='color:#5B6272'>(ağırlık %{100 * weight:.0f}, katkı "
                f"{weight * value:.1f} puan)</span>{bar_html(value, ACCENT if value >= 60 else WARN)}",
                unsafe_allow_html=True)
        st.caption("CoverQ skoru = 0.40 · satır kapsamı + 0.20 · dal kapsamı + "
                   "0.30 · mutation score + 0.10 · testlerin geçme oranı")

    cols = st.columns(5)
    kpi(cols[0], "Cover rate", f"%{a.cover_rate:.1f}", pct=a.cover_rate)
    kpi(cols[1], "Dal kapsamı", f"%{a.branch_rate:.1f}", pct=a.branch_rate)
    kpi(cols[2], "Mutation score", f"%{a.mutation_score:.1f}", pct=a.mutation_score)
    comp = 100 * a.compilation.rate if a.compilation else 0.0
    kpi(cols[3], "Compilation rate", f"%{comp:.0f}", pct=comp)
    kpi(cols[4], "RL / rastgele test", f"{a.tests} / {a.random_tests:g}",
        pct=100 * a.tests / a.random_tests if a.random_tests else None,
        help="Aynı kapsama ulaşmak için RL ajanının ve rastgele seçimin gerektirdiği test sayısı")

    st.subheader("Adım adım sonuçlar")
    steps_df = pd.DataFrame([{"Adım": s.name, "Durum": f"{STEP_ICON[s.status]} {s.status}",
                              "Ayrıntı": s.detail, "Süre (sn)": s.duration} for s in a.steps])
    st.dataframe(steps_df, hide_index=True, width="stretch")

    if a.functions:
        st.subheader("Fonksiyon bazında")
        funcs = pd.DataFrame([{
            "Fonksiyon": f.name, "Aday girdi": f.candidates, "RL test": f.tests,
            "Rastgele test": f.random_tests, "Hedef satır kapsamı %": f.coverage,
            "Öldürdüğü mutant (modülde)": f"{f.mutants_killed} / {f.mutants_total}" if f.mutants_total
            else "-", "Hata": f.error} for f in a.functions])
        st.dataframe(funcs, hide_index=True, width="stretch")

    if a.mutation and a.mutation.total and not a.mutation.error:
        st.subheader("Mutation: operatörlere göre")
        ops = pd.DataFrame([{"Operatör": OPERATOR_NAMES.get(op, op), "Toplam": total,
                             "Öldürülen": killed, "Skor %": round(100 * killed / total, 1)}
                            for op, (killed, total) in sorted(a.mutation.by_operator().items())])
        st.dataframe(ops, hide_index=True, width="stretch")

    summary = a.summary()
    d1, d2, d3 = st.columns(3)
    d1.download_button("Özet (JSON)", json.dumps({**summary, "steps": [vars(s) for s in a.steps],
                                                  "functions": [vars(f) for f in a.functions]},
                                                 ensure_ascii=False, indent=2).encode("utf-8"),
                       "coverq_ozet.json", "application/json")
    d2.download_button("Özet (CSV)", pd.DataFrame([summary]).to_csv(index=False)
                       .encode("utf-8-sig"), "coverq_ozet.csv", "text/csv")
    if a.test_code:
        d3.download_button("Üretilen testler (.py)", a.test_code.encode("utf-8"),
                           f"test_{_module_name(sample).removesuffix('.py')}.py", "text/x-python")
    st.caption(f"Toplam süre {a.duration:.1f} sn")


def _steps(sample: CodeSample | None) -> list[tuple[str, bool]]:
    ss = st.session_state
    sid = sample.task_id if sample else None
    full = bool(sample) and _full_for(sample) is not None
    def ran(key: str) -> bool:
        value = ss.get(key)
        return bool(sample) and isinstance(value, tuple) and value[0] == sid
    return [
        ("Graph", sample is not None),
        ("Metrikler", sample is not None),
        ("Cover rate", full or (bool(sample) and ss.get("run_key", (None,))[0] == sid)),
        ("RL test üretimi", full or ran("rl_key")),
        ("Mutation", full or (bool(sample) and bool(ss.get("mut")) and ss["mut"][0][0] == sid)),
        ("Toplu rapor", bool(ss.get("batch_results"))),
    ]


def main() -> None:
    sample = _select_source()
    st.sidebar.write("")
    run_all = False
    if sample is not None:
        run_all = st.sidebar.button("Tüm analizleri çalıştır", type="primary", width="stretch",
                                    help="Menüdeki bütün ölçümleri bu koda sırayla uygular")
        with st.sidebar.expander("Ayarlar"):
            st.slider("RL episode", 20, 300, 100, step=10, key="full_ep")
            st.toggle("Mutation testi", value=True, key="full_mut")
    steps_box = st.sidebar.empty()
    header(sample.task_id if sample else None,
           "Python kodu için kontrol akış grafiği, kod metrikleri ve RL tabanlı test seçimi")

    names = ["Genel bakış", "Graph", "Metrikler", "Cover rate", "RL test üretimi",
             "Mutation", "Toplu rapor"]
    tabs = dict(zip(names, st.tabs(names)))
    with tabs["Toplu rapor"]:
        _batch_tab()

    try:
        if sample is None:
            with tabs["Genel bakış"]:
                st.info("Başlamak için kenar çubuğundan bir HumanEval problemi seçin, "
                        "bir .py dosyası yükleyin ya da kod yapıştırın.")
            return
        try:
            compile(sample.source, sample.task_id, "exec")
        except SyntaxError as exc:
            with tabs["Genel bakış"]:
                st.error(f"Kod ayrıştırılamadı (satır {exc.lineno}): {exc.msg}")
            return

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
        steps_box.markdown(steps(_steps(sample)), unsafe_allow_html=True)


main()
