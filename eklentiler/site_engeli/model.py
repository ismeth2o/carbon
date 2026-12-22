"""Site engeli veri modeli (Qt'siz): kullanicinin site listesi eklentinin ayar ad alaninda tutulur.

Ayar `siteler`: [{kimlik, ad, alanlar: [..], hedef: telefon|pc|ikisi, aktif: bool, hazir: grup kimligi|None}]
Ayar `surum`: liste her degistiginde 1 artar (Asama 2'de telefon bu sayiyla degisikligi anlar).

Ayar `engel_nedenleri`: dersten BAGIMSIZ engel nedenleri [{kaynak, bitis: epoch sn|None (suresiz), baslangic}].
  Ders nedeni burada tutulmaz (oturum olaylarindan gelir). kaynak KALICI_KAYNAKLAR'dan biri; her kaynaktan en fazla bir
  kayit. Yeni tetikleyici (ör. "zamanlama", "mola_sonrasi") = KALICI_KAYNAKLAR'a ad + onu ekleyen/kaldiran kod.
Ayar `gruplar` (kullanici gruplari): [{kimlik, ad, siteler: [site kimligi, ..]}]. Site kayitlarindan AYRI tutulur
  (eski `siteler` kaydi aynen yuklenir). Bir site en fazla bir grupta; silinen site gruptan da cikar; grup silinince
  siteleri listede kalir. Gruplar `surum`u da artirir (telefon degisikligi anlar).
Ayar `veri_surumu`: yoksa 1 (gruplardan once). yukselt() 2'ye tasir: yalniz `gruplar` + `veri_surumu` yazar.
Asama 2 (telefon) icin `paylasim_ozeti(...)` -> {aktif, bitis_zamani, liste, surum} hazirdir; AG UCU YOK.
  liste girdileri: {ad, alanlar, grup: grup kimligi|None} (grup adlari motor.paylasim_ozeti "gruplar"inda).
Ayar elle bozulsa bile okuma sirasinda her girdi yeniden dogrulanir (gecersiz alanlar atilir).
"""
import logging
import re

from . import alanlar as al

_log = logging.getLogger("derstakip.eklenti.site_engeli")

EN_FAZLA_SITE = 50
EN_FAZLA_GRUP = 20
AD_UZUNLUK = 40
GRUP_AYARI = "gruplar"
VERI_SURUMU_AYARI = "veri_surumu"
VERI_SURUMU = 2                                       # 1: yalniz siteler; 2: + kullanici gruplari
_KIMLIK_RE = re.compile(r"^[a-z0-9_]{1,40}$")

NEDEN_AYARI = "engel_nedenleri"
KAYNAK_DERS = "ders"                                  # yalniz motorun urettigi (kalici degil) neden
KAYNAK_ELLE = "elle"
KAYNAK_TAKVIM = "takvim"                              # saatli engel: motorun takvim_f'ten urettigi (kalici degil) neden
# Ayarda saklanan, dersten bagimsiz nedenler. Ileride: "zamanlama" (her gun belirli saatler), "mola_sonrasi".
KALICI_KAYNAKLAR = (KAYNAK_ELLE,)


def _bool(v, varsayilan):
    if v is None:
        return varsayilan
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "evet", "on", "acik")


