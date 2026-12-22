"""Koç kapisi (ui/koc_kapisi.py): kenar sayfasi + ana ekran kutusu, kapaliyken "Koç'u etkinleştir" (mevcut izin onay
akisi), arka plan gonderimi, oneri notu ve hata mesajlari. GERCEK claude cagrisi YOK: istemcinin alt surec calistiricisi
sahte; subprocess.Popen/run test boyunca yasak. Veritabani/oneri/Beyin klasorleri tmp."""
import json
import os
import subprocess
import threading
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import DurumAPI
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui import eklenti_ayarlari as ea
from ui import koc_kapisi as kk

TZ = timezone(timedelta(hours=3))
EXE = r"C:\sahte\claude.exe" if os.name == "nt" else "/sahte/claude.exe"   # platformun mutlak yolu
YARDIM = ('  --json-schema <schema>\n  --tools <tools...>\n  --strict-mcp-config\n'
          '  --permission-mode <mode>  (choices: "acceptEdits", "auto", "default", "plan")\n')
ONERI = {"baslik": "Kapanış kartı çok uzun", "neden": "Üç gündür atlanıyor", "degisiklik_ozeti": "Tek ekrana indir",
         "oncelik": "orta"}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz(monkeypatch, tmp_path):
    def yasak(*a, **k):
        raise AssertionError("testte gerçek alt süreç çalıştırılamaz")
    monkeypatch.setattr(subprocess, "Popen", yasak)
    monkeypatch.setattr(subprocess, "run", yasak)
    from eklentiler.koc import beyin_koprusu as bk, oneri_kutusu
    monkeypatch.setattr(oneri_kutusu, "ONERI_KOKU", tmp_path / "oneriler")
    monkeypatch.setattr(bk, "YEREL_KLASOR", tmp_path / "veri_aktarim")
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()
    ey.etkin_yukleyici_ayarla(None)


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 20, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.courses.create("Kimya", "#38bdf8")
    s.settings.set("eklenti.koc.beyin_yol", str(tmp_path / "Beyin-yok"))
    return s


class Sahte:
    def __init__(self, *cikti):
        self.cikti, self.cagrilar = list(cikti), []

    def __call__(self, args, girdi, cwd, ortam, zaman_asimi, iptal=None):
        self.cagrilar.append({"args": args, "girdi": girdi, "is_parcacigi": threading.current_thread()})
        return self.cikti.pop(0) if len(self.cikti) > 1 else self.cikti[0]


def _json(yanit="Merhaba", oneri=None):
    return (0, json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "",
                           "session_id": "S1", "structured_output": {"yanit": yanit, "oneri": oneri}}), "")


def _yukleyici(servis):
    y = ey.EklentiYukleyici(ayarlar=servis.settings, yol=oy.varsayilan())
    y.tara()
    return y


def _istemciyi_sahtele(y, tmp_path, calistirici, claude_var=True):
    ist = y.servisler.al("koc.istemci")
    cwd = tmp_path / "calisma"
    cwd.mkdir(exist_ok=True)
    ist.cwd, ist.ayar_dosyasi = cwd, cwd / "koc_ayar.json"         # gercek koc_ayar.json'a yazilmaz
    ist._beyin_yolu = lambda: None
    ist._calistirici = calistirici
    ist._yardim_okuyucu = lambda exe: YARDIM
    ist._yol_ayari = lambda: None
    ist._which = (lambda n: EXE) if claude_var else (lambda n: None)
    ist._var_mi = (lambda p: p == EXE) if claude_var else (lambda p: False)
    return ist


def _yuklu_kapi(servis, tmp_path, calistirici, claude_var=True):
    y = _yukleyici(servis)
    y.etkinlestir("koc")
    y.zorunlu_izinleri_onayla("koc")
    assert y.yukle("koc", DurumAPI(servis), servis.db).durum == ey.YUKLENDI, y.bilgiler["koc"].hata
    _istemciyi_sahtele(y, tmp_path, calistirici, claude_var)
    kapi = kk.KocKapisi(servis, None, yukleyici=y, durum_api=DurumAPI(servis))
    kutu = kk.KocKutusu(lambda: kapi)
    kutu.kapi()
    return y, kapi, kutu


def _bekle(kapi, app):
    for _ in range(200):
        app.processEvents()
        if kapi.ic._is is None:
            app.processEvents()
            return
        kapi.ic._is.wait(50)
    raise AssertionError("istek bitmedi")


