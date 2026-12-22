"""Dersler sayfasi (D1-D3) testleri - gecici SQLite + gercek ServiceContainer (derslik.db'ye dokunmaz)."""
import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages import courses_page as cp
from ui.pages.courses_page import CoursesPage
from ui.pages.ders_penceresi import DersPenceresi
from ui.pages.dersler_bilesenleri import dk_yaz, haftalik_ozet, katsayi_yaz, yuzdeler

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path, app, monkeypatch):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 3, 12, 0, 0, tzinfo=TZ))      # Carsamba
    s = ServiceContainer(db, clock)
    sorular = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: (sorular.append(a), QMessageBox.Yes)[1]))
    uyarilar = []
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a, **k: uyarilar.append(a[2])))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: uyarilar.append(a[2])))
    return s, db, clock, sorular, uyarilar


def _oturum(db, cid, gun, dk):
    db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                    (cid, f"{gun}T10:00:00+03:00", f"{gun}T11:00:00+03:00", dk * 60))
    db.conn.commit()


# ----------------------------------------------------------------------------- saf yardimcilar
def test_bicimler():
    assert dk_yaz(135) == "2 sa 15 dk" and dk_yaz(60) == "1 sa" and dk_yaz(45) == "45 dk" and dk_yaz(0) == "0 dk"
    assert katsayi_yaz(2.0) == "×2" and katsayi_yaz(1.5) == "×1,5" and katsayi_yaz(0.5) == "×0,5"
    assert sum(yuzdeler([260, 110, 95, 75, 100])) == 100
    assert yuzdeler([0, 0]) == [0, 0]
    sure, toplam = haftalik_ozet([{"id": 1}, {"id": 2}],
                                 [{"course_id": 1, "total_seconds": 3600}, {"course_id": 9, "total_seconds": 60}])
    assert sure == {1: 60, 2: 0} and toplam == 60


# ----------------------------------------------------------------------------- D2 bos hal
def test_bos_hal(ortam):
    s, *_ = ortam
    p = CoursesPage(s)
    assert p.bos_karti.isVisibleTo(p)
    assert not p.liste_karti.isVisibleTo(p) and not p.metrik_kap.isVisibleTo(p)
    assert not p.btn_ekle.isVisibleTo(p)          # tek birincil: ortadaki
    assert p.lbl_alt.text() == "Henüz ders yok"
    assert [b.text() for b in p.cipler] == ["Matematik", "Fizik", "Kimya", "Biyoloji", "Türkçe", "Tarih"]


def test_servissiz_cokmez(app):
    p = CoursesPage(None)
    p.load_courses()
    p.add_course()
    assert p.delete_course_by_id(1) is False


def test_cip_pencereyi_adla_acar(ortam, monkeypatch):
    s, *_ = ortam
    p = CoursesPage(s)
    gelen = {}
    monkeypatch.setattr(p, "_pencere_ac", lambda **kw: gelen.update(kw))
    p.cipler[1].click()
    assert gelen["ad"] == "Fizik" and gelen["renk"] == "#5EEAD4"


# ----------------------------------------------------------------------------- D1 ana gorunum
def test_liste_metrikler_ve_pay(ortam):
    s, db, *_ = ortam
    mat = s.courses.create("Matematik", "#A78BFA", work_minutes=50)["id"]
    fiz = s.courses.create("Fizik", "#5EEAD4", penalty_multiplier=1.5, reward_multiplier=1.5)["id"]
    s.courses.create("Kimya", "#F9A8D4")
    _oturum(db, mat, "2026-12-01", 120)
    _oturum(db, mat, "2026-12-02", 140)
    _oturum(db, fiz, "2026-12-02", 110)
    _oturum(db, fiz, "2026-11-28", 500)           # gecen hafta: sayilmaz
    p = CoursesPage(s)
    assert [r.ders["name"] for r in p.satirlar] == ["Matematik", "Fizik", "Kimya"]     # list_active sirasi
    assert p.lbl_alt.text() == "3 ders · bu hafta 6 sa 10 dk"
    assert p.m_sayi["value"].text() == "3" and p.m_sayi["sub"].text() == "hepsi etkin"
    assert p.m_hafta["value"].text() == "6 sa 10 dk"
    assert p.m_en["value"].text() == "Matematik" and p.m_en["sub"].text() == "4 sa 20 dk"
    assert p.m_blok["value"].text() == "57 dk"           # (50+60+60)/3 = 56,7
    assert p.pay_karti.isVisibleTo(p)
    assert "%70" in p.lbl_lejant.text() and "%30" in p.lbl_lejant.text() and "Kimya" not in p.lbl_lejant.text()
    fiz_satir = p.satirlar[1]
    metinler = [l.text() for l in fiz_satir.findChildren(cp.QLabel)]
    assert "×1,5" in metinler and "1 sa 50 dk" in metinler
    assert not fiz_satir.btn_sil.isVisible()             # eylemler yalniz hover/odakta


