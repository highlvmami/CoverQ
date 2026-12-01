"""Sunuma hazır raporlar: tek kod analizi (HTML + PDF) ve toplu değerlendirme (PDF).

HTML rapor tek dosyadır, dış bağlantısı yoktur; tarayıcıda "Yazdır / PDF" ile de
kaydedilebilir. PDF rapor ek paket gerektirmez (``batch.pdf``).
"""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd

from batch.interpret import interpret
from batch.overview import SCORE_TEXT, SCORE_WEIGHTS, FullAnalysis
from batch.pdf import ACCENT, WARN, PdfDoc
from batch.report import CSS, _bar, _card, _donut, interpret_batch, markdown_bold
from core.i18n import language, tr
from core.version import __version__
from evaluation.mutation import OPERATOR_NAMES, MutantStatus

STEP_TEXT = {"tamam": "tamam", "atlandı": "atlandı", "hata": "hata", "bekliyor": "bekliyor"}


def _now() -> str:
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def _survivors(a: FullAnalysis) -> list:
    if a.mutation is None or a.mutation.error:
        return []
    return [r.mutant for r in a.mutation.results if r.status is MutantStatus.SURVIVED]


def _code_html(source: str, covered: set[int], missing: set[int]) -> str:
    rows = []
    for no, line in enumerate(source.splitlines(), start=1):
        bg = ("rgba(232,89,12,.14)" if no in missing else
              "rgba(59,91,219,.10)" if no in covered else "transparent")
        rows.append(f'<div style="background:{bg};white-space:pre"><span style="color:#8C93A3;'
                    f'display:inline-block;width:3em">{no}</span>{html.escape(line) or " "}</div>')
    return f'<pre class="code">{"".join(rows)}</pre>'


