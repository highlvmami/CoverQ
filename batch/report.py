"""US6: Veri seti bazlı özet, CSV ve HTML rapor."""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from batch.datasets import ROLE_TEXT, dataset_role
from batch.evaluate import SampleResult
from core.safe_path import safe_path
from core.config import Config
from core.i18n import language, tr

CSS = """:root{--bg:#F6F7FB;--card:#fff;--text:#1B1F2A;--muted:#5B6272;--line:#E3E6EE;--track:#E8EBF3}
body{margin:0;background:var(--bg);color:var(--text);font-family:Inter,"Segoe UI",system-ui,sans-serif}
main{max-width:1200px;margin:0 auto;padding:28px 20px 48px;display:flex;flex-direction:column;gap:18px}
h1{margin:0;font-size:28px;letter-spacing:-.4px} h2{margin:0 0 14px;font-size:16px}
.muted{color:var(--muted);font-size:14px} .badge{display:inline-block;background:#EEF1FD;color:#2B44A8;
font-size:12px;font-weight:600;padding:4px 10px;border-radius:999px;margin-left:8px;vertical-align:middle}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}
.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
.card,section{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}
.card{display:flex;flex-direction:column;gap:10px} .label{font-size:13px;color:var(--muted);font-weight:500}
.kpi{display:flex;align-items:baseline;gap:8px} .big{font-size:30px;font-weight:600} .sub{font-size:13px;color:var(--muted)}
.track{background:var(--track);border-radius:6px;width:100%}
.donut{display:flex;align-items:center;gap:20px;flex-wrap:wrap} .legends{display:flex;flex-direction:column;gap:8px;font-size:14px}
.legend{display:flex;align-items:center;gap:8px} .legend span{width:12px;height:12px;border-radius:3px;display:inline-block}
.hrow{display:grid;grid-template-columns:80px 1fr 48px;gap:10px;align-items:center;font-size:14px;margin:8px 0} .hrow b{text-align:right}
table{width:100%;border-collapse:collapse;font-size:13px} th{text-align:left;color:var(--muted);font-weight:600;padding:8px 6px;border-bottom:1px solid var(--line)}
td{padding:8px 6px;border-top:1px solid var(--line)} .mono{font-family:ui-monospace,Consolas,monospace}
.cell{display:flex;align-items:center;gap:8px} .cell span{width:40px;text-align:right}
.scroll{overflow-x:auto}
.print{position:fixed;right:18px;top:18px;background:#3B5BDB;color:#fff;border:0;border-radius:8px;
padding:8px 14px;font:600 13px Inter,"Segoe UI",sans-serif;cursor:pointer}
.interp p{margin:0 0 10px;line-height:1.55;font-size:14px}
pre.code{background:#F6F7FB;border:1px solid var(--line);border-radius:10px;padding:12px;overflow-x:auto;font-size:12px}
@media print{body{background:#fff}.print{display:none}main{padding:0;max-width:none}
section,.card{break-inside:avoid;border-color:#ccc}.scroll{overflow:visible}@page{size:A4;margin:14mm}}
"""

ACCENT = "#3B5BDB"
WARN = "#E8590C"
GREY = "#8C93A3"

COLUMN_TEXT = {
    "dataset": "Veri seti", "sample_id": "Örnek", "status": "Durum", "error": "Hata",
    "compiled": "Derlendi", "functions": "Fonksiyon", "loc": "LOC", "sloc": "SLOC",
    "cc_avg": "Ort. CC", "cc_max": "Maks. CC", "mi": "MI", "rl_functions": "RL fonksiyon",
    "rl_tests": "RL test", "random_tests": "Rastgele test",
    "optimum_tests": "Optimum test (tahmin)", "est_bugs": "Tahmini hata",
    "est_bugs_left": "Testlerden sonra tahmini hata", "tests_compiled": "Test derlendi",
    "cover_rate": "Cover rate %", "branch_rate": "Dal kapsamı %", "tests_passed": "Geçen",
    "tests_failed": "Kalan", "test_time_ms": "Test süresi (ms)",
    "mutation_score": "Mutation score %", "mutants": "Mutant",
    "own_cover_rate": "Kendi testi cover %", "duration": "Süre (sn)",
}


def _columns() -> dict[str, str]:
    return {k: tr(v) for k, v in COLUMN_TEXT.items()}


def to_frame(results: list[SampleResult]) -> pd.DataFrame:
    return pd.DataFrame([r.as_row() for r in results])


