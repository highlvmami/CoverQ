"""Kenar çubuğunun altındaki Ayarlar düğmesi ve açılan ayar penceresi."""
from __future__ import annotations

import html
import os
import platform
import sys
from importlib import metadata
from pathlib import Path

import streamlit as st

from core import maintenance, settings
from core.config import Config
from core.i18n import tr as T
from core.settings import SCORE_KEYS
from core.version import REPOSITORY, __version__

GITHUB_URL = f"https://github.com/{REPOSITORY}"
LIBRARIES = ["streamlit", "pandas", "numpy", "matplotlib", "networkx", "radon", "pytest",
             "coverage", "gymnasium"]
SCORE_LABELS = {"cover": "Satır kapsamı", "branch": "Dal kapsamı",
                "mutation": "Mutation score", "pass": "Testlerin geçme oranı"}
FOLDER_LABELS = {"reports": "Rapor klasörü", "logs": "Log klasörü", "data": "Veri seti klasörü"}
FONT_LABELS = {"small": "Küçük", "normal": "Normal", "large": "Büyük"}
LANGUAGE_LABELS = {"tr": "Türkçe", "en": "English"}
# Analiz sonuçlarının tutulduğu oturum anahtarları (önbellek temizlenince silinir)
RESULT_KEYS = ("run_result", "run_key", "rl_run", "rl_key", "mut", "full", "batch_results",
               "sugg_mut", "sugg_full", "pdf_full", "pdf_batch",
               "batch_paths")


def _open() -> None:
    st.session_state["cq_settings_visible"] = True
    st.session_state.pop("cq_draft", None)


def _close() -> None:
    st.session_state.pop("cq_settings_visible", None)
    st.session_state.pop("cq_draft", None)


def settings_button() -> None:
    """Kenar çubuğunun en altında duran Ayarlar düğmesi; pencere kapatılana kadar açık kalır."""
    st.sidebar.button(T("Ayarlar"), icon=":material/settings:", key="cq_settings_open",
                      width="stretch", on_click=_open)
    if st.session_state.get("cq_settings_visible"):
        st.dialog(T("Ayarlar"), width="large", on_dismiss=_close)(_panel)()


# ---------------------------------------------------------------------------
# Pencere
# ---------------------------------------------------------------------------
def _panel() -> None:
    ss = st.session_state
    if "cq_draft" not in ss:
        ss["cq_draft"] = settings.load()
        for key in SCORE_KEYS:
            ss[f"cq_w_{key}"] = ss["cq_draft"]["weights"][key]
    draft = ss["cq_draft"]

    names = ["Analiz", "Skor", "Görünüm", "Güncellemeler", "Klasörler", "Bakım", "Hakkında"]
    tabs = dict(zip(names, st.tabs([T(n) for n in names])))
    with tabs["Analiz"]:
        _analysis(draft)
    with tabs["Skor"]:
        _weights(draft)
    with tabs["Görünüm"]:
        _appearance(draft)
    with tabs["Güncellemeler"]:
        _updates(draft)
    with tabs["Klasörler"]:
        _folders(draft)
    with tabs["Bakım"]:
        _maintenance()
    with tabs["Hakkında"]:
        _about()

    st.divider()
    left, right = st.columns(2)
    if left.button(T("Kaydet"), type="primary", width="stretch", key="cq_save"):
        draft["weights"] = {k: ss[f"cq_w_{k}"] for k in SCORE_KEYS}
        settings.save(draft)
        _close()
        st.rerun()
    if right.button(T("Vazgeç"), width="stretch", key="cq_cancel"):
        _close()
        st.rerun()
    st.caption(T("Ayarlar şu dosyada saklanır: {path}", path=settings.settings_path()))


def _analysis(draft: dict) -> None:
    a = draft["analysis"]
    st.caption(T("Yeni analizlerde kullanılacak varsayılan değerler."))
    a["episodes"] = st.slider(T("RL episode sayısı"), 20, 500, a["episodes"], step=10,
                              key="cq_episodes",
                              help=T("Q-learning ajanının eğitimde oynadığı bölüm sayısı"))
    a["mutation"] = st.toggle(T("Mutation testi açık"), value=a["mutation"], key="cq_mutation")
    c1, c2 = st.columns(2)
    a["timeout"] = int(c1.number_input(T("Test zaman aşımı (sn)"), 5, 600, a["timeout"],
                                       key="cq_timeout",
                                       help=T("Bir test çalıştırması bu süreyi aşarsa durdurulur")))
    a["seed"] = int(c2.number_input(T("Rastgelelik tohumu (seed)"), 0, 2**31 - 1, a["seed"],
                                    key="cq_seed",
                                    help=T("Aynı tohum aynı aday girdileri ve sonuçları verir")))
    cpus = os.cpu_count() or 4
    a["workers"] = st.slider(T("Toplu değerlendirmede işçi sayısı"), 1, 16, a["workers"],
                             key="cq_workers",
                             help=T("Bu bilgisayarda {n} çekirdek var.", n=cpus))
    h = draft["history"]
    h["enabled"] = st.toggle(T("Analiz geçmişini kaydet"), value=h["enabled"], key="cq_history",
                             help=T("Her analizin sonuçları Geçmiş sekmesinde karşılaştırılmak "
                                    "üzere saklanır"))


