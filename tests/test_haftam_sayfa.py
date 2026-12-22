"""Haftam sayfasi yenilemesi (2026-12): yerlesim, metinler, pay olcegi, onay/hata satiri, duyarli izgara (tmp DB)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel

from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 1)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "haftam.db"))
    migrate(db)
    sc = ServiceContainer(db)
    sc.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    sc._kimya = sc.courses.create("Kimya", "#35C987", work_minutes=20)
    sc._mat = sc.courses.create("Matematik", "#4DC8C0", work_minutes=60)
    yield sc
    db.close()


def _oturum(db, ders, gun, saat, dk, odak=None):
    b = datetime.fromisoformat(f"{gun.isoformat()}T{saat}")
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders["id"], b.isoformat() + "+03:00", (b + timedelta(minutes=dk)).isoformat() + "+03:00", dk * 60))
        if odak is not None:
            cur.execute("INSERT INTO oturum_meta(session_id, odak_puani, yoksay) VALUES(?,?,0)", (cur.lastrowid, odak))


def _gorunen(w):
    return [l.text() for l in w.findChildren(QLabel) if not l.isHidden()]


def test_veriyle_yerlesim_ve_metinler(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    for i in range(3):
        _oturum(s.db, s._kimya, BUGUN - timedelta(days=i), "10:00:00", 50, odak=4)
    p = HaftalikPage(s)
    p.resize(1100, 900)
    p.show()
    app.processEvents()
    assert p.lbl_aralik.text() == "25 Kasım – 1 Aralık"
    b, k = p.kutu["toplam"]
    assert b.text() == "2 sa 30 dk" and k.text().startswith("Günde ortalama")
    b, k = p.kutu["odak"]
    assert b.text().startswith("4,0") and "/ 5" in b.text() and k.text().startswith("3 oturum")
    assert p.kutu["blok"][0].text() == "3 blok"
    assert p.lbl_saat.text().startswith("En verimli saatler 10:00 – ")
    assert p.cubuklar.bugun == "2026-12-01" and len(p.cubuklar.gunler) == 7
    # buyuk harfli bolum basligi yok
    for t in _gorunen(p):
        assert not (len(t) > 3 and t.isupper()), t
    assert p.grab().width() > 0
    # duyarli: genis 4 sutun, dar 1 sutun ve alt kartlar alt alta
    assert p._sutun == 4 and p._yigin is False
    p.resize(520, 900)
    app.processEvents()
    assert p._sutun == 1 and p._yigin is True
    p.close()


def test_bos_hal(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    p = HaftalikPage(s)
    assert p.kutu["odak"][0].text() == "—" and p.kutu["odak"][1].text() == "Puan verdikçe görünür"
    assert p.kutu["toplam"][0].property("bos") is True
    assert p.kutu["blok"][1].text() == "Henüz blok yok"
    assert p.lbl_saat.text() == "En verimli saatler biraz çalışınca görünür"
    assert p.lbl_oneri.text() == "Henüz öneri yok" and not p.lbl_oneri_alt.isHidden()
    assert not p.btn_onayla.isEnabled()
    assert p.grab().height() > 0


def test_pay_olcegi_ve_satir(s, app):
    from ui.pages.haftalik_page import HaftalikPage, PayCubugu
    _oturum(s.db, s._mat, BUGUN - timedelta(days=1), "15:00:00", 30)
    _oturum(s.db, s._kimya, BUGUN - timedelta(days=1), "16:00:00", 10)
    p = HaftalikPage(s)
    cubuklar = p.findChildren(PayCubugu)
    assert len(cubuklar) == 2
    assert all(abs(c.olcek - 0.9375) < 1e-6 for c in cubuklar)                 # en buyuk %75 x 1,25
    metin = " ".join(_gorunen(p))
    assert "%75" in metin and "%50" in metin                                      # gercek · plan (esit pay)
    assert "Haftalık planın yok; her ders eşit pay sayıldı." in metin
    c = PayCubugu()
    c.ayarla(0.5, 0.2, "gecersiz", olcek=5)
    assert c.olcek == 1.0 and c.renk.startswith("#")


def test_onay_ve_hata_satiri(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    p = HaftalikPage(s)
    p.show()
    assert p.hedef_kaydet(90) == 90
    assert p.lbl_onay.text() == "Kayıtlı: günde en fazla 90 dk"
    assert not p.ikon_onay.isHidden() and p.lbl_onay.property("hata") is False
    assert p.hedef_kaydet(5000) is None
    assert p.lbl_onay.property("hata") is True and p.ikon_onay.isHidden() and not p.lbl_onay.isHidden()
    p.close()