# ---------------------------------------------------------------------------
# Tek kod analizi: HTML
# ---------------------------------------------------------------------------
def render_analysis_html(a: FullAnalysis, source: str, suggestions: list | None = None) -> str:
    parts = a.score_parts()
    score_color = ACCENT if a.score >= 60 else WARN
    donut = _donut([(tr("Skor"), a.score, score_color),
                    (tr("Eksik"), 100 - a.score, "#E8EBF3")],
                   f"{a.score:.0f}", tr("CoverQ skoru / 100"))
    comps = "".join(
        f'<div class="hrow" style="grid-template-columns:200px 1fr 120px">'
        f'<span>{html.escape(tr(SCORE_TEXT[k]))}</span>'
        f'{_bar(parts[k], ACCENT if parts[k] >= 60 else WARN, 12)}'
        f'<b>%{parts[k]:.1f} · {100 * a.weights.get(k, 0):.0f}%</b></div>' for k in SCORE_WEIGHTS)
    comp = 100 * a.compilation.rate if a.compilation else 0.0
    cards = "".join([
        _card("Cover rate", f"%{a.cover_rate:.1f}", tr("satır"), a.cover_rate),
        _card(tr("Dal kapsamı"), f"%{a.branch_rate:.1f}", "", a.branch_rate),
        _card("Mutation score", f"%{a.mutation_score:.1f}",
              tr("{n} mutant", n=a.mutation.total if a.mutation else 0), a.mutation_score, WARN),
        _card("Compilation rate", f"%{comp:.0f}", "", comp),
        _card(tr("RL / rastgele test"), f"{a.tests} / {a.random_tests:g}", tr("aynı kapsam"),
              100 * a.tests / a.random_tests if a.random_tests else 0),
    ])
    steps = "".join(f"<tr><td>{html.escape(tr(s.name))}</td><td>{html.escape(tr(s.status))}</td>"
                    f"<td>{html.escape(str(s.detail))}</td><td>{s.duration}</td></tr>"
                    for s in a.steps)
    funcs = "".join(
        f'<tr><td class="mono">{html.escape(f.name)}</td><td>{f.candidates}</td><td>{f.tests}</td>'
        f'<td>{f.random_tests:g}</td><td>%{f.coverage:.0f}</td><td>{html.escape(f.error)}</td></tr>'
        for f in a.functions)
    ops = ""
    if a.mutation and a.mutation.total and not a.mutation.error:
        ops = "".join(
            f'<div class="hrow" style="grid-template-columns:200px 1fr 70px">'
            f'<span>{html.escape(tr(OPERATOR_NAMES.get(op, op)))}</span>'
            f'{_bar(100 * k / n, ACCENT if k == n else WARN, 12)}<b>{k}/{n}</b></div>'
            for op, (k, n) in sorted(a.mutation.by_operator().items()))
    by_id = {s.mutant.id: s for s in suggestions or []}
    surv = "".join(
        f'<tr><td>{m.id}</td><td>{m.lineno}</td><td>{m.operator}</td>'
        f'<td class="mono">{html.escape(m.description)}</td><td class="mono">'
        f'{html.escape(by_id[m.id].call + " → " + by_id[m.id].expected) if m.id in by_id and by_id[m.id].found else "-"}'
        f'</td><td>{html.escape(by_id[m.id].hint) if m.id in by_id else ""}</td></tr>'
        for m in _survivors(a))
    interp = "".join(f"<p><b>{html.escape(t)}.</b> {markdown_bold(x)}</p>" for t, x in interpret(a))
    fc = next(iter(a.run.files.values()), None) if a.run and a.run.ran else None
    code = _code_html(source, set(fc.covered_lines) if fc else set(),
                      set(fc.missing_lines) if fc else set())
    m = a.metrics
    meta = (f"LOC {m.loc} · SLOC {m.sloc} · {tr('Ort. CC')} {m.cc_avg} · {tr('Maks. CC')} "
            f"{m.cc_max} · MI {m.mi} ({m.mi_rank})") if m else ""

    return f"""<!doctype html>
<html lang="{language()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{tr("CoverQ raporu")} · {html.escape(a.sample_id)}</title>
<style>{CSS}</style></head><body><main>
<button class="print" onclick="window.print()">{tr("Yazdır / PDF")}</button>
<div><h1>{html.escape(a.sample_id)}<span class="badge">CoverQ v{__version__}</span></h1>
<p class="muted">{tr("CoverQ analiz raporu")} · {_now()} · {html.escape(meta)}</p></div>
<div class="grid3"><section><h2>{tr("CoverQ skoru")}</h2>{donut}</section>
<section style="grid-column:span 2"><h2>{tr("Skor bileşenleri")}</h2>{comps}</section></div>
<div class="grid">{cards}</div>
<section class="interp"><h2>{tr("Sonuçların yorumu")}</h2>{interp}</section>
<section><h2>{tr("Adım adım sonuçlar")}</h2><div class="scroll"><table>
<thead><tr><th>{tr("Adım")}</th><th>{tr("Durum")}</th><th>{tr("Ayrıntı")}</th><th>{tr("Süre (sn)")}</th></tr></thead>
<tbody>{steps}</tbody></table></div></section>
{f'''<section><h2>{tr("Fonksiyon bazında")}</h2><div class="scroll"><table><thead><tr><th>{tr("Fonksiyon")}</th>
<th>{tr("Aday girdi")}</th><th>{tr("RL test")}</th><th>{tr("Rastgele test")}</th><th>{tr("Kapsam")}</th><th>{tr("Hata")}</th></tr></thead>
<tbody>{funcs}</tbody></table></div></section>''' if funcs else ""}
{f'<section><h2>{tr("Mutation: operatörlere göre")}</h2>{ops}</section>' if ops else ""}
{f'''<section><h2>{tr("Hayatta kalan mutantlar ve test önerileri")}</h2><div class="scroll"><table><thead><tr>
<th>#</th><th>{tr("Satır")}</th><th>{tr("Operatör")}</th><th>{tr("Değişiklik")}</th><th>{tr("Önerilen test")}</th>
<th>{tr("Açıklama")}</th></tr></thead><tbody>{surv}</tbody></table></div></section>''' if surv else ""}
<section><h2>{tr("Kaynak kod ve satır kapsamı")}</h2>{code}
<p class="muted">{tr("Mavi: çalışan satır · Turuncu: hiç çalışmayan satır")}</p></section>
{f'<section><h2>{tr("Üretilen testler")}</h2><pre class="code">{html.escape(a.test_code)}</pre></section>' if a.test_code else ""}
</main></body></html>
"""


