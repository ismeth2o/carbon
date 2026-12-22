"""Gercek ana pencerede kullanici akislari: oturum surerken ders kutusu (A1), Baslat ile ders gecisi (A2), mini pencere
(A3), makine mesajlarinin dili (A6), kapanis temizliginin uygulama sinyallerine bagli olmasi (A4), tepsideyken 23:30
karti (A8).

Ortak mesaj kutusu guvencesine (conftest) dayanilmaz: her test ihtiyac duydugu kutuyu/diyalogu kendisi yamalar ve
cagrilari kaydeder."""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.odak_baslangici import ders_secimini_uygula
from ui.dialogs import niyet_dialog, oturum_sonu
from ui.main_window import MainWindow, kapanis_baglantilarini_kur
from ui.mini_pencere import KONUM_AYARI, MiniPencere

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def kutular(monkeypatch):
    """Statik mesaj kutularini kaydeder (baslik, metin); soru 'Hayir' doner."""
    kayit = []
    for ad, donus in (("warning", QMessageBox.Ok), ("information", QMessageBox.Ok), ("critical", QMessageBox.Ok),
                      ("question", QMessageBox.No)):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(
            lambda ust, baslik, metin, *a, _ad=ad, _d=donus, **k: kayit.append((_ad, baslik, metin)) or _d))
    return kayit


@pytest.fixture
def akis(monkeypatch, kutular):
    """Niyet penceresi 'niyetsiz basla' (None), oturum sonu karti kaydedilir ve istenen sonucu doner."""
    oy.varsayilan().temizle()
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    sonu = SimpleNamespace(cagrilar=[], sonuc=None)

    def _sonu(parent, oturum, *a, **k):
        sonu.cagrilar.append(dict(oturum))
        return sonu.sonuc
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", _sonu)
    yield sonu
    oy.varsayilan().temizle()


@pytest.fixture
def pencere(tmp_path, app, akis):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    kim = s.courses.create("Kimya", "#38bdf8")
    mat = s.courses.create("Matematik", "#f59e0b")
    s.breaks.add_earned(0, 900, reason="work")
    s.kim = kim["id"] if isinstance(kim, dict) else kim
    s.mat = mat["id"] if isinstance(mat, dict) else mat
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    w.show()
    yield w
    w.close()


def _ana(w):
    return w.pages[ANA]


def _kutuda_sec(ana, ders_id):
    ana.course_combo.setCurrentIndex(ana.course_combo.findData(ders_id))


def _ilerle(w, sn):
    c = w.services.clock
    c.set_fake(c.now() + timedelta(seconds=sn))
    _ana(w)._yenile()


def _oturumlar(s):
    return [dict(r) for r in s.db.conn.execute(
        "SELECT id, course_id, ended_at FROM work_sessions ORDER BY id").fetchall()]


# ----------------------------------------------------------------------------- A1: oturumda ders kutusu
def test_oturumda_kutuda_baska_ders_secmek_calisan_dersi_degistirmez(pencere):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _ilerle(pencere, 120)
    assert ana.active_session["course_id"] == s.kim

    _kutuda_sec(ana, s.mat)                     # Baslat'a basmadan baska derse bakildi
    assert ana.current_course_id == s.kim       # calisan dersin kimligi ayni
    assert ana.circular_timer.ders_rengi == "#38bdf8"

    ana.btn_ihtiyac.click()                     # ihtiyac molasi suren oturumun dersine yazilir
    satir = s.db.conn.execute("SELECT course_id FROM need_breaks ORDER BY id DESC LIMIT 1").fetchone()
    assert satir is not None and satir[0] == s.kim


def test_oturum_bitince_kutuda_secilen_ders_gecerli_olur(pencere):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _kutuda_sec(ana, s.mat)
    ana.b_reset.click()                         # Durdur
    assert ana.active_session is None
    assert ana.current_course_id == s.mat
    assert ana.circular_timer.ders_rengi == "#f59e0b"


def test_oturumda_kart_ile_ders_secimi_calisan_dersi_degistirmez(pencere):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    assert ders_secimini_uygula(ana, s.mat) is True
    assert ana.current_course_id == s.kim and ana.active_session["course_id"] == s.kim


