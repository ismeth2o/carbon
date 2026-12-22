"""Yardimciya (SYSTEM olarak calisan zamanlanmis gorev, yardimci/opus_site_yardimci.ps1) istek gonderen istemci.

AG SOKETI YOK: istek, yalniz bu kullanicinin yazabildigi `<ProgramData>\\OpusSiteEngel\\istek\\istek.json` dosyasina
atomik yazilir (gecici dosya + os.replace). Yardimci 2 sn'de bir okur.

Istek: {"surum": 1, "sira": <epoch ms>, "komut": "engelle"|"temizle", "bitis": <epoch sn>, "alanlar": [...],
        "imza": hex(HMAC-SHA256(anahtar, "surum|sira|komut|bitis|alan1,alan2,..."))}
Anahtar `anahtar.txt` (64 hex) kurulumda uretilir; yardimci imzayi, sirayi (artan ve simdiye +-120 sn yakin),
komutu, alanlari (yeniden dogrular) ve bitisi (<= simdi + 900 sn) denetler.
"""
import hashlib
import hmac
import json
import logging
import os
import re
import stat
import time
from pathlib import Path

from . import alanlar as al

_log = logging.getLogger("derstakip.eklenti.site_engeli")

SURUM = 1
KLASOR_ADI = "OpusSiteEngel"
EN_UZUN_IZIN_SN = 900            # yardimci bundan uzun bitisi reddeder
SIRA_TOLERANS_MS = 120000        # yardimci sirayi simdiye +-120 sn yakin ister (ps1 $SIRA_TOLERANS_MS)
YAZMA_DENEME = 5                 # yardimci istek.json'u okurken os.replace WinError 5 verebilir: kisa araliklarla tekrar
YAZMA_ARALIK_SN = 0.05
YANIT_BEKLEME_SN = 6             # yardimci 2 sn'de bir okur; bu sureden sonra yanit yoksa "yanit vermiyor"
# yardimci_durumu() kodlari
KURULU_DEGIL, BEKLENIYOR, YANIT_YOK, REDDETTI, HATA, TAMAM = (
    "kurulu_degil", "bekleniyor", "yanit_yok", "reddetti", "hata", "tamam")
KOMUT_ENGELLE, KOMUT_TEMIZLE = "engelle", "temizle"
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def varsayilan_klasor():
    kok = os.environ.get("ProgramData") or r"C:\ProgramData"
    return Path(kok) / KLASOR_ADI


def imza_metni(surum, sira, komut, bitis, alanlar):
    return f"{int(surum)}|{int(sira)}|{komut}|{int(bitis)}|{','.join(alanlar)}"


def imzala(anahtar_bayt, metin):
    return hmac.new(anahtar_bayt, metin.encode("ascii"), hashlib.sha256).hexdigest()


