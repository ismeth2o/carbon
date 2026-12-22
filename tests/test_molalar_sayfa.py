"""Molalar sayfasi (2. dalga gorunumu): yeni gosterimler ve korunan davranis.

Gecici veritabani kullanilir; gercek derslik.db'ye yazilmaz.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QPushButton, QTableWidget

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from database.repositories import BreaksRepo
from services.container import ServiceContainer
from ui.pages import molalar_veri as V
from ui.pages.breaks_page import SUZGECLER, BreaksPage
from ui.pages.molalar_bilesenler import BosBlok, HareketSatiri

TZ = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _ortam(tmp_path):
    db = Database(str(tmp_path / "m.db"))
    migrate(db)
    db.conn.execute("PRAGMA foreign_keys = OFF")
    clock = Clock()
    clock.set_fake(SIMDI)
    return ServiceContainer(db, clock)


def _ts(gun_once, saat=10):
    return (SIMDI - timedelta(days=gun_once)).replace(hour=saat).isoformat()


@pytest.fixture
def dolu(tmp_path, app):
    s = _ortam(tmp_path)
    r = BreaksRepo(s.db)
    r.add(0, _ts(3), 1200, "work", "131")          # +20 dk (3 gun once)
    r.add(0, _ts(1), 600, "work", _ts(1))          # +10 dk (dun; ref zaman damgasi -> gosterilmez)
    r.add(0, _ts(0, 9), -300, "planned_break", None)
    r.add(0, _ts(0, 10), 120, "break_refund", None)
    s.breaks.log_need_break(0, 240, 0)
    s.penalties.apply_unauthorized_break(0, 600)   # 10 dk x2 = 20 dk; bakiye 27 dk -> borc yok
    sayfa = BreaksPage(s)
    sayfa.combo.clear()
    sayfa.combo.addItem("Genel", 0)
    sayfa._refresh()
    return s, sayfa


# ------------------------------------------------------------------ saf fonksiyonlar
def test_kazanim_kurali_metni():
    assert V.kazanim_kurali({"work_minutes": 25, "break_minutes": 5, "reward_multiplier": 1.0}) == \
        "25 dk çalışma = 5 dk"
    assert V.kazanim_kurali({"work_minutes": 60, "break_minutes": 10, "reward_multiplier": 1.5}) == \
        "60 dk çalışma = 15 dk"
    assert V.kazanim_kurali({"work_minutes": 0, "break_minutes": 5}) is None


def test_ihtiyac_hakki():
    assert V.ihtiyac_hakki(2, 1) == (1, 2, "1 hak kaldı")
    assert V.ihtiyac_hakki(2, 3) == (0, 2, "Hak bitti")
    assert V.ihtiyac_hakki(0, 0)[2] is None


def test_gun_basligi():
    assert V.gun_basligi("2026-12-06", "2026-12-06") == "Bugün"
    assert V.gun_basligi("2026-12-05", "2026-12-06") == "Dün · 5 Aralık Cumartesi"
    assert V.gun_basligi("2026-12-03", "2026-12-06") == "3 Aralık Perşembe"


def test_son_7_gun_bakiye_geriye_dogru():
    hareketler = [{"ts": _ts(0), "amount_seconds": -300}, {"ts": _ts(2), "amount_seconds": 600}]
    m = V.son_7_gun_bakiye(hareketler, 900, "2026-12-06")
    assert m["degerler"] == [600, 600, 600, 600, 1200, 1200, 900]
    assert m["etiketler"][-1] == "Paz" and len(m["etiketler"]) == 7
    assert V.son_7_gun_bakiye(hareketler[:1], 900, "2026-12-06") is None   # < 2 gun veri


# ------------------------------------------------------------------ sayfa
def test_bos_hal_ders_yok(tmp_path, app):
    s = _ortam(tmp_path)
    sayfa = BreaksPage(s)
    assert not sayfa.combo.isEnabled() and sayfa.combo.currentText() == "Ders yok"
    assert sayfa.card_balance.value_label.text() == "—"
    assert not sayfa.pen_btn.isEnabled() and not sayfa.pen_spin.isEnabled()
    bos = sayfa.liste_ic.findChildren(BosBlok)
    assert bos and bos[0].baslik.text() == "Henüz ders yok"
    assert not any(b.text() == "Derslere git" for b in sayfa.findChildren(QPushButton))


def test_kartlar_ve_yeni_gosterimler(dolu):
    s, sayfa = dolu
    assert sayfa.card_balance.value_label.text() == "7 dk"            # 20 + 10 - 5 + 2 - 20 (ceza)
    assert sayfa.card_balance.hint_label.text() == "60 dk çalışma = 10 dk"
    assert sayfa.card_used.value_label.text() == "3 dk"               # 5 dk - 2 dk iade
    assert sayfa.card_need.value_label.text() == "1 kez · 4 dk"
    assert sayfa.card_need.hint_label.text() == "1 hak kaldı"
    assert sayfa.card_need.hak.kalan == 1 and sayfa.card_need.hak.kota == 2
    assert sayfa.bakiye_karti.isVisibleTo(sayfa)
    assert sayfa.bakiye_cizgisi.degerler[-1] == s.breaks.balance(0)
    assert not sayfa.findChildren(QTableWidget)                         # eski tablo kalkti


def test_suzgecler_eski_sekme_verisini_gosterir(dolu):
    _, sayfa = dolu
    say = {k: len(v) for k, v in sayfa._ogeler.items()}
    assert say == {"tumu": 6, "kazanilan": 2, "kullanilan": 1, "ihtiyac": 1, "ceza": 1}
    assert sayfa.tab_earned_table.table.rowCount() == 2
    sayfa.suzgec.sec("ceza")
    satirlar = sayfa.liste_ic.findChildren(HareketSatiri)
    assert len(satirlar) == 1
    assert satirlar[0].alt.text() == "10 dk izinsiz · ×2 · 20 dk kesildi"
    sayfa.suzgec.sec("tumu")
    altlar = [r.alt.text() for r in sayfa.liste_ic.findChildren(HareketSatiri) if r.alt]
    assert "Oturum #131" in altlar and "Cezasız" in altlar
    assert not any("Oturum #2026" in a for a in altlar)


def test_ceza_onizleme_ve_cip(dolu):
    _, sayfa = dolu
    sayfa.pen_spin.setValue(10)
    assert sayfa.pen_chips[10].isChecked() and not sayfa.pen_chips[5].isChecked()
    assert sayfa.pen_preview.text() == "Katsayı ×2 · 20 dk kesilir · 13 dk borca yazılır"


def test_yenileme_veri_yazmaz(dolu):
    s, sayfa = dolu
    once = s.db.conn.execute("SELECT COUNT(*), SUM(amount_seconds) FROM break_movements").fetchone()
    sayfa._refresh()
    for k, _ in SUZGECLER:
        sayfa.suzgec.sec(k)
    assert s.db.conn.execute("SELECT COUNT(*), SUM(amount_seconds) FROM break_movements").fetchone() == once


def test_dar_pencerede_alt_alta(dolu):
    _, sayfa = dolu
    sayfa.resize(700, 700)
    sayfa.show()
    QApplication.processEvents()
    assert sayfa._stat_cols == 2 and sayfa._dar
    sayfa.resize(1100, 720)
    QApplication.processEvents()
    assert sayfa._stat_cols == 4 and not sayfa._dar
    sayfa.hide()


def test_havuzdaki_hareket_gercek_derste_listede_gorunur(tmp_path, app):
    """Gercek veride hareketler course_id=0 havuzunda; secili ders (id>=1) yine de listede gormeli."""
    s = _ortam(tmp_path)
    ders = s.courses.create("Kimya", "#A78BFA")
    r = BreaksRepo(s.db)
    r.add(0, _ts(0, 9), 600, "work", "131")
    r.add(0, _ts(0, 10), -300, "planned_break", None)
    r.add(ders["id"], _ts(0, 11), 60, "activity", None)
    sayfa = BreaksPage(s)
    assert sayfa.combo.currentData() == ders["id"]
    assert len(sayfa._ogeler["tumu"]) == 3
    assert sayfa.card_used.value_label.text() == "5 dk"
    adlar = [h.ad.text() for h in sayfa.liste_ic.findChildren(HareketSatiri)]
    assert "Çalışma" in adlar and "Planlı mola" in adlar
