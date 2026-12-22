"""Hedef ve gun olaylari (P10, Qt'siz): hedef servisinin ozetinden cekirdek_tutuldu / gun_tamamlandi, saatten gun_degisti.

- cekirdek_tutuldu: gunun yapilan suresi cekirdek hedefe ilk ulastiginda, gunde bir kez.
- gun_tamamlandi:  gunun hedefine (uyarlanir modda etkin hedef - kucultulmusse kucultulmus deger; plan modunda plan)
                   ilk ulasildiginda, gunde bir kez. Yapilan sure yalniz BITMIS oturumlardan gelir (yoksay=1 haric), bu
                   yuzden olay oturum bitince (ya da hedef kucultulunce / periyodik denetimde) yayinlanir.
"Gunde bir kez" ayarlarda saklanir (olay.son_cekirdek_tutuldu / olay.son_gun_tamamlandi = mantiksal tarih): uygulama
yeniden acilsa da ayni gun tekrar yayinlanmaz.
"""
import logging
from core import olay_yolu as oy
from core.gun import servis_bugunu

_log = logging.getLogger("derstakip.hedef_olaylari")

ANAHTAR_CEKIRDEK = "olay.son_cekirdek_tutuldu"
ANAHTAR_TAMAM = "olay.son_gun_tamamlandi"


class HedefOlaylari:
    def __init__(self, hedef_servisi, settings=None, yol=None):
        """hedef_servisi: HedefServisi ya da onu donduren fonksiyon (None olabilir)."""
        self._hs = hedef_servisi if callable(hedef_servisi) and not hasattr(hedef_servisi, "hedef_ozeti") \
            else (lambda: hedef_servisi)
        self.settings = settings
        self.yol = yol or oy.varsayilan()
        self._bellek = {}                    # ayar yazilamazsa yine gunde bir kez

    def _son(self, anahtar):
        try:
            if self.settings is not None:
                return self.settings.get(anahtar, None)
        except Exception:
            pass
        return self._bellek.get(anahtar)

    def _isaretle(self, anahtar, tarih):
        self._bellek[anahtar] = tarih
        try:
            if self.settings is not None:
                self.settings.set(anahtar, tarih)
        except Exception as e:
            _log.warning("[HedefOlaylari] isaret yazilamadi: %s", e, exc_info=True)

    def denetle(self, ozet=None):
        """Ozeti (verilmezse hedef servisinden) inceler, gerekiyorsa olaylari yayinlar. Donus: ozet | None."""
        hs = self._hs()
        if ozet is None:
            if hs is None:
                return None
            try:
                ozet = hs.hedef_ozeti()
            except Exception as e:
                _log.warning("[HedefOlaylari] ozet okunamadi: %s", e, exc_info=True)
                return None
        tarih = ozet.get("tarih")
        # Olaylar yalniz BITMIS oturumlara gore (canli sure yalniz gosterim: gun icinde geri alinabilir, olay geri alinamaz)
        yapilan = int(ozet.get("biten_dk", ozet.get("yapilan_dk")) or 0)
        cek = int(ozet.get("cekirdek_dk") or 0)
        tuttu = (yapilan >= cek) if ("biten_dk" in ozet and cek > 0) else ozet.get("cekirdek_tuttu")
        if tuttu and self._son(ANAHTAR_CEKIRDEK) != tarih:
            self._isaretle(ANAHTAR_CEKIRDEK, tarih)
            self.yol.yayinla(oy.CEKIRDEK_TUTULDU, {"tarih": tarih, "yapilan_dk": yapilan, "cekirdek_dk": cek})
        hedef = int(ozet.get("hedef_dk") or 0)
        if hedef > 0 and yapilan >= hedef and self._son(ANAHTAR_TAMAM) != tarih:
            self._isaretle(ANAHTAR_TAMAM, tarih)
            self.yol.yayinla(oy.GUN_TAMAMLANDI, {"tarih": tarih, "yapilan_dk": yapilan, "etkin_dk": hedef})
        return ozet

    def hedef_guncellendi(self, ozet, neden):
        if not ozet:
            return
        self.yol.yayinla(oy.HEDEF_GUNCELLENDI, {"tarih": ozet.get("tarih"), "hedef_dk": ozet.get("hedef_dk"),
                                                "etkin_dk": ozet.get("etkin_dk"), "plan_dk": ozet.get("plan_dk"),
                                                "neden": neden})


class GunIzleyici:
    """Mantiksal gun degisince gun_degisti {onceki, yeni} yayinlar (ilk denetim yalniz baslangic degerini alir)."""

    def __init__(self, services, yol=None, bugun_f=None):
        self.services = services
        self.yol = yol or oy.varsayilan()
        self._bugun_f = bugun_f or (lambda: servis_bugunu(self.services).isoformat())
        self.son = None

    def denetle(self):
        try:
            bugun = str(self._bugun_f())
        except Exception as e:
            _log.warning("[GunIzleyici] %s", e, exc_info=True)
            return False
        onceki, self.son = self.son, bugun
        if onceki is not None and onceki != bugun:
            self.yol.yayinla(oy.GUN_DEGISTI, {"onceki": onceki, "yeni": bugun})
            return True
        return False
