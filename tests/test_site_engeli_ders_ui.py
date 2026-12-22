"""Site engeli ana sayfa / ders sirasi arayuzu (tasarim spec-II): rozet, panel, halka kalkani, 4 sn bildirim ve
"Bu ders için engeli kapat…" penceresi. Gercek ListeSunucusu + sahte istemci (yardimci, hosts, ProgramData ve
derslik.db'ye dokunulmaz); panel hallerinde sahte sunucu."""
import importlib
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QListWidget, QScrollArea, QVBoxLayout, QWidget

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from eklentiler.site_engeli import gorunum_ders as gd
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu
from ui.components import RingTimer
from ui.pages.ana import ana_gorunum as ag
from ui.pages.ana import yuvalar as yv


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class SahteIstemci:
    def __init__(self, kod=ist.TAMAM):
        self.kod = kod
        self.son_hata = None
        self.cagrilar = []

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar)))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return self.kod != ist.KURULU_DEGIL

    def yardimci_durumu(self):
        return {"kod": self.kod, "aktif": self.kod == ist.TAMAM, "bitis": None, "alan_sayisi": 0, "hata": None}


def _kur(kod=ist.TAMAM, oturum=True):
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(kod), ayar=Ayar())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.s = ListeSunucusu(c.motor)
    c.s.ders_adi_f = lambda: "KİMYA"
    if oturum:
        c.motor.oturum_basladi({"oturum_id": 1})
    return c


class SahteSayfa(QWidget):
    """Ana sayfanin rozet icin gereken parcasi: baslik satiri + halka (ana_gorunum ile ayni bag noktalari)."""

    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        ag.baslik_kur(self, root)
        self.circular_timer = RingTimer()
        root.addWidget(self.circular_timer)
        self._odak_ogeleri = []


# ----------------------------------------------------------------------------- metin yardimcilari
@pytest.mark.parametrize("saat, beklenen", [("18:30", "18:30'a kadar"), ("18:00", "18:00'e kadar"),
                                            ("20:00", "20:00'ye kadar"), ("17:50", "17:50'ye kadar"),
                                            ("16:40", "16:40'a kadar"), ("12:06", "12:06'ya kadar")])
def test_kadar_turkce_ek(saat, beklenen):
    assert gd.kadar(saat) == beklenen


def test_rozet_metni_ve_halka_kalkani():
    d = {"tur": "engelli", "sayi": 3, "bitis": None, "metin": "Site engeli açık · 3 site"}
    assert gd.rozet_metni(d, False) == ("3", "Site engeli açık · 3 site")          # saat yok -> "kadar" yok
    assert gd.rozet_metni(dict(d, bitis="18:30"), False)[1] == "Site engeli açık · 3 site · 18:30'a kadar"
    assert gd.halka_kalkani(d, False) == ("acik", "3 site engelli")
    assert gd.halka_kalkani(dict(d, bitis="18:30"), False)[1] == "3 site engelli · 18:30'a kadar"
    assert gd.rozet_metni({"tur": "sorun", "sayi": 3}, False)[0] == "Sorun"
    assert gd.halka_kalkani({"tur": "sorun"}, False)[0] == "sorun"
    assert gd.rozet_metni({"tur": "kurulu_degil", "sayi": 0}, False)[0] == "Kapalı"
    assert gd.halka_kalkani({"tur": "kurulu_degil"}, False) == (None, "")
    assert gd.rozet_metni({"tur": "kapali", "sayi": 3}, True) == (
        "Kapalı", "Site engeli bu ders için kapalı · ders bitince açılır")
    assert gd.halka_kalkani({"tur": "kapali"}, True) == (None, "")


# ----------------------------------------------------------------------------- RingTimer ekleri
def test_ringtimer_kalkan_ve_gecici_bildirim(app):
    r = RingTimer()
    r.set_subtitle("Kimya")
    r.set_kalkan("acik", "3 site engelli")
    r.grab()
    assert r._kalkan_rect is None                     # bosta kalkan cizilmez
    r.set_durum("CALISMA")
    r.grab()
    assert r._kalkan_rect is not None and r._kalkan_rect.width() == 12
    r.goster_gecici("Ders bitince geçerli olacak", 50)
    r.grab()
    assert r.gecici_metin and r._kalkan_rect is None  # bildirim surerken kalkan yok
    r.goster_gecici("Engel ders bitince yeniden açılır", 4000)    # yenisi oncekinin yerine gecer
    assert r.gecici_metin == "Engel ders bitince yeniden açılır" and r._gecici_zaman.remainingTime() > 3000
    r._gecici_bitti()
    assert r.gecici_metin is None
    r.set_kalkan("baska")
    assert r.kalkan is None