def test_kutuda_calisan_derse_geri_donmek_bekleyen_secimi_siler(pencere):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _kutuda_sec(ana, s.mat)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()                         # ayni ders: cift tik, yeni oturum acilmaz
    assert len(_oturumlar(s)) == 1


# ----------------------------------------------------------------------------- A2: Baslat ile ders gecisi
def test_baslat_ile_gecis_onceki_oturumun_sonu_kartini_acar_ve_yeni_derse_gecer(pencere, akis):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _ilerle(pencere, 600)
    ilk = ana.active_session["id"]

    _kutuda_sec(ana, s.mat)
    ana.b_start.click()

    assert [c["id"] for c in akis.cagrilar] == [ilk]          # eski oturumun "nasil gecti" karti bir kez
    oturumlar = _oturumlar(s)
    assert oturumlar[0]["ended_at"] is not None
    assert ana.active_session["course_id"] == s.mat == ana.current_course_id


def test_gecis_sirasinda_15_dk_daha_secilse_de_yeni_ders_baslar(pencere, akis):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _ilerle(pencere, 600)
    akis.sonuc = {"devam": True}
    _kutuda_sec(ana, s.mat)
    ana.b_start.click()
    acik = [o for o in _oturumlar(s) if o["ended_at"] is None]
    assert [o["course_id"] for o in acik] == [s.mat]


def test_gecis_niyet_iptal_edilirse_eski_oturum_surer(pencere, monkeypatch):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: niyet_dialog.IPTAL)
    _kutuda_sec(ana, s.mat)
    ana.b_start.click()
    assert ana.active_session["course_id"] == s.kim and len(_oturumlar(s)) == 1


# ----------------------------------------------------------------------------- A3: mini pencere
def test_mini_pencere_calisan_dersi_gosterir_ve_konumu_hatirlar(pencere):
    s, ana = pencere.services, _ana(pencere)
    _kutuda_sec(ana, s.kim)
    ana.b_start.click()
    _kutuda_sec(ana, s.mat)
    mini = MiniPencere(ana)
    try:
        mini.guncelle()
        assert mini.lbl_ders.text() == "Kimya"
        mini.move(40, 50)
        mini._konumu_kaydet()
    finally:
        mini.close()
    assert s.settings.get(KONUM_AYARI) == [40, 50]
    ikinci = MiniPencere(ana)
    try:
        assert (ikinci.x(), ikinci.y()) == (40, 50)
    finally:
        ikinci.close()


def test_mini_pencere_ekran_disi_kayitli_konumu_yok_sayar(pencere):
    pencere.services.settings.set(KONUM_AYARI, [-50000, -50000])
    mini = MiniPencere(_ana(pencere))
    try:
        assert mini.x() > -50000
    finally:
        mini.close()


# ----------------------------------------------------------------------------- A6: makine mesajlari
def test_makine_hata_mesaji_teknik_ayrintiyi_gostermez_kayda_yazar(pencere, kutular, caplog):
    ana = _ana(pencere)
    with caplog.at_level("ERROR", logger="derstakip.ui"):
        ana._mesaj_goster("kritik", "Hata", "Durdurulamadı:\nsqlite3.OperationalError: database is locked")
    (tur, baslik, metin), = kutular
    assert baslik == "Bir sorun çıktı" and "sqlite3" not in metin and metin.startswith("Durdurulamadı.")
    assert "database is locked" in caplog.text


def test_baslatma_hatasi_sakin_turkce_metin_gosterir(pencere, kutular, monkeypatch, caplog):
    s, ana = pencere.services, _ana(pencere)
    monkeypatch.setattr(s.work, "start", lambda cid: (_ for _ in ()).throw(RuntimeError("disk I/O error")))
    with caplog.at_level("ERROR", logger="derstakip.ui"):
        ana.b_start.click()
    (tur, baslik, metin), = kutular
    assert "disk I/O" not in metin and baslik == "Oturum başlatılamadı"
    assert "disk I/O error" in caplog.text


# ----------------------------------------------------------------------------- A4: kapanis sinyalleri
class _SahteUygulama(QObject):
    aboutToQuit = Signal()
    commitDataRequest = Signal(object)


