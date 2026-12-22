"""Kalite-B (2026-12-06): Molalar / Haftam / Gunluk / Koc "Gunluge ekle" ek denetimleri.

Gecici DB kullanilir; gercek derslik.db'ye yazilmaz.
"""
import importlib.util
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from database.repositories import BreaksRepo
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 5, 21, 0, tzinfo=TZ)
KOK = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "kb.db"))
    migrate(db)
    db.conn.execute("PRAGMA foreign_keys = OFF")
    c = Clock()
    c.set_fake(SIMDI)
    sc = ServiceContainer(db, c)
    yield sc
    db.close()


def _gunluk(s, w=1100, h=720):
    from ui.pages.daily_log_page import DailyLogPage
    p = DailyLogPage(s)
    p.resize(w, h)
    p.show()
    QApplication.processEvents()
    return p


def _koc(gunluk_fn):
    from eklentiler.koc import sayfa as sf

    class Ist:
        session_id = None

        def claude_yolu(self):
            return "x"

        def mod(self):
            return "dusuk"

        def mod_ayarla(self, m):
            pass

        def kisisel_acik_mi(self):
            return False

        def yeni_sohbet(self):
            pass
    return sf.KocSayfasi(Ist(), lambda m: m, lambda o, m: None, gunluk_fn=gunluk_fn)


# ------------------------------------------------------------------ Gunluk birlestirme (saf)
def test_birlestir_iki_koc_eklemesi_ve_kullanici_duzenlemesi():
    from ui.pages.daily_log_page import notlari_birlestir
    yuk = {"general_note": "A"}
    db = {"general_note": "A\n\n— Koç, 21:00 —\nK1\n\n— Koç, 21:05 —\nK2"}
    out, k = notlari_birlestir(yuk, db, {"general_note": "A+"})
    assert k and out["general_note"] == "A+\n\n— Koç, 21:00 —\nK1\n\n— Koç, 21:05 —\nK2"


def test_birlestir_kullanici_alani_sildi_koc_eki_kalir():
    from ui.pages.daily_log_page import notlari_birlestir
    out, k = notlari_birlestir({"general_note": "Eski"}, {"general_note": "Eski\n\n— Koç, 21:00 —\nK"},
                               {"general_note": ""})
    assert k and out["general_note"] == "— Koç, 21:00 —\nK"


def test_birlestir_baska_alan_duzenlendi_genel_not_dbden():
    from ui.pages.daily_log_page import notlari_birlestir
    yuk = {"general_note": "", "learned": ""}
    db = {"general_note": "— Koç, 21:00 —\nK", "learned": ""}
    out, k = notlari_birlestir(yuk, db, {"general_note": "", "learned": "Mol"})
    assert k and out == {"general_note": "— Koç, 21:00 —\nK", "learned": "Mol"}


# ------------------------------------------------------------------ Koc -> Gunluk uctan uca
def test_uctan_uca_koc_dugmesi_kaydedilmemis_duzenleme_cift_basis(app, s):
    from eklentiler.koc.sayfa import gunluk_yazici
    gun = "2026-12-05"
    s.daily_log.save_daily_notes(gun, {"general_note": "Sabah notu."})
    g = _gunluk(s)
    g.note_fields["general_note"].setPlainText("Sabah notu. Ek satır.")
    assert g._dirty
    k = _koc(gunluk_yazici(s))
    try:
        k._balon_ekle("Yarın türevle başla.", "koc", gunluge=True)
        b = k.gunluk_dugmeleri[-1]
        b.click()
        b.click()                                    # cift basis
        assert b.text() == "Günlüğe eklendi" and not b.isEnabled()
        # ayni cevap ikinci kez (or. gecmisten acilan balon) -> "zaten"
        k._balon_ekle("Yarın türevle başla.", "koc", gunluge=True)
        b2 = k.gunluk_dugmeleri[-1]
        b2.click()
        assert b2.text() == "Zaten günlükte"
    finally:
        k.close()
    assert g._save_notes()
    not_ = s.daily_log.get_daily_notes(gun)["general_note"]
    assert not_.startswith("Sabah notu. Ek satır.")
    assert not_.count("Yarın türevle başla.") == 1
    assert g.note_fields["general_note"].toPlainText() == not_
    g.close()


def test_uctan_uca_sayfa_kirli_degil_geri_donunce_yenilenir(app, s):
    from eklentiler.koc.sayfa import gunluk_yazici
    g = _gunluk(s)
    g.hide()
    assert gunluk_yazici(s)("Koç cevabı") == "eklendi"
    g.show()
    QApplication.processEvents()
    assert "Koç cevabı" in g.note_fields["general_note"].toPlainText() and not g._dirty
    g.close()


