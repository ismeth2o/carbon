"""P6: ders dengesi onerisi ve oneri karti (tmp DB, offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.denge_servisi import DengeServisi
from ui.pages.ana.oneri_karti import OneriKarti

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 1)       # sali


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "p6.db"))
    migrate(db)
    c = ServiceContainer(db)
    c.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    kimya = c.courses.create("Kimya", "#35C987", work_minutes=20)
    mat = c.courses.create("Matematik", "#4DC8C0", work_minutes=60)
    bio = c.courses.create("Biyoloji", "#036401", work_minutes=30)
    denge = DengeServisi(db, c.courses, c.settings, c.clock)
    yield db, c, kimya, mat, bio, denge
    db.close()


def _oturum(db, ders_id, gun, saat, dk):
    b = datetime.fromisoformat(f"{gun.isoformat()}T{saat}")
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders_id, b.isoformat() + "+03:00", (b + timedelta(minutes=dk)).isoformat() + "+03:00", dk * 60))


def _plan(db, hedefler, baslangic="2026-11-02"):
    with db.cursor() as cur:
        for gun in range(7):
            for ders, dk in hedefler.items():
                cur.execute("INSERT INTO program_sablon(gun, ders_id, hedef_dk, gecerli_baslangic, olusturma_zamani) "
                            "VALUES(?,?,?,?,?)", (gun, ders, dk, baslangic, "2026-11-01T00:00:00"))


def test_plan_var_en_geride_kalan(ortam):
    db, c, kimya, mat, bio, denge = ortam
    _plan(db, {mat["id"]: 60, kimya["id"]: 30, bio["id"]: 30})
    for i in range(1, 6):                                         # matematik cok, kimya az, biyoloji hic
        _oturum(db, mat["id"], BUGUN - timedelta(days=i), "15:00:00", 60)
    _oturum(db, kimya["id"], BUGUN - timedelta(days=2), "16:00:00", 15)
    o = denge.oneri(BUGUN)
    assert o["ders_id"] == bio["id"] and o["ad"] == "Biyoloji" and o["renk"] == "#036401"
    assert o["gerceklesen_yuzde"] == 0 and o["gerekce"] == "son 7 günde plana göre %0"
    assert o["sure_dk"] == 30                                      # veri yok: ders ayari (30), 15-50 icinde
    sira = [s["ad"] for s in denge.siralama(BUGUN)]
    assert sira[0] == "Biyoloji" and sira[1] == "Kimya" and sira[2] == "Matematik"


def test_haric_baska_oner(ortam):
    db, c, kimya, mat, bio, denge = ortam
    _plan(db, {mat["id"]: 60, kimya["id"]: 30, bio["id"]: 30})
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), "15:00:00", 60)
    ilk = denge.oneri(BUGUN)
    ikinci = denge.oneri(BUGUN, haric=[ilk["ders_id"]])
    assert ikinci["ders_id"] != ilk["ders_id"]
    assert denge.oneri(BUGUN, haric=[mat["id"], kimya["id"], bio["id"]]) is None


def test_plan_yok_esit_pay(ortam):
    db, c, kimya, mat, bio, denge = ortam
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), "15:00:00", 60)
    _oturum(db, bio["id"], BUGUN - timedelta(days=2), "15:00:00", 30)
    o = denge.oneri(BUGUN)
    assert o["ders_id"] == kimya["id"] and o["gerceklesen_yuzde"] == 0
    assert "en az" in o["gerekce"]
    assert o["sure_dk"] == 20


def test_hic_veri_yok_ilk_ders(ortam):
    db, c, kimya, mat, bio, denge = ortam
    o = denge.oneri(BUGUN)
    assert o is not None and o["ders_id"] == kimya["id"]            # esitlikte ders sirasi
    assert DengeServisi(db, c.courses, c.settings, c.clock).oneri(BUGUN)["sure_dk"] == 20


def test_bugun_yeterince_calisilmissa_siradaki(ortam):
    db, c, kimya, mat, bio, denge = ortam
    _plan(db, {mat["id"]: 60, kimya["id"]: 30, bio["id"]: 30})
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), "15:00:00", 60)
    assert denge.oneri(BUGUN)["ders_id"] == kimya["id"]
    _oturum(db, kimya["id"], BUGUN, "09:00:00", 25)                  # bugun kimya 25 dk >= onerilen 20
    o = denge.oneri(BUGUN)
    assert o["ders_id"] == bio["id"]
    _oturum(db, bio["id"], BUGUN, "10:00:00", 35)
    assert denge.oneri(BUGUN)["ders_id"] == mat["id"]


def test_sure_medyan_ve_sinir(ortam):
    db, c, kimya, mat, bio, denge = ortam
    for i, dk in enumerate([10, 30, 40], start=1):                   # medyan 30
        _oturum(db, mat["id"], BUGUN - timedelta(days=i), "15:00:00", dk)
    assert denge.blok_suresi(mat["id"]) == 30
    for i in range(1, 4):
        _oturum(db, kimya["id"], BUGUN - timedelta(days=i), "15:00:00", 120)
    assert denge.blok_suresi(kimya["id"]) == 50                      # ust sinir
    _oturum(db, bio["id"], BUGUN - timedelta(days=1), "15:00:00", 5)
    _oturum(db, bio["id"], BUGUN - timedelta(days=2), "15:00:00", 8)
    assert denge.blok_suresi(bio["id"]) == 15                        # medyan 6.5 dk -> alt sinir


def test_oneri_karti(app, ortam):
    db, c, kimya, mat, bio, denge = ortam
    _plan(db, {mat["id"]: 60, kimya["id"]: 30, bio["id"]: 30})
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), "15:00:00", 60)
    k = OneriKarti(denge)
    gelen = []
    k.baslat_istendi.connect(lambda d, s: gelen.append((d, s)))
    ilk = k.oneri()
    assert k.baslik.text() == f"Öneri: {ilk['ad']} · {ilk['sure_dk']} dk"
    assert k.gerekce.text().startswith("son 7 günde") and k.btn_baslat.objectName() == "oneriSatiri"  # mavi degil: metin
    assert k.gerekce.text() in k.btn_baslat.toolTip()                                            # gerekce ipucunda
    assert k.baslik.text() != k.baslik.text().upper()
    k.btn_baslat.click()
    assert gelen == [(ilk["ders_id"], ilk["sure_dk"])]
    k.baska.click()
    assert k.oneri()["ders_id"] != ilk["ders_id"]
    for _ in range(5):                                               # adaylar bitince basa doner, kart bos kalmaz
        k.baska.click()
    assert k.oneri() is not None


def test_oneri_karti_ders_yoksa_gizli(app, tmp_path):
    db = Database(str(tmp_path / "bos.db"))
    migrate(db)
    c = ServiceContainer(db)
    k = OneriKarti(DengeServisi(db, c.courses, c.settings, c.clock))
    assert k.oneri() is None and k.isHidden()
    db.close()


def test_ekran_goruntuleri(app, ortam):
    hedef = os.environ.get("QT_P6_EKRAN")
    if not hedef:
        pytest.skip("ekran goruntusu istenmedi")
    from ui.theme import apply_theme
    apply_theme(app)
    db, c, kimya, mat, bio, denge = ortam
    _plan(db, {mat["id"]: 60, kimya["id"]: 30, bio["id"]: 30})
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), "15:00:00", 60)
    os.makedirs(hedef, exist_ok=True)
    k = OneriKarti(denge)
    k.resize(620, 80)
    k.show(); app.processEvents(); k.grab().save(os.path.join(hedef, "p6_oneri_karti.png"))
