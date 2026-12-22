"""Site engeli: elle (dersten bagimsiz) engel anahtari (spec-IV, sade surum: yesil ac-kapa anahtari + sure cipleri).
Gercek ListeSunucusu + sahte istemci (yardimci, hosts, ProgramData ve derslik.db'ye dokunulmaz)."""
import os
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication

from eklentiler.site_engeli import gorunum_ders as gd
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import kaydirici as kd
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu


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
    def __init__(self, kurulu=True):
        self.kurulu = kurulu
        self.son_hata = None
        self.cagrilar = []

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar)))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return self.kurulu

    def yardimci_durumu(self):
        kod = ist.TAMAM if self.kurulu else ist.KURULU_DEGIL
        return {"kod": kod, "aktif": kod == ist.TAMAM, "bitis": None, "alan_sayisi": 0, "hata": None}


def _kur(kurulu=True):
    c = SimpleNamespace(saat=Saat(), istemci=SahteIstemci(kurulu), ayar=Ayar())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.s = ListeSunucusu(c.motor)
    c.s.ders_adi_f = lambda: "KİMYA"
    return c


def _bekle(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _panel(c):
    rozet = gd.SiteEngelRozeti(c.s)
    rozet.panel_ac_kapat()
    return rozet, rozet.panel


# ----------------------------------------------------------------------------- bilesenler
def test_anahtar_tiklama_yalniz_istek_yayar(app):
    a = kd.YesilAnahtar()
    spy = QSignalSpy(a.istendi)
    a.click()
    assert spy.count() == 1 and spy.at(0) == [True]
    assert not a.acik() and a.konum == 0.0           # durumu cagiran taraf verir
    a.ayarla(True, animasyonlu=False)
    assert a.acik() and a.konum == 1.0
    a.click()
    assert spy.at(1) == [False]


def test_anahtar_kayma_animasyonu(app):
    a = kd.YesilAnahtar()
    a.show()
    a.ayarla(True)
    assert a.anim.duration() == kd.KAYDIRICI["sure_ms"] and a.konum < 1.0
    _bekle(kd.KAYDIRICI["sure_ms"] + 150)
    assert a.konum == 1.0
    a.ayarla(False)
    _bekle(kd.KAYDIRICI["sure_ms"] + 150)
    assert a.konum == 0.0
    a.close()


def test_anahtar_klavye_ve_devre_disi(app):
    a = kd.YesilAnahtar()
    spy = QSignalSpy(a.istendi)
    QTest.keyClick(a, Qt.Key_Return)
    QTest.keyClick(a, Qt.Key_Space)
    assert spy.count() == 2
    a.setEnabled(False)
    assert a.focusPolicy() == Qt.NoFocus
    QTest.keyClick(a, Qt.Key_Return)
    a.click()
    assert spy.count() == 2


def test_sure_cipleri(app):
    s = kd.SureCipleri()
    assert s.sure() is None
    spy = QSignalSpy(s.degisti)
    QTest.keyClick(s.cipler[0], Qt.Key_Right)
    assert s.sure() == 25 and spy.at(0) == [25]
    assert s.cipler[1].focusPolicy() == Qt.TabFocus and s.cipler[0].focusPolicy() == Qt.NoFocus
    QTest.keyClick(s.cipler[1], Qt.Key_Left)
    assert s.sure() is None
    assert [b.text() for b in s.cipler] == ["Süresiz", "25 dk", "50 dk"]


def test_blok_erisilebilir_ad_ve_hata(app):
    b = kd.BaslatmaBlogu()
    assert b.anahtar.accessibleName() == "Engeli başlat · süresiz"
    b.cipler.sure_ayarla(50)
    assert b.anahtar.accessibleName() == "Engeli başlat · 50 dakika"
    b.basarisiz("yardımcı yanıt vermedi")
    assert b.neden.text() == "Engel başlatılamadı · yardımcı yanıt vermedi" and b.neden.property("sorun")
    b.durum_ayarla(True, False, None)                # yenileme hata satirini silmez
    assert not b.neden.isHidden()
    b.anahtar.click()                                # yeni denemede kalkar
    assert b.neden.isHidden()


# ----------------------------------------------------------------------------- panel halleri
def test_ders_yok_blok_etkin(app):
    c = _kur()
    ic = gd.panel_icerigi(c.s)
    assert ic["hal"] == "ders_yok" and ic["blok"] == {"etkin": True, "acik": False, "neden": None}


def test_anahtarla_baslat_ve_hemen_kapat(app):
    c = _kur()
    rozet, pn = _panel(c)
    assert pn.blok.isVisible() and pn.blok.anahtar.isEnabled()
    pn.blok.anahtar.click()
    assert c.s.elle_durum()["aktif"]
    assert pn.blok.anahtar.acik() and pn.blok.etiket.text() == "Engel sürüyor"
    assert pn.blok.cipler.isHidden()
    assert pn.icerik["hal"] == "elle" and pn.icerik["durum"].endswith("· sen kapatana kadar")
    assert "sol" not in pn.dugmeler                  # tek basina elle engel anahtarla kapanir
    metin, ipucu = gd.rozet_metni(c.s.rozet_durumu(), False)
    assert metin.isdigit() and ipucu.startswith("Site engeli açık · ") and ipucu.endswith("sen kapatana kadar")
    pn.blok.anahtar.click()                          # 30 sn yok: hemen kapanir
    assert not c.s.elle_durum()["aktif"]
    assert not pn.blok.anahtar.acik() and pn.icerik["hal"] == "ders_yok"
    assert gd.acik_pencere(c.s) is None
    rozet.kaldir()


def test_sureli_baslatma_kadar_metni(app):
    c = _kur()
    rozet, pn = _panel(c)
    pn.blok.cipler.sure_ayarla(25)
    pn.blok.anahtar.click()
    bitis = c.s.elle_durum()["bitis"]
    assert bitis and pn.icerik["durum"].endswith("· " + gd.kadar(bitis))
    rozet.kaldir()


def test_kurulu_degil_devre_disi(app):
    c = _kur(kurulu=False)
    rozet, pn = _panel(c)
    assert pn.icerik["blok"] == {"etkin": False, "acik": False, "neden": "Başlatmak için önce yardımcıyı kur."}
    assert not pn.blok.anahtar.isEnabled() and not pn.blok.cipler.isEnabled()
    assert pn.blok.neden.text() == "Başlatmak için önce yardımcıyı kur."
    rozet.kaldir()


def test_ret_nedeni_amber_satir(app, monkeypatch):
    c = _kur()
    rozet, pn = _panel(c)
    monkeypatch.setattr(c.s, "elle_baslat", lambda sure: (False, "yardımcı yanıt vermedi"))
    pn.blok.anahtar.click()
    assert not pn.blok.anahtar.acik()
    assert pn.blok.neden.text() == "Engel başlatılamadı · yardımcı yanıt vermedi"
    pn.doldur()
    assert pn.blok.neden.text() == "Engel başlatılamadı · yardımcı yanıt vermedi"
    rozet.kaldir()


def test_ders_surerken_blok_yok(app):
    c = _kur()
    c.motor.oturum_basladi({"oturum_id": 1})
    rozet, pn = _panel(c)
    assert pn.icerik["blok"] is None and pn.blok.isHidden()
    assert pn.dugmeler["sol"].text() == "Bu ders için engeli kapat…"
    rozet.kaldir()


def test_elle_sonra_ders_baslarsa(app):
    c = _kur()
    assert c.s.elle_baslat(None)[0]
    c.motor.oturum_basladi({"oturum_id": 1})
    rozet, pn = _panel(c)
    ic = pn.icerik
    assert ic["blok"] == {"etkin": True, "acik": True, "neden": None}     # elle kismi anahtarla durur
    assert ic["sol"] == ("Bu ders için engeli kapat…", "kapat")             # ders engeli 30 sn akisinda kalir
    assert ic["durum"].endswith("· sen kapatana kadar")
    pn.blok.anahtar.click()
    assert not c.s.elle_durum()["aktif"] and c.motor.engel_aktif()
    assert pn.icerik["blok"] is None
    rozet.kaldir()


def test_ders_kapatma_metinleri_aynen(app):
    c = _kur()
    c.motor.oturum_basladi({"oturum_id": 1})
    p = gd.KapatmaPenceresi(c.s, sure_ms=50)
    assert p.btn_vazgec.text() == "Vazgeç, derse dönüyorum" and p.btn_ikincil.text() == "Bu ders için engeli kapat"
    p.reject()


@pytest.mark.parametrize("saat, beklenen", [("21:15", "21:15'e kadar"), ("21:40", "21:40'a kadar"),
                                            ("20:00", "20:00'ye kadar"), ("18:30", "18:30'a kadar")])
def test_kadar_sunucu_ekini_kullanir(saat, beklenen):
    assert gd.kadar(saat) == beklenen
