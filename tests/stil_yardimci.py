"""Testler icin: kurulmus bir widget agacinin GERCEK stil sayfalarindaki renkleri ve yazi boyutlarini toplar.
Kaynak metni okumak yerine ekranda kullanilan degerler sinanir (yeniden adlandirma / tasima testleri bozmaz)."""
import re

from PySide6.QtWidgets import QWidget

_HEX = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?\b")
_BOYUT = re.compile(r"font-size:\s*(\d+)px")


def _stiller(kok):
    for w in [kok] + kok.findChildren(QWidget):
        ss = w.styleSheet()
        if ss:
            yield w, ss


def agac_renkleri(kok):
    return {m.lower() for _w, ss in _stiller(kok) for m in _HEX.findall(ss)}


def agac_yazi_boyutlari(kok):
    boyutlar = {int(b) for _w, ss in _stiller(kok) for b in _BOYUT.findall(ss)}
    boyutlar |= {w.font().pixelSize() for w in [kok] + kok.findChildren(QWidget) if w.font().pixelSize() > 0}
    return boyutlar


def token_renkleri():
    """ui.tokens'taki (aydinlik + koyu tema) tum renk degerleri."""
    from ui import tokens
    renkler = set()

    def topla(v):
        if isinstance(v, str):
            renkler.update(m.lower() for m in _HEX.findall(v))
        elif isinstance(v, dict):
            for x in v.values():
                topla(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                topla(x)
    for ad in dir(tokens):
        if not ad.startswith("__"):
            topla(getattr(tokens, ad))
    return renkler