def test_oturum_kapanisi_tepsideyken_de_temizlik_yapar(pencere, monkeypatch):
    kaldirilan = []
    monkeypatch.setattr(pencere.eklentiler, "kaldir_hepsi", lambda: kaldirilan.append(1))
    pencere.hide()                              # tepsiye kucultulmus: closeEvent hic gelmez
    uyg = _SahteUygulama()
    kapanis_baglantilarini_kur(uyg, pencere)

    uyg.commitDataRequest.emit(None)            # Windows kapanmadan once veri ister: geri alinamaz bir sey yapilmaz
    temiz = pencere.services.db.conn.execute("SELECT temiz FROM kapanis_izi_durum WHERE id = 1").fetchone()[0]
    assert temiz == 1 and kaldirilan == [] and not pencere._kapandi

    uyg.aboutToQuit.emit()
    assert pencere._kapandi and kaldirilan == [1]
    uyg.aboutToQuit.emit()                      # ikinci kez (closeEvent + aboutToQuit) temizlik tekrarlanmaz
    assert kaldirilan == [1]


# ----------------------------------------------------------------------------- A8: tepsideyken 23:30 karti
def test_kapanis_karti_tepsideyken_balon_olur_pencere_acilinca_gelir(pencere, monkeypatch):
    from ui.dialogs import kapanis_dialog
    from services.kapanis_servisi import KapanisServisi
    kartlar, balonlar = [], []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda p, kap: kartlar.append(kap) or "kart")
    monkeypatch.setattr(KapanisServisi, "hatirlatma_zamani_mi", lambda self, simdi=None: True)
    monkeypatch.setattr(pencere, "_bilgi_balonu", lambda metin: balonlar.append(metin))
    pencere.tepsi = SimpleNamespace(kullanilabilir=True, simge=None)
    pencere.hide()
    assert pencere.kapanis_kontrol() is None and pencere.kapanis_kontrol() is None
    assert kartlar == [] and len(balonlar) == 1      # tek balon, modal yok
    pencere.show()
    try:
        assert pencere.kapanis_kontrol() == "kart" and len(kartlar) == 1
    finally:
        pencere.tepsi = None


# ----------------------------------------------------------------------------- sahipsiz Koç isi cikista
def test_cikista_sahipsiz_koc_isi_iptal_edilir_zorla_sonlandirilmaz(app):
    """Iptale uyan is biter ve listeden cikar; iptali dinlemeyen is zorla sonlandirilmaz (terminate yorumlayiciyi
    yarim birakir), canli tutulur ve calisan_sahipsiz_var() bunu bildirir."""
    import threading
    import time
    from PySide6.QtCore import QThread
    from eklentiler.koc import is_parcacigi as K

    class _Is(QThread):
        def __init__(self, iptale_uyar):
            super().__init__()
            self.iptal = threading.Event()
            self.dur = threading.Event()
            self.uyar = iptale_uyar

        def run(self):
            while not ((self.uyar and self.iptal.is_set()) or self.dur.is_set()):
                time.sleep(0.01)

    uyan, inatci = _Is(True), _Is(False)
    for is_ in (uyan, inatci):
        is_.start()
        K.sahipsiz_birak(is_)
    t0 = time.monotonic()
    kalan = K.sahipsizleri_bekle(300)
    try:
        assert time.monotonic() - t0 < 2                         # ortak sure: is basina ayri bekleme yok
        assert kalan == 1 and not uyan.isRunning()
        assert inatci.isRunning() and inatci.iptal.is_set()      # iptal edildi ama zorla oldurulmedi
        assert uyan not in K._SAHIPSIZ_ISLER and inatci in K._SAHIPSIZ_ISLER
        assert K.calisan_sahipsiz_var()
    finally:
        inatci.dur.set()
        assert inatci.wait(3000)
    son = time.monotonic() + 3
    while inatci in K._SAHIPSIZ_ISLER and time.monotonic() < son:
        app.processEvents()
        time.sleep(0.01)
    assert not K.calisan_sahipsiz_var()
    assert K.sahipsizleri_bekle(100) == 0 and not K._SAHIPSIZ_ISLER