# ----------------------------------------------------------------------------- kapatma penceresi
def test_geri_sayim_halkasi_bosalir(app):
    h = gd.GeriSayimHalkasi(30000)
    assert h.sayi() == 30
    h.set_kalan(29001)
    assert h.sayi() == 30
    h.set_kalan(1)
    assert h.sayi() == 1
    h.set_kalan(0)
    h.grab()                                          # acik kilit simgesi cizilir
    assert h.kalan_ms == 0


def test_kapatma_akisi_2a_2b_2c_onay(app):
    c = _kur()
    c.motor.liste.aktif_ayarla(c.s.grup_satirlari()[0]["kimlik"], True)
    assert c.s.kapatma_mumkun()
    gd.kapatma_penceresi_ac(c.s, None)
    p = gd.acik_pencere(c.s)
    assert p is not None and p.objectName() == "engelKapatPenceresi" and p.width() == 380
    assert p.windowTitle() == "Site engeli"
    # 2a
    assert p.hal == "sayim" and p.lbl_baslik.text() == "Bir nefeslik ara"
    assert "Halka boşalınca" in p.lbl_metin.text()
    assert not p.btn_ikincil.isEnabled() and p.btn_ikincil.text() == "Bu ders için engeli kapat"
    assert p.btn_vazgec.isDefault() and not p.btn_ikincil.isDefault() and not p.btn_ikincil.autoDefault()
    assert p.anim.startValue() == 30000 and p.anim.duration() == 30000
    gd.kapatma_penceresi_ac(c.s, None)                # ikinci cagri yeni pencere acmaz
    assert gd.acik_pencere(c.s) is p
    # 2b
    c.saat.t += 31                                    # motorun monoton geri sayimi da doldu
    p.anim.setCurrentTime(30000)
    assert p.hal == "karar" and p.lbl_baslik.text() == "Karar senin" and p.halka.kalan_ms == 0
    assert p.btn_ikincil.isEnabled()
    # 2c
    p.btn_ikincil.click()
    assert p.hal == "onay" and p.lbl_baslik.text() == "Engel bu ders için kapansın mı?"
    assert p.lbl_metin.text() == "Kimya bitince engel kendiliğinden yeniden açılır. Sayacın aynen sürer."
    assert p.btn_ikincil.text() == "Evet, bu ders için kapat"
    p.btn_ikincil.click()                             # 300 ms cift tiklama korumasi
    assert not c.s.ders_icin_kapatildi() and p.hal == "onay"
    p._onay_zamani -= 1
    p.btn_ikincil.click()
    assert c.s.ders_icin_kapatildi()
    assert gd.acik_pencere(c.s) is None and not p.isVisible()


def test_kapatma_vazgec_hicbir_sey_degistirmez(app):
    c = _kur()
    gd.kapatma_penceresi_ac(c.s, None)
    p = gd.acik_pencere(c.s)
    assert c.motor.kapatma_bekliyor()
    p.btn_vazgec.click()
    assert not c.motor.kapatma_bekliyor() and not c.s.ders_icin_kapatildi()
    assert gd.acik_pencere(c.s) is None and c.s.dinleyiciler == []


def test_kapatma_ders_bitince_kendiliginden_kapanir(app):
    c = _kur()
    gd.kapatma_penceresi_ac(c.s, None)
    p = gd.acik_pencere(c.s)
    c.motor.oturum_bitti({})
    c.s._bildir()
    assert gd.acik_pencere(c.s) is None and not p.isVisible()


def test_kapatma_penceresi_engel_yokken_acilmaz(app):
    c = _kur(oturum=False)
    gd.kapatma_penceresi_ac(c.s, None)
    assert gd.acik_pencere(c.s) is None