def summarize(results: list[SampleResult]) -> dict:
    """Veri seti için özet değerler."""
    df = to_frame(results)
    if df.empty:
        return {"samples": 0}
    ok = df[df["status"] == "ok"]
    evaluated = df[df["rl_tests"] > 0]
    own = df["own_cover_rate"].dropna()
    measured = df[df["est_bugs_left"].notna()]
    name = str(df["dataset"].iloc[0])
    return {
        "dataset": name,
        "role": ROLE_TEXT[dataset_role(name)],
        "samples": int(len(df)),
        "ok": int(len(ok)),
        "status_counts": {k: int(v) for k, v in df["status"].value_counts().items()},
        "compilation_rate": round(100 * df["compiled"].mean(), 2),
        "test_compilation_rate": round(100 * evaluated["tests_compiled"].mean(), 2)
        if len(evaluated) else 0.0,
        "cover_rate": round(evaluated["cover_rate"].mean(), 2) if len(evaluated) else 0.0,
        "branch_rate": round(evaluated["branch_rate"].mean(), 2) if len(evaluated) else 0.0,
        "full_coverage": int((evaluated["cover_rate"] >= 100).sum()),
        "mutation_score": round(evaluated.loc[evaluated["mutants"] > 0, "mutation_score"].mean(), 2)
        if (evaluated["mutants"] > 0).any() else 0.0,
        "rl_tests_avg": round(evaluated["rl_tests"].mean(), 2) if len(evaluated) else 0.0,
        "random_tests_avg": round(evaluated["random_tests"].mean(), 2) if len(evaluated) else 0.0,
        "optimum_tests_avg": round(evaluated["optimum_tests"].mean(), 2) if len(evaluated) else 0.0,
        "est_bugs_total": round(measured["est_bugs"].sum(), 2),
        "est_bugs_left_total": round(measured["est_bugs_left"].sum(), 2),
        "test_pass_rate": round(100 * evaluated["tests_passed"].sum()
                                / max(1, (evaluated["tests_passed"] + evaluated["tests_failed"]).sum()), 2),
        "test_time_ms_avg": round(evaluated["test_time_ms"].mean(), 3) if len(evaluated) else 0.0,
        "own_cover_rate": round(own.mean(), 2) if len(own) else None,
        "duration": round(df["duration"].sum(), 1),
    }


def save_report(results: list[SampleResult], out_dir: str | Path | None = None) -> dict:
    """CSV (örnekler + özet), JSON özet ve HTML raporu yazar. Dosya yollarını döndürür."""
    summary = summarize(results)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = summary.get("dataset", "rapor")
    out = safe_path(out_dir) if out_dir else Config().reports_dir / f"{name}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    df = to_frame(results)
    paths = {
        "csv": out / "ornekler.csv",
        "summary_csv": out / "ozet.csv",
        "json": out / "ozet.json",
        "html": out / "rapor.html",
    }
    df.rename(columns=_columns()).to_csv(paths["csv"], index=False, encoding="utf-8-sig")
    flat = {k: v for k, v in summary.items() if not isinstance(v, dict)}
    pd.DataFrame([flat]).to_csv(paths["summary_csv"], index=False, encoding="utf-8-sig")
    paths["json"].write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["html"].write_text(render_html(summary, df), encoding="utf-8")
    return {k: str(v) for k, v in paths.items()}


def markdown_bold(text: str) -> str:
    """**kalın** işaretli metni güvenli HTML'e çevirir."""
    import re
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(str(text)))


def _estimate_text(s: dict) -> str:
    text = tr("Kontrol akış grafiğine göre bütün dalları kapsamak için örnek başına tahminen "
              "ortalama **{o}** test yeterli; ajan **{rl}** test seçti.",
              o=s["optimum_tests_avg"], rl=s["rl_tests_avg"])
    if s["est_bugs_total"]:
        text += " " + tr("Halstead'e göre mutation testi yapılan kodda toplam **{b}** hata "
                         "bekleniyor; mutation score'a göre üretilen testlerden sonra bunun "
                         "**{k}** kadarı kalır.", b=s["est_bugs_total"],
                         k=s["est_bugs_left_total"])
    return text