def _kapat(y, *w):
    for x in w:
        x.close()
    y.kaldir_hepsi()


# ----------------------------------------------------------------------------- kapali eklenti
def test_kapaliyken_sayfa_ve_kutu_etkinlestir_gosterir(app, servis):
    y = _yukleyici(servis)
    assert y.bilgiler["koc"].durum == ey.KAPALI
    kapi = kk.KocKapisi(servis, None, yukleyici=y)
    assert kapi.objectName() == "kocKapisi" and kapi.ic is None and kapi.yigin.currentWidget() is kapi.kapali
    assert kapi.btn_etkinlestir.isEnabled() and not kapi.btn_etkinlestir.isHidden()
    assert kapi.lbl_durum.text() == kk.KAPALI_METNI
    assert ey.IZIN_ACIKLAMALARI["ag_erisimi"] in kapi.lbl_izinler.text()
    kutu = kk.KocKutusu(lambda: kapi)
    kutu.kapi()
    assert kutu.objectName() == "kocKutusu" and not kutu.etkin_mi()
    assert not kutu.btn_etkinlestir.isHidden() and kutu.soru_satiri.isHidden()
    assert not kutu.gonder("Bugün ne çalışayım?") and kutu.lbl_yanit.text() == kk.KAPALI_METNI
    assert not y.etkin_mi("koc") and y.onayli_izinler("koc") == set()              # hicbir sey kendiliginden acilmadi
    kapi.close()
    kutu.close()


def test_etkinlestir_onay_reddedilirse_kapali_kalir(app, servis, monkeypatch):
    sorulan = []
    monkeypatch.setattr(ea.EklentiSatiri, "izin_onayi_iste", lambda self: sorulan.append(self.bilgi.kimlik) or False)
    y = _yukleyici(servis)
    kapi = kk.KocKapisi(servis, None, yukleyici=y)
    kutu = kk.KocKutusu(lambda: kapi)
    kutu.btn_etkinlestir.click()                                   # kutudaki dugme de ayni akisi acar
    assert sorulan == ["koc"]                                      # mevcut izin diyalogu soruldu
    assert not y.etkin_mi("koc") and y.onayli_izinler("koc") == set() and y.bilgiler["koc"].durum == ey.KAPALI
    assert kapi.ic is None and kk.ONAY_YOK_METNI in kapi.lbl_mesaj.text()
    assert kutu.lbl_yanit.text() == kk.ONAY_YOK_METNI and not kutu.etkin_mi()
    kapi.close()
    kutu.close()


def test_etkinlestir_mevcut_akisla_onaylanir_ve_acilir(app, servis, tmp_path, monkeypatch):
    sorulan = []
    monkeypatch.setattr(ea.EklentiSatiri, "izin_onayi_iste", lambda self: sorulan.append(1) or True)
    servis.settings.set("eklentiler.koc.etkin", True)              # acik ama izin onaylanmamis
    y = _yukleyici(servis)
    assert y.yukle("koc").durum == ey.IZIN_BEKLIYOR
    kapi = kk.KocKapisi(servis, None, yukleyici=y, durum_api=DurumAPI(servis))
    assert kapi.lbl_durum.text() == kk.IZIN_BEKLIYOR_METNI
    try:
        assert kapi.etkinlestir()
        assert sorulan == [1]                                      # onay atlanmadi
        b = y.bilgiler["koc"]
        assert b.durum == ey.YUKLENDI and y.onayli_izinler("koc") == set(b.izinler)   # isteğe bagli izin verilmedi
        assert kapi.ic is not None and kapi.ic.objectName() == "kocSayfasi" and kapi.yigin.currentWidget() is kapi.ic
        assert [x.text() for x in kapi.ic.btn_hazir][:1] == ["Bugün ne çalışayım?"]
    finally:
        _kapat(y, kapi)


