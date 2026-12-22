"""HedefServisi'nin elle belirlenen gunluk hedef metotlari (ayar, erteleme, bekleyen deger)."""
import logging

from services.hedef_hesap import ELLE_ALT_DK, ELLE_UST_DK, ELLE_VARSAYILAN_DK, ELLE_ANAHTARLARI, _tarih

_log = logging.getLogger("derstakip.hedef")


class ElleHedef:
    """HedefServisi'ne karistirilir: elle hedef ve ertelenen dusus."""

    def elle_dk(self):
        """hedef.elle_dk (10-900); kayitsiz/gecersizse work.daily_goal_minutes (aralikta ise) ya da 180."""
        for anahtar in ("hedef.elle_dk", "work.daily_goal_minutes"):
            try:
                v = int(float(self._ayar(anahtar, 0)))
            except (TypeError, ValueError):
                continue
            if ELLE_ALT_DK <= v <= ELLE_UST_DK:
                return v
        return ELLE_VARSAYILAN_DK

    def elle_hedef_ayarla(self, dk, gun=None):
        """Elle gunluk hedef (10-900 dk dogrulanir; gecersizse ValueError, hicbir sey yazilmaz). -> bugunku gun hedefi.

        Ayar gevsetme kurali (core/ayar_gevsetme): bugunun etkin hedefine esit ya da yuksek deger HEMEN gecerli olur
        (mod 'elle', bugunun kaydi guncellenir). Dusuk deger bir gevsetmedir: bugunun hedefi degismez, istek sonraki
        mantiksal gun baslangicinda (en az 1 saat sonra) yururluge girer (elle_hedef_bekleyen). Bugun icin hedefi
        dusurmenin yolu, en az cekirdek hedefe inen "Hedefi kucult"tur."""
        from core.ayar_dogrulama import elle_hedef_dogrula
        dk = elle_hedef_dogrula(dk)
        if self.settings is None:
            raise ValueError("Ayarlar yok.")
        bugun = self.bugun()
        g = _tarih(gun) if gun is not None else bugun
        if dk < self.etkin_hedef(bugun):
            self._elle_dususu_ertele(dk)
            return self.etkin_hedef(g)
        self.settings.set("hedef.elle_dk", dk)
        self.settings.set("hedef.mod", "elle")
        self._elle_bekleyenini_sil()
        if self._kayit_al(g) is not None and g == bugun:
            # kullanici hedefi acikca yeniden belirledi: bugunku kucultme (ayni deger girilse de) sifirlanir ve
            # bu oturumda kapanis onerisi bir daha uygulanmaz
            self.db.conn.execute("UPDATE hedef_gecmisi SET kucultuldu_dk = NULL WHERE tarih = ?", (g.isoformat(),))
            self.db.conn.commit()
            self._kapanis_atla = g
        return self.etkin_hedef(g)

    def _simdi_sn(self, gec=False):
        """Uygulama saati gercekse iki saatin (duvar + monotonik) sikidan yana olani: vade denetimi ERKEN, yeni istegin
        gecerlilik ani GEC saatle. Windows saatini oynatmak ertelenen dususu one cekemez. Sahte saat aynen kullanilir."""
        if self.clock is None or getattr(self.clock, "_fake", True) is None:
            from core import guvenli_saat
            s = guvenli_saat.varsayilan()
            return s.gec() if gec else s.erken()
        try:
            return self.clock.now().timestamp()
        except Exception:
            from core import guvenli_saat
            return guvenli_saat.varsayilan().erken()

    def _elle_dususu_ertele(self, dk):
        """Elle hedefin dusurulmesini (ve gerekirse 'elle' moduna gecisi) ertelenmis ayar olarak yazar. Tarih one
        cekilmez: yeni istek eskisinin gecerlilik anini korur (core/ayar_gevsetme.degistir ile ayni kural)."""
        from core import ayar_gevsetme as ag
        d = ag.depo(self.settings)
        b = d.bekleyenler()
        gecerli = ag.gecerlilik_ani(self._simdi_sn(gec=True), d.get(ag.GUN_BAS_ANAHTARI, ag.VARSAYILAN_GUN_BAS_SAATI))
        gecerli = max([gecerli] + [b[k]["gecerli"] for k in ELLE_ANAHTARLARI if k in b])
        b["hedef.elle_dk"] = {"deger": int(dk), "gecerli": int(gecerli)}
        if self.elle_mi():
            b.pop("hedef.mod", None)
        else:
            b["hedef.mod"] = {"deger": "elle", "gecerli": int(gecerli)}
        d.bekleyenleri_yaz(b)

    def _elle_bekleyenini_sil(self):
        from core import ayar_gevsetme as ag
        d = ag.depo(self.settings)
        b = d.bekleyenler()
        if any(b.pop(k, None) is not None for k in list(ELLE_ANAHTARLARI)):
            d.bekleyenleri_yaz(b)

    def elle_hedef_bekleyen(self):
        """Ertelenmis elle hedef dususu: {"dk", "gecerli" (epoch sn)} | None (arayuz bilgi metni icin)."""
        if self.settings is None:
            return None
        from core import ayar_gevsetme as ag
        try:
            g = ag.depo(self.settings).bekleyenler().get("hedef.elle_dk")
        except Exception:
            return None
        return {"dk": int(g["deger"]), "gecerli": int(g["gecerli"])} if g else None

    def _vadesi_gelenleri_uygula(self):
        """Vadesi gelen ertelenmis gevsetmeler (elle hedef dususu dahil) uygulama acikken de gun basinda gecerli
        olsun: kurallı bir ayar okunurken uygulanir."""
        from core.ayar_gevsetme import uygula_vadesi_gelenler
        try:
            uygula_vadesi_gelenler(self.settings, self._simdi_sn())
        except Exception:
            _log.debug("ertelenmis ayarlar uygulanamadi", exc_info=True)
