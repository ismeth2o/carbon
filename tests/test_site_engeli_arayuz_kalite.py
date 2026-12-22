"""Kalite: site engeli yeni arayuzu (sozlesme-arayuz.md + kullanici istekleri).

Gercek ListeSunucusu + sahte istemci; derslik.db, hosts, kayit defteri ve ProgramData'ya dokunulmaz.
Bazi testler bilinen/yeni bulunan hatalari BELGELER (kalite-arayuz.md); hata duzelince gecerler.
"""
import ast
import inspect
import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from eklentiler.site_engeli import gorunum as gr
from eklentiler.site_engeli import gorunum_ders as gd
from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import sunucu as sn
from eklentiler.site_engeli.sunucu import ListeSunucusu
from ui.components import RingTimer
from ui.pages.ana import ana_gorunum as ag

KOK = Path(__file__).resolve().parent.parent / "eklentiler" / "site_engeli"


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
        self.son_alanlar = None

    def engelle(self, alanlar, sure_sn):
        self.son_alanlar = list(alanlar)
        return True

    def temizle(self):
        self.son_alanlar = []
        return True

    def kurulu_mu(self):
        return self.kod != ist.KURULU_DEGIL

    def yardimci_durumu(self):
        return {"kod": self.kod, "aktif": self.kod == ist.TAMAM, "bitis": None, "alan_sayisi": 0, "hata": None}


def _kur(kod=ist.TAMAM, oturum=True):
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(kod), ayar=Ayar())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.s = ListeSunucusu(c.motor)
    c.s.ders_adi_f = lambda: "Kimya"
    if oturum:
        c.motor.oturum_basladi({"oturum_id": 1})
    return c


def _sil_ve_isle(w):
    w.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


class SahteSayfa(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        ag.baslik_kur(self, root)
        self.circular_timer = RingTimer()
        root.addWidget(self.circular_timer)
        self._odak_ogeleri = []


# ============================================================ sozlesme <-> gercek kullanim
SOZLESME = {
    "cihaz_ozeti": [], "grup_satirlari": [], "cihaz_ayarla": ["kimlik", "cihaz", "acik"], "ekle_tek": ["metin"],
    "rozet_durumu": [], "ders_icin_kapatildi": [], "dinle": ["fn"], "birak_dinle": ["fn"],
    "kapatma_baslat": [], "kapatma_kalan_sn": [], "kapatma_mumkun": [], "kapatma_onayla": [], "kapatma_iptal": [],
}


@pytest.mark.parametrize("ad, parametreler", sorted(SOZLESME.items()))
def test_sozlesme_imzalari(ad, parametreler):
    f = getattr(ListeSunucusu, ad)
    assert list(inspect.signature(f).parameters)[1:] == parametreler


def test_kapatma_penceresi_ac_imzasi():
    assert list(inspect.signature(gd.kapatma_penceresi_ac).parameters) == ["sunucu", "ebeveyn"]


def _sunucu_ozellikleri(dosya):
    """Arayuz dosyasinda sunucu uzerinden erisilen tum ozellik adlari (sunucu.x, self.sunucu.x, getattr(sunucu,'x'))."""
    agac = ast.parse((KOK / dosya).read_text(encoding="utf-8"))
    adlar = set()

    def sunucu_mu(n):
        return (isinstance(n, ast.Name) and n.id == "sunucu") or (
            isinstance(n, ast.Attribute) and n.attr == "sunucu" and isinstance(n.value, ast.Name))

    for n in ast.walk(agac):
        if isinstance(n, ast.Attribute) and sunucu_mu(n.value):
            adlar.add(n.attr)
        elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "getattr" and len(n.args) >= 2
              and sunucu_mu(n.args[0]) and isinstance(n.args[1], ast.Constant)):
            adlar.add(n.args[1].value)
    return adlar


@pytest.mark.parametrize("dosya", ["gorunum.py", "gorunum_ders.py", "gorunum_yenile.py", "gorunum_eylemler.py",
                                   "gorunum_panel.py", "gorunum_panel_icerigi.py", "gorunum_telefon_wifi.py"])
def test_arayuzun_kullandigi_her_sunucu_api_si_var(dosya):
    c = _kur(oturum=False)
    eksik = sorted(a for a in _sunucu_ozellikleri(dosya) if not hasattr(c.s, a))
    assert eksik == []