# ----------------------------------------------------------------------------- gonderim
def test_kutudan_gonderim_arka_planda_ve_oneri_notu(app, servis, tmp_path):
    from eklentiler.koc.oneri_kutusu import GELISTIRICI_AYARI
    sahte = Sahte(_json("Önce 25 dk Kimya ile başlayalım. " + "Ayrıntı " * 40, ONERI))
    servis.settings.set(f"eklenti.koc.{GELISTIRICI_AYARI}", True)      # .git olmayan kopyada da
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, sahte)
    try:
        assert kutu.etkin_mi() and not kutu.soru_satiri.isHidden() and kutu.btn_etkinlestir.isHidden()
        kutu.giris.setText("Bugün ne çalışayım?")
        kutu._gonder_tikla()
        assert kutu.lbl_yanit.text() == kk.DUSUNUYOR_METNI and not kutu.btn_gonder.isEnabled()
        assert not kapi.ic.bekle_alani.isHidden()                  # sayfadaki "düşünüyor…" gostergesi
        _bekle(kapi, app)
        assert len(sahte.cagrilar) == 1 and sahte.cagrilar[0]["is_parcacigi"] is not threading.main_thread()
        assert "Bugün ne çalışayım?" in sahte.cagrilar[0]["girdi"]
        metin = kutu.lbl_yanit.text()
        assert metin.startswith("Önce 25 dk Kimya") and "…" in metin and kk.ONERI_NOTU in metin
        assert not kapi.lbl_oneri_notu.isHidden() and kk.ONERI_NOTU in kapi.lbl_oneri_notu.text()
        assert ("kullanici", "Bugün ne çalışayım?") in kapi.ic.balonlar                # sohbet gecmisi sayfada
        assert len(list((tmp_path / "oneriler" / "gelen").glob("*.json"))) == 1          # oneriyi UYGULAMA yazdi
        assert kutu.btn_gonder.isEnabled()
        kapi.ic.gonder("Moralim düşük")                            # sayfadan sorulan soru da kutuya yansir
        assert kutu.lbl_yanit.text() == kk.DUSUNUYOR_METNI
        _bekle(kapi, app)
    finally:
        _kapat(y, kapi, kutu)


def test_claude_bulunamazsa_anlasilir_mesaj(app, servis, tmp_path):
    sahte = Sahte(_json())
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, sahte, claude_var=False)
    try:
        assert kutu.lbl_yanit.text() == kk.CLAUDE_YOK_METNI
        assert not kutu.gonder("Selam") and kutu.lbl_yanit.text() == kk.CLAUDE_YOK_METNI
        assert sahte.cagrilar == []
        assert kapi.ic.balonlar[-1][0] == "hata" and "bulunamadı" in kapi.ic.balonlar[-1][1]
    finally:
        _kapat(y, kapi, kutu)


def test_giris_hatasi_kutuda_turkce(app, servis, tmp_path):
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, Sahte((1, "", "Not logged in")))
    try:
        assert kutu.gonder("Haftamı değerlendir")
        _bekle(kapi, app)
        assert "giriş" in kutu.lbl_yanit.text() and kapi.lbl_oneri_notu.isHidden()
    finally:
        _kapat(y, kapi, kutu)


def test_bos_soru_gonderilmez(app, servis, tmp_path):
    sahte = Sahte(_json())
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, sahte)
    try:
        assert not kutu.gonder("   ") and sahte.cagrilar == [] and kapi.ic._is is None
    finally:
        _kapat(y, kapi, kutu)


def test_kisa_metin():
    assert kk.kisa_metin("a\n b  c") == "a b c"
    k = kk.kisa_metin("x" * 500)
    assert len(k) == kk.KISA_SINIR and k.endswith("…")


# ----------------------------------------------------------------------------- ana pencere
def test_ana_pencerede_koc_sayfasi_ve_kutusu(app, servis):
    from ui.main_window import MainWindow
    w = MainWindow(servis)
    w.pages["Ana Menü"].timer.stop()
    try:
        kapi = w.pages[kk.KOC_SAYFA_ADI]
        assert isinstance(kapi, kk.KocKapisi) and kapi.ic is None                # eklenti kapali (varsayilan)
        adlar = list(w.pages)
        assert adlar.index(kk.KOC_SAYFA_ADI) == adlar.index("Ayarlar") - 1
        ana = w.pages["Ana Menü"]
        assert not hasattr(ana, "koc_kutusu")                                    # ana ekranda Koç seridi yok
        kose = w.koc_kosesi
        kutu = kose.kutu
        assert kutu not in ana._ust_ogeler and kutu.parent() is w.centralWidget()
        assert kutu.kapi() is kapi and not kutu.btn_etkinlestir.isHidden()
        assert not kose.dugme.isHidden() and kose.dugme.objectName() == "kocDugmesi" and not kose.acik_mi()
        w.resize(1000, 700)
        w.show()
        app.processEvents()
        ev = w.centralWidget()
        from ui.tokens import SIZES
        b = SIZES["kose_bosluk"]
        assert kose.dugme.geometry().right() == ev.width() - b - 1                 # sag alt kosede kalir
        assert kose.dugme.geometry().bottom() == ev.height() - b - 1
        kose.dugme.click()                                                        # ac
        assert kose.acik_mi() and kutu.geometry().right() == ev.width() - b - 1
        assert kutu.geometry().bottom() < kose.dugme.geometry().top()             # dugmenin ustunde
        kose.dugme.click()                                                        # tekrar basinca kapanir
        assert not kose.acik_mi()
        kose.ac()
        w._esc_odak_cik()                                                         # Esc paneli kapatir
        assert not kose.acik_mi()
        kose.ac()
        kutu.btn_sayfa.click()                                                    # "Koç sayfasını aç"
        assert w.sidebar.currentRow() == adlar.index(kk.KOC_SAYFA_ADI) and w.stack.currentWidget() is kapi
        assert not kose.acik_mi() and kose.dugme.isHidden()                       # Koç sayfasinda gizli
        w.sidebar.setCurrentRow(0)
        assert not kose.dugme.isHidden()
        w.odak_gir(animasyon=False)
        assert kose.dugme.isHidden()                                              # odak modunda gizli
        w.odak_cik(animasyon=False)
        assert not kose.dugme.isHidden()
    finally:
        w.close()


