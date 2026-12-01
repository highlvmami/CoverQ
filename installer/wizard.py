"""CoverQ kurulum sihirbazı (tkinter).

Adımlar: Hoş geldiniz -> Kurulum konumu -> Kurulum (indirme + dosya listesi) -> Tamamlandı.
İş arka planda bir iş parçacığında yürür; arayüz bir kuyruktan güncellenir.
"""
from __future__ import annotations

import os
import queue
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from installer import core

ACCENT = "#3B5BDB"
ACCENT_DARK = "#2F4AC0"
BG = "#FFFFFF"
SIDE = "#1E2A5A"
TEXT = "#1B1F2A"
MUTED = "#5B6272"
OK = "#2B8A3E"
FONT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
STEPS = ["Hoş geldiniz", "Kurulum konumu", "Kurulum", "Tamamlandı"]


class Wizard:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.events: queue.Queue = queue.Queue()
        self.cancel = threading.Event()
        self.release: core.ReleaseInfo | None = None
        self.report: core.InstallReport | None = None
        self.busy = False
        self.step = 0
        self.target = tk.StringVar(value=str(core.default_target()))
        self.want_desktop = tk.BooleanVar(value=True)
        self.want_start = tk.BooleanVar(value=True)
        self.want_launch = tk.BooleanVar(value=True)
        self.filter_text = tk.StringVar()
        self.filter_text.trace_add("write", lambda *_: self._apply_filter())
        self._build()
        self._show(0)
        threading.Thread(target=self._fetch_release, daemon=True).start()
        self.root.after(80, self._poll)

    # ------------------------------------------------------------------ iskelet
    def _build(self) -> None:
        r = self.root
        r.title("CoverQ Kurulum Sihirbazı")
        r.geometry("880x600")
        r.minsize(820, 560)
        r.configure(bg=BG)
        r.protocol("WM_DELETE_WINDOW", self._on_close)
        style = ttk.Style(r)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        else:
            style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT, font=(FONT, 10))
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Title.TLabel", font=(FONT, 17, "bold"))
        style.configure("H.TLabel", font=(FONT, 10, "bold"))
        style.configure("Big.TLabel", font=(FONT, 20, "bold"), foreground=ACCENT)
        style.configure("TCheckbutton", background=BG, font=(FONT, 10))
        style.configure("Accent.Horizontal.TProgressbar", troughcolor="#E3E6EE",
                        background=ACCENT, bordercolor="#E3E6EE", thickness=10)
        style.configure("Treeview", font=(FONT, 9), rowheight=22)
        style.configure("Treeview.Heading", font=(FONT, 9, "bold"))

        side = tk.Frame(r, bg=SIDE, width=210)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = tk.Canvas(side, width=56, height=56, bg=SIDE, highlightthickness=0)
        logo.create_rectangle(0, 0, 56, 56, fill=ACCENT, outline=ACCENT)
        logo.create_oval(13, 12, 37, 36, outline="white", width=4)
        logo.create_line(34, 33, 44, 43, fill="white", width=5, capstyle="round")
        logo.pack(anchor="w", padx=24, pady=(28, 10))
        tk.Label(side, text="CoverQ", bg=SIDE, fg="white", font=(FONT, 18, "bold")).pack(
            anchor="w", padx=24)
        tk.Label(side, text="Kurulum Sihirbazı", bg=SIDE, fg="#AFC0FF",
                 font=(FONT, 10)).pack(anchor="w", padx=24, pady=(0, 26))
        self.step_labels = []
        for i, name in enumerate(STEPS):
            lab = tk.Label(side, text=f"  {i + 1}   {name}", bg=SIDE, fg="#8C9AD0",
                           font=(FONT, 10), anchor="w")
            lab.pack(fill="x", padx=14, pady=3, ipady=5)
            self.step_labels.append(lab)
        self.side_version = tk.Label(side, text="", bg=SIDE, fg="#8C9AD0", font=(FONT, 9),
                                     justify="left")
        self.side_version.pack(side="bottom", anchor="w", padx=24, pady=20)

        main = tk.Frame(r, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        bar = tk.Frame(main, bg="#F6F7FB", height=58)
        bar.pack(side="bottom", fill="x")
        tk.Frame(main, bg="#E3E6EE", height=1).pack(side="bottom", fill="x")
        self.btn_cancel = ttk.Button(bar, text="İptal", command=self._on_close)
        self.btn_cancel.pack(side="right", padx=(6, 20), pady=14)
        self.btn_next = ttk.Button(bar, text="İleri  ›", command=self._next)
        self.btn_next.pack(side="right", padx=6, pady=14)
        self.btn_back = ttk.Button(bar, text="‹  Geri", command=self._back)
        self.btn_back.pack(side="right", padx=6, pady=14)

        self.body = ttk.Frame(main, padding=(30, 26, 30, 12))
        self.body.pack(fill="both", expand=True)
        self.pages = [self._page_welcome(), self._page_location(), self._page_install(),
                      self._page_done()]

    def _page(self, title: str, subtitle: str) -> ttk.Frame:
        page = ttk.Frame(self.body)
        ttk.Label(page, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(page, text=subtitle, style="Muted.TLabel", wraplength=600,
                  justify="left").pack(anchor="w", pady=(4, 18))
        return page

    # ------------------------------------------------------------------ sayfalar
    def _page_welcome(self) -> ttk.Frame:
        page = self._page("CoverQ kurulumuna hoş geldiniz",
                          "Sihirbaz CoverQ'nun en güncel sürümünü GitHub'dan indirip "
                          "bilgisayarınıza kuracak. Kurulum yönetici izni gerektirmez.")
        card = tk.Frame(page, bg="#F6F7FB", highlightbackground="#E3E6EE",
                        highlightthickness=1)
        card.pack(fill="x", pady=(0, 18))
        self.release_label = tk.Label(card, text="Son sürüm bilgisi alınıyor...", bg="#F6F7FB",
                                      fg=TEXT, font=(FONT, 11, "bold"), anchor="w")
        self.release_label.pack(fill="x", padx=16, pady=(14, 2))
        self.release_detail = tk.Label(card, text="", bg="#F6F7FB", fg=MUTED, font=(FONT, 10),
                                       anchor="w", justify="left")
        self.release_detail.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Label(page, text="Kurulacaklar", style="H.TLabel").pack(anchor="w", pady=(0, 6))
        for line in ("CoverQ masaüstü uygulaması (Python kurulumu gerekmez)",
                     "Test üretimi, coverage, mutation ve metrik araçları",
                     "Masaüstü ve Başlat menüsü kısayolları (isteğe bağlı)",
                     "Açılışta otomatik güncelleme"):
            ttk.Label(page, text=f"•  {line}").pack(anchor="w", pady=1)
        return page

    def _page_location(self) -> ttk.Frame:
        page = self._page("Kurulum konumu",
                          "CoverQ aşağıdaki klasöre kurulacak. Varsayılan klasör kullanıcıya "
                          "özeldir; otomatik güncelleme için yazma izni gerekir.")
        row = ttk.Frame(page)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.target, font=(FONT, 10)).pack(
            side="left", fill="x", expand=True, ipady=3)
        ttk.Button(row, text="Gözat...", command=self._browse).pack(side="left", padx=(8, 0))
        self.space_label = ttk.Label(page, text="", style="Muted.TLabel")
        self.space_label.pack(anchor="w", pady=(8, 18))
        self.target.trace_add("write", lambda *_: self._update_space())
        ttk.Label(page, text="Seçenekler", style="H.TLabel").pack(anchor="w", pady=(0, 6))
        ttk.Checkbutton(page, text="Masaüstüne kısayol oluştur",
                        variable=self.want_desktop).pack(anchor="w", pady=2)
        ttk.Checkbutton(page, text="Başlat menüsüne ekle",
                        variable=self.want_start).pack(anchor="w", pady=2)
        return page

    def _page_install(self) -> ttk.Frame:
        page = self._page("Kuruluyor", "Paket indiriliyor ve dosyalar tek tek açılıyor.")
        self.install_title = page.winfo_children()[0]
        grid = ttk.Frame(page)
        grid.pack(fill="x")
        self.phase_labels = {}
        for col, (key, text) in enumerate((("download", "1. İndirme"),
                                           ("extract", "2. Dosyaları açma"),
                                           ("finish", "3. Kısayollar ve kayıt"))):
            lab = ttk.Label(grid, text="○  " + text, style="Muted.TLabel")
            lab.grid(row=0, column=col, sticky="w", padx=(0, 26))
            self.phase_labels[key] = lab
        self.progress = ttk.Progressbar(page, style="Accent.Horizontal.TProgressbar",
                                        maximum=1000)
        self.progress.pack(fill="x", pady=(12, 4))
        self.status = ttk.Label(page, text="Hazırlanıyor...")
        self.status.pack(anchor="w")
        self.substatus = ttk.Label(page, text="", style="Muted.TLabel")
        self.substatus.pack(anchor="w", pady=(0, 10))

        head = ttk.Frame(page)
        head.pack(fill="x")
        self.list_title = ttk.Label(head, text="İndirilen dosyalar", style="H.TLabel")
        self.list_title.pack(side="left")
        ttk.Entry(head, textvariable=self.filter_text, width=26).pack(side="right")
        ttk.Label(head, text="Ara:", style="Muted.TLabel").pack(side="right", padx=4)
        frame = ttk.Frame(page)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("name", "folder", "kind", "size", "packed")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=9)
        for col, text, width, anchor in (("name", "Dosya", 160, "w"),
                                         ("folder", "Klasör", 180, "w"),
                                         ("kind", "Tür", 95, "w"),
                                         ("size", "Boyut", 70, "e"),
                                         ("packed", "Sıkıştırılmış", 80, "e")):
            self.tree.heading(col, text=text, command=lambda c=col: self._sort(c))
            self.tree.column(col, width=width, anchor=anchor, stretch=col in ("name", "folder"))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.tag_configure("odd", background="#F8F9FC")
        self.sort_desc = False
        return page

    def _page_done(self) -> ttk.Frame:
        page = self._page("Kurulum tamamlandı", "")
        self.done_sub = page.winfo_children()[1]
        stats = ttk.Frame(page)
        stats.pack(fill="x", pady=(0, 14))
        self.stat_values = []
        for i, title in enumerate(("Sürüm", "Dosya", "Kurulu boyut", "Süre")):
            box = tk.Frame(stats, bg="#F6F7FB", highlightbackground="#E3E6EE",
                           highlightthickness=1)
            box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            stats.columnconfigure(i, weight=1)
            tk.Label(box, text=title, bg="#F6F7FB", fg=MUTED, font=(FONT, 9)).pack(
                anchor="w", padx=12, pady=(10, 0))
            value = tk.Label(box, text="-", bg="#F6F7FB", fg=ACCENT, font=(FONT, 16, "bold"))
            value.pack(anchor="w", padx=12, pady=(0, 10))
            self.stat_values.append(value)
        ttk.Label(page, text="Türlere göre dağılım", style="H.TLabel").pack(anchor="w")
        frame = ttk.Frame(page)
        frame.pack(fill="x", pady=(6, 12))
        self.kind_tree = ttk.Treeview(frame, columns=("kind", "count", "size", "share"),
                                      show="headings", height=6)
        for col, text, width, anchor in (("kind", "Tür", 200, "w"), ("count", "Dosya", 90, "e"),
                                         ("size", "Boyut", 110, "e"), ("share", "Pay", 90, "e")):
            self.kind_tree.heading(col, text=text)
            self.kind_tree.column(col, width=width, anchor=anchor)
        self.kind_tree.pack(fill="x")
        self.shortcut_label = ttk.Label(page, text="", style="Muted.TLabel", justify="left")
        self.shortcut_label.pack(anchor="w")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(row, text="Bitir'e basınca CoverQ'yu başlat",
                        variable=self.want_launch).pack(side="left")
        ttk.Button(row, text="Kurulum klasörünü aç", command=self._open_folder).pack(
            side="right")
        return page

    # ------------------------------------------------------------------ gezinme
    def _show(self, step: int) -> None:
        for page in self.pages:
            page.pack_forget()
        self.pages[step].pack(fill="both", expand=True)
        self.step = step
        for i, lab in enumerate(self.step_labels):
            if i == step:
                lab.configure(bg=ACCENT, fg="white", font=(FONT, 10, "bold"))
            else:
                lab.configure(bg=SIDE, fg="#C7D2FF" if i < step else "#8C9AD0",
                              font=(FONT, 10))
            lab.configure(text=f"  {'✓' if i < step else i + 1}   {STEPS[i]}")
        self.btn_back.configure(state="normal" if step == 1 else "disabled")
        self.btn_next.configure(text={0: "İleri  ›", 1: "Kur", 2: "İleri  ›", 3: "Bitir"}[step])
        if step == 0:
            self.btn_next.configure(state="normal" if self.release else "disabled")
        elif step == 1:
            self._update_space()
        elif step == 2:
            self.btn_next.configure(state="disabled")
        self.btn_cancel.configure(state="disabled" if step == 3 else "normal")

    def _next(self) -> None:
        if self.step == 0:
            self._show(1)
        elif self.step == 1:
            self._start_install()
        elif self.step == 2:
            self._show(3)
        else:
            if self.want_launch.get() and self.report:
                try:
                    core.launch(Path(self.report.target))
                except OSError as exc:
                    messagebox.showerror("CoverQ", f"Uygulama başlatılamadı: {exc}")
            self.root.destroy()

    def _back(self) -> None:
        if self.step == 1:
            self._show(0)
        elif self.step == 2 and not self.busy:
            self.status.configure(foreground=TEXT)
            self._show(1)

    def _on_close(self) -> None:
        if self.busy:
            if messagebox.askyesno("Kurulumu iptal et", "Kurulum sürüyor. İptal edilsin mi?"):
                self.cancel.set()
            return
        self.root.destroy()

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.target.get(),
                                         title="Kurulum klasörünü seçin")
        if chosen:
            path = Path(chosen)
            if path.name.lower() != core.APP_NAME.lower():
                path = path / core.APP_NAME
            self.target.set(str(path))

    def _update_space(self) -> None:
        need = self.release.size * 3 if self.release else 0
        free = core.free_space(Path(self.target.get() or "."))
        text = f"Boş alan: {core.human_size(free)}"
        if need:
            text += f"   ·   Gereken yaklaşık: {core.human_size(need)}"
        current = core.installed_version(Path(self.target.get()))
        if current:
            text += f"   ·   Bu klasörde v{current} kurulu, üzerine yazılacak"
        self.space_label.configure(text=text)

    def _open_folder(self) -> None:
        if self.report and os.name == "nt":
            os.startfile(self.report.target)  # noqa: S606 - kullanıcının kendi klasörü

    # ------------------------------------------------------------------ arka plan
    def _fetch_release(self) -> None:
        try:
            self.events.put(("release", core.latest_release()))
        except Exception as exc:  # noqa: BLE001
            self.events.put(("release_error", str(exc)))

    def _start_install(self) -> None:
        target = Path(self.target.get()).expanduser()
        if not self.target.get().strip():
            messagebox.showwarning("Kurulum konumu", "Bir klasör seçin.")
            return
        if core.app_running():
            messagebox.showwarning("CoverQ açık", "Kuruluma devam etmeden önce CoverQ'yu "
                                                  "kapatın.")
            return
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".yazma_denemesi"
            probe.write_text("x")
            probe.unlink()
        except OSError as exc:
            messagebox.showerror("Kurulum konumu", f"Bu klasöre yazılamıyor:\n{exc}")
            return
        self.busy = True
        self.cancel.clear()
        self.tree.delete(*self.tree.get_children())
        self.rows: list[core.FileEntry] = []
        self._show(2)
        args = (target, self.want_desktop.get(), self.want_start.get())
        threading.Thread(target=self._worker, args=args, daemon=True).start()

    def _worker(self, target: Path, desktop: bool, start: bool) -> None:
        put = self.events.put
        work = Path(tempfile.mkdtemp(prefix="coverq_setup_"))
        try:
            report = core.install(
                self.release, target, work,
                on_progress=lambda d, t, s: put(("download", (d, t, s))),
                on_file=lambda e, i, n: put(("file", (e, i, n))),
                on_phase=lambda p: put(("phase", p)), cancel=self.cancel)
            put(("phase", "finish"))
            core.finalize(report, desktop, start)
            put(("done", report))
        except core.Cancelled:
            put(("failed", "Kurulum iptal edildi."))
        except Exception as exc:  # noqa: BLE001
            put(("failed", f"{type(exc).__name__}: {exc}"))

    def _poll(self) -> None:
        files: list = []
        try:
            for _ in range(400):
                kind, data = self.events.get_nowait()
                if kind == "file":
                    files.append(data)
                    continue
                if files:
                    self._add_files(files)
                    files = []
                getattr(self, f"_on_{kind}")(data)
        except queue.Empty:
            pass
        if files:
            self._add_files(files)
        self.root.after(80, self._poll)

    # ------------------------------------------------------------------ olaylar
    def _on_release(self, release: core.ReleaseInfo) -> None:
        self.release = release
        self.release_label.configure(text=f"CoverQ v{release.version}")
        detail = f"Yayın tarihi: {release.published}    İndirme boyutu: " \
                 f"{core.human_size(release.size)}"
        current = core.installed_version(Path(self.target.get()))
        if current:
            detail += f"\nBu bilgisayarda kurulu sürüm: v{current}"
        self.release_detail.configure(text=detail)
        self.side_version.configure(text=f"Kurulacak sürüm\nv{release.version}")
        if self.step == 0:
            self.btn_next.configure(state="normal")

    def _on_release_error(self, message: str) -> None:
        self.release_label.configure(text="Sürüm bilgisi alınamadı", fg="#C92A2A")
        self.release_detail.configure(text=f"İnternet bağlantınızı kontrol edin.\n{message}")
        self.btn_next.configure(text="Tekrar dene", state="normal",
                                command=self._retry_release)

    def _retry_release(self) -> None:
        self.btn_next.configure(text="İleri  ›", state="disabled", command=self._next)
        self.release_label.configure(text="Son sürüm bilgisi alınıyor...", fg=TEXT)
        self.release_detail.configure(text="")
        threading.Thread(target=self._fetch_release, daemon=True).start()

    def _on_phase(self, phase: str) -> None:
        if phase == "verify":
            self.status.configure(text="İndirilen paket doğrulanıyor (SHA-256)...")
            self.substatus.configure(text="")
            return
        order = ["download", "extract", "finish"]
        for key, lab in self.phase_labels.items():
            text = lab.cget("text")[3:]
            if order.index(key) < order.index(phase):
                lab.configure(text="✓  " + text, foreground=OK)
            elif key == phase:
                lab.configure(text="●  " + text, foreground=ACCENT)
        if phase == "extract":
            self.progress.configure(value=0)
            self.status.configure(text="Dosyalar açılıyor...")
        elif phase == "finish":
            self.progress.configure(value=1000)
            self.status.configure(text="Kısayollar ve Windows kaydı oluşturuluyor...")
        self.started = time.monotonic()

    def _on_download(self, data) -> None:
        done, total, speed = data
        frac = done / total if total else 0
        self.progress.configure(value=int(1000 * frac))
        self.status.configure(text=f"İndiriliyor: {core.human_size(done)} / "
                                   f"{core.human_size(total)}  (%{100 * frac:.0f})")
        eta = (total - done) / speed if speed and total else 0
        self.substatus.configure(text=f"Hız {core.human_size(speed)}/sn   ·   Kalan süre "
                                      f"{core.human_time(eta)}")

    def _add_files(self, batch) -> None:
        for entry, i, n in batch:
            self.rows.append(entry)
            if self._matches(entry):
                self._insert(entry)
        entry, i, n = batch[-1]
        self.progress.configure(value=int(1000 * i / n))
        self.status.configure(text=f"Açılıyor: {i} / {n} dosya")
        total = sum(e.size for e in self.rows)
        self.substatus.configure(text=f"{entry.path}")
        self.list_title.configure(text=f"İndirilen dosyalar ({len(self.rows)} dosya · "
                                       f"{core.human_size(total)})")
        children = self.tree.get_children()
        if children and not self.filter_text.get():
            self.tree.see(children[-1])

    def _insert(self, e: core.FileEntry) -> None:
        tag = ("odd",) if len(self.tree.get_children()) % 2 else ()
        self.tree.insert("", "end", values=(e.name, e.folder or "(kök)", e.kind,
                                            core.human_size(e.size),
                                            core.human_size(e.compressed)
                                            if e.compressed else "—"), tags=tag)

    def _matches(self, e: core.FileEntry) -> bool:
        q = self.filter_text.get().strip().lower()
        return not q or q in e.path.lower() or q in e.kind.lower()

    def _apply_filter(self, rows=None) -> None:
        self.tree.delete(*self.tree.get_children())
        for e in rows if rows is not None else getattr(self, "rows", []):
            if self._matches(e):
                self._insert(e)

    def _sort(self, col: str) -> None:
        if self.busy:
            return
        keys = {"name": lambda e: e.name.lower(), "folder": lambda e: e.folder.lower(),
                "kind": lambda e: e.kind, "size": lambda e: e.size,
                "packed": lambda e: e.compressed}
        self.sort_desc = not self.sort_desc
        self._apply_filter(sorted(self.rows, key=keys[col], reverse=self.sort_desc))

    def _on_done(self, report: core.InstallReport) -> None:
        self.busy = False
        self.report = report
        for lab in self.phase_labels.values():
            lab.configure(text="✓  " + lab.cget("text")[3:], foreground=OK)
        self.status.configure(text=f"Kurulum tamamlandı: {len(report.files)} dosya, "
                                   f"{core.human_size(report.total_size)}")
        self.substatus.configure(text=f"Klasör: {report.target}   ·   Dosya listesi "
                                      f"{core.MANIFEST} dosyasına kaydedildi.")
        self.install_title.configure(text="Dosyalar kuruldu")
        self.btn_next.configure(state="normal")
        self.btn_cancel.configure(state="disabled")

        seconds = report.download_seconds + report.extract_seconds
        for lab, value in zip(self.stat_values,
                              (f"v{report.version}", f"{len(report.files):,}".replace(",", "."),
                               core.human_size(report.total_size), core.human_time(seconds))):
            lab.configure(text=value)
        self.done_sub.configure(text=f"CoverQ {report.target} klasörüne kuruldu. İndirme "
                                     f"{core.human_size(report.downloaded)} · "
                                     f"{core.human_time(report.download_seconds)}, açma "
                                     f"{core.human_time(report.extract_seconds)}.")
        total = report.total_size or 1
        for kind, count, size in report.by_kind():
            self.kind_tree.insert("", "end", values=(kind, count, core.human_size(size),
                                                     f"%{100 * size / total:.1f}"))
        if report.shortcuts:
            self.shortcut_label.configure(text="Kısayollar:\n" + "\n".join(
                f"   {s}" for s in report.shortcuts))
        else:
            self.shortcut_label.configure(text="Kısayol oluşturulmadı.")

    def _on_failed(self, message: str) -> None:
        self.busy = False
        self.status.configure(text="Kurulum tamamlanamadı", foreground="#C92A2A")
        self.substatus.configure(text=message)
        self.install_title.configure(text="Kurulum başarısız")
        self.btn_next.configure(state="disabled")
        self.btn_back.configure(state="normal")


def main() -> int:
    root = tk.Tk()
    if core.frozen():
        icon = Path(getattr(sys, "_MEIPASS", ".")) / "coverq.ico"
        if icon.exists() and os.name == "nt":
            root.iconbitmap(default=str(icon))
    Wizard(root)
    root.mainloop()
    return 0
