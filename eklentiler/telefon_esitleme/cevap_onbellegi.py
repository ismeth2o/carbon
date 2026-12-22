"""Telefon esitleme: istek nonce'una bagli kisa omurlu cevap onbellegi (Qt'siz, yalniz stdlib).

Neden: idempotent olmayan yazmalarin (POST /v2/program, /v2/takvim-engel, /v2/takvim/acil, elle engel "baslat")
cevabi yolda kaybolursa telefon istegin islenip islenmedigini bilemez; ayni istegi YENI nonce ile gondermek islemi iki
kez yaptirabilir (or. acil hak iki kez dusmez ama ikinci deneme "hak_yok" alir ve hak bosa gitmis gorunur).

Cozum (docs/sozlesme-esitleme.md §5 "Ayni istegin tekrari"): PC kabul ettigi her esli POST'un duz cevabini istek
nonce'u altinda ONBELLEK_SURESI_SN tutar. Telefon cevap alamazsa AYNI istegi (ayni zaman, nonce, muhur; bayt bayt ayni)
bir kez daha gonderir. Nonce defteri bunu normalde yeniden oynatma diye reddeder; onbellekte o nonce icin AYNI izli
(metot, yol, zaman basligi, govde) kayit varsa islem YAPILMAZ, saklanan cevap yeni cevap zamaniyla yeniden muhurlenip
gonderilir. Ilk istek hala islenirken tekrar gelirse sonucu (en cok bekleme suresi kadar) beklenir.

Guvenlik: tekrar istegin kendisi kimlik dogrulamasindan gecmis olmalidir (anahtar + zaman penceresi); ayni baytlari
yeniden oynatan saldirgan yalniz zaten gordugu (sifreli) cevabin yeni bir muhurunu alir, islem tekrarlanmaz. Iz farkli
ise (ayni nonce, baska govde: ancak anahtar sahibinin hatasi) kayit kullanilmaz, istek yeniden oynatma sayilir.
"""
import hashlib
import threading

ONBELLEK_SURESI_SN = 120          # = 2 * ZAMAN_PAYI_SN: daha gec gelen tekrar zaten zaman penceresinin disindadir
EN_FAZLA_KAYIT = 64
EN_FAZLA_BAYT = 1024 * 1024        # saklanan duz cevaplarin toplam ust siniri (yazma cevaplari kucuktur)


def istek_izi(metot, yol, zaman, govde):
    """Ayni istegin (bayt bayt) tekrarini taniyan iz: SHA-256(lp(metot) || lp(yol) || lp(zaman) || lp(govde)). Nonce
    onbellegin anahtaridir; POST'ta muhur govdenin kendisidir."""
    h = hashlib.sha256()
    for alan in (metot, yol, zaman or "", govde or b""):
        b = alan.encode("utf-8") if isinstance(alan, str) else bytes(alan)
        h.update(len(b).to_bytes(4, "big") + b)
    return h.digest()


class Kayit:
    """Bir istegin cevabi: islenirken bos; bitince (durum, duz_veri) ya da basarisiz (None)."""
    __slots__ = ("iz", "zaman", "_olay", "sonuc")

    def __init__(self, iz, zaman):
        self.iz, self.zaman = iz, zaman
        self._olay = threading.Event()
        self.sonuc = None

    def bekle(self, sure):
        """Ilk istegin sonucu: (durum, duz_veri | None) | None (bitmedi ya da cevap uretilemedi)."""
        return self.sonuc if self._olay.wait(sure) else None

    def _bitir(self, sonuc):
        self.sonuc = sonuc
        self._olay.set()


class CevapOnbellegi:
    """Is parcacigi guvenli. baslat(nonce, iz) istek kabul edilince, bitir(nonce, durum, veri) cevap uretilince
    (muhurlemeden ONCE, duz ve dolgulu), bul(nonce, iz) tekrar geldiginde cagrilir."""

    def __init__(self, saat, sure=ONBELLEK_SURESI_SN, en_fazla=EN_FAZLA_KAYIT, en_fazla_bayt=EN_FAZLA_BAYT):
        self._saat, self._sure, self._en_fazla, self._en_fazla_bayt = saat, sure, en_fazla, en_fazla_bayt
        self._kilit = threading.Lock()
        self._kayitlar = {}                        # nonce -> Kayit (ekleme sirasiyla)
        self._bayt = 0

    def _budama(self, simdi):
        for n in [n for n, k in self._kayitlar.items() if not 0 <= simdi - k.zaman < self._sure]:
            self._sil(n)
        while len(self._kayitlar) >= self._en_fazla or self._bayt > self._en_fazla_bayt:
            self._sil(next(iter(self._kayitlar)))   # en eski

    def _sil(self, n):
        k = self._kayitlar.pop(n)
        if k.sonuc is not None and k.sonuc[1]:
            self._bayt -= len(k.sonuc[1])
        k._bitir(k.sonuc)                          # bekleyen varsa birakilir

    def baslat(self, nonce, iz):
        with self._kilit:
            simdi = self._saat()
            self._budama(simdi)
            self._kayitlar[nonce] = Kayit(iz, simdi)

    def bitir(self, nonce, durum, veri):
        """Cevap uretildi (duz). veri None: bos govdeli cevap (or. 401). Kayit yoksa (GET, budanmis) bir sey yapmaz."""
        with self._kilit:
            k = self._kayitlar.get(nonce)
            if k is None or k.sonuc is not None:
                return
            veri = bytes(veri) if veri else None
            self._bayt += len(veri) if veri else 0
            k._bitir((int(durum), veri))
            if self._bayt > self._en_fazla_bayt:
                self._budama(self._saat())

    def birak(self, nonce):
        """Cevap uretilemedi (beklenmeyen hata): kayit silinir, bekleyen tekrar cevapsiz kalir."""
        with self._kilit:
            if nonce in self._kayitlar and self._kayitlar[nonce].sonuc is None:
                self._kayitlar.pop(nonce)._bitir(None)

    def bul(self, nonce, iz):
        """Ayni izli, suresi gecmemis kayit | None."""
        with self._kilit:
            k = self._kayitlar.get(nonce)
            if k is None or not 0 <= self._saat() - k.zaman < self._sure:
                return None
            return k if k.iz == iz else None

    def __len__(self):
        with self._kilit:
            return len(self._kayitlar)
