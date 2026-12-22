"""Gunluk kayit defteri yenileme: zaman seridi, ozet seridi, kartlar, Ay bakisi. Gecici DB (derslik.db'ye yazmaz)."""
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel

from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from ui.pages import gunluk_ortak as G
from ui.tokens import DURUM_ASIM, DURUM_MOLA, DURUM_ASIM_YAZI, DURUM_MOLA_YAZI, COLORS

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent


class _Saat:
    def __init__(self, dt):
        self.dt = dt

    def now(self):
        return self.dt

    def now_iso(self):
        return self.dt.isoformat()


def doldur(s, gun="2026-12-05"):
    """Ornek gun: 3 oturum (2 ders), mola, ceza, 2 gorev, notlar."""
    c = s.db.conn
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT OR IGNORE INTO courses(id, name, color) VALUES (1, 'Kimya', '#A78BFA')")
    c.execute("INSERT OR IGNORE INTO courses(id, name, color) VALUES (2, 'Matematik', '#FCD34D')")
    for cid, bas, bit in ((1, "09:10", "09:50"), (2, "10:05", "10:55"), (1, "20:15", "20:40")):
        b, e = f"{gun}T{bas}:00+03:00", f"{gun}T{bit}:00+03:00"
        net = int((datetime.fromisoformat(e) - datetime.fromisoformat(b)).total_seconds())
        sid = c.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                        (cid, b, e, net)).lastrowid
        c.execute("INSERT INTO timeline_events(session_id, start_ts, end_ts, event_type, course_id) "
                  "VALUES (?,?,?,'work',?)", (sid, b, e, cid))
    c.execute("INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (1, ?, 900, 'earned')",
              (f"{gun}T10:00:00+03:00",))
    c.execute("INSERT INTO break_movements(course_id, ts, amount_seconds, reason) VALUES (1, ?, -600, 'planned_break')",
              (f"{gun}T11:00:00+03:00",))
    c.execute("INSERT INTO penalties(course_id, ts, penalty_seconds) VALUES (1, ?, 120)", (f"{gun}T12:00:00+03:00",))
    c.commit()
    s.daily_log.add_task(gun, "Kimya 1. ünite özeti", 1)
    tid = s.daily_log.add_task(gun, "20 türev sorusu", 2)
    s.daily_log.toggle_task(tid if isinstance(tid, int) else s.daily_log.get_daily_tasks(gun)[-1]["id"])
    s.daily_log.save_daily_notes(gun, {"learned": "Mol kavramı #mol", "incomplete": "",
                                       "difficulties": "Zincir kuralı #türev", "tomorrow_plan": "",
                                       "general_note": "Akşam bloğu verimliydi."})


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    return ServiceContainer(db, _Saat(datetime(2026, 12, 5, 21, 0, tzinfo=TZ)))


def _sayfa(s, w=1100, h=720):
    from ui.pages.daily_log_page import DailyLogPage
    p = DailyLogPage(s)
    p.resize(w, h)
    p.show()
    QApplication.processEvents()
    return p


# --- zaman seridi (saf) -------------------------------------------------------
def test_zaman_olcegi_varsayilan_06_24():
    bl = G.zaman_bloklari([{"start_time": "09:10", "end_time": "09:50", "course_color": "#111111",
                            "course_name": "Kimya"}], 4)
    assert bl[0][:2] == (550, 590)
    assert G.zaman_olcegi(bl, 4) == (360, 1440)


def test_zaman_olcegi_gece_yarisini_asan_ve_erken_oturum():
    bl = G.zaman_bloklari([{"start_time": "23:30", "end_time": "01:10"},
                           {"start_time": "04:30", "end_time": "05:00"}], 4)
    assert bl[0][:2] == (1410, 1510)          # 01:10 ertesi takvim gunu -> +24 sa
    assert G.zaman_olcegi(bl, 4) == (240, 1560)
    assert G.saat_etiketi(1440) == "24" and G.saat_etiketi(1560) == "02"