def _zaman(v):
    """Epoch sn (pozitif int) ya da None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v) if v > 0 else None


def varsayilan_liste():
    """Ilk acilista hazir gruplar: hepsi aktif, YouTube telefon, digerleri ikisi."""
    return [{"kimlik": k, "ad": g["ad"], "alanlar": list(g["alanlar"]), "hedef": g["hedef"], "aktif": True,
             "hazir": k} for k, g in al.HAZIR_GRUPLAR.items()]


def _girdi_temizle(g):
    """Ayardan gelen girdiyi dogrular; bozuksa None."""
    if not isinstance(g, dict):
        return None
    kimlik = str(g.get("kimlik") or "")
    if not _KIMLIK_RE.match(kimlik):
        return None
    ad = str(g.get("ad") or "").strip()[:AD_UZUNLUK] or kimlik
    hedef = g.get("hedef") if g.get("hedef") in al.HEDEFLER else al.HEDEF_IKISI
    ham = g.get("alanlar")
    if not isinstance(ham, (list, tuple)):
        return None
    alanlar = []
    for a in ham[:al.EN_FAZLA_SITE_ALANI]:
        ok, n = al.alan_adi_dogrula(str(a))
        if ok and n not in alanlar:
            alanlar.append(n)
    if not alanlar:
        return None
    hazir = g.get("hazir") if g.get("hazir") in al.HAZIR_GRUPLAR else None
    return {"kimlik": kimlik, "ad": ad, "alanlar": alanlar, "hedef": hedef, "aktif": _bool(g.get("aktif"), True),
            "hazir": hazir}


class SiteListesi:
    def __init__(self, ayarlar):
        self.ayarlar = ayarlar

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

    # ------------------------------------------------------------------ okuma
    def siteler(self):
        v = self._get("siteler")
        if not isinstance(v, (list, tuple)):
            return varsayilan_liste()
        sonuc, gorulen = [], set()
        for g in v[:EN_FAZLA_SITE]:
            t = _girdi_temizle(g)
            if t is not None and t["kimlik"] not in gorulen:
                gorulen.add(t["kimlik"])
                sonuc.append(t)
        return sonuc

    def surum(self):
        try:
            return max(0, int(self._get("surum", 0) or 0))
        except (TypeError, ValueError):
            return 0

    def bul(self, kimlik):
        return next((s for s in self.siteler() if s["kimlik"] == kimlik), None)

    def pc_alanlari(self):
        """PC'de engellenecek alanlar (hedef pc/ikisi + aktif), hosts icin genisletilmis."""
        ham = [a for s in self.siteler() if s["aktif"] and al.hedef_pc_mi(s["hedef"]) for a in s["alanlar"]]
        return al.genislet(ham)

    def telefon_listesi(self):
        uye = self.grup_eslemesi()
        return [{"ad": s["ad"], "alanlar": list(s["alanlar"]), "grup": uye.get(s["kimlik"])} for s in self.siteler()
                if s["aktif"] and al.hedef_telefon_mu(s["hedef"])]

    def paylasim_ozeti(self, aktif, bitis_zamani):
        """Asama 2: telefona sunulacak model. (Ag ucu henuz yok.)"""
        return {"aktif": bool(aktif), "bitis_zamani": int(bitis_zamani) if aktif and bitis_zamani else None,
                "liste": self.telefon_listesi(), "surum": self.surum()}

    # ------------------------------------------------------------------ engel nedenleri (dersten bagimsiz)
    def nedenler(self, simdi=None):
        """Gecerli kalici nedenler [{kaynak, bitis, baslangic}] (KALICI_KAYNAKLAR sirasiyla). simdi verilirse suresi
        dolanlar (bitis <= simdi) atlanir (ayara yazilmaz; bkz. suresi_dolanlari_temizle)."""
        v = self._get(NEDEN_AYARI)
        if not isinstance(v, (list, tuple)):
            return []
        bulunan = {}                                 # her kaynagin ILK gecerli kaydi (sonrakiler yok sayilir)
        for g in v[:20]:
            if not isinstance(g, dict) or g.get("kaynak") not in KALICI_KAYNAKLAR or g["kaynak"] in bulunan:
                continue
            bitis = _zaman(g.get("bitis"))
            if g.get("bitis") is not None and bitis is None:
                continue                             # bozuk bitis: suresiz sayma, at
            bulunan[g["kaynak"]] = {"kaynak": g["kaynak"], "bitis": bitis, "baslangic": _zaman(g.get("baslangic"))}
        return [bulunan[k] for k in KALICI_KAYNAKLAR
                if k in bulunan and (simdi is None or bulunan[k]["bitis"] is None or bulunan[k]["bitis"] > simdi)]

    def neden_bul(self, kaynak, simdi=None):
        return next((n for n in self.nedenler(simdi) if n["kaynak"] == kaynak), None)

    def neden_ekle(self, kaynak, bitis, baslangic):
        """Kaynagin kaydini yazar (varsa degistirir). bitis None = suresiz."""
        if kaynak not in KALICI_KAYNAKLAR:
            raise ValueError(f"bilinmeyen engel kaynağı: {kaynak!r}")
        liste = [n for n in self.nedenler() if n["kaynak"] != kaynak]
        liste.append({"kaynak": kaynak, "bitis": None if bitis is None else int(bitis), "baslangic": int(baslangic)})
        self._set(NEDEN_AYARI, liste)

    def neden_kaldir(self, kaynak=None):
        """kaynak None: hepsi. Donus: bir kayit kaldirildi mi."""
        eski = self.nedenler()
        yeni = [n for n in eski if kaynak is not None and n["kaynak"] != kaynak]
        if len(yeni) != len(eski):
            self._set(NEDEN_AYARI, yeni)
            return True
        return False

    def suresi_dolanlari_temizle(self, simdi):
        """Suresi dolan kalici nedenleri ayardan siler. Donus: silinen var mi."""
        eski = self.nedenler()
        yeni = self.nedenler(simdi)
        if len(yeni) != len(eski):
            self._set(NEDEN_AYARI, yeni)
            return True
        return False

    # ------------------------------------------------------------------ yazma
    def _kaydet(self, liste):
        self._set("siteler", liste)
        self._set("surum", self.surum() + 1)

    def _yeni_kimlik(self, ad, mevcut):
        taban = re.sub(r"[^a-z0-9]+", "_", ad.lower()).strip("_")[:30] or "site"
        kimlik, i = taban, 2
        while kimlik in mevcut or kimlik in al.HAZIR_GRUPLAR:
            kimlik, i = f"{taban}_{i}", i + 1
        return kimlik

    def ekle(self, ad, alanlar_metni, hedef=al.HEDEF_IKISI):
        """(True, mesaj) | (False, mesaj). Alanlar virgul/bosluk ile ayrilir; her biri sikica dogrulanir."""
        ad = (ad or "").strip()
        if hedef not in al.HEDEFLER:
            return False, "Hedef telefon, bilgisayar ya da ikisi olmalı."
        gecerli, hatalar = al.alanlari_ayristir(alanlar_metni)
        if hatalar:
            return False, hatalar[0]
        if not gecerli:
            return False, "En az bir alan adı yaz (ör. ornek.com)."
        liste = self.siteler()
        if len(liste) >= EN_FAZLA_SITE:
            return False, f"En fazla {EN_FAZLA_SITE} site eklenebilir."
        ad = (ad or gecerli[0])[:AD_UZUNLUK]
        kimlik = self._yeni_kimlik(ad, {s["kimlik"] for s in liste})
        liste.append({"kimlik": kimlik, "ad": ad, "alanlar": gecerli, "hedef": hedef, "aktif": True, "hazir": None})
        self._kaydet(liste)
        return True, f"{ad} listeye eklendi."

    def _degistir(self, kimlik, fn):
        liste = self.siteler()
        for s in liste:
            if s["kimlik"] == kimlik:
                fn(s)
                self._kaydet(liste)
                return True
        return False

    def sil(self, kimlik):
        liste = self.siteler()
        yeni = [s for s in liste if s["kimlik"] != kimlik]
        if len(yeni) == len(liste):
            return False
        gruplar = self.gruplar(liste)                # ayni kimlikle eklenecek yeni site eski gruba dusmesin
        self._kaydet(yeni)
        if any(kimlik in g["siteler"] for g in gruplar):
            for g in gruplar:
                g["siteler"] = [k for k in g["siteler"] if k != kimlik]
            self._set(GRUP_AYARI, gruplar)
        return True

    def hedef_ayarla(self, kimlik, hedef):
        if hedef not in al.HEDEFLER:
            return False
        return self._degistir(kimlik, lambda s: s.update(hedef=hedef))

    def aktif_ayarla(self, kimlik, aktif):
        return self._degistir(kimlik, lambda s: s.update(aktif=bool(aktif)))

    def hedef_aktif_ayarla(self, kimlik, hedef, aktif):
        """Hedef ve aktif tek kayitta (cihaz dugmeleri). Gecersiz hedef/kimlik -> False."""
        if hedef not in al.HEDEFLER:
            return False
        return self._degistir(kimlik, lambda s: s.update(hedef=hedef, aktif=bool(aktif)))

    def dolu_mu(self):
        return len(self.siteler()) >= EN_FAZLA_SITE

    def hazir_gruplari_geri_yukle(self):
        """Silinmis hazir gruplari varsayilan hedefleriyle geri ekler (mevcutlara dokunmaz). Liste EN_FAZLA_SITE'de
        durur; donus gercekten eklenen sayidir."""
        liste = self.siteler()
        var = {s["kimlik"] for s in liste}
        eklenen = [g for g in varsayilan_liste() if g["kimlik"] not in var][:max(0, EN_FAZLA_SITE - len(liste))]
        if eklenen:
            self._kaydet(liste + eklenen)
        return len(eklenen)

    # ------------------------------------------------------------------ kullanici gruplari
    def veri_surumu(self):
        try:
            return max(1, int(self._get(VERI_SURUMU_AYARI, 1) or 1))
        except (TypeError, ValueError):
            return 1

    def yukselt(self):
        """Eski kaydi (veri_surumu < 2) gruplu bicime tasir: `siteler` ve `surum`a DOKUNMAZ; yalniz gecerli `gruplar`
        (yoksa bos) ve `veri_surumu` yazar. Tekrar cagrilmasi zararsiz. Donus: yukseltildi mi."""
        if self.veri_surumu() >= VERI_SURUMU:
            return False
        self._set(GRUP_AYARI, self.gruplar())
        self._set(VERI_SURUMU_AYARI, VERI_SURUMU)
        return True

    def gruplar(self, siteler=None):
        """Gecerli gruplar [{kimlik, ad, siteler}] (ayar sirasiyla). Bilinmeyen/tekrarlanan site kimlikleri atilir;
        bir site birden cok grupta yazilmissa yalniz ILKINDE sayilir."""
        v = self._get(GRUP_AYARI)
        if not isinstance(v, (list, tuple)):
            return []
        var = {s["kimlik"] for s in (siteler if siteler is not None else self.siteler())}
        sonuc, gorulen, alinan = [], set(), set()
        for g in v[:EN_FAZLA_GRUP]:
            if not isinstance(g, dict):
                continue
            kimlik = str(g.get("kimlik") or "")
            if not _KIMLIK_RE.match(kimlik) or kimlik in gorulen:
                continue
            gorulen.add(kimlik)
            ad = str(g.get("ad") or "").strip()[:AD_UZUNLUK] or kimlik
            ham = g.get("siteler") if isinstance(g.get("siteler"), (list, tuple)) else []
            uyeler = []
            for k in ham[:EN_FAZLA_SITE]:
                k = str(k)
                if k in var and k not in alinan:
                    alinan.add(k)
                    uyeler.append(k)
            sonuc.append({"kimlik": kimlik, "ad": ad, "siteler": uyeler})
        return sonuc

    def grup_bul(self, kimlik):
        return next((g for g in self.gruplar() if g["kimlik"] == kimlik), None)

    def grup_eslemesi(self):
        """{site kimligi: grup kimligi} (yalniz gruptaki siteler)."""
        return {k: g["kimlik"] for g in self.gruplar() for k in g["siteler"]}

    def _grup_kaydet(self, gruplar):
        self._set(GRUP_AYARI, gruplar)
        self._set(VERI_SURUMU_AYARI, VERI_SURUMU)
        self._set("surum", self.surum() + 1)

    @staticmethod
    def _grup_adi(ad):
        return " ".join(str(ad or "").split())[:AD_UZUNLUK]

    def _ad_hatasi(self, ad, gruplar, haric=None):
        if not ad:
            return "Grup için bir ad yaz."
        if any(g["ad"].casefold() == ad.casefold() and g["kimlik"] != haric for g in gruplar):
            return "Bu adda bir grup zaten var."
        return None

    def grup_olustur(self, ad):
        """(True, yeni grup kimligi) | (False, Turkce hata). Grup bos baslar."""
        ad = self._grup_adi(ad)
        gruplar = self.gruplar()
        hata = self._ad_hatasi(ad, gruplar)
        if hata:
            return False, hata
        if len(gruplar) >= EN_FAZLA_GRUP:
            return False, f"En fazla {EN_FAZLA_GRUP} grup oluşturulabilir."
        taban = "grup_" + (re.sub(r"[^a-z0-9]+", "_", ad.lower()).strip("_")[:24] or "yeni")
        var = {g["kimlik"] for g in gruplar}
        kimlik, i = taban, 2
        while kimlik in var:
            kimlik, i = f"{taban}_{i}", i + 1
        gruplar.append({"kimlik": kimlik, "ad": ad, "siteler": []})
        self._grup_kaydet(gruplar)
        return True, kimlik

    def grup_yeniden_adlandir(self, kimlik, ad):
        """(True, "") | (False, Turkce hata)."""
        ad = self._grup_adi(ad)
        gruplar = self.gruplar()
        g = next((x for x in gruplar if x["kimlik"] == kimlik), None)
        if g is None:
            return False, "Grup bulunamadı."
        hata = self._ad_hatasi(ad, gruplar, haric=kimlik)
        if hata:
            return False, hata
        if g["ad"] != ad:
            g["ad"] = ad
            self._grup_kaydet(gruplar)
        return True, ""

    def grup_sil(self, kimlik):
        """Grubu kaldirir; siteleri listede (grupsuz) kalir."""
        gruplar = self.gruplar()
        yeni = [g for g in gruplar if g["kimlik"] != kimlik]
        if len(yeni) == len(gruplar):
            return False
        self._grup_kaydet(yeni)
        return True

    def gruba_ekle(self, grup, site):
        """Siteyi gruba ekler (baska gruptaysa oradan tasir). Bilinmeyen grup/site ya da zaten oradaysa False."""
        if self.bul(site) is None:
            return False
        gruplar = self.gruplar()
        hedef = next((g for g in gruplar if g["kimlik"] == grup), None)
        if hedef is None or site in hedef["siteler"]:
            return False
        for g in gruplar:
            g["siteler"] = [k for k in g["siteler"] if k != site]
        hedef["siteler"].append(site)
        self._grup_kaydet(gruplar)
        return True

    def gruptan_cikar(self, site):
        gruplar = self.gruplar()
        if not any(site in g["siteler"] for g in gruplar):
            return False
        for g in gruplar:
            g["siteler"] = [k for k in g["siteler"] if k != site]
        self._grup_kaydet(gruplar)
        return True

    def grup_siteleri_degistir(self, grup, fn):
        """Gruptaki her siteye fn(site) uygular; TEK kayit (tek surum artisi). Bilinmeyen/bos grup -> False."""
        g = self.grup_bul(grup)
        if g is None or not g["siteler"]:
            return False
        uyeler = set(g["siteler"])
        liste = self.siteler()
        for s in liste:
            if s["kimlik"] in uyeler:
                fn(s)
        self._kaydet(liste)
        return True

    def grup_aktif_ayarla(self, grup, aktif):
        """Gruptaki tum sitelerin engeli (hedefleri korunur)."""
        return self.grup_siteleri_degistir(grup, lambda s: s.update(aktif=bool(aktif)))

    def grup_hedef_ayarla(self, grup, hedef):
        """Gruptaki tum siteler: ayni hedef + engelli."""
        if hedef not in al.HEDEFLER:
            return False
        return self.grup_siteleri_degistir(grup, lambda s: s.update(hedef=hedef, aktif=True))
