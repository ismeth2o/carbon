"""Koc onerileri Paket C: sohbet gecmisi (yerel DB, resume), internet etiketi, asistan aciklamasi (gercek claude YOK)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from types import SimpleNamespace
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from database.db import Database
from eklentiler.koc import claude_istemci as ci
from eklentiler.koc import gecmis as gm
from eklentiler.koc import sayfa as sy


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def baglam(tmp_path):
    from core import eklenti_yukleyici as ey
    from core import olay_yolu as oy
    from database.migrations import migrate
    db = Database(str(tmp_path / "c.db"))
    migrate(db)
    b = ey.EklentiBaglami(ey.EklentiBilgisi(kimlik="koc", yol=None), oy.OlayYolu(), None, ey.ServisKaydi(), {}, db)
    yield b
    db.close()


class SahteIstemci:
    def __init__(self):
        self.session_id = None
        self.istemler = []

    def mod(self):
        return "dusuk"

    def mod_ayarla(self, m):
        return m

    def claude_yolu(self):
        return "C:/x/claude.exe"

    def yeni_sohbet(self):
        self.session_id = None

    def sor(self, istem, iptal=None, mesaj=None):
        self.istemler.append((istem, self.session_id))
        self.session_id = "abcd1234-0000-1111-2222-333344445555"
        return ci.Yanit(yanit=f"yanıt: {mesaj}", session_id=self.session_id)


def _sayfa(gecmis, istemci=None):
    return sy.KocSayfasi(istemci or SahteIstemci(), lambda m: f"ISTEM {m}", lambda o, m: "x", gecmis=gecmis)


def _bekle(sayfa):
    if sayfa._is is not None:
        sayfa._is.wait(5000)
    QApplication.processEvents()


def test_session_kimligi_dogrulama():
    assert gm.session_gecerli_mi("abcd1234-0000-1111-2222-333344445555")
    for kotu in (None, "", "--dangerously-skip-permissions", "../x", "a b c d e f g h", "kisa", "x" * 80):
        assert not gm.session_gecerli_mi(kotu)


def test_gecmis_yalniz_kendi_tablolari_ve_silme(baglam):
    g = gm.SohbetGecmisi(baglam)
    s1 = g.yeni("Bugün ne çalışayım?")
    g.mesaj_ekle(s1, "kullanici", "Bugün ne çalışayım?")
    g.mesaj_ekle(s1, "koc", "Kimya 20 dk", "abcd1234-0000-1111-2222-333344445555")
    g.mesaj_ekle(s1, "koc", "sahte", "--resume-bayragi")                  # gecersiz kimlik saklanmaz
    s2 = g.yeni("ikinci")
    g.mesaj_ekle(s2, "kullanici", "ikinci")
    assert [s["id"] for s in g.sohbetler()] == [s2, s1]
    assert g.son_session(s1) == "abcd1234-0000-1111-2222-333344445555"
    assert [m["rol"] for m in g.mesajlar(s1)] == ["kullanici", "koc", "koc"]
    with pytest.raises(PermissionError):
        baglam.ek_satir_sil("work_sessions")                                # cekirdek tabloya dokunamaz
    g.sil(s1)
    assert [s["id"] for s in g.sohbetler()] == [s2] and g.mesajlar(s1) == []
    g.tumunu_sil()
    assert g.sohbetler() == []


def test_sayfa_yazar_kapanip_acilinca_gosterir_ve_devam_eder(app, baglam):
    g = gm.SohbetGecmisi(baglam)
    s = _sayfa(g)
    assert s.gonder("merhaba")
    _bekle(s)
    assert ("koc", "yanıt: merhaba") in s.balonlar
    ikinci = SahteIstemci()                                                 # uygulama yeniden acildi
    s2 = _sayfa(g, ikinci)
    assert ("kullanici", "merhaba") in s2.balonlar and ("koc", "yanıt: merhaba") in s2.balonlar
    assert ikinci.session_id == "abcd1234-0000-1111-2222-333344445555"     # --resume ile devam
    s2.gonder("devam")
    _bekle(s2)
    assert ikinci.istemler[0][1] == "abcd1234-0000-1111-2222-333344445555"
    assert len(g.sohbetler()) == 1 and len(g.mesajlar(g.sohbetler()[0]["id"])) == 4


def test_yeni_sohbet_ve_gecmis_penceresi_silme(app, baglam, monkeypatch):
    g = gm.SohbetGecmisi(baglam)
    s = _sayfa(g)
    s.gonder("bir")
    _bekle(s)
    s.yeni_sohbet()
    s.gonder("iki")
    _bekle(s)
    assert len(g.sohbetler()) == 2
    d = sy.GecmisPenceresi(s)
    assert d.liste.count() == 2
    d.liste.setCurrentRow(1)
    d.ac()
    assert ("kullanici", "bir") in s.balonlar and ("kullanici", "iki") not in s.balonlar
    monkeypatch.setattr(sy, "silme_onayi", lambda p, m: False)
    d = sy.GecmisPenceresi(s)
    d.tumunu_sil()
    assert len(g.sohbetler()) == 2                                          # onay yok: silinmez
    monkeypatch.setattr(sy, "silme_onayi", lambda p, m: True)
    d.sil()
    assert len(g.sohbetler()) == 1
    d.tumunu_sil()
    assert g.sohbetler() == [] and d.liste.count() == 0


def test_internet_etiketi(app):
    assert sy.internet_etiketi("dusuk") == "Yalnız yapıştırdığın linkler"
    assert sy.internet_etiketi("yuksek") == "Arama + tarayıcı (kontrollü)"
    assert sy.internet_etiketi("dusuk", claude_var=False) == "İnternet yok"
    s = _sayfa(None)
    assert s.lbl_internet.text() == "Yalnız yapıştırdığın linkler" and not s.btn_gecmis.isVisibleTo(s)


def test_derslik_db_koc_okuma_kapsami_disinda():
    ayar = ci.ayar_icerigi(db_yolu="C:/proje/derslik.db")
    deny = ayar["permissions"]["deny"]
    assert any("derslik.db)" in k for k in deny) and any("derslik.db-wal" in k for k in deny)
    assert ayar["permissions"]["blockReadsOutsideWorkingDirectories"] is True
    assert ci.DERSLIK_DB.name == "derslik.db"


def test_asistan_aciklamasi(monkeypatch):
    """Ornek asistan sayfasi kullaniciya asil asistanin Koç oldugunu soyler (sayfa kurularak sinanir)."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    import importlib
    from PySide6.QtWidgets import QApplication, QLabel
    QApplication.instance() or QApplication([])
    mod = importlib.import_module("eklentiler._ornek_asistan")
    sayfalar = []
    baglam = SimpleNamespace(kenar_sayfasi_kaydet=lambda ad, fabrika, **k: sayfalar.append((ad, fabrika)),
                             durum_api=SimpleNamespace(ozet=lambda: {}), izin_var=lambda ad: True)
    mod.kur(baglam)
    (ad, fabrika), = sayfalar
    w = fabrika(None, None)
    try:
        metinler = [l.text() for l in w.findChildren(QLabel)]
        assert any("Bu bir örnek eklentidir; asıl asistan Koç" in m for m in metinler)
    finally:
        w.close()