# ============================================================ ders sirasinda azaltan / artiran
def test_azaltan_cihaz_degisikligi_ders_bitince_artiran_hemen():
    c = _kur()
    assert "instagram.com" in c.istemci.son_alanlar
    assert "youtube.com" not in c.istemci.son_alanlar          # YouTube varsayilan: yalniz telefon
    # artiran: hemen
    assert c.s.cihaz_ayarla("youtube", "pc", True) is None
    assert "youtube.com" in c.istemci.son_alanlar
    # azaltan (pc): ders bitince
    assert c.s.cihaz_ayarla("instagram", "pc", False) == sn.BEKLEME_METNI
    assert "instagram.com" in c.istemci.son_alanlar
    g = {x["kimlik"]: x for x in c.s.grup_satirlari()}
    assert g["instagram"]["bekleyen"]["pc"] is True and g["instagram"]["pc"] is False
    # azaltan (telefon): ders bitince
    assert c.s.cihaz_ayarla("tiktok", "telefon", False) == sn.BEKLEME_METNI
    c.motor.oturum_bitti()
    c.motor.oturum_basladi()
    assert "instagram.com" not in c.istemci.son_alanlar and "youtube.com" in c.istemci.son_alanlar


def test_ayarlar_cihaz_dugmesi_bekleyen_notu_gorunur(app):
    c = _kur()
    b = gr.SiteAyarBolumu(c.s)
    try:
        k = b._kutucuklar["instagram"]
        k.cihazlar.dugmeler["pc"].click()
        assert not k.not_.isHidden()
        assert k.cihazlar.dugmeler["pc"].bekliyor
        assert b.lbl_ipucu.text() == sn.BEKLEME_METNI
    finally:
        _sil_ve_isle(b)


def test_artiran_degisiklik_bekleme_notu_gostermez(app):
    """BULGU: baska bir sitede bekleyen azaltma varken ARTIRAN degisiklik de "bu degisiklik oturum bitince gecerli
    olacak" (AZALTMA_NOTU) mesajiyla gosteriliyor -> yaniltici (gorunum._cihaz: not_ or bilgi_notu())."""
    c = _kur()
    b = gr.SiteAyarBolumu(c.s)
    try:
        b._kutucuklar["instagram"].cihazlar.dugmeler["pc"].click()     # azalt
        b._kutucuklar["youtube"].cihazlar.dugmeler["pc"].click()       # artir (hemen gecerli)
        assert "bitince" not in b.lbl_ipucu.text()
    finally:
        _sil_ve_isle(b)


def test_ana_anahtar_ders_sirasinda_kapatilinca(app):
    """BULGU: ders surerken 'Site engelini kullan' kapatilinca engel ders sonuna dek surer (dogru), ama Ayarlar
    'Kullanılmıyor' yaziyor, 'Ders bitince geçerli olacak' gorunmuyor ve 'Bu ders için engeli kapat…' gizleniyor."""
    c = _kur()
    b = gr.SiteAyarBolumu(c.s)
    try:
        b.chk_acik.setChecked(False)
        assert c.motor.engel_aktif() and "instagram.com" in c.istemci.son_alanlar     # veri: dogru
        sorunlar = []
        if sn.BEKLEME_METNI not in b.lbl_ipucu.text():
            sorunlar.append(f"ipucu: {b.lbl_ipucu.text()!r}")
        if b.kart_pc.lbl_durum.text() == "Kullanılmıyor":
            sorunlar.append("kart_pc 'Kullanılmıyor' ama engel suruyor")
        if b.btn_kapat.isHidden():
            sorunlar.append("btn_kapat gizli ama engel suruyor")
        assert sorunlar == []
    finally:
        _sil_ve_isle(b)


# ============================================================ metin tutarliligi
def _metinler(modul):
    """Modulun kullaniciya gorunen metin sabitleri (buyuk harfli ad, bosluk iceren dize; stil sayfalari haric)."""
    return [v for k, v in vars(modul).items() if k.isupper() and isinstance(v, str) and " " in v
            and not v.lstrip().startswith(("Q", "<", "background", "font"))]


@pytest.mark.parametrize("modul", [sn, gr, gd], ids=["sunucu", "gorunum", "gorunum_ders"])
def test_kapatma_eylemi_her_yerde_ders(modul):
    """Kullanici karari: kapatma eylemi her yerde 'Bu ders için engeli kapat…' ('oturum' degil)."""
    eski = [m for m in _metinler(modul) if "oturum için engeli kapat" in m.lower()]
    assert eski == []


