"""Genel bakıştaki sonuçların yorumu: her ölçümün ne anlama geldiği ve bu kod için ne dediği.

``interpret(analysis)`` başlık ve paragraf çiftleri döndürür. Metinler seçili arayüz
dilindedir (``core.i18n.tr``).
"""
from __future__ import annotations

from batch.overview import FullAnalysis
from core.i18n import tr
from evaluation.mutation import OPERATOR_NAMES


def _b(text) -> str:
    """Kritik ifadeyi kalın yazar (Markdown)."""
    text = str(text)
    return f"**{text}**" if text else text


def _band(score: float) -> str:
    if score >= 80:
        return tr("çok iyi")
    if score >= 60:
        return tr("iyi")
    if score >= 40:
        return tr("orta")
    return tr("zayıf")


def _pct(value: float) -> str:
    return _b(f"%{value:.0f}" if value == int(value) else f"%{value:.1f}")


def _summary(a: FullAnalysis) -> str:
    from batch.overview import SCORE_TEXT
    parts = a.score_parts()
    weighted = {k: parts[k] for k in parts if a.weights.get(k, 0) > 0}
    text = tr("CoverQ skoru {score} / 100 ile {band} düzeyde. Skor; satır kapsamı, dal kapsamı, "
              "mutation score ve testlerin geçme oranının Ayarlar'daki ağırlıklarla "
              "ortalamasıdır.", score=_b(f"{a.score:.0f}"), band=_b(_band(a.score)))
    if weighted:
        best = max(weighted, key=weighted.get)
        worst = min(weighted, key=weighted.get)
        if weighted[best] - weighted[worst] >= 5:
            text += " " + tr("En güçlü yan {best} ({bv}), en zayıf yan {worst} ({wv}); skoru "
                             "yükseltmek için önce buna bakmak gerekir.",
                             best=_b(tr(SCORE_TEXT[best]).lower()), bv=_pct(weighted[best]),
                             worst=_b(tr(SCORE_TEXT[worst]).lower()), wv=_pct(weighted[worst]))
        else:
            text += " " + _b(tr("Bileşenler birbirine yakın; belirgin bir zayıf nokta yok."))
    return text


def _compilation(a: FullAnalysis) -> str:
    step = a.steps[0]
    if step.status != "tamam":
        return tr("Kod bytecode'a derlenemedi, bu yüzden diğer ölçümler yapılamadı. Derleme, "
                  "kodun Python tarafından çalıştırılabilir olup olmadığını denetler. Hata: "
                  "{err}", err=_b(step.detail))
    rate = 100 * a.compilation.rate if a.compilation else 100.0
    return tr("Derleme, kaynak kodun ve üretilen test dosyasının Python tarafından "
              "çalıştırılabilir bytecode'a çevrilip çevrilemediğini denetler. Compilation "
              "rate {rate}: {text}", rate=_pct(rate),
              text=_b(tr("tüm dosyalar sorunsuz derlendi.")) if rate >= 100
              else _b(tr("bazı dosyalar derlenemedi; bu dosyalardaki testler çalışmaz.")))


def _metrics(a: FullAnalysis) -> str | None:
    m = a.metrics
    if m is None:
        return None
    if m.cc_max <= 5:
        cc = tr("fonksiyonlar basit ve az dallanmalı; test etmesi kolay")
    elif m.cc_max <= 10:
        cc = tr("orta karmaşıklıkta; her dal için ayrı test girdisi gerekir")
    else:
        cc = tr("en karmaşık fonksiyon yüksek dallanmaya sahip; tam kapsam için çok sayıda "
                "test gerekir ve bölünmesi düşünülebilir")
    mi = {"A": tr("kodun bakımı kolay"), "B": tr("kodun bakımı orta zorlukta"),
          "C": tr("kodun bakımı zor")}.get(m.mi_rank, "")
    return tr("Kod {loc} satır ({sloc} kaynak satırı) ve {f} fonksiyondan oluşuyor. Cyclomatic "
              "complexity bir fonksiyondaki bağımsız yol sayısıdır; ortalama {avg}, en yüksek "
              "{max}: {cc}. Maintainability index {mi} ({rank}): {mitext}.",
              loc=m.loc, sloc=m.sloc, f=m.functions, avg=m.cc_avg, max=m.cc_max, cc=_b(cc),
              mi=m.mi, rank=_b(m.mi_rank), mitext=_b(mi))


def _rl(a: FullAnalysis) -> str:
    step = a.steps[2]
    if step.status == "atlandı":
        return tr("RL test üretimi yapılmadı: {why} Q-learning ajanı yalnızca parametre alan "
                  "modül düzeyi fonksiyonlar için girdi seçebilir.", why=step.detail)
    if step.status == "hata":
        return tr("RL test üretimi başarısız oldu: {err}", err=step.detail)
    tested = [f for f in a.functions if f.tests]
    text = tr("Q-learning ajanı her fonksiyon için aday girdi havuzundan, en az testle en "
              "yüksek kapsamı veren girdileri seçmeyi öğrendi. {f} fonksiyon için toplam {t} "
              "test seçti.", f=_b(len(tested)), t=_b(a.tests))
    if a.random_tests:
        if a.tests < a.random_tests:
            text += " " + tr("Rastgele seçim aynı kapsama ancak ortalama {r} testle ulaşıyor; "
                             "ajan testleri {x} kat daha verimli seçti.", r=f"{a.random_tests:g}",
                             x=_b(f"{a.random_tests / max(1, a.tests):.1f}"))
        else:
            text += " " + _b(tr("Rastgele seçim de benzer sayıda testle ({r}) aynı kapsama "
                             "ulaşıyor; bu kod için girdi seçimi zor değil.",
                             r=f"{a.random_tests:g}"))
    return text


