"""Mola hatirlatmasi (gunluk kullanim sozlesmesi, is M). Qt'siz, saf zamanlama mantigi.

- Mola (normal mola ya da ihtiyac molasi) bitince bir bildirim.
- Mola suresi 10 dk ya da daha uzunsa ek olarak bitmeden 1 dk once bir bildirim.
Baska hatirlatma yok. Ceza / hak / seviye / mola suresi DEGISMEZ: bu sinif yalniz okur, hicbir sey yazmaz.

Kullanim: arayuz zamanlayicisi her saniye `adim(...)` cagirir (makine_durumu + makinenin kalan_sn()); donen olaylar (BIR_DK, BITTI) tepsi balonuyla gosterilir.
Her mola (bitis anina gore) icin her olay en cok bir kez doner. Kullanici molayi erken bitirdiyse (Devam / Durdur)
"bitti" bildirimi gelmez.
"""

UZUN_MOLA_SN = 600              # bu kadar ya da daha uzun molada 1 dk kala uyari
ON_UYARI_SN = 60
ON_UYARI_ALT_SN = 15            # 15 sn'den az kalmissa (uygulama gec acildi) "1 dk kaldi" yerine yalniz "bitti"
BITIS_PAYI_SN = 2               # moddan cikis bitise bu kadar yakinsa "sure doldu" sayilir

BIR_DK = "bir_dk"
BITTI = "bitti"

MOLA = "mola"
IHTIYAC = "ihtiyac"

METINLER = {
    (MOLA, BIR_DK): "Molanın bitmesine 1 dakika kaldı. Masaya dönmeye hazırlan.",
    (MOLA, BITTI): "Molan bitti. Masaya dön ve Devam'a bas.",
    (IHTIYAC, BIR_DK): "İhtiyaç molanın bitmesine 1 dakika kaldı.",
    (IHTIYAC, BITTI): "İhtiyaç molan bitti. Masaya dön ve Devam'a bas.",
}
BASLIK = "Mola"


def metin(tur, olay):
    return METINLER.get((tur, olay), METINLER[(MOLA, olay)])


class MolaHatirlatici:
    """Durumlu, saf. `adim(tur, kimlik, kalan_sn, sure_sn, simdi, asim=None)`:
    tur: MOLA | IHTIYAC | None (mola yok); kimlik: molayi ayirt eden sabit deger (makinenin bitis_ts'i);
    kalan_sn: bitise kalan saniye; sure_sn: molanin toplam suresi; simdi: duvar saati (epoch sn);
    asim: makine asimda mi (makine.durum.asim_suruyor()). Normal mola suresi dolunca makine asima gecer; Devam/Durdur
    ile erken cikista asim yoktur. Verilirse normal molanin "bitti"si YALNIZ asim True iken (son 2 sn icinde Devam'a
    basinca balon cikmaz); None ise eski zaman payi kurali (BITIS_PAYI_SN). Ihtiyac molasi dolunca asima gecmez
    (modlar kapanir), onda her zaman zaman payi kurali.
    Donus: gosterilecek olaylar listesi [(tur, olay)]."""

    def __init__(self):
        self._kimlik = None             # suren molanin kimligi
        self._tur = None
        self._bitis = None              # tahmini bitis (duvar saati; her adimda tazelenir)
        self._gonderilen = set()

    def adim(self, tur, kimlik, kalan_sn, sure_sn, simdi, asim=None):
        olaylar = []
        simdi = float(simdi)
        if tur is None or kimlik is None:
            # mola yok: az once suren mola suresi dolarak mi bitti? (erken Devam/Durdur'da bildirim yok)
            if asim is not None and self._tur == MOLA:
                doldu = bool(asim)
            else:
                doldu = self._bitis is not None and simdi >= self._bitis - BITIS_PAYI_SN
            if self._kimlik is not None and BITTI not in self._gonderilen and doldu:
                olaylar.append((self._tur, BITTI))
            self._kimlik = self._tur = self._bitis = None
            self._gonderilen = set()
            return olaylar
        if self._kimlik != kimlik or self._tur != tur:
            self._kimlik, self._tur, self._gonderilen = kimlik, tur, set()
        kalan = float(kalan_sn or 0)
        self._bitis = simdi + kalan
        if kalan <= 0:
            if BITTI not in self._gonderilen:
                self._gonderilen.add(BITTI)
                olaylar.append((tur, BITTI))
            return olaylar
        if (int(sure_sn or 0) >= UZUN_MOLA_SN and ON_UYARI_ALT_SN < kalan <= ON_UYARI_SN
                and BIR_DK not in self._gonderilen):
            self._gonderilen.add(BIR_DK)
            olaylar.append((tur, BIR_DK))
        return olaylar


def makine_durumu(durum):
    """OturumDurumu -> (tur, kimlik, sure_sn) | (None, None, 0). Kimlik = makinenin bitis_ts'i (mola boyunca sabit)."""
    if durum is None:
        return None, None, 0
    if getattr(durum, "ihtiyac_modu", False):
        tur = IHTIYAC
    elif getattr(durum, "mola_modu", False):
        tur = MOLA
    else:
        return None, None, 0
    kimlik = getattr(durum, "bitis_ts", None)
    if kimlik is None:
        return None, None, 0
    return tur, kimlik, int(getattr(durum, "planlanan_sn", 0) or 0)