def test_pasif_ve_engelli_ayni_sozcukle_anlatilmiyor():
    """BULGU (bilinen): kutucukta pasif site 'Kapalı'; alt ipucunda 'dolu olan cihazda site kapalı' = engelli."""
    pasif = gr.hedef_ozeti(False, False).lower()
    assert not ("kapalı" in pasif and "site kapalı" in gr.IPUCU_NORMAL.lower())


def test_cihaz_dugmesi_ipucunda_acik_engel_yok_anlaminda_kullanilmiyor(app):
    """BULGU: rozet 'Site engeli açık' = engel devrede; cihaz dugmesi 'Bilgisayarda açık' = engel YOK."""
    d = gr.CihazDugmesi("pc", "Instagram", lambda *_: None)
    d.ayarla(False, False)
    assert "açık" not in d.toolTip().lower()


def test_halka_bosalinca_ve_vazgec_her_halde_birincil(app):
    c = _kur()
    p = gd.KapatmaPenceresi(c.s, sure_ms=50)
    try:
        assert "Halka boşalınca" in p.lbl_metin.text() and "dolunca" not in p.lbl_metin.text()
        for hal in ("sayim", "karar", "onay"):
            p._hal_uygula(hal)
            assert p.btn_vazgec.text() == "Vazgeç, derse dönüyorum"
            assert p.btn_vazgec.isDefault() and not p.btn_ikincil.isDefault()
        p._hal_uygula("sayim")
        assert not p.btn_ikincil.isEnabled()
    finally:
        p.reject()


# ============================================================ tek girdili ekleme
def test_ekle_tek_www_tekrar_ve_turkce_i():
    c = _kur(oturum=False)
    assert c.s.ekle_tek("WWW.Reddit.com") == (True, al.ekleme_notu(["reddit.com"]))
    s = [x for x in c.s.grup_satirlari() if not x["hazir"]]
    assert [x["ad"] for x in s] == ["reddit.com"] and s[0]["alanlar"] == ["reddit.com"]
    assert s[0]["pc"] and s[0]["telefon"]                       # varsayilan hedef: ikisi
    for tekrar in ("reddit.com", "https://www.reddit.com/r/x", "REDDİT.COM", "İNSTAGRAM.COM", "music.youtube.com"):
        assert c.s.ekle_tek(tekrar) == (False, sn.ZATEN_VAR), tekrar
    assert c.s.ekle_tek("")[0] is False and c.s.ekle_tek("1.2.3.4")[0] is False
    assert c.s.ekle_tek("İzmir.com.tr") == (True, al.ekleme_notu(["izmir.com.tr"]))          # CapsLock "İ" -> duz "i" (xn-- degil)
    yeni = [x for x in c.s.grup_satirlari() if x["ad"] == "izmir.com.tr"]
    assert yeni and yeni[0]["harf"] == "İ"


def test_ayarlar_ekleme_hatasi_girdinin_altinda(app):
    c = _kur(oturum=False)
    b = gr.SiteAyarBolumu(c.s)
    try:
        b.txt_site.setText("www.twitch.tv")
        b._ekle()
        assert b.txt_site.text() == "" and any(s.lbl_ad.text() == "twitch.tv" for s in b._satirlar.values())
        b.txt_site.setText("twitch.tv")
        b._ekle()
        assert not b.lbl_hata.isHidden() and b.lbl_hata.text() == sn.ZATEN_VAR
    finally:
        _sil_ve_isle(b)


# ============================================================ rozet halleri (gercek sunucu)
@pytest.mark.parametrize("kod, oturum, kapat, beklenen", [
    (ist.TAMAM, False, False, ("Kapalı", "Site engeli · ders başlayınca açılır")),
    (ist.TAMAM, True, False, ("6", None)),
    (ist.YANIT_YOK, True, False, ("Sorun", "Site engeli şu an çalışmıyor")),
    (ist.KURULU_DEGIL, True, False, ("Kapalı", "Site engeli kapalı · yardımcı kurulu değil")),
    (ist.TAMAM, True, True, ("Kapalı", "Site engeli bu ders için kapalı · ders bitince açılır")),
])
def test_rozet_halleri(kod, oturum, kapat, beklenen):
    c = _kur(kod, oturum)
    if kapat:
        assert c.s.kapatma_baslat()
        c.saat.t += 31
        assert c.s.kapatma_onayla()
    d = c.s.rozet_durumu()
    metin, ipucu = gd.rozet_metni(d, c.s.ders_icin_kapatildi())
    if beklenen[1] is None:
        assert metin == str(d["sayi"]) and d["tur"] == "engelli" and d["sayi"] > 0
    else:
        assert (metin, ipucu) == beklenen