def test_zaman_olcegi_gun_disina_cikmaz_ve_bozuk_saat_atlanir():
    bl = G.zaman_bloklari([{"start_time": "x", "end_time": "09:00"}, {"start_time": "03:00", "end_time": "04:00"}], 4)
    assert len(bl) == 1
    alt, ust = G.zaman_olcegi(bl, 4)
    assert alt >= 240 and ust <= 240 + 1440


def test_zaman_seridi_etiketleri_ve_ipucu(app):
    z = G.ZamanSeridi()
    z.resize(400, z.height())
    z.set_data([{"start_time": "09:00", "end_time": "12:00", "course_name": "Kimya", "course_color": "#A78BFA"}], 4)
    assert [G.saat_etiketi(d) for d in z.etiketler()] == ["06", "09", "12", "15", "18", "21", "24"]
    assert z.toolTip() == "06:00 – 24:00"
    x = z._x(600)
    assert z.blok_at(x) == ("Kimya", "09:00 – 12:00")
    assert z.blok_at(z._x(1200)) is None


# --- gun gorunumu --------------------------------------------------------------
def test_dolu_gun_kartlari(app, s):
    doldur(s)
    p = _sayfa(s)
    assert p.current_date == date(2026, 12, 5)
    assert p.lbl_date.text() == "5 Aralık 2026 · Cumartesi"
    assert p.lbl_oturum.text() == "3 oturum"
    assert len(p.zaman.bloklar) == 3
    assert p.zaman.bloklar[1][2].upper() == "#FCD34D"
    assert p.by_course_w.isVisible() and p.by_course_flow.count() == 2
    assert p.lbl_gorev.text() == "1 / 2"
    assert p.oz_calisma.deger.text() == "1 sa 55 dk"
    assert DURUM_MOLA_YAZI.lower() in p.oz_kazanilan.deger.styleSheet().lower()   # Kâğıt: durumun yazi tonu
    assert DURUM_ASIM_YAZI.lower() in p.oz_ceza.deger.styleSheet().lower()
    assert "/ 2" in p.oz_gorev.deger.text()
    assert p.note_fields["learned"].toPlainText() == "Mol kavramı #mol"
    assert not p.dirty_dot.isVisible() and not p.btn_today.isEnabled()
    assert p.btn_save.objectName() == "dlPrimary" and p.btn_add.objectName() == "dlGhost"
    assert p.report_body.count() >= 3


def test_bos_gun(app, s):
    p = _sayfa(s)
    p._shift_day(-3)
    assert p.zaman.bloklar == [] and p.lbl_oturum.text() == ""
    assert not p.by_course_w.isVisible()
    metinler = [w.text() for w in p.findChildren(QLabel)]
    assert "Bu gün için çalışma kaydı yok." in metinler
    assert "Görev yok. Yukarıdan ekleyebilirsin." in metinler
    assert COLORS["text_muted"].lower() in p.oz_ceza.deger.styleSheet().lower()
    assert p.btn_today.isEnabled()


def test_kaydedilmemis_isaret_ve_kaydet(app, s):
    p = _sayfa(s)
    p.note_fields["tomorrow_plan"].setPlainText("Türev tekrarı")
    assert p.dirty_dot.isVisible() and p.save_state.text() == "Kaydedilmemiş değişiklik"
    assert p._save_notes()
    assert not p.dirty_dot.isVisible() and p.save_state.text() == "Kaydedildi"
    assert s.daily_log.get_daily_notes("2026-12-05")["tomorrow_plan"] == "Türev tekrarı"