def _coverage(a: FullAnalysis) -> str | None:
    if a.run is None or not a.run.ran:
        return None
    missing = sorted({n for f in a.run.files.values() for n in f.missing_lines})
    text = tr("Cover rate, testler çalışırken kodun satırlarından kaçının en az bir kez "
              "çalıştığını gösterir; dal kapsamı ise her if/döngü kararının hem doğru hem yanlış "
              "yönünün denenip denenmediğini ölçer. Satır kapsamı {c}, dal kapsamı {b}.",
              c=_pct(a.cover_rate), b=_pct(a.branch_rate))
    if not missing and a.branch_rate >= 100:
        text += " " + _b(tr("Kodun bütün satırları ve bütün dalları en az bir testte çalıştı."))
    elif not missing:
        text += " " + _b(tr("Bütün satırlar çalıştı ama bazı koşulların bir yönü hiç denenmedi; "
                         "bu koşullar için karşı yönü tetikleyen girdiler eklenmeli."))
    else:
        shown = ", ".join(map(str, missing[:10])) + ("..." if len(missing) > 10 else "")
        text += " " + tr("Hiç çalışmayan satırlar: {lines}. Bu satırlara ulaşan girdiler "
                         "eklenmedikçe buradaki hatalar testlerle yakalanamaz.", lines=_b(shown))
    return text


def _pass_rate(a: FullAnalysis) -> str | None:
    if a.run is None or not a.run.ran:
        return None
    total = a.run.passed + a.run.failed + a.run.errors
    text = tr("Testlerin geçme oranı {p} ({ok} / {n}). Üretilen testler fonksiyonun bugünkü "
              "davranışını kaydeder (regresyon testi): kod ileride değişip farklı sonuç "
              "verirse bu testler bunu yakalar.", p=_pct(a.pass_rate), ok=a.run.passed, n=total)
    if a.run.passed < total:
        text += " " + _b(tr("Kalan testler, fonksiyonun aynı girdiye her seferinde aynı sonucu "
                         "vermediğini (rastgelelik, zaman, dış kaynak) gösteriyor olabilir."))
    return text


def _mutation(a: FullAnalysis) -> str:
    step = a.steps[4]
    if step.status == "atlandı":
        return tr("Mutation testi yapılmadı: {why}", why=step.detail)
    r = a.mutation
    if r is None or r.error:
        return tr("Mutation testi tamamlanamadı: {err}", err=step.detail)
    text = tr("Mutation testi koda bilerek küçük hatalar (mutant) ekler, ör. `+` yerine `-`, "
              "`<` yerine `<=`, ve testlerin bu hataları fark edip etmediğine bakar. Kapsam "
              "yalnızca satırın çalıştığını söyler; mutation score testlerin sonucu gerçekten "
              "denetleyip denetlemediğini gösterir. {n} mutantın {k} tanesi yakalandı, mutation "
              "score {s}.", n=_b(r.total), k=_b(r.killed + r.timeout), s=_pct(a.mutation_score))
    if r.survived == 0:
        text += " " + _b(tr("Hiçbir mutant hayatta kalmadı; testler koddaki küçük değişikliklere "
                         "karşı çok hassas."))
    else:
        ops = sorted(((total - killed, op) for op, (killed, total) in r.by_operator().items()
                      if total > killed), reverse=True)
        names = ", ".join(f"{tr(OPERATOR_NAMES.get(op, op)).lower()} ({n})" for n, op in ops[:3])
        text += " " + tr("{s} mutant hayatta kaldı, yani bu değişiklikler yapılsa testler yine "
                         "geçerdi. En çok kaçırılan türler: {ops}. Bu noktalarda sınır "
                         "değerlerini ve sonucu daha sıkı denetleyen testler eklemek skoru "
                         "artırır.", s=_b(r.survived), ops=_b(names))
    return text


def _own(a: FullAnalysis) -> str | None:
    if a.own_run is None or not a.own_run.ran:
        return None
    own = a.own_run.cover_rate
    text = tr("Örneğin kendi testi kodun {c} kadarını çalıştırıyor.", c=_pct(own))
    if a.run and a.run.ran:
        if a.cover_rate > own:
            text += " " + tr("RL'in ürettiği testler ({rl}) kendi testinden daha fazla satır "
                             "kapsıyor.", rl=_pct(a.cover_rate))
        elif a.cover_rate < own:
            text += " " + tr("Kendi testi RL'in ürettiği testlerden ({rl}) daha fazla satır "
                             "kapsıyor.", rl=_pct(a.cover_rate))
        else:
            text += " " + _b(tr("RL'in ürettiği testlerle aynı kapsamda."))
    return text


def interpret(a: FullAnalysis) -> list[tuple[str, str]]:
    """(başlık, paragraf) listesi."""
    sections = [
        (tr("Genel değerlendirme"), _summary(a)),
        (tr("Derleme"), _compilation(a)),
    ]
    if a.steps[0].status != "tamam":
        return sections
    sections += [
        (tr("Kod metrikleri"), _metrics(a)),
        (tr("RL test üretimi"), _rl(a)),
        (tr("Cover rate ve dal kapsamı"), _coverage(a)),
        (tr("Testlerin geçme oranı"), _pass_rate(a)),
        (tr("Mutation score"), _mutation(a)),
        (tr("Kendi testi"), _own(a)),
    ]
    return [(title, text) for title, text in sections if text]
