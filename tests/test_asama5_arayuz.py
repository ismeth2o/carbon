"""PC arayuzu / eklenti davranis testleri (asama 5): gercek MainWindow, gercek SQLite.

- Kapanista eklenti temizligi (site engeli birak dahil) bitmeyen Koç islerini beklemeden once calisir; Koç isi zorla
  sonlandirilmaz, surec sonunda yorumlayici temizligi atlanarak cikilir.
"""
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QApplication

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.dialogs import niyet_dialog, oturum_sonu
from ui.main_window import MainWindow

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def servisler(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    kim = s.courses.create("Kimya", "#38bdf8")
    s.kim = kim["id"] if isinstance(kim, dict) else kim
    yield s
    db.close() if hasattr(db, "close") else None


@pytest.fixture
def pencere(servisler, app, monkeypatch):
    oy.varsayilan().temizle()
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", lambda *a, **k: None)
    w = MainWindow(servisler)
    w.pages[ANA].timer.stop()
    w.show()
    yield w
    w.close()
    oy.varsayilan().temizle()


class _InatciIs(QThread):
    """Iptali dinlemeyen Koç isi (en kotu durum); test sonunda dur ile biter."""
    def __init__(self):
        super().__init__()
        self.iptal = threading.Event()
        self.dur = threading.Event()

    def run(self):
        while not self.dur.is_set():
            time.sleep(0.01)


# ----------------------------------------------------------------------------- kapanis sirasi
def test_kapanista_eklentiler_koc_beklemesinden_once_kaldirilir(pencere, monkeypatch):
    from eklentiler.koc import is_parcacigi as K
    sira = []
    monkeypatch.setattr(pencere.eklentiler, "kaldir_hepsi", lambda: sira.append("kaldir"))
    gercek = K.sahipsizleri_bekle
    monkeypatch.setattr(K, "sahipsizleri_bekle", lambda *a, **k: (sira.append("bekle"), gercek(50))[1])
    pencere._kapanis_temizligi()
    assert sira == ["kaldir", "bekle"]


def test_eklenti_temizligi_patlasa_da_koc_isleri_iptal_edilir(pencere, monkeypatch):
    from eklentiler.koc import is_parcacigi as K

    def patla():
        raise RuntimeError("temizlik hatasi")
    monkeypatch.setattr(pencere.eklentiler, "kaldir_hepsi", patla)
    monkeypatch.setattr(K, "CIKIS_BEKLEME_MS", 50)
    is_ = _InatciIs()
    is_.start()
    K.sahipsiz_birak(is_)
    try:
        monkeypatch.setattr(K, "sahipsizleri_bekle", lambda sure_ms=50, g=K.sahipsizleri_bekle: g(50))
        pencere._kapanis_temizligi()
        assert is_.iptal.is_set() and is_.isRunning()          # iptal edildi, zorla oldurulmedi
        assert K.calisan_sahipsiz_var()
    finally:
        is_.dur.set()
        assert is_.wait(3000)
        son = time.monotonic() + 3
        while is_ in K._SAHIPSIZ_ISLER and time.monotonic() < son:
            QApplication.processEvents()
            time.sleep(0.01)
    assert not K.calisan_sahipsiz_var()


# ----------------------------------------------------------------------------- surec cikisi
def test_cikis_calisan_koc_isi_varsa_yorumlayici_temizligini_atlar(monkeypatch):
    from app import main as M
    from eklentiler.koc import is_parcacigi as K
    cagri = []
    monkeypatch.setattr(M.os, "_exit", lambda kod: cagri.append(("_exit", kod)))
    monkeypatch.setattr(K, "calisan_sahipsiz_var", lambda: True)
    M.cikis_yap(3)
    assert cagri == [("_exit", 3)]


def test_cikis_calisan_is_yoksa_normal_sys_exit(monkeypatch):
    from app import main as M
    from eklentiler.koc import is_parcacigi as K
    cagri = []
    monkeypatch.setattr(M.os, "_exit", lambda kod: cagri.append(("_exit", kod)))
    monkeypatch.setattr(K, "calisan_sahipsiz_var", lambda: False)
    with pytest.raises(SystemExit) as e:
        M.cikis_yap(0)
    assert e.value.code == 0 and cagri == []


# ----------------------------------------------------------------------------- Koç Yuksek mod: onayli sitede tiklama
C = "mcp__claude-in-chrome__"
WIKI = (C + "navigate", {"url": "https://tr.wikipedia.org/wiki/Mol", "tabId": 7})
SEPET = (C + "navigate", {"url": "https://www.ornekmagaza.com.tr/sepetim", "tabId": 7})
URUN = (C + "navigate", {"url": "https://www.ornekmagaza.com.tr/urun/kalem-123", "tabId": 7})
TIK = (C + "computer", {"action": "left_click", "coordinate": [10, 10], "tabId": 7})
YAZ = (C + "form_input", {"ref": "e1", "value": "merhaba", "tabId": 7})


class _Kul:
    def __init__(self, *yanitlar):
        self.yanitlar, self.kartlar = list(yanitlar), []

    def __call__(self, kart):
        self.kartlar.append(kart)
        return self.yanitlar.pop(0) if self.yanitlar else "zaman_asimi"


def _izinli(*siteler):
    from eklentiler.koc import kapi
    depo = {"k": []}
    iz = kapi.SiteIzinleri(lambda: depo["k"], lambda k: depo.__setitem__("k", k))
    for s in siteler:
        iz.kaydet(s, "her_zaman")
    return iz


class _X2:
    """Denetci: adim turune gore karar; gelen istekler kaydedilir."""
    def __init__(self, gezinme="guvenli", tiklama="guvenli"):
        self.kararlar, self.istekler = {"gezinme": gezinme, "tiklama": tiklama, "yazma": "guvenli"}, []

    def __call__(self, istek):
        self.istekler.append(istek)
        return {"karar": self.kararlar[istek["adim"]["tur"]], "neden": "deneme"}


def test_izinli_sitede_hassas_sayfadaki_tiklama_her_seferinde_kart_ister():
    """'Bir daha sorma' listesindeki alisveris sitesinde sepet sayfasinda tiklama: denetci 'guvenli' dese de kart;
    'bir daha sorma' cevabi kalici izin vermez, yalniz o tiklama yapilir; sonraki tiklama yine sorulur."""
    from eklentiler.koc import kapi
    kul, x2 = _Kul("her_zaman", "evet"), _X2()
    g = kapi.KapiDenetcisi(_izinli("www.ornekmagaza.com.tr"), x2, kul, "kalem fiyatlarına bak")
    assert g.karar(*SEPET) == (True, "izin listesindeki site")
    assert g.karar(*TIK) == (True, "onaylı sitede tıklama")
    assert len(kul.kartlar) == 1 and kul.kartlar[0]["tek_sefer"] and kul.kartlar[0]["tur"] == "tiklama"
    assert "ornekmagaza.com.tr/sepetim" in kul.kartlar[0]["metin"] and "yalnız bu tıklama" in kul.kartlar[0]["metin"]
    assert not any(i["adim"]["tur"] == "tiklama" for i in x2.istekler)   # kod kurali: denetciye bile sorulmaz
    assert g.karar(*TIK)[0] is False                                      # tiklamadan sonra sayfa bilinmiyor
    assert g.karar(*SEPET)[0] and g.karar(*TIK)[0] and len(kul.kartlar) == 2
    assert g.izinler.izinli_siteler() == ["www.ornekmagaza.com.tr"]       # liste degismedi


def test_hassas_tiklama_reddedilince_ayni_sayfada_yeniden_sorulmaz():
    from eklentiler.koc import kapi
    kul = _Kul("hayir")
    g = kapi.KapiDenetcisi(_izinli("www.ornekmagaza.com.tr"), _X2(), kul, "m")
    assert g.karar(*SEPET)[0]
    izin, neden = g.karar(*TIK)
    assert not izin and "izin vermedi" in neden
    assert g.karar(*SEPET)[0]                                              # gezinme izni durur
    assert g.karar(*TIK) == (False, "Kullanıcı bu sayfada tıklamaya izin vermedi.") and len(kul.kartlar) == 1
    assert g.karar(*URUN)[0] and g.karar(*TIK)[0] and len(kul.kartlar) == 1   # baska (sıradan) sayfa: denetci guvenli


def test_izinli_sitede_siradan_tiklama_denetciye_sorulur_supheli_ise_kart():
    """Urun sayfasindaki tek tikla 'Hemen al' dugmesini kapi goremez: tiklama denetciye (X2) sayfa adresiyle sorulur;
    'guvenli' demezse kullanici karti cikar."""
    from eklentiler.koc import kapi
    kul, x2 = _Kul("evet"), _X2(tiklama="supheli")
    g = kapi.KapiDenetcisi(_izinli("www.ornekmagaza.com.tr"), x2, kul, "kalem öner")
    assert g.karar(*URUN)[0] and x2.istekler == []                          # izinli site: gezinme denetcisiz
    assert g.karar(*TIK) == (True, "onaylı sitede tıklama")
    tik = [i for i in x2.istekler if i["adim"]["tur"] == "tiklama"]
    assert len(tik) == 1 and tik[0]["adim"]["url"].endswith("/urun/kalem-123") and tik[0]["adim"]["action"] == "left_click"
    assert len(kul.kartlar) == 1 and kul.kartlar[0]["tek_sefer"]
    # ayni sayfada ikinci tiklama: denetci karari bu istekte yeniden kullanilir (ayni girdi), kart yine sorulur
    assert g.karar(*URUN)[0] and g.karar(*TIK)[0] is False                  # _Kul yanit kalmadi: zaman asimi
    assert len([i for i in x2.istekler if i["adim"]["tur"] == "tiklama"]) == 1 and len(kul.kartlar) == 2


def test_izinli_sitede_denetci_guvenli_derse_tiklama_kartsiz():
    from eklentiler.koc import kapi
    kul, x2 = _Kul(), _X2()
    g = kapi.KapiDenetcisi(_izinli("tr.wikipedia.org"), x2, kul, "mol nedir")
    assert g.karar(*WIKI)[0]
    assert g.karar(*TIK) == (True, "onaylı sitede tıklama") and kul.kartlar == []
    assert [i["adim"]["tur"] for i in x2.istekler] == ["tiklama"]


def test_yazi_yazilan_sayfada_tiklama_formu_gonderebilir_kart_ister():
    """Kullanici yaziyi kartla onaylasa da ardindan gelen tiklama (Gönder / Giriş) ayrica sorulur."""
    from eklentiler.koc import kapi
    kul, x2 = _Kul("evet", "hayir"), _X2()
    g = kapi.KapiDenetcisi(_izinli("tr.wikipedia.org"), x2, kul, "m")
    assert g.karar(*WIKI)[0]
    assert g.karar(*YAZ)[0] and len(kul.kartlar) == 1                     # yazma her zaman kart
    izin, _ = g.karar(*TIK)
    assert not izin and len(kul.kartlar) == 2 and kul.kartlar[1]["tek_sefer"]
    assert "yazı yazıldı" in kul.kartlar[1]["neden"]
    assert g.karar(*WIKI)[0] and g.karar(*TIK)[0] is False                # reddedilen sayfa


def test_yeniden_gezinme_yazi_bayragini_siler():
    from eklentiler.koc import kapi
    kul, x2 = _Kul("evet"), _X2()
    g = kapi.KapiDenetcisi(_izinli("tr.wikipedia.org"), x2, kul, "m")
    assert g.karar(*WIKI)[0] and g.karar(*YAZ)[0]
    assert g.karar(*WIKI)[0]                                               # sayfa yeniden yuklendi: form bos
    assert g.karar(*TIK)[0] and len(kul.kartlar) == 1


def test_sekmesiz_tiklama_son_sayfa_adresiyle_denetlenir():
    from eklentiler.koc import kapi
    kul, x2 = _Kul("evet"), _X2()
    g = kapi.KapiDenetcisi(_izinli("www.ornekmagaza.com.tr"), x2, kul, "m")
    assert g.karar(C + "navigate", {"url": "https://www.ornekmagaza.com.tr/odeme"})[0]
    assert g.karar(C + "computer", {"action": "left_click"})[0] and len(kul.kartlar) == 1


@pytest.mark.parametrize("url,hassas", [
    ("https://www.ornek.com/checkout/step1", True), ("https://accounts.google.com/signin", True),
    ("https://mail.ornek.com/", True), ("https://www.ornek.com.tr/sepetim", True),
    ("https://www.ornek.com/uye-girisi", True), ("https://www.ornek.com/hesabim/siparislerim", True),
    ("https://www.ornek.com/sign-in", True), ("https://www.ornek.com/users/sign_in", True),
    ("https://www.ornek.com/Log-In?next=/", True), ("https://www.ornek.com/sign%20up", True),
    ("https://sign-in.ornek.com/", True), ("https://www.ornek.com/GİRİŞ", True), ("https://www.ornek.com/check-out", True),
    ("https://www.ornek.com/signon", True), ("https://www.ornek.com/session/new", True),
    ("https://www.ornek.com/parola-yenile", True), ("https://www.ornek.com/%256Cogin", True),
    ("https://www.ornek.com/①pay", True), ("https://www.ornek.com/x?y=²login", True), ("https://www.ornek.com/ｌｏｇｉｎ", True),
    ("https://www.ornek.com/road-sign/index", False), ("https://www.ornek.com/log/integral", False),
    ("https://twitter.com/compose/post", True), ("https://www.ornek.com/odeme?adim=2", True), (None, True),
    ("https://tr.wikipedia.org/wiki/Mol", False), ("https://www.khanacademy.org/math/algebra", False),
    ("https://www.meb.gov.tr/ders-kitaplari", False),
])
def test_hassas_sayfa_sezgisi(url, hassas):
    from eklentiler.koc import kapi
    assert kapi.hassas_sayfa_mi(url) is hassas


def test_tek_seferlik_kartta_kalici_izin_dugmesi_gizlenir(app):
    """Hassas tiklama kartinda 'Evet, bu sitede bir daha sorma' dugmesi gorunmez (yalniz bu tiklama)."""
    from eklentiler.koc import sayfa as sf
    from eklentiler.koc import kapi

    class _Ist:
        claude_yolu = staticmethod(lambda: None)

        def __getattr__(self, ad):
            return lambda *a, **k: None
    p = sf.KocSayfasi(_Ist(), lambda m: m, lambda o, m: "x")
    p.show()
    try:
        for tek, gorunur in ((True, False), (False, True)):
            kart = {"tur": "tiklama", "site": "ornek.com", "tek_sefer": tek, "neden": "deneme"}
            kart["metin"] = kapi.kart_metni(kart)
            b = sf._Bekleyen(kart)
            p._kart_goster(b)
            assert b.dugmeler["her_zaman"].isHidden() is not gorunur and not b.dugmeler["evet"].isHidden()
            p._kart_yaniti(b, "evet")
    finally:
        p.close()


# ----------------------------------------------------------------------------- mini pencere ve yatis hakki
def _oturum_baslat(pencere):
    ana, s = pencere.pages[ANA], pencere.services
    ana.course_combo.setCurrentIndex(ana.course_combo.findData(s.kim))
    ana._start_session()
    assert ana._makine.durum.mod == "CALISMA"
    return ana, s


def test_mini_pencere_oturum_surerken_ders_adi_icin_veritabanina_gitmez(pencere, monkeypatch):
    ana, s = _oturum_baslat(pencere)
    s.settings.set("general.mini_pencere", "1")
    pencere._mini_guncelle()
    mini = pencere.mini
    cagri = []
    gercek = s.courses.get
    monkeypatch.setattr(s.courses, "get", lambda *a, **k: (cagri.append(a), gercek(*a, **k))[1])
    for _ in range(10):
        mini.guncelle()
    assert mini.lbl_ders.text() == "Kimya" and cagri == []
    # ders oturum sirasinda listeden kalkarsa (kutuda yok) ad veritabanindan BIR kez okunur
    ana.course_combo.blockSignals(True)                  # kutu degisim yuvalari bu sayima karismasin
    ana.course_combo.clear()
    ana.course_combo.blockSignals(False)
    for _ in range(5):
        mini.guncelle()
    assert mini.lbl_ders.text() == "Kimya" and len(cagri) == 1
    ana._refresh_courses()                               # ders listesi yenilenince onbellek bosalir
    mini.guncelle()
    assert mini.lbl_ders.text() == "Kimya"
    ana._stop_session()


def test_mini_pencere_durum_degisimini_yoklamayi_beklemeden_gosterir(pencere):
    ana, s = _oturum_baslat(pencere)
    s.settings.set("general.mini_pencere", "1")
    pencere._mini_guncelle()
    mini = pencere.mini
    mini._zaman.stop()                                   # yoklama yok: yalniz sinyal
    assert mini.btn.text() == "Duraklat"
    ana._pause_session()
    assert mini.btn.text() == "Devam"
    ana._stop_session()


def test_yatis_hakki_dakika_icinde_yeniden_baslayan_oturumda_yenilenir(pencere, monkeypatch):
    from core import ayar_dogrulama as ad
    balonlar = []
    monkeypatch.setattr(pencere, "_bilgi_balonu", balonlar.append)
    monkeypatch.setattr(ad, "yatis_penceresinde_mi", lambda *a, **k: True)
    ana, s = _oturum_baslat(pencere)
    assert balonlar == [ad.YATIS_METNI]
    pencere.yatis_kontrol()
    assert len(balonlar) == 1                            # ayni oturum: tekrar yok
    ana._stop_session()                                  # 60 sn'lik denetim BOS'u hic gormeden...
    _oturum_baslat(pencere)                              # ...yeni oturum basladi
    assert len(balonlar) == 2
    ana._stop_session()
