"""Koç isteginin arka plan is parcacigi ve kapanista bitmeyen islerin yonetimi (sayfa'dan ayrildi): calisan bir
QThread yok edilirse uygulama coker; is ya beklenir ya sahipsiz birakilip bitince temizlenir, cikista iptal edilip
sureli beklenir; is parcacigi hicbir zaman zorla sonlandirilmaz."""
import threading
import time

from PySide6.QtCore import QThread, Signal

from . import claude_istemci as ci


class _Is(QThread):
    """claude -p cagrisini arka planda yapar."""
    bitti = Signal(object)

    def __init__(self, istemci, istem, parent=None, mesaj=None):
        super().__init__(parent)
        self.istemci, self.istem, self.mesaj = istemci, istem, mesaj
        self.iptal = threading.Event()

    def run(self):
        try:
            y = self.istemci.sor(self.istem, self.iptal, mesaj=self.mesaj)
        except Exception as e:                  # noqa: BLE001 - is parcacigi asla sessizce olmesin
            y = ci.Yanit(durum="hata", hata_kodu=ci.DIGER, hata_mesaji=ci.HATA_METINLERI[ci.DIGER], ek={"ayrinti": str(e)})
        self.bitti.emit(y)


KAPANIS_BEKLEME_MS = 1500
_SAHIPSIZ_ISLER = set()                         # kapanista bitmeyen isler: referans tutulur, bitince silinir


def sahipsiz_birak(is_):
    """Hala calisan is parcacigini ebeveyninden ayirir ve bitene kadar canli tutar (yikimda cokme olmaz)."""
    is_.setParent(None)
    _SAHIPSIZ_ISLER.add(is_)
    is_.finished.connect(lambda i=is_: (_SAHIPSIZ_ISLER.discard(i), i.deleteLater()))


CIKIS_BEKLEME_MS = 3000


def sahipsizleri_bekle(sure_ms=CIKIS_BEKLEME_MS):
    """Uygulama cikarken: sahipsiz birakilan islerin hepsi once iptal edilir (claude alt sureci oldurulur, is
    parcacigi kendisi cikar), sonra toplam en cok sure_ms beklenir. Is parcacigi ZORLA SONLANDIRILMAZ
    (QThread.terminate yorumlayiciyi yarim bir is parcacigi durumuyla birakir, kilit tutuyorsa sureci kilitler):
    hala calisan is sahipsiz listesinde canli kalir ve surecin sonu calisan_sahipsiz_var() ile ele alinir.
    Donus: sure dolunca hala calisan is sayisi."""
    isler = list(_SAHIPSIZ_ISLER)
    for is_ in isler:                           # once hepsi iptal: bekleme siralı degil, ortak bir sure icinde
        try:
            is_.iptal.set()
        except (RuntimeError, AttributeError):
            pass
    son = time.monotonic() + max(0, int(sure_ms)) / 1000
    kalan = 0
    for is_ in isler:
        try:
            bitti = is_.wait(max(0, int((son - time.monotonic()) * 1000)))
        except RuntimeError:                    # C++ nesnesi zaten silinmis
            bitti = True
        if bitti:
            _SAHIPSIZ_ISLER.discard(is_)
        else:
            kalan += 1                          # referans tutulmaya devam eder: calisan QThread yok edilmez
    return kalan


def calisan_sahipsiz_var():
    """Sahipsiz listesinde hala calisan bir is parcacigi var mi (surec cikisinda yorumlayici kapanirken calisan
    bir QThread yok edilirse surec duser; app.main bu durumda yorumlayici temizligini atlayarak cikar)."""
    for is_ in list(_SAHIPSIZ_ISLER):
        try:
            if is_.isRunning():
                return True
        except RuntimeError:
            continue
    return False