def _rebalance(changed: str) -> None:
    ss = st.session_state
    current = {k: ss[f"cq_w_{k}"] for k in SCORE_KEYS}
    for key, value in settings.rebalance(current, changed, current[changed]).items():
        ss[f"cq_w_{key}"] = value


def _weights(draft: dict) -> None:
    ss = st.session_state
    st.caption(T("CoverQ skoru bu dört ölçümün ağırlıklı ortalamasıdır. Bir ağırlığı "
                 "değiştirdiğinizde diğerleri oranlarını koruyarak ayarlanır; toplam hep %100."))
    for key in SCORE_KEYS:
        st.slider(T(SCORE_LABELS[key]), 0, 100, key=f"cq_w_{key}", format="%d%%",
                  on_change=_rebalance, args=(key,))
    total = sum(ss[f"cq_w_{k}"] for k in SCORE_KEYS)
    st.markdown(T("Toplam: **%{n}**", n=total))
    if st.button(T("Varsayılan ağırlıklar"), key="cq_w_reset"):
        for key, value in settings.DEFAULTS["weights"].items():
            ss[f"cq_w_{key}"] = value
        st.rerun(scope="fragment")


def _appearance(draft: dict) -> None:
    look = draft["appearance"]
    look["dark"] = st.toggle(T("Koyu tema"), value=look["dark"], key="cq_dark")
    look["font_size"] = st.radio(T("Yazı boyutu"), list(FONT_LABELS), horizontal=True,
                                 index=list(FONT_LABELS).index(look["font_size"]),
                                 format_func=lambda k: T(FONT_LABELS[k]), key="cq_font")
    look["language"] = st.radio(T("Dil"), list(LANGUAGE_LABELS), horizontal=True,
                                index=list(LANGUAGE_LABELS).index(look["language"]),
                                format_func=LANGUAGE_LABELS.get, key="cq_lang")
    st.caption(T("Görünüm değişiklikleri Kaydet'e basınca uygulanır."))


def _updates(draft: dict) -> None:
    from desktop import updater

    ss = st.session_state
    st.markdown(T("Kurulu sürüm: **v{v}**", v=__version__))
    draft["updates"]["auto"] = st.toggle(
        T("Açılışta güncellemeleri denetle ve otomatik kur"), value=draft["updates"]["auto"],
        key="cq_auto")
    c1, c2 = st.columns(2)
    if c1.button(T("Şimdi denetle"), icon=":material/refresh:", key="cq_check"):
        with st.spinner(T("GitHub'a bağlanılıyor...")):
            ss["cq_latest"] = updater.latest_release() or "offline"
    if c2.button(T("Bu sürümün notları"), key="cq_notes"):
        with st.spinner(T("GitHub'a bağlanılıyor...")):
            ss["cq_notes_rel"] = updater.release_for(__version__) or "offline"

    latest = ss.get("cq_latest")
    if latest == "offline":
        st.warning(T("GitHub'a ulaşılamadı. İnternet bağlantınızı denetleyin."))
    elif latest is not None:
        if updater.is_newer(latest.version):
            st.info(T("Yeni sürüm var: **v{v}**", v=latest.version))
            if updater.FROZEN:
                st.caption(T("Uygulama baştan başlar, yeni sürümü indirip kurar ve kendiliğinden "
                             "yeniden açılır. Kaydedilmemiş sonuçlar kaybolur."))
                if st.button(T("Yeniden başlat ve güncelle"), type="primary",
                             icon=":material/system_update:", key="cq_restart_update"):
                    from desktop.main import request_restart
                    request_restart()
                    st.info(T("Uygulama yeniden başlatılıyor..."))
            elif st.button(T("Şimdi güncelle (git pull)"), key="cq_pull"):
                with st.spinner(T("Güncelleniyor...")):
                    ok = updater.update_source()
                if ok:
                    st.success(T("Güncellendi. Değişikliklerin geçerli olması için uygulamayı "
                                 "yeniden başlatın."))
                else:
                    st.error(T("Güncellenemedi. Kaynak klasör bir git deposu değil ya da "
                               "yerel değişiklikler var."))
        else:
            st.success(T("CoverQ güncel (son sürüm v{v}).", v=latest.version))
        if latest.notes:
            with st.expander(T("v{v} sürüm notları", v=latest.version)):
                st.markdown(latest.notes)

    notes = ss.get("cq_notes_rel")
    if notes == "offline":
        st.warning(T("Bu sürümün notları GitHub'da bulunamadı."))
    elif notes is not None:
        with st.expander(T("v{v} sürüm notları", v=notes.version), expanded=True):
            st.markdown(notes.notes or T("(not yok)"))


