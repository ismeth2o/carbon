"""22 Aralik taramasi: oyun engelleyici ve site engeli duzeltmeleri."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from eklentiler.oyun_engelleyici.arayuz import AyarBolumu, EngelDenetleyici
from eklentiler.site_engeli import acil_hak as ah
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import model as md
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import uygulama_izi as uiz
from test_oyun_engelleyici import _motor

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class Ayar(dict):
    def set(self, k, v):
        self[k] = v


def test_izin_suresi_yazilirken_ara_deger_yururluge_girmez(app):
    c = _motor()
    b = AyarBolumu(c.motor, EngelDenetleyici(c.motor))
    b.show()
    gorulen = []
    asil = c.motor.sayi_ayarla
    c.motor.sayi_ayarla = lambda k, v: (gorulen.append(v), asil(k, v))[1]
    b.spn_izin.setFocus()
    b.spn_izin.lineEdit().selectAll()
    QTest.keyClicks(b.spn_izin.lineEdit(), "12")
    assert gorulen == []
    QTest.keyClick(b.spn_izin.lineEdit(), Qt.Key_Return)
    assert gorulen == [12]
    b.hide()


class _Istemci:
    son_hata = None

    def __init__(self, kod):
        self.kod = kod

    def engelle(self, _alanlar, _sn):
        return True

    def temizle(self):
        return True

    def kurulu_mu(self):
        return True

    def yardimci_durumu(self):
        return {"kod": self.kod}


def test_uygulama_kapaninca_uygulanamadi_araligi_biter():
    ayar, an = Ayar(), [datetime(2026, 12, 21, 14, 5, tzinfo=TZ).timestamp()]
    m = mt.SiteEngelMotoru(ayar, istemci=_Istemci(ist.YANIT_YOK), saat=lambda: an[0], mod_f=lambda: "calisma")
    m.oturum_basladi({"ders_id": 1})
    for _ in range(3):
        m.yenile()
        an[0] += 60
    assert m.iz.acik_kayit() is not None
    m.birak()
    ertesi = datetime(2026, 12, 22, 10, 0, tzinfo=TZ).timestamp()
    assert "dün" in uiz.kart_metni(m.iz.kayitlar(), ertesi) and "14:08" in uiz.kart_metni(m.iz.kayitlar(), ertesi)


def _liste(ayar):
    sinif = next(v for v in vars(md).values() if isinstance(v, type) and hasattr(v, "hazir_gruplari_geri_yukle"))
    return sinif(ayar)


def test_hazir_gruplar_site_sinirini_asmaz_ve_gercek_sayiyi_dondurur():
    ayar = Ayar()
    l = _liste(ayar)
    for x in list(l.siteler()):
        l.sil(x["kimlik"])
    for i in range(md.EN_FAZLA_SITE - 1):
        assert l.ekle(f"Site {i}", f"ornek{i}.com")[0]
    assert l.hazir_gruplari_geri_yukle() == 1
    assert len(l.siteler()) == len(ayar["siteler"]) == md.EN_FAZLA_SITE and l.dolu_mu()
    assert l.hazir_gruplari_geri_yukle() == 0


def test_acil_hak_kullanilamazsa_nedeni_gorunur(app):
    class S:
        def acil_gosterim(self):
            return {"gorunur": True, "gri": "", "dugme": "Acil hak kullan", "etkin": True, "ipucu": ""}

        def kalan_hedef_metni(self):
            return ""

        def acil_bekleme_baslat(self):
            pass

        acil_iptal = acil_bekleme_baslat

        def acil_onayla(self):
            return False, "Şu an kaydedilemedi."

    a = ah.AcilHakAlani(S())
    a.yenile()
    a.show()
    a._ac()
    p = next(w for w in app.topLevelWidgets() if isinstance(w, ah.AcilBeklemePenceresi) and w.isVisible())
    p._kaldir()
    a.yenile()
    assert not p.isVisible() and a.lbl_ipucu.isVisible() and a.lbl_ipucu.text() == "Şu an kaydedilemedi."
    a.hide()