# ----------------------------------------------------------------------------- panel halleri (sahte sunucu)
class SahteSunucu:
    def __init__(self, tur="engelli", sayi=2, kapatildi=False, acik=True, gruplar=None, bitis=None):
        self.d = {"tur": tur, "sayi": sayi, "bitis": bitis, "metin": ""}
        self.kapatildi, self._acik = kapatildi, acik
        self.gruplar = gruplar if gruplar is not None else [
            {"kimlik": "a", "ad": "YouTube", "pc": True, "telefon": True, "bekleyen": {"pc": False, "telefon": False}},
            {"kimlik": "b", "ad": "Instagram", "pc": True, "telefon": False,
             "bekleyen": {"pc": False, "telefon": False}},
            {"kimlik": "c", "ad": "X", "pc": False, "telefon": False, "bekleyen": {"pc": False, "telefon": False}}]
        self.dinleyiciler = []

    def rozet_durumu(self):
        return dict(self.d)

    def ders_icin_kapatildi(self):
        return self.kapatildi

    def acik(self):
        return self._acik

    def cihaz_ozeti(self):
        return {"pc": {"sayi": self.d["sayi"], "durum": "hazir"}, "telefon": {"sayi": 0, "durum": "hazir_degil"}}

    def grup_satirlari(self):
        return [dict(g) for g in self.gruplar]

    def kapatma_mumkun(self):
        return self.d["tur"] == "engelli" and not self.kapatildi

    def dinle(self, fn):
        self.dinleyiciler.append(fn)

    def birak_dinle(self, fn):
        if fn in self.dinleyiciler:
            self.dinleyiciler.remove(fn)

    def bildir(self):
        for fn in list(self.dinleyiciler):
            fn()


def test_panel_engelli_hali():
    ic = gd.panel_icerigi(SahteSunucu(sayi=2))
    assert ic["hal"] == "engelli" and ic["isaret"] == "dolu"
    assert ic["durum"] == "Bilgisayarda 2 site engelli"               # bitis yok -> saat parcasi yok
    assert [s["ad"] for s in ic["satirlar"]] == ["YouTube", "Instagram"]   # pasif X listelenmez
    assert not ic["cihaz_sutunu"]                                       # telefon ucu yok: simge sutunu gizli
    assert ic["sol"] == ("Bu ders için engeli kapat…", "kapat") and ic["sag"] == ("Ayarlar'da düzenle", "ayarlar")
    assert gd.panel_icerigi(SahteSunucu(bitis="18:30"))["durum"] == "Bilgisayarda 2 site engelli · 18:30'a kadar"


def test_panel_bekleyen_ve_ana_anahtar_satiri():
    s = SahteSunucu()
    s.gruplar[1]["pc"] = False
    s.gruplar[1]["bekleyen"] = {"pc": True, "telefon": False}
    ic = gd.panel_icerigi(s)
    assert [(x["ad"], x["bekleyen"]) for x in ic["satirlar"]] == [("YouTube", False), ("Instagram", True)]
    s._acik = False
    ic = gd.panel_icerigi(s)
    assert ic["satirlar"][1]["ad"] == "Site engeli kullanılmayacak" and ic["satirlar"][1]["bekleyen"]


def test_panel_en_cok_alti_satir():
    gruplar = [{"kimlik": str(i), "ad": f"S{i}", "pc": True, "telefon": False,
                "bekleyen": {"pc": False, "telefon": False}} for i in range(9)]
    ic = gd.panel_icerigi(SahteSunucu(sayi=9, gruplar=gruplar))
    assert len(ic["satirlar"]) == 6 and ic["fazla"] == 3