def test_koc_gunluge_ekle_normal_not_gibi_duzenlenir(app, s):
    """Koc'un ekledigi metin genel notta gorunur; duzenlenip silinebilir (servis fonksiyonuna dokunulmaz)."""
    assert callable(getattr(s.daily_log, "gunluge_ekle", None))     # yeniden adlandirilirsa test kirilir, atlanmaz
    p = _sayfa(s)
    p.hide()
    s.daily_log.gunluge_ekle("2026-12-05", "Yarın türevle başla.")
    p.show()
    QApplication.processEvents()
    te = p.note_fields["general_note"]
    assert "Yarın türevle başla." in te.toPlainText() and not te.isReadOnly()
    te.setPlainText("")
    assert p._save_notes()
    assert (s.daily_log.get_daily_notes("2026-12-05").get("general_note") or "") == ""


def test_gorev_ekle_ve_isaretle(app, s):
    p = _sayfa(s)
    p.task_input.setText("Paragraf: 15 soru")
    p._add_task()
    assert p.lbl_gorev.text() == "0 / 1"
    tid = s.daily_log.get_daily_tasks("2026-12-05")[0]["id"]
    p._on_task_clicked(tid)
    assert p.lbl_gorev.text() == "1 / 1"


def test_dar_pencerede_ozet_3_arti_2(app, s):
    p = _sayfa(s, 880)
    assert p.ozet._genis is True and p._two_col
    p.resize(700, 720)
    QApplication.processEvents()
    assert p.ozet._genis is False and not p._two_col
    assert p.ozet.grid.getItemPosition(p.ozet.grid.indexOf(p.oz_gorev))[:2] == (1, 1)


def test_ust_satir_ve_ay_modu(app, s):
    doldur(s)
    p = _sayfa(s)
    assert (p.mode_day.text(), p.mode_month.text(), p.btn_today.text()) == ("Gün", "Ay", "Bugün")
    p._set_mode("month")
    QApplication.processEvents()
    m = p.month
    assert p.act_stack.currentWidget() is m.btn_this and m.btn_this.text() == "Bu ay"
    assert m.lbl_title.text() == "Aralık 2026"
    assert m.btn_prev.text() == "" and "Önceki ay" in m.btn_prev.toolTip()
    assert m.grid_cal.secili == date(2026, 12, 5) and 5 in m.grid_cal.dots
    assert m.lbl_count.text() == "1 not · 1 gün"
    m.search.setText("zincir")
    assert len(m._visible) == 1
    assert m.tags_info.toolTip().startswith("Notlarına #türev")
    p._nav(-1)
    assert m.lbl_title.text() == "Kasım 2026" and m.btn_this.isEnabled()


