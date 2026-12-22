"""Calisma sirasindaki hata kaydi (TEK yer).

Uygulama otomatik baslatmada ve Baslat menusunden pythonw ile calisir: konsol yoktur, print() ve logging ciktilari ve
Qt yuvalarinda yakalanmayan istisnalar iz birakmadan kaybolur. kur() bunlarin hepsini proje klasorundeki
kayitlar/carbon.log dosyasina (donen: 1 MB x 3) yazar:
  - logging kok kaydedicisi (INFO ve ustu),
  - print() ciktilari (stdout/stderr; konsol varsa oraya da yazilmaya devam eder),
  - yakalanmamis istisnalar: ana is parcacigi (sys.excepthook, PySide yuvalari dahil) ve diger is parcaciklari
    (threading.excepthook),
  - Qt uyarilari (qInstallMessageHandler, Qt yuklenebiliyorsa).
Kayit yalniz yerel dosyadir, hicbir yere gonderilmez.
"""
import logging
import logging.handlers
import os
import sys
import threading

KAYIT_KLASORU = "kayitlar"
KAYIT_DOSYASI = "carbon.log"
EN_BUYUK_BAYT = 1024 * 1024
YEDEK_SAYISI = 3
_BICIM = "%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s"

_kurulu = {"yol": None}


class _AkisKopyasi:
    """print() ciktisini satir satir kaydediciye, varsa asil akisa da yazar."""

    def __init__(self, asil, kaydedici, seviye):
        self._asil = asil
        self._kaydedici = kaydedici
        self._seviye = seviye
        self._tampon = ""
        self._kilit = threading.Lock()

    def write(self, metin):
        if self._asil is not None:
            try:
                self._asil.write(metin)
            except Exception:                       # noqa: BLE001 (kapanmis konsol kaydi durdurmasin)
                pass
        if not isinstance(metin, str):
            metin = str(metin)
        with self._kilit:
            self._tampon += metin
            satirlar = self._tampon.split("\n")
            self._tampon = satirlar.pop()
        for satir in satirlar:
            if satir.strip():
                self._kaydedici.log(self._seviye, satir.rstrip())
        return len(metin)

    def flush(self):
        if self._asil is not None:
            try:
                self._asil.flush()
            except Exception:                       # noqa: BLE001
                pass

    def isatty(self):
        return False


def kayit_yolu():
    """Kurulduysa kayit dosyasinin yolu, degilse None."""
    return _kurulu["yol"]


def kur(kok_dizin, stdout_kopyala=True):
    """Kayit dosyasini kurar ve kancalari takar. Ikinci cagri bir sey yapmaz. -> kayit dosyasinin yolu | None.
    Klasor yazilamazsa uygulama yine acilir (None doner)."""
    if _kurulu["yol"] is not None:
        return _kurulu["yol"]
    klasor = os.path.join(str(kok_dizin), KAYIT_KLASORU)
    try:
        os.makedirs(klasor, exist_ok=True)
        yol = os.path.join(klasor, KAYIT_DOSYASI)
        isleyici = logging.handlers.RotatingFileHandler(yol, maxBytes=EN_BUYUK_BAYT, backupCount=YEDEK_SAYISI,
                                                        encoding="utf-8", delay=True)
    except OSError:
        return None
    isleyici.setFormatter(logging.Formatter(_BICIM))
    kok = logging.getLogger()
    kok.addHandler(isleyici)
    if kok.level == logging.NOTSET or kok.level > logging.INFO:
        kok.setLevel(logging.INFO)

    hata_k = logging.getLogger("carbon.yakalanmamis")

    def ana_kanca(tur, deger, iz):
        if issubclass(tur, KeyboardInterrupt):
            sys.__excepthook__(tur, deger, iz)
            return
        hata_k.error("Yakalanmamis istisna", exc_info=(tur, deger, iz))

    def is_parcacigi_kancasi(arg):
        if arg.exc_type is SystemExit:
            return
        hata_k.error("Is parcaciginda yakalanmamis istisna (%s)", getattr(arg.thread, "name", "?"),
                     exc_info=(arg.exc_type, arg.exc_value, arg.exc_traceback))

    sys.excepthook = ana_kanca
    threading.excepthook = is_parcacigi_kancasi

    if stdout_kopyala:
        sys.stdout = _AkisKopyasi(sys.stdout, logging.getLogger("carbon.cikti"), logging.INFO)
        sys.stderr = _AkisKopyasi(sys.stderr, logging.getLogger("carbon.hata_ciktisi"), logging.WARNING)

    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler
        qt_k = logging.getLogger("carbon.qt")
        seviyeler = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO,
                     QtMsgType.QtWarningMsg: logging.WARNING, QtMsgType.QtCriticalMsg: logging.ERROR,
                     QtMsgType.QtFatalMsg: logging.CRITICAL}

        def qt_kanca(tur, _baglam, mesaj):
            qt_k.log(seviyeler.get(tur, logging.WARNING), mesaj)

        qInstallMessageHandler(qt_kanca)
    except Exception:                               # noqa: BLE001 (Qt yoksa diger kancalar yeter)
        pass

    _kurulu["yol"] = yol
    logging.getLogger("carbon").info("Kayit basladi (python %s)", sys.version.split()[0])
    return yol
