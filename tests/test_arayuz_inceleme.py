"""Bagimsiz arayuz incelemesinin bulgulari: bayat ayar formu, kapanista not, kilitli takvim, HTML ders adi, donma."""
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QLabel, QMessageBox

from core import ayar_gevsetme as ag
from core import olay_yolu as oy
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def servis(app, tmp_path):
    oy.varsayilan().temizle()
    db = Database(str(tmp_path / "ai.db"))
    migrate(db)
    s = ServiceContainer(db)
    s.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    s.courses.create("Kimya", "#35C987", work_minutes=20)
    yield s
    db.close()
    oy.varsayilan().temizle()


# ---- ayarlar
def test_ayarlar_dokunulmamis_alani_yazmaz_ve_gosterilince_tazelenir(servis):
    from ui.pages.settings_page import SettingsPage
    st = servis.settings
    st.set("hedef.mod", "uyarlanir")
    p = SettingsPage(servis)
    hedef, oturum = p.bolumler["hedef"], p.bolumler["yatis"]
    st.set("hedef.mod", "elle")                           # form kurulduktan sonra ana sayfa seridinden degisti
    st.set("hedef.elle_dk", 300)
    st.set("work.daily_goal_minutes", 300)
    w = next(k for k, a in oturum.tanimlar.items() if a.tur == "bool")
    oturum.alanlar[w].setChecked(not oturum.alanlar[w].isChecked())
    assert p._save()
    assert st.get("hedef.mod") == "elle" and int(st.get("hedef.elle_dk")) == 300
    assert int(st.get("work.daily_goal_minutes")) == 300
    bekleyen = ag.depo(st).bekleyenler()
    assert not {"hedef.mod", "hedef.elle_dk", "work.daily_goal_minutes"} & set(bekleyen)
    assert hedef.alanlar["hedef.mod"].currentData() == "elle" and p.goal_spin.value() == 300
    st.set("hedef.elle_dk", 330)
    p.show()                                              # yeniden acilinca guncel deger, "kaydedilmedi" uyarisi yok
    assert hedef.alanlar["hedef.elle_dk"].value() == 330 and p.degisiklik_sayisi() == 0
    p.hide()
    hedef.alanlar["hedef.elle_dk"].setValue(345)          # kaydedilmemis duzenleme gosterimde ezilmez
    p.show()
    assert hedef.alanlar["hedef.elle_dk"].value() == 345
    p.close()


def test_ayarlarda_eski_degere_donmek_bekleyen_gevsetmeyi_iptal_eder(servis):
    from ui.pages.settings_page import SettingsPage
    st = servis.settings
    st.set("work.daily_goal_minutes", 240)
    st.set("hedef.cekirdek_dk", 60)
    p = SettingsPage(servis)
    cekirdek = p.bolumler["hedef"].alanlar["hedef.cekirdek_dk"]
    p.goal_spin.setValue(120)
    cekirdek.setValue(30)
    assert p._save()
    assert {"work.daily_goal_minutes", "hedef.cekirdek_dk"} <= set(ag.depo(st).bekleyenler())
    p.goal_spin.setValue(240)                             # vazgecti
    cekirdek.setValue(60)
    assert p._save()
    assert not {"work.daily_goal_minutes", "hedef.cekirdek_dk"} & set(ag.depo(st).bekleyenler())
    assert p.goal_spin.value() == 240 and cekirdek.value() == 60
    p.close()