# ----------------------------------------------------------------------------- kalite eki: sarma / yasam dongusu
def test_yenile_tekrar_sarmaz_tek_sinyal(app, servis, tmp_path):
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, Sahte(_json("Tamam")))
    try:
        ic, g = kapi.ic, kapi.ic.gonder
        kapi.yenile()
        kapi.yenile()
        assert kapi.ic is ic and kapi.ic.gonder == g                   # cift sarma yok
        gidenler = []
        kapi.soru_gitti.connect(gidenler.append)
        kutu.kapi_bagla(kapi)                                          # ayni kapi tekrar baglanirsa cift baglanmaz
        assert kutu.gonder("Selam")
        _bekle(kapi, app)
        assert gidenler == ["Selam"]
    finally:
        _kapat(y, kapi, kutu)


def test_bitti_sarmali_ana_is_parcaciginda_calisir(app, servis, tmp_path):
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, Sahte(_json("Tamam")))
    try:
        parcalar = []
        kapi.yanit_geldi.connect(lambda t, m: parcalar.append(threading.current_thread()))
        assert kutu.gonder("Selam")
        _bekle(kapi, app)
        assert parcalar and all(p is threading.main_thread() for p in parcalar)   # arayuz isi worker'da degil
    finally:
        _kapat(y, kapi, kutu)


def test_etkinlestir_yukle_istisnasi_cokmez(app, servis, monkeypatch):
    monkeypatch.setattr(ea.EklentiSatiri, "izin_onayi_iste", lambda self: True)
    y = _yukleyici(servis)
    kapi = kk.KocKapisi(servis, None, yukleyici=y, durum_api=DurumAPI(servis))

    def patla(*a, **k):
        raise RuntimeError("yukleme patladi")
    monkeypatch.setattr(y, "yukle", patla)
    try:
        assert kapi.etkinlestir() is False and kapi.ic is None
        assert kapi.yigin.currentWidget() is kapi.kapali and kapi.lbl_mesaj.text()
    finally:
        kapi.close()


def test_yukle_hata_verirse_hata_metni_gorunur(app, servis, monkeypatch):
    monkeypatch.setattr(ea.EklentiSatiri, "izin_onayi_iste", lambda self: True)
    y = _yukleyici(servis)
    kapi = kk.KocKapisi(servis, None, yukleyici=y, durum_api=DurumAPI(servis))
    from eklentiler.koc import sayfa as ks
    monkeypatch.setattr(ks, "sayfa_fabrikasi", lambda *a, **k: (_ for _ in ()).throw(ValueError("kur bozuk")))
    try:
        assert kapi.etkinlestir() is False and kapi.ic is None
        assert "yüklenemedi" in kapi.lbl_mesaj.text() and "kur bozuk" in kapi.lbl_mesaj.text()
    finally:
        kapi.close()
        y.kaldir_hepsi()


def test_eklenti_kapatilinca_kapi_kapali_gorunur(app, servis, tmp_path):
    sahte = Sahte(_json("Tamam"))
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, sahte)
    try:
        assert y.kapat("koc")
        kapi.yenile()
        assert not kapi.etkin_mi()
        assert not kutu.gonder("Selam") and sahte.cagrilar == []
    finally:
        _kapat(y, kapi, kutu)


