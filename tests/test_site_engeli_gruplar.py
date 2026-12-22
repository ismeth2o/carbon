"""Site engeli KULLANICI GRUPLARI: model (gruplar ayari, surum yukseltme), sunucu (toplu engel/cihaz, ders azaltma
kurali), telefon ozeti + Wi-Fi DNS ve Ayarlar arayuzu. Sahte istemci: yardimci, hosts, ProgramData, derslik.db'ye
dokunulmaz; DNS testi soket acmaz (sahte sunucu)."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from eklentiler.site_engeli import dns_sunucu as dns
from eklentiler.site_engeli import gorunum as gr
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import model as md
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import sunucu as sn
from eklentiler.site_engeli.sunucu import ListeSunucusu


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class SahteIstemci:
    def __init__(self):
        self.cagrilar = []
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return True

    def yardimci_durumu(self):
        return {"kod": ist.TAMAM, "aktif": True, "bitis": None, "alan_sayisi": 0, "hata": None}


def _kur(ayar=None):
    c = SimpleNamespace(saat=SimpleNamespace(t=1_800_000_000.0), ayar=ayar if ayar is not None else Ayar(),
                        istemci=SahteIstemci())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=lambda: c.saat.t, mod_f=lambda: "calisma")
    c.s = ListeSunucusu(c.motor)
    return c


def _grup(c, kimlik):
    return next(g for g in c.s.gruplar() if g["kimlik"] == kimlik)


def _sosyal(c, uyeler=("instagram", "x", "tiktok")):
    ok, k = c.s.grup_olustur("Sosyal medya")
    assert ok
    for u in uyeler:
        assert c.s.gruba_ekle(k, u)
    return k


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


# ----------------------------------------------------------------------------- model + surum yukseltme
ESKI_SITELER = [
    {"kimlik": "youtube", "ad": "YouTube", "alanlar": ["youtube.com", "youtu.be"], "hedef": "telefon", "aktif": True,
     "hazir": "youtube"},
    {"kimlik": "reddit_com", "ad": "reddit.com", "alanlar": ["reddit.com"], "hedef": "pc", "aktif": False,
     "hazir": None},
]


def test_eski_kayit_bozulmadan_yukseltilir():
    import copy
    a = Ayar(siteler=copy.deepcopy(ESKI_SITELER), surum=7)
    c = _kur(a)
    assert a["siteler"] == ESKI_SITELER and a["surum"] == 7           # siteler ve surum aynen
    assert a[md.VERI_SURUMU_AYARI] == md.VERI_SURUMU and a[md.GRUP_AYARI] == []
    assert [s["kimlik"] for s in c.motor.liste.siteler()] == ["youtube", "reddit_com"]
    assert c.motor.liste.bul("reddit_com")["aktif"] is False and c.s.gruplar() == []
    assert c.motor.liste.yukselt() is False and a["surum"] == 7         # tekrar: zararsiz


def test_yeni_kurulumda_yukseltme_siteleri_yazmaz():
    a = Ayar()
    _kur(a)
    assert "siteler" not in a and "surum" not in a and a[md.VERI_SURUMU_AYARI] == 2


def test_bozuk_grup_ayari_dogrulanir():
    import copy
    a = Ayar(siteler=copy.deepcopy(ESKI_SITELER), veri_surumu=2, gruplar=[
        {"kimlik": "grup_a", "ad": "  A  ", "siteler": ["youtube", "yok_boyle", "youtube"]},
        {"kimlik": "grup_b", "ad": "", "siteler": ["youtube", "reddit_com"]},     # youtube zaten A'da
        {"kimlik": "../kotu", "ad": "x", "siteler": []}, "metin", None,
        {"kimlik": "grup_a", "ad": "tekrar", "siteler": []},
        {"kimlik": "grup_c", "ad": "C", "siteler": "reddit_com"},
    ])
    g = md.SiteListesi(a).gruplar()
    assert g == [{"kimlik": "grup_a", "ad": "A", "siteler": ["youtube"]},
                 {"kimlik": "grup_b", "ad": "grup_b", "siteler": ["reddit_com"]},
                 {"kimlik": "grup_c", "ad": "C", "siteler": []}]


def test_grup_olustur_adlandir_sil_ve_surum():
    liste = md.SiteListesi(Ayar())
    ok, k = liste.grup_olustur("  Sosyal   medya ")
    assert ok and k == "grup_sosyal_medya" and liste.grup_bul(k)["ad"] == "Sosyal medya" and liste.surum() == 1
    assert liste.grup_olustur("sosyal MEDYA") == (False, "Bu adda bir grup zaten var.")
    assert liste.grup_olustur("   ") == (False, "Grup için bir ad yaz.")
    assert liste.grup_olustur("Şık?!")[1] == "grup_k"                 # ascii disi atilir, kimlik yine gecerli
    assert liste.grup_yeniden_adlandir(k, "Eğlence") == (True, "") and liste.grup_bul(k)["ad"] == "Eğlence"
    assert liste.grup_yeniden_adlandir(k, "şık?!") == (False, "Bu adda bir grup zaten var.")
    assert liste.grup_yeniden_adlandir("yok", "x") == (False, "Grup bulunamadı.")
    assert liste.gruba_ekle(k, "youtube") and liste.grup_eslemesi() == {"youtube": k}
    s0 = liste.surum()
    assert liste.grup_sil(k) and liste.grup_bul(k) is None and liste.surum() == s0 + 1
    assert liste.bul("youtube") is not None and liste.grup_eslemesi() == {}     # site listede kalir
    assert not liste.grup_sil(k)


def test_grup_siniri():
    liste = md.SiteListesi(Ayar())
    for i in range(md.EN_FAZLA_GRUP):
        assert liste.grup_olustur(f"G{i}")[0]
    assert liste.grup_olustur("Fazla") == (False, f"En fazla {md.EN_FAZLA_GRUP} grup oluşturulabilir.")


def test_site_tek_grupta_tasinir_ve_silinince_gruptan_cikar():
    liste = md.SiteListesi(Ayar())
    _, a = liste.grup_olustur("A")
    _, b = liste.grup_olustur("B")
    assert liste.gruba_ekle(a, "x") and not liste.gruba_ekle(a, "x") and not liste.gruba_ekle(a, "yok")
    assert not liste.gruba_ekle("grup_yok", "x")
    assert liste.gruba_ekle(b, "x") and liste.grup_bul(a)["siteler"] == [] and liste.grup_bul(b)["siteler"] == ["x"]
    assert liste.gruptan_cikar("x") and not liste.gruptan_cikar("x")
    assert liste.ekle("Reddit", "reddit.com", "pc")[0] and liste.gruba_ekle(a, "reddit")
    assert liste.sil("reddit") and liste.grup_bul(a)["siteler"] == []
    assert liste.ekle("Reddit", "reddit.com", "pc")[0] and liste.bul("reddit") is not None
    assert liste.grup_bul(a)["siteler"] == []                          # ayni kimlikli yeni site eski gruba dusmez


# ----------------------------------------------------------------------------- sunucu: toplu engel ve cihaz
def test_grup_engeli_tek_dokunusla_hedefleri_korur():
    c = _kur()
    k = _sosyal(c)
    g = _grup(c, k)
    assert g["sayi"] == 3 and g["aktif"] and g["engelli_sayi"] == 3 and g["adlar"] == ["Instagram", "X / Twitter",
                                                                                     "TikTok"]
    assert g["pc"] and g["telefon"] and g["harf"] == "S"
    s0 = c.motor.liste.surum()
    assert c.s.grup_engel_ayarla(k, False) is None                     # ders yok: hemen, not yok
    assert c.motor.liste.surum() == s0 + 1                             # tek kayit
    assert all(not c.motor.liste.bul(x)["aktif"] for x in ("instagram", "x", "tiktok"))
    assert "instagram.com" not in c.motor.liste.pc_alanlari() and c.motor.liste.bul("youtube")["aktif"]
    g = _grup(c, k)
    assert not g["aktif"] and g["engelli_sayi"] == 0 and not g["pc"] and not g["telefon"]
    c.s.grup_engel_ayarla(k, True)
    assert all(c.motor.liste.bul(x)["hedef"] == "ikisi" and c.motor.liste.bul(x)["aktif"]
               for x in ("instagram", "x", "tiktok"))


def test_grup_cihaz_ve_hedef_topluca():
    c = _kur()
    k = _sosyal(c, ("youtube", "instagram"))                           # youtube: telefon, instagram: ikisi
    g = _grup(c, k)
    assert g["telefon"] and not g["pc"] and g["aktif"]
    c.s.grup_cihaz_ayarla(k, "pc", True)
    assert [c.motor.liste.bul(x)["hedef"] for x in ("youtube", "instagram")] == ["ikisi", "ikisi"]
    c.s.grup_cihaz_ayarla(k, "telefon", False)
    assert [c.motor.liste.bul(x)["hedef"] for x in ("youtube", "instagram")] == ["pc", "pc"]
    c.s.grup_cihaz_ayarla(k, "pc", False)                              # iki cihaz da bos: engelsiz, hedef kalir
    assert all(not c.motor.liste.bul(x)["aktif"] and c.motor.liste.bul(x)["hedef"] == "pc"
               for x in ("youtube", "instagram"))
    c.s.grup_hedef_ayarla(k, "telefon")
    assert all(c.motor.liste.bul(x)["aktif"] and c.motor.liste.bul(x)["hedef"] == "telefon"
               for x in ("youtube", "instagram"))
    assert c.s.grup_hedef_ayarla(k, "tablet") is None and c.motor.liste.bul("youtube")["hedef"] == "telefon"
    with pytest.raises(ValueError):
        c.s.grup_cihaz_ayarla(k, "tablet", True)
    c.s.cihaz_ayarla("youtube", "telefon", False)                      # kismen engelli grup
    g = _grup(c, k)
    assert not g["aktif"] and g["engelli_sayi"] == 1 and gr.grup_ozeti(g) == "2 site · 1'i engelli"


def test_bos_ve_bilinmeyen_grup_degisiklik_yapmaz():
    c = _kur()
    _, k = c.s.grup_olustur("Boş")
    s0 = c.motor.liste.surum()
    assert c.s.grup_engel_ayarla(k, False) is None and c.s.grup_cihaz_ayarla("yok", "pc", True) is None
    assert c.motor.liste.surum() == s0
    g = _grup(c, k)
    assert g["sayi"] == 0 and not g["aktif"] and not g["pc"] and gr.grup_ozeti(g) == gr.GRUP_SITE_YOK


def test_grup_silinince_siteler_ve_engelleri_kalir():
    c = _kur()
    k = _sosyal(c)
    once = c.motor.liste.siteler()
    assert c.s.grup_sil(k) and c.s.gruplar() == [] and c.motor.liste.siteler() == once
    assert c.s.site_grubu("instagram") is None


def test_ders_sirasinda_grup_azaltmasi_ders_bitince_gecerli():
    c = _kur()
    k = _sosyal(c)
    c.motor.oturum_basladi()
    assert "instagram.com" in c.motor.etkin_alanlar()
    assert c.s.grup_engel_ayarla(k, False) == sn.BEKLEME_METNI         # azaltan: bekler
    assert "instagram.com" in c.motor.etkin_alanlar()                  # ders bitene dek engelli
    g = _grup(c, k)
    assert g["bekleyen"] == {"pc": True, "telefon": True} and not g["aktif"]
    assert c.s.grup_engel_ayarla(k, True) is None                      # artiran: hemen, not yok
    assert _grup(c, k)["bekleyen"] == {"pc": False, "telefon": False}
    assert c.s.grup_cihaz_ayarla(k, "telefon", False) == sn.BEKLEME_METNI
    assert _grup(c, k)["bekleyen"] == {"pc": False, "telefon": True}
    c.s.grup_engel_ayarla(k, False)
    c.motor.oturum_bitti()
    assert "instagram.com" not in c.motor.etkin_alanlar() and _grup(c, k)["bekleyen"] == {"pc": False,
                                                                                         "telefon": False}


def test_ders_sirasinda_gruba_ekleme_ve_grup_silme_azaltma_sayilmaz():
    c = _kur()
    k = _sosyal(c, ())
    c.motor.oturum_basladi()
    assert c.s.gruba_ekle(k, "instagram") and c.s.grup_sil(k)
    assert not c.motor.bekleyen_azaltma_var_mi() and "instagram.com" in c.motor.etkin_alanlar()


def test_grup_degisikligi_dinleyicilere_bildirilir():
    c = _kur()
    cagri = []
    c.s.dinle(lambda: cagri.append(1))
    _, k = c.s.grup_olustur("A")
    c.s.gruba_ekle(k, "x")
    c.s.grup_yeniden_adlandir(k, "B")
    c.s.gruptan_cikar("x")
    c.s.grup_sil(k)
    assert len(cagri) == 5 and c.s.tazele() is False


# ----------------------------------------------------------------------------- telefon ozeti + Wi-Fi DNS
def test_paylasim_ozeti_grup_bilgisini_tasir():
    c = _kur()
    k = _sosyal(c, ("youtube", "instagram"))
    c.motor.oturum_basladi()
    o = c.motor.paylasim_ozeti()
    assert o["gruplar"] == [{"kimlik": k, "ad": "Sosyal medya"}]
    gruplu = {x["ad"]: x["grup"] for x in o["liste"]}
    assert gruplu == {"YouTube": k, "Instagram": k, "X / Twitter": None, "TikTok": None}
    c.s.grup_cihaz_ayarla(k, "telefon", False)                         # ders sirasinda azaltma: listede kalir
    o = c.motor.paylasim_ozeti()
    assert {x["ad"]: x["grup"] for x in o["liste"]} == gruplu
    c.motor.oturum_bitti()
    assert {x["ad"] for x in c.motor.paylasim_ozeti()["liste"]} == {"X / Twitter", "TikTok"}
    assert set(c.motor.liste.paylasim_ozeti(True, 1)) == {"aktif", "bitis_zamani", "liste", "surum"}


class _SahteDnsSunucusu:
    def __init__(self):
        self.son = None

    def engel_ayarla(self, aktif, alanlar, bitis):
        self.son = (bool(aktif), set(alanlar))


def test_wifi_dns_grup_engelini_dogru_uygular():
    c = _kur()
    k = _sosyal(c, ("youtube",))
    t = dns.TelefonDns(c.ayar, c.motor.paylasim_ozeti, port=0, adres="127.0.0.1")
    t.sunucu = _SahteDnsSunucusu()                                     # soket acilmaz
    c.motor.oturum_basladi()
    t.guncelle()
    assert t.sunucu.son[0] and "youtube.com" in t.sunucu.son[1]
    c.s.grup_engel_ayarla(k, False)                                    # ders sirasinda kapatildi: ders sonuna dek
    t.guncelle()
    assert "youtube.com" in t.sunucu.son[1]
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()                                           # sonraki derste grup engelsiz
    t.guncelle()
    assert t.sunucu.son[0] and "youtube.com" not in t.sunucu.son[1] and "instagram.com" in t.sunucu.son[1]
    c.s.grup_engel_ayarla(k, True)                                     # artiran: hemen
    t.guncelle()
    assert "youtube.com" in t.sunucu.son[1]


# ----------------------------------------------------------------------------- arayuz
def test_metinler_sozluge_uyar():
    metinler = [gr.GRUPLAR_BASLIK, gr.GRUP_YER_TUTUCU, gr.GRUP_OLUSTUR, gr.GRUP_SITE_YOK, gr.GRUP_SITE_SEC,
                gr.GRUP_SILINDI]
    for m in metinler:
        assert "oturum" not in m.lower() and " açık" not in m and " kapalı" not in m and m != m.upper()


@pytest.mark.parametrize("n,ek", [(1, "i"), (2, "si"), (3, "ü"), (4, "ü"), (5, "i"), (6, "sı"), (7, "si"), (8, "i"),
                                  (9, "u"), (10, "u"), (20, "si"), (30, "u"), (40, "ı"), (50, "si"), (11, "i")])
def test_iyelik_eki(n, ek):
    assert gr._iyelik(n) == ek


def test_arayuzde_grup_olustur_uye_ekle_engel_ve_sil(app):
    c = _kur()
    w = gr.SiteAyarBolumu(c.s)
    assert not w.grup_alani.isHidden() and w._grup_satirlari == {}
    w.txt_grup.setText("Sosyal medya")
    w.btn_grup.click()
    assert list(w._grup_satirlari) == ["grup_sosyal_medya"] and w.txt_grup.text() == ""
    r = w._grup_satirlari["grup_sosyal_medya"]
    assert r.acik and not r.duzen.isHidden() and r.btn_duzenle.text() == "Bitti"   # yeni grup duzenlemede acilir
    assert not r.btn_engel.isEnabled() and r.lbl_ozet.toolTip() == "" and r._ozet == gr.GRUP_SITE_YOK
    i = r.cmb_site.findData("instagram")
    assert i > 0 and r.cmb_site.itemText(0) == gr.GRUP_SITE_SEC
    r.cmb_site.setCurrentIndex(i)
    r.btn_uye_ekle.click()
    r = w._grup_satirlari["grup_sosyal_medya"]
    assert c.s.site_grubu("instagram") == "grup_sosyal_medya" and r.cmb_site.findData("instagram") == -1
    assert r.btn_engel.isChecked() and r.btn_engel.text() == "Engelli" and r._ozet == "1 site · Telefon + PC"
    r.btn_engel.click()                                                # tek dokunus: engel yok
    assert not c.motor.liste.bul("instagram")["aktif"] and r.btn_engel.text() == "Engel yok"
    assert not w._kutucuklar["instagram"].cihazlar.dugmeler["pc"].isChecked()
    r.cihazlar.dugmeler["telefon"].click()                             # yalniz telefonda engelle
    s = c.motor.liste.bul("instagram")
    assert s["aktif"] and s["hedef"] == "telefon" and r._ozet == "1 site · Yalnız telefon"
    w.txt_grup.setText("sosyal medya")                                 # ayni ad
    w._grup_olustur()
    assert not w.lbl_grup_hata.isHidden() and len(w._grup_satirlari) == 1
    r.txt_ad.setText("Eğlence")
    r.btn_ad.click()
    assert c.motor.liste.grup_bul("grup_sosyal_medya")["ad"] == "Eğlence" and r.lbl_hata.isHidden()
    r.txt_ad.setText("")
    r.btn_ad.click()
    assert not r.lbl_hata.isHidden()
    cikar = r.uye_kutusu.itemAt(0).widget().findChildren(gr.QPushButton)[0]
    cikar.click()
    assert c.s.site_grubu("instagram") is None and c.motor.liste.bul("instagram") is not None
    r.btn_sil.click()
    assert w._grup_satirlari == {} and c.s.gruplar() == [] and w.lbl_ipucu.text() == gr.GRUP_SILINDI


def test_arayuzde_ders_sirasinda_grup_bekliyor(app):
    c = _kur()
    k = _sosyal(c)
    w = gr.SiteAyarBolumu(c.s)
    r = w._grup_satirlari[k]
    assert not r.acik and r.duzen.isHidden()
    c.motor.oturum_basladi()
    w.yenile()
    r.btn_engel.click()
    assert w.lbl_ipucu.text() == gr.BEKLEYEN and not r.not_.isHidden() and r.lbl_ozet.isHidden()
    assert r.cihazlar.dugmeler["pc"].property("bekliyor") == "1"
    c.motor.oturum_bitti()
    w.yenile()
    assert r.not_.isHidden() and r.cihazlar.dugmeler["pc"].property("bekliyor") == "0"


def test_grup_baska_gruptaki_siteyi_adiyla_gosterir_ve_tasir(app):
    c = _kur()
    a = _sosyal(c, ("x",))
    _, b = c.s.grup_olustur("Video")
    w = gr.SiteAyarBolumu(c.s)
    rb = w._grup_satirlari[b]
    i = rb.cmb_site.findData("x")
    assert rb.cmb_site.itemText(i) == "X / Twitter (Sosyal medya)"
    rb.cmb_site.setCurrentIndex(i)
    rb.btn_uye_ekle.click()
    assert c.s.site_grubu("x") == b and _grup(c, a)["sayi"] == 0
    rb = w._grup_satirlari[b]
    rb.cmb_site.setCurrentIndex(0)                                     # "Gruba site ekle…" secili: bir sey yapmaz
    s0 = c.motor.liste.surum()
    rb.btn_uye_ekle.click()
    assert c.motor.liste.surum() == s0


def test_grupsuz_eski_sunucuda_alan_gizli(app):
    class Eski:
        dinleyiciler = []

        def grup_satirlari(self):
            return []

        def acik(self):
            return True

        def cihaz_ozeti(self):
            return {"pc": {"sayi": 0, "durum": "hazir"}, "telefon": {"sayi": 0, "durum": "hazir_degil"}}

        def durum_metni(self):
            return ""

        def kapatma_dugmesi_gorunur(self):
            return False

        def rozet_durumu(self):
            return {"tur": "kapali"}

        def bilgi_notu(self):
            return ""

    w = gr.SiteAyarBolumu(Eski())
    assert w.grup_alani.isHidden() and w._grup_satirlari == {}