def test_hafta_kaydi_yoksa(ortam):
    s, *_ = ortam
    s.courses.create("Mat", "#A78BFA")
    p = CoursesPage(s)
    assert p.m_en["value"].text() == "—"
    assert not p.pay_karti.isVisibleTo(p)


def test_renk_degistirme_eski_islev(ortam, monkeypatch):
    s, *_ = ortam
    cid = s.courses.create("Mat", "#A78BFA")["id"]
    p = CoursesPage(s)
    monkeypatch.setattr(cp.QColorDialog, "getColor", staticmethod(lambda *a, **k: cp.QColor("#123456")))
    p.satirlar[0].renk_karesi.click()
    assert s.courses.get(cid)["color"].lower() == "#123456"


def test_silme_onayli(ortam):
    s, _, _, sorular, _ = ortam
    s.courses.create("Mat", "#A78BFA")
    p = CoursesPage(s)
    p.satirlar[0].btn_sil.click()
    assert sorular and "silinsin mi" in sorular[0][2]
    assert s.courses.list_active() == [] and p.bos_karti.isVisibleTo(p)


def test_silme_vazgecilirse_kalir(ortam, monkeypatch):
    s, *_ = ortam
    s.courses.create("Mat", "#A78BFA")
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.No))
    p = CoursesPage(s)
    assert p.delete_course_by_id(p.satirlar[0].ders["id"]) is False
    assert len(s.courses.list_active()) == 1


def test_dar_pencerede_sutunlar(ortam):
    s, *_ = ortam
    s.courses.create("Mat", "#A78BFA")
    p = CoursesPage(s)
    p.resize(600, 700)
    p.show()
    QApplication.processEvents()
    assert not p.satirlar[0].hucreler["ceza"].isVisible() and p._sutun == 2
    p.resize(1100, 700)
    QApplication.processEvents()
    assert p.satirlar[0].hucreler["ceza"].isVisible() and p._sutun == 4


# ----------------------------------------------------------------------------- D3 pencere
def _pencereyi_yakala(p, monkeypatch, islem):
    """_pencere_ac'i gercek pencereyle, exec yerine islem(pencere) cagirarak calistirir."""
    def ac(**kw):
        d = DersPenceresi(p, **kw)
        return islem(d)
    monkeypatch.setattr(p, "_pencere_ac", ac)


def test_ekleme_penceresi(ortam, monkeypatch):
    s, *_ = ortam
    p = CoursesPage(s)

    def islem(d):
        assert d.btn_kaydet.text() == "Ekle" and not d.btn_kaydet.isEnabled()      # ad bos: pasif
        assert d.btn_sil is None
        d.ad_girdi.setText("Tarih")
        assert d.btn_kaydet.isEnabled()
        d.ornekler[5].click()
        d.spin_work.setValue(45)
        d.spin_break.setValue(5)
        d.spin_mult.setValue(1.5)
        d.spin_reward.setValue(2.0)
        assert d.spin_mult.text() == "×1,5"
        d.show()
        QTest.keyClick(d.ad_girdi, Qt.Key_Return)          # Enter = Ekle
        return d.result()

    _pencereyi_yakala(p, monkeypatch, islem)
    p.btn_bos_ekle.click()
    d = s.courses.list_active()
    assert len(d) == 1 and d[0]["name"] == "Tarih" and d[0]["color"].upper() == "#FDBA74"
    a = s.courses.get_settings_at(d[0]["id"])
    assert (a["work_minutes"], a["break_minutes"], a["unauthorized_penalty_multiplier"], a["reward_multiplier"]) == \
        (45, 5, 1.5, 2.0)
    assert len(p.satirlar) == 1 and not p.bos_karti.isVisibleTo(p)