def test_pencere_kapanisinda_calisan_koc_isi_iptal_edilir(app, servis, tmp_path):
    from ui.main_window import MainWindow
    engel, basladi = threading.Event(), threading.Event()

    def calistirici(args, girdi, cwd, ortam, zaman_asimi, iptal=None):
        basladi.set()
        for _ in range(100):                                       # gercek calistirici gibi iptali dinler
            if engel.wait(0.05) or (iptal is not None and iptal.is_set()):
                break
        return _json("gec")
    servis.settings.set("eklentiler.koc.etkin", True)
    w = MainWindow(servis)
    w.pages["Ana Menü"].timer.stop()
    try:
        y = w.eklentiler
        y.zorunlu_izinleri_onayla("koc")
        y.yukle("koc", w.durum_api, servis.db)
        _istemciyi_sahtele(y, tmp_path, calistirici)
        kapi = w.pages[kk.KOC_SAYFA_ADI]
        kapi.yenile()
        assert kapi.ic is not None and kapi.ic.gonder("Selam")
        basladi.wait(2)
        th = kapi.ic._is
        w.close()
        assert th.iptal.is_set()
    finally:
        engel.set()
        if kapi.ic is not None and kapi.ic._is is not None:
            kapi.ic._is.wait(3000)


# ----------------------------------------------------------------------------- inceleme duzeltmeleri
def test_kapatilinca_temizlik_kaydi_sayfayi_birakir_ve_yeniden_yuklenince_kurar(app, servis, tmp_path):
    sahte = Sahte(_json("Tamam"))
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, sahte)
    try:
        eski = kapi.ic
        y.etkinlestir("koc", False)
        assert y.kapat("koc")
        assert kapi.ic is None                                   # temizlik kaydi hemen birakti (yenile beklemeden)
        app.processEvents()
        assert kapi.yigin.currentWidget() is kapi.kapali and not kutu.etkin_mi() and kutu.soru_satiri.isHidden()
        assert not kutu.gonder("Selam") and sahte.cagrilar == []
        y.etkinlestir("koc", True)
        assert y.yukle("koc", DurumAPI(servis), servis.db).durum == ey.YUKLENDI
        _istemciyi_sahtele(y, tmp_path, sahte)
        kapi.yenile()
        assert kapi.ic is not None and kapi.ic is not eski and kutu.etkin_mi()
    finally:
        _kapat(y, kapi, kutu)


def test_oneri_kaydedilemezse_notr_not(app, servis, tmp_path, monkeypatch):
    from eklentiler.koc import oneri_kutusu
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, Sahte(_json("Tamam", ONERI)))
    monkeypatch.setattr(oneri_kutusu, "oneri_yaz", lambda *a, **k: (_ for _ in ()).throw(OSError("disk dolu")))
    try:
        assert kutu.gonder("Selam")
        _bekle(kapi, app)
        assert kapi.lbl_oneri_notu.text() == kk.ONERI_NOTR_NOTU and kk.ONERI_NOTU not in kutu.lbl_yanit.text()
    finally:
        _kapat(y, kapi, kutu)


def test_gonder_reddedilirse_mesgul_degilse_notr_mesaj(app, servis, tmp_path):
    y, kapi, kutu = _yuklu_kapi(servis, tmp_path, Sahte(_json()))
    try:
        kapi.ic.gonder = lambda m: False
        assert not kutu.gonder("Selam") and kutu.lbl_yanit.text() == kk.GONDERILEMEDI_METNI
    finally:
        _kapat(y, kapi, kutu)


def test_yukle_istisnasi_gercek_hatayi_gosterir(app, servis, monkeypatch):
    monkeypatch.setattr(ea.EklentiSatiri, "izin_onayi_iste", lambda self: True)
    y = _yukleyici(servis)
    kapi = kk.KocKapisi(servis, None, yukleyici=y, durum_api=DurumAPI(servis))
    monkeypatch.setattr(y, "yukle", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("<b>yukleme patladi</b>")))
    try:
        assert kapi.etkinlestir() is False
        assert "yukleme patladi" in kapi.lbl_mesaj.text() and kapi.lbl_mesaj.textFormat() == Qt.PlainText
        assert kapi.lbl_durum.textFormat() == Qt.PlainText and kapi.lbl_izinler.textFormat() == Qt.PlainText
    finally:
        kapi.close()