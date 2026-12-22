"""Gevsetme gunlugu (Asama 3 ortak sozlesmesi; Qt'siz, saf Python).

Engeli gevseten kararlarin notr kaydi: haftalik aynada (Haftam sayfasi) gri satir olarak gosterilir, kirmizi degil,
sorgu sorulmaz. Yalniz an, tur ve kisa aciklama tutulur; kisisel not ya da gerekce yok.

Turler:
- ACIL       : gunluk acil hak kullanildi (saatli engel o gun 00:00'a dek kalkti). Kaynak "pc" ya da "telefon".
- YARIN      : gevseten bir degisiklik istendi, ertesi gun 00:00'da gecerli olacak.
- VAZGECILDI : bekleyen gevsetmeden vazgecildi (bilgi; aynada sayilmaz).

Depo: SettingsManager benzeri get/set nesnesi (anahtar AYAR). En cok EN_FAZLA kayit (en yeniler). GUN_SAKLA yazarken
budama icin KULLANILMAZ: saat ileri alinip yazilan tek kayit eski kayitlarin hepsini (or. acil hak)
silerdi; okumada zaten son `gun` gun gosterilir.
"""
import time
from datetime import datetime, timedelta, timezone

AYAR = "asama3.gevsetmeler"
EN_FAZLA = 200
GUN_SAKLA = 35
ACIL, YARIN, VAZGECILDI = "acil", "yarin", "vazgecildi"
TURLER = (ACIL, YARIN, VAZGECILDI)
KAYNAKLAR = ("pc", "telefon")
_TZ = timezone(timedelta(hours=3))
_GUNLER = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
_ACIKLAMA_EN_UZUN = 80


class GevsetmeGunlugu:
    """ayarlar: get(k, v)/set(k, v) sunan nesne. saat: () -> epoch sn."""

    def __init__(self, ayarlar, saat=time.time):
        self.ayarlar = ayarlar
        self.saat = saat

    def _oku(self):
        try:
            ham = self.ayarlar.get(AYAR, []) or []
        except Exception:                                   # noqa: BLE001
            return []
        sonuc = []
        for k in ham if isinstance(ham, list) else []:
            if not isinstance(k, dict):
                continue
            an, tur = k.get("an"), k.get("tur")
            if isinstance(an, bool) or not isinstance(an, (int, float)) or tur not in TURLER:
                continue
            kaynak = k.get("kaynak") if k.get("kaynak") in KAYNAKLAR else "pc"
            aciklama = str(k.get("aciklama") or "")[:_ACIKLAMA_EN_UZUN]
            sonuc.append({"an": int(an), "tur": tur, "kaynak": kaynak, "aciklama": aciklama})
        sonuc.sort(key=lambda k: k["an"])
        return sonuc

    def ekle(self, tur, kaynak="pc", aciklama=""):
        if tur not in TURLER:
            raise ValueError("bilinmeyen tur")
        kaynak = kaynak if kaynak in KAYNAKLAR else "pc"
        simdi = int(self.saat())
        kayitlar = self._oku()                              # zamana gore budama yok (modul belgesi); yalniz sayi siniri
        kayitlar.append({"an": simdi, "tur": tur, "kaynak": kaynak, "aciklama": str(aciklama or "")[:_ACIKLAMA_EN_UZUN]})
        kayitlar = kayitlar[-EN_FAZLA:]
        try:
            self.ayarlar.set(AYAR, kayitlar)
        except Exception:                                   # noqa: BLE001
            pass
        return kayitlar[-1]

    def son_gunler(self, gun=7):
        sinir = int(self.saat()) - gun * 86400
        return [k for k in self._oku() if k["an"] >= sinir]

    def ozet_satiri(self, gun=7):
        """Aynadaki gri satir: 'Gevşetmeler: Sal 21:10 acil hak · Cum yarından itibaren 1 değişiklik'. Yoksa ''."""
        parcalar = []
        yarin_sayisi = {}
        for k in self.son_gunler(gun):
            t = datetime.fromtimestamp(k["an"], _TZ)
            gun_adi = _GUNLER[t.weekday()]
            if k["tur"] == ACIL:
                parcalar.append(f"{gun_adi} {t:%H:%M} acil hak")
            elif k["tur"] == YARIN:
                yarin_sayisi[gun_adi] = yarin_sayisi.get(gun_adi, 0) + 1
        for g, n in yarin_sayisi.items():
            parcalar.append(f"{g} yarından itibaren {n} değişiklik")
        return ("Gevşetmeler: " + " · ".join(parcalar)) if parcalar else ""
