"""Sözdizimi hatalarını kullanıcıya anlaşılır biçimde açıklar.

Python'un hata mesajı (ör. ``expected an indented block``) yeni başlayanlar için
kapalıdır. ``explain`` hatanın türüne bakarak sorunun ne olduğunu ve nasıl
düzeltileceğini seçili arayüz dilinde (Türkçe / İngilizce) döndürür. Ayrıca kodda
sık yapılan başka hatalar (``//`` ile yorum, akıllı tırnak, ``;`` ile biten satır
vb.) varsa bunlar için ek ipuçları verir.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.i18n import tr


@dataclass
class SyntaxHelp:
    line: int | None
    problem: str
    fix: str
    original: str                      # Python'un kendi mesajı
    hints: list[str] = field(default_factory=list)
    line_text: str = ""


# (mesajda aranan düzenli ifade, sorun, çözüm) - ilk eşleşen kullanılır
_RULES: list[tuple[str, str, str]] = [
    (r"expected an indented block",
     "Bir önceki satır `:` ile bitiyor (def, if, for, while...) ama altındaki satır içeriden "
     "başlamıyor. Python blokları girintiyle anlar.",
     "Bu bloğun içindeki satırların başına 4 boşluk koyun."),
    (r"unexpected indent",
     "Bu satır gereğinden fazla içeriden başlıyor; üstünde onu içine alacak bir blok "
     "(def, if, for...) yok.",
     "Satırın başındaki fazla boşlukları silin; üstteki satırla aynı hizaya getirin."),
    (r"unindent does not match",
     "Bu satırın girintisi üstteki hiçbir blokla aynı hizada değil.",
     "Satırın başındaki boşluk sayısını ait olduğu bloğun satırlarıyla aynı yapın "
     "(genelde 4'ün katı)."),
    (r"inconsistent use of tabs and spaces",
     "Girintide sekme (Tab) ve boşluk karışık kullanılmış.",
     "Girintilerin hepsini boşlukla yapın (her seviye için 4 boşluk)."),
    (r"was never closed",
     "Açılan bir parantez, köşeli parantez ya da süslü parantez kapatılmamış.",
     "Bu satırdaki açılan her `(`, `[`, `{` için kapanışını (`)`, `]`, `}`) ekleyin."),
    (r"unmatched|does not match opening parenthesis",
     "Açılmamış bir parantez kapatılıyor ya da parantez türleri karışmış.",
     "Fazladan kapanan parantezi silin ya da eşleşen açılışı ekleyin."),
    (r"expected ':'",
     "def, if, elif, else, for, while, class, try gibi satırlar `:` ile bitmeli.",
     "Satırın sonuna `:` ekleyin."),
    (r"unterminated (triple-quoted )?string",
     "Bir metin (string) açılmış ama kapatılmamış.",
     "Metni açtığınız tırnakla (`'` ya da `\"`) aynı satırda kapatın."),
    (r"Missing parentheses in call to 'print'",
     "Python 3'te print bir fonksiyondur; parantezsiz yazılamaz.",
     "`print 'merhaba'` yerine `print('merhaba')` yazın."),
    (r"forgot a comma",
     "Yan yana iki değer arasında virgül eksik görünüyor.",
     "Değerlerin arasına `,` koyun, ör. `f(a, b)`."),
    (r"cannot assign to",
     "Eşittir işaretinin solunda değer atanamayacak bir şey var (sayı, işlem, fonksiyon çağrısı).",
     "Karşılaştırma yapmak istiyorsanız `==` kullanın; atama yapacaksanız solda bir "
     "değişken adı olmalı."),
    (r"invalid character",
     "Kodda Python'un tanımadığı bir karakter var (çoğunlukla Word ya da web sayfasından "
     "kopyalanan “akıllı” tırnak veya tire).",
     "Bu karakteri silip klavyeden düz tırnak (`\"` ya da `'`) veya `-` yazın."),
    (r"invalid decimal literal|invalid digit",
     "Bir sayının hemen yanına harf yazılmış (ör. `1a`) ya da değişken adı rakamla başlıyor.",
     "Değişken adları harf ya da `_` ile başlamalı; sayı ile harfin arasına işlem koyun."),
    (r"'return' outside function",
     "`return` yalnızca bir fonksiyonun içinde kullanılabilir.",
     "`return` satırını bir `def` bloğunun içine (girintili) taşıyın."),
    (r"'(break|continue)' (outside loop|not properly in loop)",
     "`break` / `continue` yalnızca bir döngünün içinde kullanılabilir.",
     "Bu satırı bir `for` ya da `while` bloğunun içine taşıyın."),
    (r"unexpected EOF|incomplete input",
     "Kod yarım kalmış; bir blok ya da parantez bitmeden dosya sona eriyor.",
     "Son satırları denetleyin: açık kalan parantez ya da gövdesi yazılmamış blok olabilir."),
    (r"invalid syntax",
     "Python bu satırı anlayamadı.",
     "Satırı yazım yanlışı, eksik ya da fazla işaret için denetleyin. Aşağıdaki ipuçlarına "
     "da bakın."),
]

# (satırda aranan düzenli ifade, ipucu)
_LINE_HINTS: list[tuple[str, str]] = [
    (r"^\s*//", "Python'da yorum satırı `//` ile değil `#` ile başlar."),
    (r"^\s*/\*|\*/\s*$", "Python'da `/* ... */` yorumu yoktur; her satırın başına `#` koyun."),
    (r"[“”‘’]", "Kodda “akıllı” tırnak var; düz tırnak (`\"` ya da `'`) kullanın."),
    (r";\s*$", "Python'da satırlar `;` ile bitmez; satır sonundaki `;` gereksizdir."),
    (r"^\s*(\}|\{)\s*$", "Python blokları süslü parantezle değil girintiyle yazılır."),
    (r"===|!==", "Python'da `===` yoktur; karşılaştırma için `==` (eşit değil için `!=`) kullanın."),
    (r"&&|\|\|", "Python'da `&&` ve `||` yerine `and` ve `or` yazılır."),
    (r"^\s*(else if)\b", "Python'da `else if` yerine `elif` yazılır."),
    (r"\b(true|false|null)\b", "Python'da `True`, `False` ve `None` büyük harfle başlar."),
]


def _clean_original(exc: SyntaxError) -> str:
    return f"{type(exc).__name__}: {exc.msg}"


def explain(source: str, exc: SyntaxError) -> SyntaxHelp:
    msg = exc.msg or ""
    problem, fix = "Python bu satırı anlayamadı.", "Satırı yazım yanlışı için denetleyin."
    for pattern, p, f in _RULES:
        if re.search(pattern, msg, re.IGNORECASE):
            problem, fix = p, f
            break
    lines = source.splitlines()
    line = exc.lineno
    line_text = lines[line - 1] if line and 0 < line <= len(lines) else (exc.text or "").rstrip()

    hints: list[str] = []
    for pattern, hint in _LINE_HINTS:
        smart = "“" in pattern
        hit = next((i for i, text in enumerate(lines, start=1)
                    if re.search(pattern, text if smart else _code_part(text))), None)
        if hit is not None:
            text = tr(hint)
            if hit != line:
                text += " " + tr("(satır {n})", n=hit)
            hints.append(text)
    return SyntaxHelp(line, tr(problem), tr(fix), _clean_original(exc), hints, line_text)


def _code_part(text: str) -> str:
    """Metinler ve ``#`` yorumu çıkarılmış satır (onlardaki işaretler ipucu üretmesin)."""
    text = re.sub(r"(['\"]).*?\1", "''", text)
    return text.split("#", 1)[0]
