"""Ay bakisi sabitleri ve saf metin / renk yardimcilari (etiket, arama vurgusu, kisa tarih)."""
import html
import re

from PySide6.QtGui import QColor

from ui.pages.gunluk_ortak import ikon


MONTHS = ["Ocak", "\u015eubat", "Mart", "Nisan", "May\u0131s", "Haziran",
          "Temmuz", "A\u011fustos", "Eyl\u00fcl", "Ekim", "Kas\u0131m", "Aral\u0131k"]
MONTHS_SHORT = ["Oca", "\u015eub", "Mar", "Nis", "May", "Haz", "Tem", "A\u011fu", "Eyl", "Eki", "Kas", "Ara"]
WEEKDAYS = ["Pzt", "Sal", "\u00c7ar", "Per", "Cum", "Cmt", "Paz"]
TABS = [
    ("difficulties", "Zorland\u0131klar\u0131m"),
    ("learned", "\u00d6\u011frendiklerim"),
    ("incomplete", "Tamamlanamayanlar"),
    ("tomorrow_plan", "Yar\u0131n"),
    ("general_note", "Genel"),
]
TAG_RE = re.compile(r"#(\w+)")
TAG_YARDIM = "Notlar\u0131na #t\u00fcrev gibi etiket yazarsan burada otomatik say\u0131l\u0131r."


# --- metin yardimcilari ---------------------------------------------------------
def _norm(s):
    """Turkce duyarli, UZUNLUK KORUYAN normallestirme: \u0130->i, I->\u0131, gerisi kucuk harf."""
    out = []
    for ch in s:
        if ch == "\u0130":
            out.append("i")
        elif ch == "I":
            out.append("\u0131")
        else:
            low = ch.lower()
            out.append(low if len(low) == 1 else ch)
    return "".join(out)


def _tags(text):
    """Metindeki benzersiz etiketler (normallestirilmis, '#' olmadan), ilk gorulme sirasiyla."""
    seen, out = set(), []
    for m in TAG_RE.finditer(text or ""):
        t = _norm(m.group(1))
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _mix(fg, bg, a):
    f, b = QColor(fg), QColor(bg)
    return QColor(int(f.red() * a + b.red() * (1 - a)),
                  int(f.green() * a + b.green() * (1 - a)),
                  int(f.blue() * a + b.blue() * (1 - a))).name()


def _highlight_html(text, q, color):
    text = text.replace("\r\n", "\n")
    if not q:
        return html.escape(text).replace("\n", "<br>")
    nt, out, i = _norm(text), [], 0
    while True:
        j = nt.find(q, i)
        if j < 0:
            break
        out.append(html.escape(text[i:j]))
        out.append(f'<span style="background-color:{color};">{html.escape(text[j:j + len(q)])}</span>')
        i = j + len(q)
    out.append(html.escape(text[i:]))
    return "".join(out).replace("\n", "<br>")


def _short_date(d):
    return f"{d.day} {MONTHS_SHORT[d.month - 1]}"


def _icon(kind, color, size=18, width=1.7):
    return ikon(kind, color, size, width)
