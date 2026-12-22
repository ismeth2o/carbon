"""P8: kamerayla asimda otomatik donus + kamera bildirimlerinin oturum ozetine sadelesmesi (sahte olaylar, kamera acilmaz)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core import oturum_makinesi as om
from core.oturum_makinesi import OturumMakinesi
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.kamera_koprusu import KameraKoprusu
from services.mola_asim_servisi import MolaAsimServisi
from services.notification_service import CAT_CAMERA, CAT_BREAK
from settings.manager import DEFAULTS
from test_oturum_makinesi import _Servisler, _SahteSaat


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


# ------------------------------------------------------------------ otomatik donus
@pytest.fixture
def asim():
    s = _Servisler()
    m = OturumMakinesi(saat=_SahteSaat())
    arayuz = []
    servis = MolaAsimServisi(s, m, arayuz.append)
    m.durum.ders_id = 1
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    m.asim_ayarla(42)
    return s, m, servis, arayuz


def _cezalar(s):
    return [c[3] for c in s.cagrilar if c[0] == "penalties"]


def test_varsayilan_kapali():
    assert DEFAULTS["camera.asim_otomatik_donus"] is False


def test_ayar_kapaliyken_asimda_donmez(asim):
    s, m, servis, arayuz = asim
    k = KameraKoprusu(s, m, servis.uygula)
    k.olay_isle("person_lost")
    k.olay_isle("person_seen")
    assert m.durum.mod == om.ASIM and _cezalar(s) == []


def test_ayar_aciksa_person_seen_devam_eder_tek_ceza(asim):
    s, m, servis, arayuz = asim
    s.settings.d["camera.asim_otomatik_donus"] = True
    k = KameraKoprusu(s, m, servis.uygula)
    k.olay_isle("person_seen")
    assert m.durum.mod == om.CALISMA
    assert _cezalar(s) == [42]
    assert ("work", "resume", 5) in s.cagrilar
    k.olay_isle("person_seen")                      # ikinci olay ceza yazmaz
    assert _cezalar(s) == [42]


def test_ayar_aciksa_asim_disinda_degisiklik_yok(asim):
    s, m, servis, arayuz = asim
    s.settings.d["camera.asim_otomatik_donus"] = "1"
    m.durum.asim_aktif = False
    k = KameraKoprusu(s, m, servis.uygula)
    k.olay_isle("phone_seen")
    k.olay_isle("person_seen")                      # asim yok, kisi bayragi yok -> etkisiz
    assert m.durum.telefon_duraklatti and _cezalar(s) == []


def test_ayar_aciksa_phone_seen_asimda_donus_yapmaz(asim):
    s, m, servis, arayuz = asim
    s.settings.d["camera.asim_otomatik_donus"] = True
    KameraKoprusu(s, m, servis.uygula).olay_isle("phone_seen")
    assert _cezalar(s) == [] and m.durum.asim_suruyor()


# ------------------------------------------------------------------ bildirim ozeti
@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "p8.db"))
    migrate(db)
    c = ServiceContainer(db)
    yield db, c
    db.close()


def _ozetler(c):
    return [n for n in c.notifications.list_all() if n["notif_type"] == "camera_ozet"]


def test_tek_olay_bildirimi_uretilmez(ortam):
    db, c = ortam
    n = c.notifications
    assert n.create_camera_event("phone_seen", "x") is None
    n.kamera_olayi_say("phone_seen")
    assert n.list_all() == []


def test_sifir_olayda_ozet_yok(ortam):
    db, c = ortam
    assert c.notifications.kamera_ozeti_yaz(1000.0) is None
    c.notifications.kamera_olayi_say("person_lost", ts=1100.0)   # yalniz kisi olayi: telefon yok
    assert c.notifications.kamera_ozeti_yaz(1000.0) is None
    assert c.notifications.list_all() == []


def test_tek_olay_ozeti(ortam):
    db, c = ortam
    n = c.notifications
    n.kamera_olayi_say("phone_seen", ts=1000.0 + 26 * 60 + 5)
    assert n.kamera_ozeti_yaz(1000.0)
    (o,) = _ozetler(c)
    assert o["message"] == "Bu oturumda 1 telefon anı oldu, 27. dakikada."
    assert o["category"] == CAT_CAMERA and o["is_read"] == 0


def test_cok_olay_en_yogun_dakika(ortam):
    db, c = ortam
    n = c.notifications
    for dk in (5, 26, 26, 26, 40):
        n.kamera_olayi_say("phone_seen", ts=1000.0 + dk * 60 + 3)
    n.kamera_ozeti_yaz(1000.0)
    (o,) = _ozetler(c)
    assert o["message"] == "Bu oturumda 5 telefon anı oldu, en yoğun 27. dakikada."
    n.kamera_ozeti_yaz(1000.0)                       # sayac sifirlandi: ikinci ozet yok
    assert len(_ozetler(c)) == 1


def test_esitlikte_erken_dakika_ve_baslangicsiz(ortam):
    db, c = ortam
    n = c.notifications
    for dk in (10, 3):
        n.kamera_olayi_say("telefon_algilandi", ts=60.0 * dk)
    n.kamera_ozeti_yaz(0.0)
    assert "en yoğun 4. dakikada" in _ozetler(c)[0]["message"]
    n.kamera_olayi_say("phone_seen", ts=5.0)
    n.kamera_ozeti_yaz()
    assert any(o["message"] == "Bu oturumda 1 telefon anı oldu." for o in _ozetler(c))


def test_kopru_olaylari_sayar_ve_oturum_bitince_ozet(ortam):
    db, c = ortam
    s, m = _Servisler(), OturumMakinesi(saat=_SahteSaat())
    s.notifications = c.notifications
    m.durum.ders_id = 1
    k = KameraKoprusu(s, m, MolaAsimServisi(s, m, lambda e: None).uygula)
    for olay in ("phone_seen", "phone_gone", "phone_seen", "person_seen"):
        k.olay_isle(olay)
    assert c.notifications.list_all() == []
    c.notifications.kamera_ozeti_yaz(c.notifications._simdi_ts() - 120)
    assert "2 telefon anı" in _ozetler(c)[0]["message"]


# ------------------------------------------------------------------ Onemli filtresi ve sayfa
def _eski_kamera(db, n):
    for i in range(n):
        db.conn.execute(
            "INSERT INTO notifications(notif_type, category, title, message, is_read, created_at) "
            "VALUES('camera_telefon_algilandi','camera','Kamera: telefon_algilandi','x',0,?)",
            (f"2026-11-30T10:{i % 60:02d}:00",))
    db.conn.commit()


def test_onemli_filtresi_eskileri_silmez(ortam):
    db, c = ortam
    n = c.notifications
    _eski_kamera(db, 30)
    n.create("break_bitti", CAT_BREAK, "Mola bitti", "m")
    n.kamera_olayi_say("phone_seen", ts=100.0)
    n.kamera_ozeti_yaz(0.0)
    onemli = n.list_onemli()
    assert {x["notif_type"] for x in onemli} == {"break_bitti", "camera_ozet"}
    assert len(n.list_all()) == 32                   # eskiler silinmedi
    assert n.unread_count() == 32 and n.unread_count_onemli() == 2


def test_sayfa_varsayilan_onemli_tumu_ve_hepsi_okundu(app, ortam):
    from ui.pages.notifications_page import NotificationsPage
    db, c = ortam
    _eski_kamera(db, 12)
    c.notifications.create("break_bitti", CAT_BREAK, "Mola bitti", "m")
    p = NotificationsPage(c)
    assert p.current_filter == "onemli" and p.filter_buttons["onemli"].isChecked()
    assert p.list_widget.count() == 1
    assert p.unread_lbl.text() == "1 okunmamış"
    p._set_filter("all")
    assert p.list_widget.count() == 13 and p.unread_lbl.text() == "13 okunmamış"
    p.btn_mark_all.click()
    assert c.notifications.unread_count() == 0 and p.unread_lbl.text() == "0 okunmamış"
    assert len(c.notifications.list_all()) == 13     # yalniz okundu isaretlendi