def interpret_batch(s: dict) -> list[tuple[str, str]]:
    """Toplu sonuçların paragraf halinde yorumu (başlık, metin)."""
    if not s.get("samples"):
        return []
    out = [(tr("Genel değerlendirme"),
            tr("{n} örneğin {ok} tanesi sorunsuz ölçüldü. Ortalama cover rate **%{c}**, dal "
               "kapsamı **%{b}**, mutation score **%{m}**.", n=s["samples"], ok=s["ok"],
               c=f'{s["cover_rate"]:.1f}', b=f'{s["branch_rate"]:.1f}',
               m=f'{s["mutation_score"]:.1f}'))]
    rl, rnd = s["rl_tests_avg"], s["random_tests_avg"]
    if rl and rnd:
        gain = 100 * (rnd - rl) / rnd
        out.append((tr("RL ve rastgele seçim"),
                    tr("Q-learning ajanı aynı kapsama fonksiyon başına ortalama **{rl}** testle "
                       "ulaşırken rastgele seçim **{rnd}** test gerektiriyor; ajan **%{g}** daha "
                       "az testle aynı sonucu veriyor.", rl=rl, rnd=rnd, g=f"{gain:.0f}")
                    if rl < rnd else
                    tr("Rastgele seçim de benzer sayıda testle ({rnd}) aynı kapsama ulaşıyor; "
                       "bu veri setinde girdi seçimi zor değil.", rnd=rnd)))
    if s.get("optimum_tests_avg"):
        out.append((tr("Optimum test sayısı ve tahmini hata"), _estimate_text(s)))
    gap = s["cover_rate"] - s["mutation_score"]
    out.append((tr("Kapsam ve mutation score"),
                tr("Kapsam ile mutation score arasındaki fark **{g} puan**. Kapsam satırların "
                   "çalıştığını, mutation score ise testlerin sonucu gerçekten denetlediğini "
                   "gösterir; fark büyükse testler çalışıyor ama hataları yakalamakta zayıf.",
                   g=f"{gap:.1f}")))
    failed = s["samples"] - s["ok"]
    if failed:
        out.append((tr("Ölçülemeyen örnekler"),
                    tr("{n} örnek ölçülemedi (derleme hatası, fonksiyon yok ya da içe aktarma "
                       "hatası). Ayrıntı tablodaki Hata sütununda.", n=failed)))
    return out


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------
def _bar(value: float, color: str = ACCENT, height: int = 8) -> str:
    width = max(0.0, min(100.0, value))
    return (f'<div class="track" style="height:{height}px"><div style="width:{width:.1f}%;'
            f'height:{height}px;background:{color};border-radius:{height // 2}px"></div></div>')


def _card(label: str, value: str, sub: str, pct: float, color: str = ACCENT) -> str:
    return (f'<div class="card"><span class="label">{label}</span>'
            f'<div class="kpi"><span class="big">{value}</span><span class="sub">{sub}</span></div>'
            f'{_bar(pct, color)}</div>')


def _donut(parts: list[tuple[str, float, str]], center: str, sub: str) -> str:
    total = sum(v for _, v, _ in parts) or 1
    circles, offset = [], 25.0
    for _, value, color in parts:
        pct = 100 * value / total
        if pct <= 0:
            continue
        circles.append(f'<circle cx="21" cy="21" r="15.9155" fill="none" stroke="{color}" '
                       f'stroke-width="5.5" stroke-dasharray="{pct:.2f} {100 - pct:.2f}" '
                       f'stroke-dashoffset="{offset:.2f}"></circle>')
        offset -= pct
    legend = "".join(f'<div class="legend"><span style="background:{c}"></span>'
                     f'{html.escape(label)} · {int(v)}</div>' for label, v, c in parts)
    return (f'<div class="donut"><svg width="150" height="150" viewBox="0 0 42 42" role="img" '
            f'aria-label="{html.escape(sub)}"><circle cx="21" cy="21" r="15.9155" fill="none" '
            f'stroke="#E8EBF3" stroke-width="5.5"></circle>{"".join(circles)}'
            f'<text x="21" y="21.5" text-anchor="middle" font-size="7" font-weight="600" '
            f'fill="#1B1F2A">{html.escape(center)}</text><text x="21" y="27" text-anchor="middle" '
            f'font-size="3" fill="#5B6272">{html.escape(sub)}</text></svg>'
            f'<div class="legends">{legend}</div></div>')


def _histogram(values: pd.Series) -> str:
    bins = [(0, 50), (50, 70), (70, 90), (90, 100), (100, 101)]
    labels = ["<%50", "%50-70", "%70-90", "%90-99", "%100"]
    counts = [int(((values >= lo) & (values < hi)).sum()) for lo, hi in bins]
    top = max(counts) or 1
    rows = []
    for label, count in zip(labels, counts):
        color = ACCENT if label == "%100" else (WARN if label in ("<%50", "%50-70") else GREY)
        rows.append(f'<div class="hrow"><span>{label}</span>{_bar(100 * count / top, color, 14)}'
                    f'<b>{count}</b></div>')
    return "".join(rows)