# ============================================================ dinleyici sizintisi / temizlik
def test_ayar_bolumu_silinince_dinleyici_kalmaz(app):
    c = _kur(oturum=False)
    b = gr.SiteAyarBolumu(c.s)
    assert len(c.s.dinleyiciler) == 1
    _sil_ve_isle(b)
    assert c.s.dinleyiciler == []


def test_rozet_kaldir_ve_kaldirmadan_silinme(app):
    c = _kur()
    sayfa = SahteSayfa()
    kayit = []
    gd.rozet_kur(c.s, sayfa, kayit)
    r = kayit[0]
    assert r.yenile in c.s.dinleyiciler
    r.kaldir()
    assert r.yenile not in c.s.dinleyiciler and sayfa.circular_timer.kalkan is None
    # kaldir() cagrilmadan sayfa silinirse: ilk bildirimde dinleyici temizlenmeli
    sayfa2 = SahteSayfa()
    gd.rozet_kur(c.s, sayfa2, kayit)
    _sil_ve_isle(sayfa2)
    c.s._bildir()
    assert len(c.s.dinleyiciler) == 0


def test_kapatma_penceresi_kapaninca_dinleyici_kalmaz(app):
    c = _kur()
    gd.kapatma_penceresi_ac(c.s, None)
    p = gd.acik_pencere(c.s)
    assert p is not None and len(c.s.dinleyiciler) == 1
    p.reject()
    assert c.s.dinleyiciler == [] and gd.acik_pencere(c.s) is None
    assert not c.motor.kapatma_bekliyor()                       # vazgec: sayac sifir


def test_ebeveyn_silinince_kapatma_penceresi_yeniden_acilabilir(app):
    """OLASI: pencere done() cagrilmadan (ebeveyni silinerek) yok olursa _ACIK_PENCERELER bayat kaydi kalir;
    sonraki kapatma_penceresi_ac silinmis nesnede raise_() cagirip RuntimeError atar."""
    c = _kur()
    ana = QWidget()
    ana.show()
    gd.kapatma_penceresi_ac(c.s, ana)
    assert gd.acik_pencere(c.s) is not None
    _sil_ve_isle(ana)
    try:
        gd.kapatma_penceresi_ac(c.s, None)
        yeni = gd.acik_pencere(c.s)
        assert yeni is not None and yeni.isVisible()
    finally:
        gd._ACIK_PENCERELER.clear()


# ============================================================ ders sirasinda silinen site / yalniz telefon
def test_ders_sirasinda_silinen_site_bekleyen_olarak_gorunur():
    """BULGU: ders surerken silinen site engelli kalir (dogru) ve sayiya girer, ama grup_satirlari'nda satiri yok:
    panel 'Bilgisayarda 4 site engelli' deyip 3 satir gosteriyor, 'Ders bitince geçerli olacak' hic gorunmuyor."""
    c = _kur(oturum=False)
    assert c.s.ekle_tek("reddit.com") == (True, al.ekleme_notu(["reddit.com"]))
    c.motor.oturum_basladi()
    k = [x for x in c.s.grup_satirlari() if x["ad"] == "reddit.com"][0]["kimlik"]
    assert c.s.sil(k) and "reddit.com" in c.istemci.son_alanlar
    ic = gd.panel_icerigi(c.s)
    bekleyenler = [s["ad"] for s in ic["satirlar"] if s["bekleyen"]]
    assert "reddit.com" in bekleyenler


def test_yalniz_telefon_siteleri_varken_panel_liste_bos_demez():
    """OLASI/KUCUK: liste dolu ama hepsi yalniz telefon -> panel 'Listede site yok' + 'Ayarlar'da site ekle'."""
    c = _kur(oturum=False)
    for g in ("instagram", "x", "tiktok"):
        c.s.cihaz_ayarla(g, "pc", False)
    assert gd.panel_icerigi(c.s)["durum"] != "Listede site yok"