# ---- gunluk notu
def test_kapanista_kaydedilmemis_not_sessizce_yazilir(servis, monkeypatch):
    from ui.main_window import MainWindow
    from ui.pages.daily_log_page import DailyLogPage
    kutular = []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: kutular.append(a)))
    p = DailyLogPage(servis)
    alan, te = next(iter(p.note_fields.items()))
    te.setPlainText("yarın integral tekrar")
    assert p._dirty

    class _Pencere:
        pages = {"Günlük Kayıt Defteri": p, "Baska": object()}
        _kapandi = True
        _bekleyen_notlari_kaydet = MainWindow._bekleyen_notlari_kaydet
    MainWindow.oturum_kapanisi_hazirla(_Pencere())
    assert servis.daily_log.get_daily_notes(p.current_date.isoformat())[alan] == "yarın integral tekrar"
    assert not p._dirty

    te.setPlainText("ikinci")
    monkeypatch.setattr(servis.daily_log, "save_daily_notes", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    assert p.kapanista_kaydet() is False and kutular == []          # kutu kapanisi bekletmez
    p.close()


def test_gunluk_rapor_hatasinda_ham_istisna_gorunmez(servis, monkeypatch):
    from ui.pages.daily_log_page import DailyLogPage
    monkeypatch.setattr(servis.daily_log, "get_daily_report",
                        lambda *a: (_ for _ in ()).throw(sqlite3.OperationalError("no such table: x")))
    p = DailyLogPage(servis)
    assert not any("no such table" in l.text() for l in p.findChildren(QLabel))
    p.close()


# ---- takvim
class _Kaynak:
    def __init__(self, gunler): self.gunler = gunler
    def get_sessions_for_date(self, d): return self.gunler.get(d, [])


@pytest.fixture
def takvim(app, tmp_path, monkeypatch):
    from database.takvim_deposu import TakvimDeposu
    from ui.pages import calendar_page as cp
    monkeypatch.setattr(cp, "TakvimDeposu", lambda: TakvimDeposu(str(tmp_path / "takvim.db")))
    p = cp.CalendarPage(None)
    yield cp, p
    p.close()


def test_takvim_notu_yazilamazsa_pencere_ayni_metinle_yeniden_acilir(takvim, monkeypatch):
    cp, p = takvim
    mesajlar, acilis = [], []
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: mesajlar.append(a[2])))

    def _exec(dlg):
        acilis.append(dlg.content_edit.toPlainText())
        dlg.content_edit.setPlainText("uzun not")
        dlg._accept()
        return QDialog.Accepted
    monkeypatch.setattr(cp.NoteDialog, "exec", _exec)
    gercek, n = p.store.add_note, []

    def _bir_kez_kilitli(*a):
        n.append(1)
        if len(n) == 1:
            raise sqlite3.OperationalError("database is locked")
        return gercek(*a)
    monkeypatch.setattr(p.store, "add_note", _bir_kez_kilitli)
    p._add_note()
    assert acilis == ["", "uzun not"] and len(mesajlar) == 1 and "locked" not in mesajlar[0]
    assert [x["content"] for x in p.store.get_notes(p._selected_date)] == ["uzun not"]


def test_takvim_gorev_yazilamazsa_isaret_ve_metin_gercegi_gosterir(takvim, monkeypatch):
    _cp, p = takvim
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *a, **k: None))
    p._todo_input.setText("Ar&Ge")
    p._add_todo()
    kutu = p._todo_container.itemAt(0).widget().findChild(QCheckBox)
    assert kutu.text() == "Ar&&Ge" and kutu.shortcut().isEmpty()

    def _kilitli(*a):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(p.store, "toggle_todo", _kilitli)
    monkeypatch.setattr(p.store, "add_todo", _kilitli)
    kutu.setChecked(True)
    assert not p._todo_container.itemAt(p._todo_container.count() - 1).widget().findChild(QCheckBox).isChecked()
    p._todo_input.setText("kaybolmasın")
    p._add_todo()
    assert p._todo_input.text() == "kaybolmasın"


def test_takvim_aylik_ozet_gercek_toplami_gosterir(takvim):
    _cp, p = takvim
    def ozet():
        return p._summary_container.itemAt(p._summary_container.count() - 1).widget().text()
    p.work_source = _Kaynak({})
    p._render_calendar()
    assert "bulunmuyor" in ozet()
    p.work_source = _Kaynak({p._selected_date: [{"duration_minutes": 60}, {"duration_minutes": 35}]})
    p._render_calendar()
    assert "1 sa 35 dk" in ozet()


# ---- duz metin, oneri, donma
def test_program_penceresi_ders_adini_duz_metin_gosterir(app):
    from PySide6.QtCore import Qt
    from ui.pages.program_dialoglari import PlanDuzenleDialog
    ad = "<b>x</b><img src='file:///yok'>"
    d = PlanDuzenleDialog(None, [{"id": 1, "name": ad}], lambda _d: "#111111", {}, "Programı düzenle")
    etiket = next(l for l in d.findChildren(QLabel) if l.text() == ad)
    assert etiket.textFormat() == Qt.PlainText
    d.close()


def test_dusuk_oneri_yarini_soyler():
    from ui.pages.ana.hedef_seridi import HedefSeridi
    o = {"gerekce": "g.", "onerilen_dk": 150}
    assert "Yarından itibaren 150" in HedefSeridi._oneri_metni({**o, "mevcut_dk": 300})
    assert "Bugün için 150" in HedefSeridi._oneri_metni({**o, "mevcut_dk": 90})


def test_listeden_doldur_arayuzu_dondurmaz(app):
    from ui.seri_ayarlari import SeriDialog
    birak = threading.Event()

    def _yavas(_url):
        birak.wait(10)
        raise OSError("ag")
    d = SeriDialog(None, [], getir=_yavas)
    d.link.setText("https://www.youtube.com/playlist?list=PL0123456789abcdef")
    bas = time.monotonic()
    d.btn_cek.click()
    assert time.monotonic() - bas < 2 and not d.btn_cek.isEnabled()
    birak.set()
    dongu = QEventLoop()
    t = QTimer()
    t.timeout.connect(lambda: d.btn_cek.isEnabled() and dongu.quit())
    t.start(20)
    QTimer.singleShot(8000, dongu.quit)
    dongu.exec()
    assert d.btn_cek.isEnabled() and "elle girebilirsin" in d.durum.text()
    d.close()