def render_html(summary: dict, df: pd.DataFrame) -> str:
    """Tek dosyalık, dışa bağımlılığı olmayan HTML rapor."""
    s = summary
    evaluated = df[df["rl_tests"] > 0]
    status = s.get("status_counts", {})
    status_names = {"ok": (tr("Başarılı"), ACCENT), "error": (tr("Hata"), WARN),
                    "compile_error": (tr("Derlenemedi"), "#C92A2A"),
                    "no_function": (tr("Fonksiyon / metot yok"), GREY)}
    donut = _donut([(status_names.get(k, (k, GREY))[0], v, status_names.get(k, (k, GREY))[1])
                    for k, v in status.items()], f'{s["ok"]}/{s["samples"]}', tr("örnek başarılı"))

    rl, rnd = s["rl_tests_avg"], s["random_tests_avg"]
    top = max(rl, rnd, 1)
    compare = (f'<div class="hrow"><span>{tr("RL ajanı")}</span>{_bar(100 * rl / top, ACCENT, 14)}<b>{rl}</b></div>'
               f'<div class="hrow"><span>{tr("Rastgele")}</span>{_bar(100 * rnd / top, WARN, 14)}<b>{rnd}</b></div>')

    worst = evaluated.sort_values(["cover_rate", "mutation_score"]).head(10)
    worst_rows = "".join(
        f'<tr><td class="mono">{html.escape(str(r.sample_id))}</td><td>{r.cc_max}</td>'
        f'<td>{r.rl_tests}</td><td><div class="cell">{_bar(r.cover_rate, ACCENT if r.cover_rate >= 90 else WARN)}'
        f'<span>%{r.cover_rate:.0f}</span></div></td><td><div class="cell">'
        f'{_bar(r.mutation_score, ACCENT if r.mutation_score >= 80 else WARN)}'
        f'<span>%{r.mutation_score:.0f}</span></div></td></tr>' for r in worst.itertuples())

    cols = ["sample_id", "status", "functions", "cc_max", "rl_tests", "random_tests", "optimum_tests", "cover_rate",
            "branch_rate", "mutation_score", "own_cover_rate", "test_time_ms", "duration", "error"]
    table = df[cols].rename(columns=_columns()).to_html(index=False, classes="full",
                                                          na_rep="-", border=0, escape=True)
    own = f'%{s["own_cover_rate"]}' if s.get("own_cover_rate") is not None else "-"
    interp = "".join(f"<p><b>{html.escape(t)}.</b> {markdown_bold(x)}</p>"
                     for t, x in interpret_batch(s))

    return f"""<!doctype html>
<html lang="{language()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{tr("CoverQ raporu")} · {html.escape(s["dataset"])}</title>
<style>
{CSS}</style></head><body><main>
<button class="print" onclick="window.print()">{tr("Yazdır / PDF")}</button>
<div><h1>{html.escape(s["dataset"])}<span class="badge">{html.escape(tr(s["role"]))}</span></h1>
<p class="muted">{tr("CoverQ toplu değerlendirme raporu · {n} örnek · {d} sn işlem süresi", n=s["samples"], d=s["duration"])} ·
{datetime.now().strftime("%d.%m.%Y %H:%M")}</p></div>
<div class="grid">
{_card(tr("Ortalama cover rate"), f'%{s["cover_rate"]:.1f}', tr("{n} örnek %100", n=s["full_coverage"]), s["cover_rate"])}
{_card(tr("Dal kapsamı"), f'%{s["branch_rate"]:.1f}', tr("ortalama"), s["branch_rate"])}
{_card("Mutation score", f'%{s["mutation_score"]:.1f}', tr("ortalama"), s["mutation_score"], WARN)}
{_card("Compilation rate", f'%{s["compilation_rate"]:.0f}', tr("testler %{n}", n=f'{s["test_compilation_rate"]:.0f}'), s["compilation_rate"])}
{_card(tr("Geçen test oranı"), f'%{s["test_pass_rate"]:.0f}', tr("ort. {n} ms", n=s["test_time_ms_avg"]), s["test_pass_rate"])}
</div>
<div class="grid3">
<section><h2>{tr("Örnek durumu")}</h2>{donut}</section>
<section><h2>{tr("Cover rate dağılımı")}</h2>{_histogram(evaluated["cover_rate"])}</section>
<section><h2>{tr("Fonksiyon başına test sayısı (aynı kapsam)")}</h2>{compare}
<p class="muted">{tr("Kendi testleriyle cover rate: {v}", v=own)}</p></section>
</div>
<section class="interp"><h2>{tr("Sonuçların yorumu")}</h2>{interp}</section>
<section><h2>{tr("En düşük kapsamlı örnekler")}</h2><div class="scroll"><table>
<thead><tr><th>{tr("Örnek")}</th><th>{tr("Maks. CC")}</th><th>RL test</th><th style="width:28%">Cover rate</th><th style="width:28%">Mutation score</th></tr></thead>
<tbody>{worst_rows}</tbody></table></div></section>
<section><h2>{tr("Tüm örnekler")}</h2><div class="scroll">{table}</div></section>
</main></body></html>
"""