# ---------------------------------------------------------------------------
# Tek kod analizi: PDF
# ---------------------------------------------------------------------------
def render_analysis_pdf(a: FullAnalysis, source: str, suggestions: list | None = None) -> bytes:
    doc = PdfDoc(f"CoverQ · {a.sample_id}", f"CoverQ v{__version__} · {a.sample_id}")
    m = a.metrics
    doc.title(a.sample_id, f"{tr('CoverQ analiz raporu')} · {_now()}" +
              (f" · LOC {m.loc} · {tr('Ort. CC')} {m.cc_avg} · MI {m.mi} ({m.mi_rank})"
               if m else ""))
    comp = 100 * a.compilation.rate if a.compilation else 0.0
    doc.kpis([(tr("CoverQ skoru"), f"{a.score:.0f} / 100", a.score),
              ("Cover rate", f"%{a.cover_rate:.1f}", a.cover_rate),
              (tr("Dal kapsamı"), f"%{a.branch_rate:.1f}", a.branch_rate),
              ("Mutation score", f"%{a.mutation_score:.1f}", a.mutation_score),
              ("Compilation rate", f"%{comp:.0f}", comp),
              (tr("Testlerin geçme oranı"), f"%{a.pass_rate:.0f}", a.pass_rate),
              (tr("RL test"), str(a.tests), None),
              (tr("Rastgele test"), f"{a.random_tests:g}", None)])
    doc.heading(tr("Skor bileşenleri"))
    parts = a.score_parts()
    doc.bars([(tr(SCORE_TEXT[k]), parts[k],
               f"%{parts[k]:.1f} · {tr('ağırlık')} %{100 * a.weights.get(k, 0):.0f}")
              for k in SCORE_WEIGHTS])
    doc.heading(tr("Sonuçların yorumu"))
    for title, text in interpret(a):
        doc.paragraph(text, bold_lead=title)
    doc.heading(tr("Adım adım sonuçlar"))
    doc.table([tr("Adım"), tr("Durum"), tr("Ayrıntı"), tr("Süre (sn)")],
              [[tr(s.name), tr(s.status), s.detail, s.duration] for s in a.steps],
              [0.2, 0.12, 0.56, 0.12])
    if a.functions:
        doc.heading(tr("Fonksiyon bazında"))
        doc.table([tr("Fonksiyon"), tr("Aday girdi"), tr("RL test"), tr("Rastgele test"),
                   tr("Kapsam"), tr("Hata")],
                  [[f.name, f.candidates, f.tests, f"{f.random_tests:g}", f"%{f.coverage:.0f}",
                    f.error] for f in a.functions], [0.24, 0.12, 0.1, 0.13, 0.1, 0.31])
    if a.mutation and a.mutation.total and not a.mutation.error:
        doc.heading(tr("Mutation: operatörlere göre"))
        doc.bars([(tr(OPERATOR_NAMES.get(op, op)), 100 * k / n, f"{k} / {n}")
                  for op, (k, n) in sorted(a.mutation.by_operator().items())])
    survivors = _survivors(a)
    if survivors:
        by_id = {s.mutant.id: s for s in suggestions or []}
        doc.heading(tr("Hayatta kalan mutantlar ve test önerileri"))
        doc.table(["#", tr("Satır"), tr("Değişiklik"), tr("Önerilen test")],
                  [[mt.id, mt.lineno, f"{mt.operator}: {mt.description}",
                    (f"{by_id[mt.id].call} → {by_id[mt.id].expected}"
                     if mt.id in by_id and by_id[mt.id].found else "-")]
                   for mt in survivors[:60]], [0.07, 0.08, 0.35, 0.5])
    doc.heading(tr("Kaynak kod"))
    doc.code(source)
    if a.test_code:
        doc.heading(tr("Üretilen testler"))
        doc.code(a.test_code, max_lines=250)
    return doc.finish()


