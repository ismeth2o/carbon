"""Site engeli ders arayuzunun ortak parcalari (gorunum_ders'ten ayrildi): metinler, gomulu simgeler, sunucu
dinleme/birakma ve metin yardimcilari."""
import logging


from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Kâğıt: DURUM_ASIM bu modulde yalniz yazi/simge rengi; acik zeminde okunur koyu ton kullanilir

_log = logging.getLogger("derstakip.eklenti.site_engeli")

BEKLEME_METNI = "Ders bitince geçerli olacak"
SILINDI_METNI = "Ders bitince kaldırılacak"          # ders sirasinda silinen site (grup_satirlari silindi=True)
KAPATILDI_BILDIRIMI = "Engel ders bitince yeniden açılır"
AYAR_ANAHTARI = "site_engeli.ayarlar"          # eklenti.py: ayar_bolumu_kaydet("ayarlar", ...) -> "<kimlik>.ayarlar"
AYARLAR_SAYFASI = "Ayarlar"
PANEL_EN_COK_SATIR = 6

# Yalniz Parca II simgeleri (spec-II 0); digerleri simgeler.py'den
_NS = 'xmlns="http://www.w3.org/2000/svg"'
_YEREL_SVG = {
    "acik": (f'<svg viewBox="0 0 16 16" {_NS}><rect x="3" y="7" width="10" height="7" rx="1.5" fill="none" '
             'stroke="currentColor" stroke-width="1.4"/><path d="M5.5 7V5a2.5 2.5 0 0 1 4.8-1" fill="none" '
             'stroke="currentColor" stroke-width="1.4"/></svg>'),
    "uyari": (f'<svg viewBox="0 0 16 16" {_NS}><path d="M8 2.2 14.3 13.5H1.7z" fill="none" stroke="currentColor" '
              'stroke-width="1.4" stroke-linejoin="round"/><path d="M8 6.5v3.2" stroke="currentColor" '
              'stroke-width="1.4" stroke-linecap="round"/><circle cx="8" cy="11.6" r=".8" fill="currentColor"/></svg>'),
}


def simge_pixmap(ad, boyut, renk):
    """simgeler.py'deki ad -> oradan; acik/uyari -> yerel SVG. Cizilemezse bos (saydam) pixmap."""
    if ad not in _YEREL_SVG:
        try:
            from . import simgeler
            return simgeler.pixmap(ad, boyut, renk)
        except Exception as e:                       # noqa: BLE001
            _log.warning("simge çizilemedi (%s): %s", ad, e)
            pm = QPixmap(boyut, boyut)
            pm.fill(Qt.transparent)
            return pm
    from PySide6.QtGui import QGuiApplication
    oran = max(1.0, QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0)
    pm = QPixmap(int(boyut * oran), int(boyut * oran))
    pm.fill(Qt.transparent)
    QSvgRenderer(QByteArray(_YEREL_SVG[ad].replace("currentColor", renk).encode())).render(
        p := QPainter(pm), QRectF(0, 0, pm.width(), pm.height()))
    p.end()
    pm.setDevicePixelRatio(oran)
    return pm


# ---------------------------------------------------------------------------------------------- metin yardimcilari
def kadar(saat):
    """'18:30' -> "18:30'a kadar", '20:00' -> "20:00'ye kadar" (ek: sunucu.saat_eki, tek yer)."""
    from .sunucu import saat_eki
    try:
        return f"{saat}{saat_eki(str(saat))} kadar"
    except (ValueError, IndexError, KeyError, AttributeError):
        return f"{saat}'e kadar"


def _guvenli(fn, varsayilan=None):
    try:
        return fn()
    except Exception as e:                           # noqa: BLE001 - gorunum hatasi uygulamayi bozmasin
        _log.warning("site engeli durumu okunamadı: %s", e)
        return varsayilan


def _dinle(sunucu, fn):
    f = getattr(sunucu, "dinle", None)
    if f is not None:
        f(fn)
    elif fn not in sunucu.dinleyiciler:
        sunucu.dinleyiciler.append(fn)


def _birak(sunucu, fn):
    f = getattr(sunucu, "birak_dinle", None)
    if f is not None:
        f(fn)
    elif fn in getattr(sunucu, "dinleyiciler", []):
        sunucu.dinleyiciler.remove(fn)


def _yeniden_bicimle(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def _ders_adi(sunucu):
    f = getattr(sunucu, "ders_adi_f", None)
    ad = _guvenli(f) if f is not None else None
    if not ad:
        return "Ders"
    from ui.pages.ana.ana_gorunum import tr_title
    return tr_title(ad)
