"""Arayüz tasarımı: açık panel teması, KPI kartları ve adım kutusu."""
from __future__ import annotations

import html

import matplotlib as mpl
import streamlit as st

ACCENT = "#3B5BDB"     # kapsanan / öldürülen
WARN = "#E8590C"       # kaçırılan / hayatta kalan
GREY = "#8C93A3"
INK = "#1B1F2A"
MUTED = "#5B6272"
LINE = "#E3E6EE"

_CSS = f"""
<style>
.block-container {{ padding-top: 1.6rem; max-width: 1400px; }}
h1, h2, h3 {{ letter-spacing: -0.3px; }}
[data-testid="stMetric"] label p {{ color: {MUTED}; font-size: 13px; font-weight: 500; }}
[data-testid="stMetricValue"] {{ font-family: 'Space Grotesk', sans-serif; font-weight: 600; }}
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [data-testid="stMetric"]),
.cq-card {{ background: #FFFFFF; }}
[data-testid="stTabs"] button[role="tab"] p {{ font-size: 15px; }}
[data-testid="stTabs"] [aria-selected="true"] p {{ color: {ACCENT}; font-weight: 600; }}
.cq-bar {{ height: 8px; border-radius: 99px; background: #EDEFF5; overflow: hidden; margin: 2px 0 4px; }}
.cq-bar > span {{ display: block; height: 100%; border-radius: 99px; }}
.cq-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px;
           margin-bottom: 6px; }}
.cq-logo {{ width: 38px; height: 38px; border-radius: 10px; background: {ACCENT};
           display: flex; align-items: center; justify-content: center; }}
.cq-brand {{ font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 26px;
            color: {INK}; letter-spacing: -0.4px; }}
.cq-crumb {{ font-size: 14px; color: {MUTED}; }}
.cq-crumb b {{ color: {INK}; font-weight: 600; }}
.cq-sub {{ color: {MUTED}; font-size: 14px; margin: -2px 0 14px; }}
.cq-steps {{ border: 1px solid {LINE}; border-radius: 12px; padding: 14px 14px 10px;
            background: #F6F7FB; }}
.cq-steps h4 {{ margin: 0 0 4px; font-size: 13px; font-weight: 600; color: {INK}; }}
.cq-steps .cq-count {{ font-size: 12px; color: {MUTED}; margin-bottom: 8px; }}
.cq-step {{ display: flex; align-items: center; gap: 8px; font-size: 13px; color: #3A4152;
           padding: 3px 0; }}
.cq-dot {{ width: 18px; height: 18px; border-radius: 50%; font-size: 11px; flex: none;
          display: flex; align-items: center; justify-content: center; }}
.cq-dot.done {{ background: {ACCENT}; color: #FFF; }}
.cq-dot.todo {{ border: 1.5px solid #C5CAD6; color: transparent; }}
</style>
"""

_LOGO = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
         'stroke-width="2.4" stroke-linecap="round" aria-hidden="true">'
         '<circle cx="11" cy="11" r="7"></circle><path d="M16 16l4 4"></path></svg>')


def apply_theme() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
    mpl.rcParams.update({
        "axes.edgecolor": "#C5CAD6", "axes.labelcolor": MUTED, "xtick.color": MUTED,
        "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
        "axes.prop_cycle": mpl.cycler(color=[ACCENT, WARN, GREY, "#0E7C86"]),
        "font.size": 10, "axes.titlesize": 11, "axes.titleweight": "bold",
    })


def header(crumb: str | None, subtitle: str) -> None:
    crumb_html = ""
    if crumb:
        parts = [html.escape(p) for p in crumb.split("/", 1)]
        crumb_html = (f'<span class="cq-crumb">{parts[0]} / <b>{parts[1]}</b></span>'
                      if len(parts) == 2 else f'<span class="cq-crumb"><b>{parts[0]}</b></span>')
    st.markdown(f'<div class="cq-head"><div class="cq-logo">{_LOGO}</div>'
                f'<span class="cq-brand">CoverQ</span>{crumb_html}</div>'
                f'<div class="cq-sub">{html.escape(subtitle)}</div>', unsafe_allow_html=True)


def bar_html(pct: float, color: str = ACCENT) -> str:
    pct = max(0.0, min(100.0, pct))
    return f'<div class="cq-bar"><span style="width:{pct:.1f}%;background:{color}"></span></div>'


def kpi(col, label: str, value, pct: float | None = None, delta=None,
        color: str = ACCENT, delta_color: str = "normal", help: str | None = None) -> None:
    """Çerçeveli KPI kartı: değer ve isteğe bağlı ilerleme çubuğu (0-100)."""
    card = col.container(border=True)
    card.metric(label, value, delta, delta_color=delta_color, help=help)
    # Çubuğu olmayan kartlara da aynı yükseklikte boşluk konur; satırdaki kartlar hizalı kalır.
    card.markdown(bar_html(pct, color) if pct is not None
                  else '<div class="cq-bar" style="visibility:hidden"></div>',
                  unsafe_allow_html=True)


def steps(items: list[tuple[str, bool]]) -> str:
    done = sum(1 for _, ok in items if ok)
    rows = "".join(
        f'<div class="cq-step"><span class="cq-dot {"done" if ok else "todo"}">✓</span>'
        f'{html.escape(name)}</div>' for name, ok in items)
    return (f'<div class="cq-steps"><h4>Analiz adımları</h4>'
            f'<div class="cq-count">{done} / {len(items)} tamamlandı</div>'
            f'{bar_html(100 * done / len(items))}{rows}</div>')