# ---------------------------------------------------------------------------
# Toplu değerlendirme: PDF
# ---------------------------------------------------------------------------
def render_batch_pdf(summary: dict, df: pd.DataFrame) -> bytes:
    s = summary
    doc = PdfDoc(f"CoverQ · {s['dataset']}", f"CoverQ v{__version__} · {s['dataset']}")
    doc.title(s["dataset"], f"{tr('CoverQ toplu değerlendirme raporu · {n} örnek · {d} sn işlem süresi', n=s['samples'], d=s['duration'])} · {tr(s['role'])} · {_now()}")
    doc.kpis([(tr("Ortalama cover rate"), f"%{s['cover_rate']:.1f}", s["cover_rate"]),
              (tr("Dal kapsamı"), f"%{s['branch_rate']:.1f}", s["branch_rate"]),
              ("Mutation score", f"%{s['mutation_score']:.1f}", s["mutation_score"]),
              ("Compilation rate", f"%{s['compilation_rate']:.0f}", s["compilation_rate"]),
              (tr("Örnek"), f"{s['ok']} / {s['samples']}", 100 * s["ok"] / max(1, s["samples"])),
              (tr("Geçen test oranı"), f"%{s['test_pass_rate']:.0f}", s["test_pass_rate"]),
              (tr("RL test (ort.)"), str(s["rl_tests_avg"]), None),
              (tr("Rastgele test (ort.)"), str(s["random_tests_avg"]), None)])
    doc.heading(tr("Sonuçların yorumu"))
    for title, text in interpret_batch(s):
        doc.paragraph(text, bold_lead=title)
    evaluated = df[df["rl_tests"] > 0]
    if len(evaluated):
        doc.heading(tr("Cover rate dağılımı"))
        bins = [(0, 50, "<%50"), (50, 70, "%50-70"), (70, 90, "%70-90"), (90, 100, "%90-99"),
                (100, 101, "%100")]
        counts = [int(((evaluated["cover_rate"] >= lo) & (evaluated["cover_rate"] < hi)).sum())
                  for lo, hi, _ in bins]
        top = max(counts) or 1
        doc.bars([(label, 100 * c / top, str(c)) for (_, _, label), c in zip(bins, counts)])
        doc.heading(tr("En düşük kapsamlı örnekler"))
        worst = evaluated.sort_values(["cover_rate", "mutation_score"]).head(15)
        doc.table([tr("Örnek"), tr("Maks. CC"), "RL test", "Cover rate", "Mutation score"],
                  [[r.sample_id, r.cc_max, r.rl_tests, f"%{r.cover_rate:.0f}",
                    f"%{r.mutation_score:.0f}"] for r in worst.itertuples()],
                  [0.44, 0.12, 0.12, 0.16, 0.16])
    doc.heading(tr("Tüm örnekler"))
    doc.table([tr("Örnek"), tr("Durum"), "RL", "Cover %", tr("Dal %"), "Mutation %"],
              [[r.sample_id, r.status, r.rl_tests, f"{r.cover_rate:.0f}", f"{r.branch_rate:.0f}",
                f"{r.mutation_score:.0f}"] for r in df.head(400).itertuples()],
              [0.42, 0.14, 0.08, 0.12, 0.12, 0.12], size=7)
    return doc.finish()