def test_uctan_uca_sayfa_acikken_eklenen_kayitsiz_kaydette_ezilmez(app, s):
    """Sayfa gorunur ve kirli degilken eklenirse (yuzen panel vb.) duz Kaydet de eklenen kismi silmemeli."""
    from eklentiler.koc.sayfa import gunluk_yazici
    s.daily_log.save_daily_notes("2026-12-05", {"general_note": "X"})
    g = _gunluk(s)
    assert gunluk_yazici(s)("Koç cevabı") == "eklendi"
    assert g._save_notes()
    assert "Koç cevabı" in s.daily_log.get_daily_notes("2026-12-05")["general_note"]
    g.close()


def test_gun_degistirirken_kaydet_secimi_de_birlestirir(app, s, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from eklentiler.koc.sayfa import gunluk_yazici
    g = _gunluk(s)
    g.note_fields["learned"].setPlainText("Mol")
    gunluk_yazici(s)("Koç cevabı")
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda self: self.buttons()[0])  # "Kaydet"
    g._shift_day(-1)
    n = s.daily_log.get_daily_notes("2026-12-05")
    assert n["learned"] == "Mol" and "Koç cevabı" in n["general_note"]
    g.close()


# ------------------------------------------------------------------ Molalar: hesaplar (altin degerler)
# Eskiden depo DISINDAKI bir yedek klasorundeki (../otomatik_20261204-174437) eski breaks_page.py yuklenip karsilastirilirdi;
# yalniz gelistiricinin bilgisayarinda kosuyordu. O karsilastirmanin dogruladigi degerler artik sabit (altin) degerler.
@pytest.mark.parametrize("ceza_dk,tahmin", [(5.0, (2.0, 600, 180)), (60.0, (2.0, 7200, 6780))])
def test_molalar_hesaplar_altin_degerler(app, s, ceza_dk, tahmin):
    from ui.pages.breaks_page import BreaksPage
    ders = s.courses.create("Kimya", "#A78BFA")
    r = BreaksRepo(s.db)
    ts = lambda h: SIMDI.replace(hour=h).isoformat()       # noqa: E731
    r.add(0, ts(9), 1500, "work", "1")
    r.add(0, ts(10), -600, "planned_break", None)
    r.add(0, ts(11), 120, "break_refund", None)
    s.breaks.log_need_break(ders["id"], 240, 30)
    s.penalties.apply_unauthorized_break(ders["id"], 300)
    p = BreaksPage(s)
    p.combo.setCurrentIndex(p.combo.findData(ders["id"]))
    p.pen_spin.setValue(ceza_dk)
    p._refresh()
    assert p._balance == 420 and p.card_balance.value_label.text() == "7 dk"
    assert p.card_debt.value_label.text() == "0 dk" and p.card_need.value_label.text() == "1 kez · 4 dk 30 sn"
    assert p._penalty_estimate(ders["id"], int(ceza_dk * 60)) == tahmin
    # Bugun kullanilan havuzdan (yonetici onayli): 10 - 2 = 8 dk
    assert p.card_used.value_label.text() == "8 dk"
    assert len(p._ogeler["ceza"]) == 1 and len(p._ogeler["ihtiyac"]) == 1


def test_molalar_havuz_secili_ders_0_ise_tekrar_yok(app, s):
    from ui.pages.breaks_page import BreaksPage
    r = BreaksRepo(s.db)
    r.add(0, SIMDI.isoformat(), 600, "work", "1")
    p = BreaksPage(s)
    p.combo.clear()
    p.combo.addItem("Genel", 0)
    p._refresh()
    assert len(p._defter_hareketleri(0)) == 1


# ------------------------------------------------------------------ dar pencere
@pytest.mark.parametrize("w", [520, 440])
def test_haftam_dar_pencerede_tasmaz(app, s, w):
    from ui.pages.haftalik_page import HaftalikPage
    p = HaftalikPage(s)
    p.resize(w, 700)
    p.show()
    QApplication.processEvents()
    assert p.minimumSizeHint().width() <= w, p.minimumSizeHint()
    p.close()


@pytest.mark.parametrize("w", [700])  # eski surum 776 px; yeni 632 px (560 sigmaz, spec dar esik vermiyor)
def test_gunluk_dar_pencerede_tasmaz(app, s, w):
    p = _gunluk(s, w)
    assert p.minimumSizeHint().width() <= w, p.minimumSizeHint()
    p._set_mode("month")
    QApplication.processEvents()
    assert p.minimumSizeHint().width() <= w, p.minimumSizeHint()
    p.close()