def test_ayni_ad_uyarisi_pencere_acik_kalir(ortam, monkeypatch):
    s, _, _, _, uyarilar = ortam
    s.courses.create("Mat", "#A78BFA")
    p = CoursesPage(s)
    sonuc = {}

    def islem(d):
        d.ad_girdi.setText("Mat")
        d.btn_kaydet.click()
        sonuc["r"] = d.result()
    _pencereyi_yakala(p, monkeypatch, islem)
    p.add_course()
    assert uyarilar == ["'Mat' adında bir ders zaten var. Başka bir ad seçebilirsin."]
    assert sonuc["r"] != QDialog.Accepted
    assert len(s.courses.list_active()) == 1


def test_diger_renk(ortam, monkeypatch):
    s, *_ = ortam
    p = CoursesPage(s)
    monkeypatch.setattr(cp.QColorDialog, "getColor", staticmethod(lambda *a, **k: cp.QColor("#102030")))
    import ui.pages.ders_penceresi as db_mod
    monkeypatch.setattr(db_mod.QColorDialog, "getColor", staticmethod(lambda *a, **k: cp.QColor("#102030")))

    def islem(d):
        d.ad_girdi.setText("Fizik")
        d.btn_diger.click()
        assert d.ozel_ornek.isVisibleTo(d) and d.ozel_ornek.isChecked()
        assert not any(o.isChecked() for o in d.ornekler)
        d.btn_kaydet.click()
    _pencereyi_yakala(p, monkeypatch, islem)
    p.add_course()
    assert s.courses.list_active()[0]["color"].upper() == "#102030"


def test_duzenleme_ad_renk_ve_ayar(ortam, monkeypatch):
    s, _, clock, _, _ = ortam
    cid = s.courses.create("Mat", "#A78BFA")["id"]
    clock.set_fake(datetime(2026, 12, 3, 12, 5, 0, tzinfo=TZ))
    p = CoursesPage(s)

    def islem(d):
        assert d.lbl_baslik.text() == "Mat" and d.btn_kaydet.text() == "Kaydet" and d.btn_sil is not None
        assert d.ad_girdi.text() == "Mat" and d.spin_work.value() == 60 and d.ornekler[0].isChecked()
        d.ad_girdi.setText("Matematik")
        d.ornekler[1].click()
        d.spin_work.setValue(40)
        d.spin_mult.setValue(3.0)
        d.btn_kaydet.click()
        return d.result()
    _pencereyi_yakala(p, monkeypatch, islem)
    p.satirlar[0].btn_duzenle.click()
    ders = s.courses.get(cid)
    assert ders["name"] == "Matematik" and ders["color"].upper() == "#5EEAD4"
    a = s.courses.get_settings_at(cid)
    assert a["work_minutes"] == 40 and a["unauthorized_penalty_multiplier"] == 3.0 and a["break_minutes"] == 10
    assert p.satirlar[0].ders["name"] == "Matematik"


def test_duzenleme_degisiklik_yoksa_yeni_surum_yazmaz(ortam, monkeypatch):
    s, db, *_ = ortam
    cid = s.courses.create("Mat", "#A78BFA")["id"]
    p = CoursesPage(s)
    _pencereyi_yakala(p, monkeypatch, lambda d: d.btn_kaydet.click())
    p.edit_course(cid)
    n = db.conn.execute("SELECT COUNT(*) FROM course_settings WHERE course_id=?", (cid,)).fetchone()[0]
    assert n == 1


def test_duzenleme_penceresinden_sil(ortam, monkeypatch):
    s, *_ = ortam
    cid = s.courses.create("Mat", "#A78BFA")["id"]
    p = CoursesPage(s)
    sonuc = {}

    def islem(d):
        d.btn_sil.click()
        sonuc["r"] = d.result()
    _pencereyi_yakala(p, monkeypatch, islem)
    p.edit_course(cid)
    assert sonuc["r"] == DersPenceresi.SILINDI and s.courses.list_active() == []


def test_pencere_esc_vazgec(ortam):
    s, *_ = ortam
    p = CoursesPage(s)
    d = DersPenceresi(p, ad="X")
    d.show()
    QTest.keyClick(d, Qt.Key_Escape)
    assert d.result() == QDialog.Rejected