def test_ekrandaki_renkler_yalniz_tokenlardan_ve_harf_araligi_yok(app, s):
    """Kurulmus Gunluk sayfasinin (gun + ay gorunumu) stil sayfalarindaki her renk tema tokenidir; harf araligi
    degistirilmis yazi yok."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QWidget
    from stil_yardimci import agac_renkleri, token_renkleri
    p = _sayfa(s)
    try:
        renkler = agac_renkleri(p)
        p._nav(-1)                                         # ay gorunumu de kurulsun
        renkler |= agac_renkleri(p)
        assert renkler and renkler <= token_renkleri(), renkler - token_renkleri()
        for w in [p] + p.findChildren(QWidget):
            f = w.font()
            assert f.letterSpacingType() == QFont.PercentageSpacing and f.letterSpacing() in (0.0, 100.0), w
    finally:
        p.close()


# --- kaydedilmemis duzenleme + Koc eklemesi cakismasi -------------------------------
def test_birlestir_saf():
    from ui.pages.daily_log_page import notlari_birlestir
    yuk = {"general_note": "A", "learned": "x"}
    db = {"general_note": "A\n\n\u2014 Ko\u00e7, 21:00 \u2014\nK", "learned": "x"}
    out, k = notlari_birlestir(yuk, db, {"general_note": "A duzeltildi", "learned": "y"})
    assert k and out["general_note"] == "A duzeltildi\n\n\u2014 Ko\u00e7, 21:00 \u2014\nK" and out["learned"] == "y"
    out, k = notlari_birlestir(yuk, db, {"general_note": "A", "learned": "x"})
    assert k and out["general_note"] == db["general_note"]           # kullanici dokunmadi -> DB hali
    out, k = notlari_birlestir(yuk, yuk, {"general_note": "B", "learned": "x"})
    assert not k and out["general_note"] == "B"                       # cakisma yok -> aynen
    out, k = notlari_birlestir({"general_note": "A"}, {"general_note": "Z"}, {"general_note": "B"})
    assert k and "B" in out["general_note"] and "Z" in out["general_note"]   # hicbiri kaybolmaz


def test_kaydedilmemis_duzenleme_koc_eklemesini_ezmez(app, s):
    assert callable(getattr(s.daily_log, "gunluge_ekle", None))     # yeniden adlandirilirsa test kirilir, atlanmaz
    s.daily_log.save_daily_notes("2026-12-05", {"learned": "", "incomplete": "", "difficulties": "",
                                                "tomorrow_plan": "", "general_note": "Sabah notu."})
    p = _sayfa(s)
    p.note_fields["general_note"].setPlainText("Sabah notu, d\u00fczeltildi.")
    p.note_fields["learned"].setPlainText("Mol")
    assert p._dirty
    assert s.daily_log.gunluge_ekle("2026-12-05", "T\u00fcrev tekrar\u0131 yap.") == "eklendi"
    assert p._save_notes()
    kayit = s.daily_log.get_daily_notes("2026-12-05")
    assert kayit["general_note"].startswith("Sabah notu, d\u00fczeltildi.")
    assert "T\u00fcrev tekrar\u0131 yap." in kayit["general_note"] and kayit["learned"] == "Mol"
    assert p.note_fields["general_note"].toPlainText() == kayit["general_note"]
    assert "korundu" in p.save_state.text() and not p._dirty
    # ikinci kayit: yeni ekleme yok -> duz "Kaydedildi", ikinci kopya olusmaz
    p.note_fields["learned"].setPlainText("Mol kavram\u0131")
    assert p._save_notes() and p.save_state.text() == "Kaydedildi"
    assert s.daily_log.get_daily_notes("2026-12-05")["general_note"].count("T\u00fcrev tekrar\u0131 yap.") == 1


def test_ders_adi_html_kacisli(app, s):
    s.db.conn.execute("INSERT INTO courses(id, name, color) VALUES (7, '<b>X</b>&Y', '#A78BFA')")
    s.db.conn.commit()
    p = _sayfa(s)
    p._render_by_course([{"course_name": "<b>X</b>&Y", "course_color": None, "seconds": 600}])
    metin = p.by_course_host.findChildren(QLabel)[-1].text()
    assert "&lt;b&gt;X&lt;/b&gt;&amp;Y" in metin


def test_koc_eki_korununca_imlec_yerinde(app, s):
    assert callable(getattr(s.daily_log, "gunluge_ekle", None))     # yeniden adlandirilirsa test kirilir, atlanmaz
    p = _sayfa(s)
    te = p.note_fields["general_note"]
    te.setPlainText("Uzun bir sabah notu.")
    imlec = te.textCursor()
    imlec.setPosition(5)
    te.setTextCursor(imlec)
    s.daily_log.gunluge_ekle("2026-12-05", "Ek.")
    assert p._save_notes() and "korundu" in p.save_state.text()
    assert te.textCursor().position() == 5 and "Ek." in te.toPlainText()


def test_guncel_not_okunamazsa_kaydetmez(app, s, monkeypatch):
    p = _sayfa(s)
    p.note_fields["learned"].setPlainText("Yeni")
    kayitlar = []
    monkeypatch.setattr(s.daily_log, "get_daily_notes", lambda ds: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr(s.daily_log, "save_daily_notes", lambda ds, d: kayitlar.append(d))
    assert p._save_notes() is False
    assert kayitlar == [] and p._dirty and p.dirty_dot.isVisible()
    assert p.save_state.text() == "Kaydedilemedi, tekrar dene"
    assert p.note_fields["learned"].toPlainText() == "Yeni"