class YardimciIstemcisi:
    def __init__(self, klasor=None, saat=time.time, monoton=time.monotonic, uyu=time.sleep):
        self.klasor = Path(klasor) if klasor is not None else varsayilan_klasor()
        self._saat = saat
        self._monoton = monoton
        self._uyu = uyu
        self._son_sira = 0
        self.son_gonderilen = None       # (sira, komut, monoton zaman) - yalniz basariyla yazilan istek
        self.son_hata = None

    @property
    def istek_yolu(self):
        return self.klasor / "istek" / "istek.json"

    @property
    def durum_yolu(self):
        return self.klasor / "durum.json"

    def _anahtar(self):
        try:
            metin = (self.klasor / "anahtar.txt").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            return None
        return bytes.fromhex(metin) if _HEX64.match(metin) else None

    def kurulu_mu(self):
        return self._anahtar() is not None and self.istek_yolu.parent.is_dir()

    def _sira(self):
        simdi = int(self._saat() * 1000)
        if self._son_sira > simdi + SIRA_TOLERANS_MS:
            # Saat geri alindi (ya da yanlis ileri saat duzeltildi): eski sira ileride kalirsa her istek yardimcida
            # 'sira saatle uyusmuyor' ile reddedilir ve PC engeli yeniden baslatmaya dek oluyordu. Yardimci da kendi
            # son_sira'sini ayni kuralla sifirliyor (Reset-IleriSira); tekrar oynatma acilmaz, cunku her istek yine
            # simdiye +-120 sn yakin ve artan sirali olmak zorunda.
            _log.warning("istek sırası saatten ileride (saat geri alınmış); sıfırlandı")
            self._son_sira = 0
        s = max(simdi, self._son_sira + 1)
        self._son_sira = s
        return s

    def _gonder(self, komut, alanlar, bitis):
        anahtar = self._anahtar()
        if anahtar is None or not self.istek_yolu.parent.is_dir():
            self.son_hata = "Yardımcı kurulu değil."
            return False
        sira = self._sira()
        istek = {"surum": SURUM, "sira": sira, "komut": komut, "bitis": int(bitis), "alanlar": list(alanlar),
                 "imza": imzala(anahtar, imza_metni(SURUM, sira, komut, bitis, alanlar))}
        gecici = self.istek_yolu.with_name(f"istek.{os.getpid()}.tmp")
        try:
            gecici.write_text(json.dumps(istek, ensure_ascii=True), encoding="ascii")
            for deneme in range(YAZMA_DENEME):
                try:
                    os.replace(gecici, self.istek_yolu)
                    break
                except PermissionError:
                    if deneme == YAZMA_DENEME - 1:
                        raise
                    if deneme == 0:
                        # G15 K05: istek.json salt okunur yapilmissa (attrib +r) os.replace hep reddedilir; bayragi kaldir.
                        try:
                            os.chmod(self.istek_yolu, stat.S_IWRITE | stat.S_IREAD)
                        except OSError:
                            pass
                    self._uyu(YAZMA_ARALIK_SN)
        except OSError as e:
            self.son_hata = f"İstek yazılamadı: {e}"
            _log.warning("yardımcı isteği yazılamadı: %s", e)
            try:
                gecici.unlink()
            except OSError:
                pass
            return False
        self.son_hata = None
        self.son_gonderilen = (sira, komut, self._monoton())
        return True

    def engelle(self, alanlar, sure_sn):
        """Dogrulanmis alanlari simdi + sure_sn'ye kadar engelle (sure 900 sn ile sinirli)."""
        temiz = al.genislet(alanlar)
        if not temiz:
            return self.temizle()
        sure = min(EN_UZUN_IZIN_SN, max(30, int(sure_sn)))
        return self._gonder(KOMUT_ENGELLE, temiz, int(self._saat()) + sure)

    def temizle(self):
        return self._gonder(KOMUT_TEMIZLE, [], 0)

    def durum(self):
        """Yardimcinin yazdigi durum.json (yoksa/bozuksa None)."""
        try:
            if self.durum_yolu.stat().st_size > 65536:
                return None
            d = json.loads(self.durum_yolu.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) else None

    def yardimci_durumu(self):
        """Yardimcinin son istege gercek yaniti (durum.json: surum, aktif, bitis, alan_sayisi, son_sira, son_hata).
        Donus: {"kod": KURULU_DEGIL|BEKLENIYOR|YANIT_YOK|REDDETTI|HATA|TAMAM, "aktif", "bitis", "alan_sayisi", "hata"}."""
        if not self.kurulu_mu():
            return {"kod": KURULU_DEGIL, "aktif": False, "bitis": None, "alan_sayisi": 0, "hata": None}
        d = self.durum() or {}
        hata = d.get("son_hata")
        hata = _temiz_metin(hata) if isinstance(hata, str) and hata.strip() else None
        sonuc = {"aktif": d.get("aktif") is True, "bitis": d.get("bitis") if isinstance(d.get("bitis"), int) else None,
                 "alan_sayisi": d.get("alan_sayisi") if isinstance(d.get("alan_sayisi"), int) else 0, "hata": hata}
        try:
            son_sira = int(d.get("son_sira") or 0)
        except (TypeError, ValueError):
            son_sira = 0
        if self.son_gonderilen is not None and son_sira < self.son_gonderilen[0]:
            gecen = self._monoton() - self.son_gonderilen[2]
            if gecen < YANIT_BEKLEME_SN:
                return dict(sonuc, kod=BEKLENIYOR)
            return dict(sonuc, kod=REDDETTI if hata else YANIT_YOK)
        if not d:
            return dict(sonuc, kod=YANIT_YOK if self.son_gonderilen is not None else BEKLENIYOR)
        return dict(sonuc, kod=HATA if hata else TAMAM)


def _temiz_metin(m, uzunluk=160):
    """Yardimcidan gelen metin: kontrol karakterleri atilir, kisaltilir (arayuzde guvenle gosterilir)."""
    return "".join(c for c in m if c.isprintable())[:uzunluk]
