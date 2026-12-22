"""Oyun engelleyici motoru: ayarlar, gevsetmeyi erteleme (bekleyen deger) ve engelleme listesi."""
import logging

from core.ayar_gevsetme import gecerlilik_ani
from . import surecler as sr
from .motor_sabitleri import VARSAYILAN_HEDEFLER, YUKSEK, ORTA, GEVSEYEBILEN, SAYISAL, _hedef_listesi, _bool

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")


class AyarYonetimi:
    """EngelMotoru'na karistirilir: ayar ve hedef listesi."""

    # ------------------------------------------------------------------ ayarlar
    def _get(self, k, v=None):
        try:
            return self.ayarlar.get(k, v) if self.ayarlar is not None else v
        except Exception as e:                       # noqa: BLE001
            _log.warning("ayar okunamadı (%s): %s", k, e)
            return v

    def _set(self, k, v):
        try:
            if self.ayarlar is not None:
                self.ayarlar.set(k, v)
        except Exception as e:                       # noqa: BLE001
            _log.warning("ayar yazılamadı (%s): %s", k, e)

    def acik(self):
        return _bool(self._get("acik"), True)

    def acik_ayarla(self, v):
        self._iste("acik", bool(v))

    def yalniz_yuksek(self):
        return _bool(self._get("yalniz_yuksek"), True)

    def yalniz_yuksek_ayarla(self, v):
        self._iste("yalniz_yuksek", bool(v))

    @staticmethod
    def _sayi_normal(anahtar, deger):
        v0, alt, ust = SAYISAL[anahtar]
        try:
            return min(ust, max(alt, int(deger)))
        except (TypeError, ValueError):
            return v0

    def sayi(self, anahtar):
        return self._sayi_normal(anahtar, self._get(anahtar, SAYISAL[anahtar][0]))

    def sayi_ayarla(self, anahtar, deger):
        v0, alt, ust = SAYISAL[anahtar]
        self._iste(anahtar, min(ust, max(alt, int(deger))))

    # ---- bekleyen (ertelenmis) gevsetmeler
    def _etkin(self, k):
        if k == "acik":
            return self.acik()
        if k == "yalniz_yuksek":
            return self.yalniz_yuksek()
        if k == "hedefler":
            return self.hedefler()
        return self.sayi(k)

    @staticmethod
    def _gevsetir(k, etkin, yeni):
        if k == "acik":
            return bool(etkin) and not yeni
        if k == "yalniz_yuksek":
            return not etkin and bool(yeni)
        if k == "hedefler":
            return any(x not in yeni for x in etkin)
        return yeni > etkin                          # uyari_sn, izin_dk, izin_hakki: buyuk = gevsek

    def _bekleyen_kayit(self):
        v = self._get("bekleyen_ayar")
        if not isinstance(v, dict) or not isinstance(v.get("degerler"), dict):
            return None
        degerler = {k: self._normal(k, v["degerler"][k]) for k in GEVSEYEBILEN if k in v["degerler"]}
        try:
            zaman = float(v.get("zaman") or 0)
        except (TypeError, ValueError):
            zaman = 0.0
        return {"degerler": degerler, "gun": str(v.get("gun") or ""), "zaman": zaman}

    def _bekleyen_yaz(self, kayit):
        self._set("bekleyen_ayar", kayit if kayit and kayit["degerler"] else {})

    def bekleyen_ayar(self):
        """{anahtar: istenen deger}: engel bitince uygulanacak gevsetmeler (arayuz ayri gosterir)."""
        k = self._bekleyen_kayit()
        return dict(k["degerler"]) if k else {}

    def bekleyen_var(self):
        return bool(self.bekleyen_ayar())

    def istenen(self, k):
        """Arayuz icin: bekleyen istek varsa o, yoksa yururlukteki deger."""
        b = self.bekleyen_ayar()
        return b[k] if k in b else self._etkin(k)

    def istenen_hedefler(self):
        return list(self.istenen("hedefler"))

    def _iste(self, k, yeni):
        """Kullanicinin ayar istegi: engel gerekliyken gevsetme bekler, aksi hemen yazilir."""
        self.degerlendir()
        yeni = self._normal(k, yeni)
        etkin = self._etkin(k)
        kayit = self._bekleyen_kayit() or {"degerler": {}, "gun": "", "zaman": 0.0}
        if self.gerekli and self._gevsetir(k, etkin, yeni):
            if k == "hedefler":                      # eklenenler hemen, cikarilanlar bekler
                birlesik = etkin + [x for x in yeni if x not in etkin]
                if birlesik != etkin:
                    self._set("hedefler", birlesik)
            kayit["degerler"][k] = yeni
            kayit["gun"] = self.bugun()
            kayit["zaman"] = max(kayit["zaman"], float(self._saat()))
            self._bekleyen_yaz(kayit)
            _log.info("gevşetme engel bitene dek bekliyor: %s", k)
        else:
            self._set(k, yeni)
            if kayit["degerler"].pop(k, None) is not None:
                self._bekleyen_yaz(kayit)
        self.degerlendir()

    def _vadesi_geldi(self, kayit):
        """Sonraki mantiksal gun: uygulamanin gunu degisti VE gercek zamanda (sabit +03:00) gun baslangici gecti."""
        return (bool(kayit["gun"]) and self.bugun() != kayit["gun"]
                and self._saat() >= gecerlilik_ani(kayit["zaman"]))

    def _bekleyenleri_uygula(self, kayit):
        for k, v in kayit["degerler"].items():
            self._set(k, v)
        self._set("bekleyen_ayar", {})
        _log.info("bekleyen ayarlar uygulandı: %s", ", ".join(sorted(kayit["degerler"])))

    def izinli_seviyeler(self):
        return (YUKSEK,) if self.yalniz_yuksek() else (YUKSEK, ORTA)

    # ---- hedef listesi
    def hedefler(self):
        return _hedef_listesi(self._get("hedefler"))

    def hedef_ekle(self, ad, onay_f=None):
        """(True, mesaj) | (False, mesaj). Korumali/gecersiz ad reddedilir. Tarayici/iletisim/gelistirici araci
        (sr.riskli_mi) ise `onay_f(uyari_metni) -> bool` ile ONAY istenir; onay_f yoksa ya da onay verilmezse eklenmez."""
        ok, normal = sr.hedef_ad_dogrula(ad)
        if not ok:
            return False, normal
        liste = self.istenen_hedefler()
        if normal in liste:
            return False, f"{normal} zaten listede."
        if sr.riskli_mi(normal):
            if onay_f is None:
                return False, sr.RISKLI_UYARI
            if not onay_f(sr.RISKLI_UYARI):
                return False, f"{normal} listeye eklenmedi."
        liste.append(normal)
        self._iste("hedefler", liste)
        return True, f"{normal} listeye eklendi."

    def hedef_cikar(self, ad):
        """Istenen listeden cikarir. Engel gerekliyken cikarma engel bitince gecerli olur (BEKLEYEN_METNI)."""
        normal = sr.ad_normalize(ad)
        liste = self.istenen_hedefler()
        if normal not in liste:
            return False
        liste.remove(normal)
        self._iste("hedefler", liste)
        return True

    def hedefleri_sifirla(self):
        self._iste("hedefler", list(VARSAYILAN_HEDEFLER))