@pytest.mark.parametrize("kw, hal, durum, sol, sag", [
    ({"tur": "kapali", "sayi": 2}, "ders_yok", "Ders başlayınca 2 site engellenir", None, "Ayarlar'da düzenle"),
    ({"tur": "kapali", "sayi": 0, "gruplar": []}, "bos", "Listede site yok", "Ayarlar'da site ekle", None),
    ({"tur": "kurulu_degil"}, "kurulu_degil", "Kapalı · yardımcı kurulu değil", "Ayarlar'da kur", None),
    ({"tur": "sorun"}, "sorun", "Engel şu an çalışmıyor", "Ayarlar'da ayrıntı", None),
    ({"tur": "kapali", "kapatildi": True}, "kapatildi", "Bu ders için kapalı · ders bitince yeniden açılır", None,
     "Ayarlar'da düzenle"),
])
def test_panel_halleri(kw, hal, durum, sol, sag):
    ic = gd.panel_icerigi(SahteSunucu(**kw))
    assert ic["hal"] == hal and ic["durum"] == durum
    assert (ic["sol"][0] if ic["sol"] else None) == sol and (ic["sag"][0] if ic["sag"] else None) == sag
    if hal == "sorun":
        assert ic["isaret"] == "uyari"
    if hal == "kapatildi":
        assert ic["soluk"] and ic["satirlar"]


# ----------------------------------------------------------------------------- rozet (sayfada)
def test_rozet_baslik_satirinda_ve_halka_kalkani(app):
    c = _kur()
    sayfa = SahteSayfa()
    kayit = []
    assert gd.rozet_kur(c.s, sayfa, kayit) is None    # ust yuvaya oge eklenmez
    r = kayit[0]
    assert r.objectName() == "siteEngelRozeti" and sayfa.baslik_satiri.indexOf(r) >= 0
    assert r in sayfa._baslik_ogeleri and r in sayfa._odak_ogeleri
    assert r.sizePolicy().retainSizeWhenHidden() and r.height() == 28
    n = c.s.rozet_durumu()["sayi"]
    assert n > 0 and r.text() == str(n) and r.toolTip() == f"Site engeli açık · {n} site"
    h = sayfa.circular_timer
    assert h.kalkan == "acik" and h.kalkan_ipucu == f"{n} site engelli"
    c.istemci.kod = ist.YANIT_YOK
    r.yenile()
    assert r.text() == "Sorun" and r.property("durum") == "sorun" and h.kalkan == "sorun"
    r.kaldir()
    assert h.kalkan is None and r not in sayfa._odak_ogeleri and c.s.dinleyiciler == []


def test_rozet_kapatilinca_bildirim_ve_kapali(app):
    c = _kur()
    sayfa = SahteSayfa()
    kayit = []
    gd.rozet_kur(c.s, sayfa, kayit)
    sayfa.show()
    r, h = kayit[0], sayfa.circular_timer
    c.saat.t += 0
    c.motor.kapatma_baslat()
    c.saat.t += 31
    assert c.s.kapatma_onayla()                       # dinleyici -> rozet yenilenir
    assert r.text() == "Kapalı" and h.kalkan is None
    assert h.gecici_metin == "Engel ders bitince yeniden açılır"
    r.kaldir()


def test_rozet_bekleyen_bildirimi_ana_menuye_donunce(app):
    c = _kur()
    sayfa = SahteSayfa()
    kayit = []
    gd.rozet_kur(c.s, sayfa, kayit)
    r, h = kayit[0], sayfa.circular_timer
    sayfa.hide()                                      # kullanici Ayarlar'da
    k = next(g["kimlik"] for g in c.s.grup_satirlari() if g["pc"])
    assert c.s.cihaz_ayarla(k, "pc", False) == gd.BEKLEME_METNI
    assert h.gecici_metin is None                     # sayfa gorunmuyor: bekletilir
    assert r.text() == str(c.s.rozet_durumu()["sayi"])    # sayi degismez (site hala engelli)
    sayfa.show()
    r.yenile()
    assert h.gecici_metin == gd.BEKLEME_METNI
    h._gecici_bitti()
    r.yenile()
    assert h.gecici_metin is None                     # yalniz bir kez
    r.kaldir()


