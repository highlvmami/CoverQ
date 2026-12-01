"""Arayüz tasarımı: açık/koyu panel teması, KPI kartları ve adım kutusu."""
from __future__ import annotations

import html

import matplotlib as mpl
import streamlit as st

from core.i18n import tr
from core.settings import FONT_SIZES

ACCENT = "#3B5BDB"     # kapsanan / öldürülen
WARN = "#E8590C"       # kaçırılan / hayatta kalan
GREY = "#8C93A3"

LIGHT = {"bg": "#F6F7FB", "card": "#FFFFFF", "ink": "#1B1F2A", "muted": "#5B6272",
         "line": "#E3E6EE", "track": "#EDEFF5", "soft": "#F6F7FB", "sidebar": "#FFFFFF",
         "secondary": "#EEF1FD", "todo": "#C5CAD6", "step": "#3A4152", "empty": "#E8EBF3"}
DARK = {"bg": "#0F1219", "card": "#171B24", "ink": "#E6E8EF", "muted": "#9AA1B2",
        "line": "#2A303D", "track": "#262C38", "soft": "#141821", "sidebar": "#141821",
        "secondary": "#1E2433", "todo": "#4A5263", "step": "#C9CEDA", "empty": "#262C38"}

# Geriye dönük uyumluluk: açık temanın renkleri
INK, MUTED, LINE = LIGHT["ink"], LIGHT["muted"], LIGHT["line"]

_current = dict(LIGHT)


def palette() -> dict[str, str]:
    """Etkin temanın renkleri."""
    return _current


def _css(p: dict[str, str]) -> str:
    return f"""
<style>
.block-container {{ padding-top: 1.6rem; max-width: 1400px; }}
h1, h2, h3 {{ letter-spacing: -0.3px; }}
[data-testid="stMetric"] label p {{ color: {p["muted"]}; font-size: 13px; font-weight: 500; }}
[data-testid="stMetricValue"] {{ font-family: 'Space Grotesk', sans-serif; font-weight: 600; }}
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div > [data-testid="stMetric"]),
.cq-card {{ background: {p["card"]}; }}
[data-testid="stTabs"] button[role="tab"] p {{ font-size: 15px; }}
[data-testid="stTabs"] [aria-selected="true"] p {{ color: {ACCENT}; font-weight: 600; }}
.cq-bar {{ height: 8px; border-radius: 99px; background: {p["track"]}; overflow: hidden;
          margin: 2px 0 4px; }}
.cq-bar > span {{ display: block; height: 100%; border-radius: 99px; }}
.cq-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px 18px;
           margin-bottom: 6px; }}
.cq-logo {{ width: 38px; height: 38px; border-radius: 10px; background: {ACCENT};
           display: flex; align-items: center; justify-content: center; }}
.cq-brand {{ font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 26px;
            color: {p["ink"]}; letter-spacing: -0.4px; }}
.cq-crumb {{ font-size: 14px; color: {p["muted"]}; }}
.cq-crumb b {{ color: {p["ink"]}; font-weight: 600; }}
.cq-sub {{ color: {p["muted"]}; font-size: 14px; margin: -2px 0 14px; }}
.cq-steps {{ border: 1px solid {p["line"]}; border-radius: 12px; padding: 14px 14px 10px;
            background: {p["soft"]}; }}
.cq-steps h4 {{ margin: 0 0 4px; font-size: 13px; font-weight: 600; color: {p["ink"]}; }}
.cq-steps .cq-count {{ font-size: 12px; color: {p["muted"]}; margin-bottom: 8px; }}
.cq-step {{ display: flex; align-items: center; gap: 8px; font-size: 13px; color: {p["step"]};
           padding: 3px 0; }}
.cq-dot {{ width: 18px; height: 18px; border-radius: 50%; font-size: 11px; flex: none;
          display: flex; align-items: center; justify-content: center; }}
.cq-dot.done {{ background: {ACCENT}; color: #FFF; }}
.cq-dot.todo {{ border: 1.5px solid {p["todo"]}; color: transparent; }}
.cq-muted {{ color: {p["muted"]}; }}
/* Ayarlar düğmesi kenar çubuğunun en altında durur */
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]:has(> .st-key-cq_settings_open) {{
    min-height: calc(100vh - 7.5rem); }}
.st-key-cq_settings_open {{ margin-top: auto; position: sticky; bottom: 0; padding: 10px 0 6px;
                          background: {p["sidebar"]}; z-index: 5; }}
.cq-about td {{ padding: 4px 14px 4px 0; }}
.cq-about td:first-child {{ color: {p["muted"]}; }}
</style>
"""


_LOGO = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
         'stroke-width="2.4" stroke-linecap="round" aria-hidden="true">'
         '<circle cx="11" cy="11" r="7"></circle><path d="M16 16l4 4"></path></svg>')


def streamlit_theme(dark: bool, font_size: str) -> dict[str, object]:
    """Streamlit tema seçenekleri (``.streamlit/config.toml`` ile aynı anahtarlar)."""
    p = DARK if dark else LIGHT
    return {
        "theme.base": "dark" if dark else "light",
        "theme.backgroundColor": p["bg"],
        "theme.secondaryBackgroundColor": p["secondary"],
        "theme.textColor": p["ink"],
        "theme.borderColor": p["line"],
        "theme.baseFontSize": FONT_SIZES.get(font_size, 16),
        "theme.sidebar.backgroundColor": p["sidebar"],
        "theme.sidebar.secondaryBackgroundColor": p["soft"],
    }


def sync_streamlit_theme(dark: bool, font_size: str) -> bool:
    """Tema seçeneklerini Streamlit yapılandırmasına yazar.

    Bir değer değiştiyse ``True`` döner: yeni tema tarayıcıya bir sonraki çalıştırmada
    gönderildiği için çağıran sayfayı yeniden çalıştırmalıdır.
    """
    from streamlit import config as st_config
    changed = False
    for key, value in streamlit_theme(dark, font_size).items():
        try:
            if st_config.get_option(key) != value:
                st_config.set_option(key, value)
                changed = True
        except Exception:  # noqa: BLE001 - eski Streamlit sürümünde olmayan seçenek
            continue
    return changed


def apply_theme(dark: bool = False) -> None:
    global _current
    _current = dict(DARK if dark else LIGHT)
    p = _current
    st.markdown(_css(p), unsafe_allow_html=True)
    mpl.rcParams.update({
        "figure.facecolor": "none", "axes.facecolor": "none", "savefig.facecolor": "none",
        "axes.edgecolor": p["todo"], "axes.labelcolor": p["muted"], "xtick.color": p["muted"],
        "ytick.color": p["muted"], "text.color": p["ink"],
        "axes.spines.top": False, "axes.spines.right": False,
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
    return (f'<div class="cq-steps"><h4>{html.escape(tr("Analiz adımları"))}</h4>'
            f'<div class="cq-count">'
            f'{html.escape(tr("{done} / {total} tamamlandı", done=done, total=len(items)))}</div>'
            f'{bar_html(100 * done / len(items))}{rows}</div>')
