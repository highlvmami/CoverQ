"""Ek paket gerektirmeyen PDF çıktısı (matplotlib ``PdfPages``).

A4 sayfaya başlık, paragraf, KPI kartları, çubuk, tablo ve kod bloğu yazan küçük
bir yardımcı. Sayfa dolunca yenisine geçer. Türkçe karakterler DejaVu Sans ile
sorunsuz basılır.
"""
from __future__ import annotations

import io
import re
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ACCENT = "#3B5BDB"
WARN = "#E8590C"
GREY = "#8C93A3"
INK = "#1B1F2A"
MUTED = "#5B6272"
LINE = "#E3E6EE"
TRACK = "#E8EBF3"

W, H = 8.27, 11.69          # A4 (inç)
MARGIN = 0.6


def plain(text: str) -> str:
    """Markdown kalın/kod işaretlerini atar."""
    return re.sub(r"\*\*|`", "", str(text))


class PdfDoc:
    def __init__(self, title: str, footer: str = "") -> None:
        # Geç içe aktarma: PDF arka ucu yoksa yalnızca PDF düğmesi hata verir, uygulama açılır
        from matplotlib.backends.backend_pdf import PdfPages
        self.buf = io.BytesIO()
        self.pdf = PdfPages(self.buf, metadata={"Title": title, "Creator": "CoverQ"})
        self.footer = footer
        self.page_no = 0
        self.fig = None
        self.y = 0.0
        self._new_page()

    # --- sayfa ---------------------------------------------------------------
    def _new_page(self) -> None:
        if self.fig is not None:
            self._close_page()
        self.page_no += 1
        self.fig = plt.figure(figsize=(W, H))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(0, H)
        self.ax.axis("off")
        self.y = H - MARGIN

    def _close_page(self) -> None:
        self.ax.text(W / 2, 0.35, f"{self.footer}  ·  {self.page_no}", ha="center",
                     fontsize=7, color=MUTED)
        self.pdf.savefig(self.fig)
        plt.close(self.fig)

    def need(self, height: float) -> None:
        if self.y - height < MARGIN + 0.3:
            self._new_page()

    def space(self, h: float = 0.15) -> None:
        self.y -= h

    # --- içerik ---------------------------------------------------------------
    def title(self, text: str, sub: str = "") -> None:
        self.ax.text(MARGIN, self.y - 0.3, plain(text), fontsize=20, fontweight="bold",
                     color=INK, va="baseline")
        self.y -= 0.45
        if sub:
            self.ax.text(MARGIN, self.y - 0.1, plain(sub), fontsize=9, color=MUTED,
                         va="top")
            self.y -= 0.3
        self.space(0.1)

    def heading(self, text: str) -> None:
        self.need(0.6)
        self.space(0.1)
        self.ax.text(MARGIN, self.y - 0.2, plain(text), fontsize=13, fontweight="bold",
                     color=INK, va="baseline")
        self.ax.plot([MARGIN, W - MARGIN], [self.y - 0.3] * 2, color=LINE, lw=0.8)
        self.y -= 0.45

    def paragraph(self, text: str, bold_lead: str = "", size: float = 9.5,
                  color: str = INK) -> None:
        width = int((W - 2 * MARGIN) * 72 / (size * 0.53))
        body = (f"{plain(bold_lead)}. " if bold_lead else "") + plain(text)
        lines = textwrap.wrap(body, width) or [""]
        step = size / 72 * 1.45
        for i, line in enumerate(lines):
            self.need(step)
            if i == 0 and bold_lead:
                lead = f"{plain(bold_lead)}."
                t = self.ax.text(MARGIN, self.y - step, lead, fontsize=size,
                                 fontweight="bold", color=color)
                rest = line[len(lead):]
                self.ax.annotate(rest, xycoords=t, xy=(1, 0), fontsize=size, color=color,
                                 va="bottom")
            else:
                self.ax.text(MARGIN, self.y - step, line, fontsize=size, color=color)
            self.y -= step
        self.space(0.08)

    def _bar(self, x: float, y: float, w: float, pct: float | None, color: str) -> None:
        if pct is None:
            return
        self.ax.add_patch(FancyBboxPatch((x, y), w, 0.05, boxstyle="round,pad=0,rounding_size=0.025",
                                         fc=TRACK, ec="none"))
        filled = w * max(0.0, min(100.0, pct)) / 100
        if filled > 0:
            self.ax.add_patch(FancyBboxPatch((x, y), filled, 0.05,
                                             boxstyle="round,pad=0,rounding_size=0.025",
                                             fc=color, ec="none"))

    def kpis(self, items: list[tuple[str, str, float | None]], color: str = ACCENT) -> None:
        """(etiket, değer, yüzde) kartları; satır başına en fazla 4."""
        for start in range(0, len(items), 4):
            row = items[start:start + 4]
            self.need(1.0)
            gap = 0.15
            w = (W - 2 * MARGIN - gap * 3) / 4
            for i, (label, value, pct) in enumerate(row):
                x = MARGIN + i * (w + gap)
                self.ax.add_patch(FancyBboxPatch((x, self.y - 0.9), w, 0.85,
                                                 boxstyle="round,pad=0,rounding_size=0.08",
                                                 fc="white", ec=LINE, lw=0.8))
                self.ax.text(x + 0.12, self.y - 0.22, plain(label), fontsize=8, color=MUTED)
                self.ax.text(x + 0.12, self.y - 0.56, plain(value), fontsize=15,
                             fontweight="bold", color=INK)
                c = color if pct is None or pct >= 60 else WARN
                self._bar(x + 0.12, self.y - 0.78, w - 0.24, pct, c)
            self.y -= 1.0

    def bars(self, items: list[tuple[str, float, str]], suffix: str = "%") -> None:
        """Yatay çubuklar: (etiket, 0-100 değer, metin)."""
        for label, value, text in items:
            self.need(0.28)
            self.ax.text(MARGIN, self.y - 0.2, plain(label), fontsize=9, color=INK)
            self._bar(MARGIN + 2.4, self.y - 0.2, W - 2 * MARGIN - 4.4, value,
                      ACCENT if value >= 60 else WARN)
            self.ax.text(W - MARGIN, self.y - 0.2, plain(text), fontsize=9, color=INK,
                         ha="right")
            self.y -= 0.28

    def table(self, header: list[str], rows: list[list], widths: list[float] | None = None,
              size: float = 8) -> None:
        total = W - 2 * MARGIN
        widths = widths or [1 / len(header)] * len(header)
        xs = [MARGIN]
        for w in widths[:-1]:
            xs.append(xs[-1] + w * total)
        step = size / 72 * 1.9

        def line(cells, bold=False, color=INK):
            self.need(step)
            for x, w, cell in zip(xs, widths, cells):
                limit = max(4, int(w * total * 72 / (size * 0.56)))
                text = plain("-" if cell is None else cell)
                text = text if len(text) <= limit else text[:limit - 1] + "…"
                self.ax.text(x + 0.03, self.y - step * 0.7, text, fontsize=size, color=color,
                             fontweight="bold" if bold else "normal")
            self.ax.plot([MARGIN, W - MARGIN], [self.y - step] * 2, color=LINE, lw=0.5)
            self.y -= step

        line(header, bold=True, color=MUTED)
        for r in rows:
            line(r)
        self.space(0.1)

    def code(self, text: str, size: float = 7.2, max_lines: int = 400) -> None:
        step = size / 72 * 1.35
        lines = text.splitlines()
        cut = len(lines) > max_lines
        width = int((W - 2 * MARGIN - 0.2) * 72 / (size * 0.6))
        for raw in lines[:max_lines]:
            for part in textwrap.wrap(raw, width, drop_whitespace=False) or [""]:
                self.need(step)
                self.ax.add_patch(plt.Rectangle((MARGIN, self.y - step), W - 2 * MARGIN, step,
                                                fc="#F6F7FB", ec="none"))
                self.ax.text(MARGIN + 0.1, self.y - step * 0.78, part, fontsize=size,
                             family="monospace", color=INK)
                self.y -= step
        if cut:
            self.paragraph(f"... (+{len(lines) - max_lines})", size=7, color=MUTED)
        self.space(0.1)

    def image(self, fig, height: float) -> None:
        """Bir matplotlib figürünü sayfaya gömer (genişlik sayfa kadar)."""
        self.need(height)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        img = plt.imread(buf)
        h, w = img.shape[:2]
        width = min(W - 2 * MARGIN, height * w / h)
        x = (W - width) / 2
        self.ax.imshow(img, extent=(x, x + width, self.y - height, self.y), aspect="auto")
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(0, H)
        self.y -= height + 0.1

    def finish(self) -> bytes:
        self._close_page()
        self.fig = None
        self.pdf.close()
        return self.buf.getvalue()