def test_rozet_paneli_acilir_ve_ayarlara_gider(app):
    c = _kur()
    pencere = QWidget()
    pencere.pages = {"Ana Menü": QWidget(), "Ayarlar": QWidget()}
    pencere.sidebar = QListWidget()
    for ad in pencere.pages:
        pencere.sidebar.addItem(ad)
    ayar_sayfasi = pencere.pages["Ayarlar"]
    alan = QScrollArea(ayar_sayfasi)
    ic = QWidget()
    QVBoxLayout(ic).addWidget(bolum := QLabel("site"))
    alan.setWidget(ic)
    ayar_sayfasi.bolumler = {gd.AYAR_ANAHTARI: bolum}
    sayfa = SahteSayfa()
    sayfa.setParent(pencere)
    QHBoxLayout(pencere).addWidget(sayfa)
    kayit = []
    gd.rozet_kur(c.s, sayfa, kayit)
    pencere.show()
    r = kayit[0]
    r.click()
    p = r.panel
    assert p is not None and p.isVisible() and p.width() == 340 and r.property("acik") is True
    assert p.icerik["hal"] == "engelli" and set(p.dugmeler) == {"sol", "sag"}
    assert p.dugmeler["sol"].text() == "Bu ders için engeli kapat…"
    p.dugmeler["sag"].click()                         # Ayarlar'da düzenle
    assert not p.isVisible() and r.property("acik") is False
    assert pencere.sidebar.currentRow() == 1
    r.click()
    r.panel.dugmeler["sol"].click()                   # kapatma penceresi acilir
    k = gd.acik_pencere(c.s)
    assert k is not None and k.hal == "sayim"
    k.reject()
    r.kaldir()
    pencere.close()


# ----------------------------------------------------------------------------- eklenti kaydi
def test_eklenti_rozet_yuvasi_ve_ayar_bolumu(app, tmp_path):
    c = _kur(oturum=False)
    eklenti = importlib.import_module("eklentiler.site_engeli.eklenti")
    yol = oy.OlayYolu()
    bilgi = ey.EklentiBilgisi(kimlik="site_engeli", yol=tmp_path, izinler=["site_engelleme"])
    baglam = ey.EklentiBaglami(bilgi, yol, None, ey.ServisKaydi(), Ayar())
    once = list(yv.UST_YUVA)
    eklenti.kur(baglam, istemci=c.istemci, saat=c.saat)
    try:
        yeni = [k for k in yv.UST_YUVA if k not in once]
        assert len(yeni) == 1
        from ui import ayar_bolumleri as ab
        assert any(b.anahtar == "site_engeli.ayarlar" for b in ab.AYAR_BOLUMLERI)
        sayfa = SahteSayfa()
        assert yeni[0].fabrika(sayfa) is None
        r = sayfa._baslik_ogeleri[0]
        assert r.text() == "Kapalı"
        yol.yayinla(oy.OTURUM_BASLADI, {"oturum_id": 1, "ders_id": 2})
        assert r.text() not in ("Kapalı", "")          # olay -> dinleyici -> rozet yenilendi
    finally:
        baglam.geri_al()
    assert all(k in once for k in yv.UST_YUVA)
    assert sayfa._baslik_ogeleri == []                # temizlik rozeti kaldirdi


# ----------------------------------------------------------------------------- duzeltme turu 1
def test_panel_silinen_site_ve_yalniz_telefon(app):
    s = SahteSunucu()
    s.gruplar.append({"kimlik": "d", "ad": "reddit.com", "pc": False, "telefon": False, "silindi": True,
                      "bekleyen": {"pc": True, "telefon": False}})
    ic = gd.panel_icerigi(s)
    son = ic["satirlar"][-1]
    assert son["ad"] == "reddit.com" and son["bekleyen"] and son["silindi"]
    pn = gd.SiteEngelPaneli(s, gd.SiteEngelRozeti(s))
    assert any(l.text() == gd.SILINDI_METNI for l in pn.findChildren(QLabel))
    ic = gd.panel_icerigi(SahteSunucu(tur="kapali", gruplar=[
        {"kimlik": "a", "ad": "YouTube", "pc": False, "telefon": True, "bekleyen": {"pc": False, "telefon": False}}]))
    assert ic["durum"] == "Bilgisayar için seçili site yok" and ic["sag"][0] == "Ayarlar'da düzenle"
    assert gd.panel_icerigi(SahteSunucu(tur="kapali", acik=False))["durum"] == "Site engeli kullanılmıyor"


def test_ringtimer_kalkan_yokken_ipucu_olayi_normal(app):
    r = RingTimer()
    r.setToolTip("deneme")
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtCore import QEvent
    e = QHelpEvent(QEvent.ToolTip, QPoint(5, 5), QPoint(5, 5))
    assert r.event(e) in (True, False)                # super().event'e gider, hata yok