def _folders(draft: dict) -> None:
    cfg = Config()
    st.caption(T("Boş bırakılan klasör için varsayılan konum kullanılır. Log klasörü "
                 "değişikliği uygulama yeniden başlatılınca geçerli olur."))
    for key, label in FOLDER_LABELS.items():
        default = cfg.default_dirs[key]
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        value = c1.text_input(T(label), value=draft["folders"][key], key=f"cq_dir_{key}",
                              placeholder=str(default))
        draft["folders"][key] = value.strip()
        target = Path(value.strip()).expanduser() if value.strip() else default
        if c2.button(T("Aç"), key=f"cq_open_{key}", width="stretch"):
            try:
                maintenance.open_folder(target)
            except OSError as exc:
                st.error(T("Klasör açılamadı: {err}", err=exc))


def _maintenance() -> None:
    ss = st.session_state
    cfg = Config()

    st.markdown("**" + T("Önbellek") + "**")
    temp = maintenance.temp_dirs()
    size = sum(maintenance.folder_size(p) for p in temp)
    st.caption(T("Kaydedilmiş analiz sonuçları ve {n} geçici klasör ({size}).", n=len(temp),
                 size=maintenance.human_size(size)))
    if st.button(T("Önbelleği temizle"), key="cq_clear_cache"):
        st.cache_data.clear()
        for key in RESULT_KEYS:
            ss.pop(key, None)
        freed = maintenance.clear_temp()
        st.success(T("Önbellek temizlendi ({size} boşaltıldı).",
                     size=maintenance.human_size(freed)))

    st.markdown("**" + T("Loglar") + "**")
    logs = maintenance.log_files(cfg.log_dir)
    st.caption(T("{n} log dosyası, {size} · {path}", n=len(logs), path=cfg.log_dir,
                 size=maintenance.human_size(sum(p.stat().st_size for p in logs))))
    if st.button(T("Logları temizle"), key="cq_clear_logs"):
        freed = maintenance.clear_logs(cfg.log_dir)
        st.success(T("Loglar temizlendi ({size} boşaltıldı).", size=maintenance.human_size(freed)))

    st.markdown("**" + T("Ayarları dışa / içe aktar") + "**")
    c1, c2 = st.columns(2)
    c1.download_button(T("Ayarları dışa aktar (JSON)"), settings.export_json(),
                       "coverq_ayarlar.json", "application/json", key="cq_export",
                       width="stretch")
    upload = c2.file_uploader(T("Ayar dosyası"), type=["json"], key="cq_import_file",
                              label_visibility="collapsed")
    if upload is not None and c2.button(T("İçe aktar"), key="cq_import", width="stretch"):
        try:
            settings.import_json(upload.getvalue().decode("utf-8"))
        except ValueError as exc:
            st.error(T("Ayar dosyası okunamadı: {err}", err=exc))
        else:
            _close()
            st.rerun()

    st.markdown("**" + T("Ayarları sıfırla") + "**")
    sure = st.checkbox(T("Tüm ayarlar varsayılana dönsün"), key="cq_reset_sure")
    if st.button(T("Varsayılanlara dön"), key="cq_reset", disabled=not sure):
        settings.reset()
        _close()
        st.rerun()


def _version_of(package: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return T("kurulu değil")


def _about() -> None:
    st.markdown(f"### CoverQ v{__version__}")
    st.caption(T("Python kodu için pekiştirmeli öğrenme (Q-learning) tabanlı otomatik test "
                 "üretimi, kod kapsamı, mutation score ve kod metrikleri."))
    st.link_button("GitHub", GITHUB_URL, icon=":material/open_in_new:")
    rows = [(T("Sürüm"), f"v{__version__}"), ("Python", platform.python_version()),
            (T("İşletim sistemi"), f"{platform.system()} {platform.release()}"),
            (T("Çalışma biçimi"), T("Masaüstü uygulaması") if getattr(sys, "frozen", False)
             else T("Kaynak koddan"))]
    rows += [(name, _version_of(name)) for name in LIBRARIES]
    body = "".join(f"<tr><td>{html.escape(k)}</td><td><code>{html.escape(v)}</code></td></tr>"
                   for k, v in rows)
    st.markdown(f'<table class="cq-about">{body}</table>', unsafe_allow_html=True)
