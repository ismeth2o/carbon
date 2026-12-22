"""Duz metin kurali, davranis olarak (ui/duz_metin.py): HTML gibi gorunen kullanici metni (ders adi, takvim notu,
planli saat, seri, bildirim, eklenti hatasi) gercek pencerede harfi harfine gorunur, ham istisna metni kullaniciya
gosterilmez. Kuralin statik yarisi tests/test_statik_tarama.py'dedir.

Ayrica takvimin not deposu (database/takvim_deposu.py): her islem baglantisini kapatir, eski dosyayi yukseltir.
"""
import os
import sqlite3
from datetime import date, datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtCore import Qt
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtWidgets import QApplication, QLabel, QListWidget, QWidget

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from database.takvim_deposu import TakvimDeposu
from services.container import ServiceContainer
from ui.dialogs import niyet_dialog, oturum_sonu
from ui.duz_metin import ipucu_metni

TZ = timezone(timedelta(hours=3))
ISARET = "<b>Zz</b>"                     # AutoText bunu kalin "Zz" diye cizer; duz metin harfi harfine gosterir


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _html_yorumlanir(metin, bicim=Qt.AutoText):
    """Qt bu metni (ISARET'i etiket olarak) HTML diye mi cizer: RichText her zaman, AutoText (QLabel ve ipucunun
    varsayilani) Qt.mightBeRichText'e gore."""
    if ISARET not in metin or bicim == Qt.PlainText:
        return False
    return bicim == Qt.RichText or GuiQt.mightBeRichText(metin)


def _ihlaller(kok):
    """ISARET'i HTML olarak yorumlayacak etiketler ve ipuclari."""
    sonuc = []
    for lbl in kok.findChildren(QLabel):
        if _html_yorumlanir(lbl.text(), lbl.textFormat()):
            sonuc.append(f"etiket {lbl.objectName() or type(lbl.parent()).__name__}: {lbl.text()[:60]!r}")
    for w in [kok, *kok.findChildren(QWidget)]:
        if _html_yorumlanir(w.toolTip()):
            sonuc.append(f"ipucu {type(w).__name__}: {w.toolTip()[:60]!r}")
    for liste in kok.findChildren(QListWidget):
        for i in range(liste.count()):
            if _html_yorumlanir(liste.item(i).toolTip()):
                sonuc.append(f"liste ipucu: {liste.item(i).toolTip()[:60]!r}")
    return sonuc


def _gorunen_var(kok):
    return any(ISARET in lbl.text() and lbl.textFormat() == Qt.PlainText for lbl in kok.findChildren(QLabel))


@pytest.fixture
def servisler(tmp_path, monkeypatch):
    monkeypatch.setenv("CARBON_TAKVIM_DB", str(tmp_path / "takvim.db"))
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    yield s
    db.close()


def test_gercek_pencerede_html_gibi_ad_her_sayfada_duz_metin(servisler, app, monkeypatch):
    from services.planli_saat_servisi import PlanliSaatServisi
    from services.seri_servisi import SeriServisi
    from ui.main_window import MainWindow
    s = servisler
    ders = s.courses.create(f"{ISARET} ders", "#38bdf8")
    PlanliSaatServisi.servislerden(s).gunden_itibaren_kaydet(s.clock.now().date(), [(ders["id"], "15:00", "16:00")])
    SeriServisi.servislerden(s).ekle(f"{ISARET} seri", 3, ders_id=ders["id"], birim="video",
                                     videolar=[{"baslik": ISARET}, {"baslik": "b"}, {"baslik": "c"}])
    s.notifications.create("bilgi", "system", f"{ISARET} baslik", f"{ISARET} ileti")
    TakvimDeposu().add_note(date(2026, 12, 1), f"{ISARET} not", f"{ISARET} icerik", "genel", ISARET)

    oy.varsayilan().temizle()
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", lambda *a, **k: None)
    w = MainWindow(s)
    try:
        w.pages["Ana Menü"].timer.stop()
        w.show()
        ihlal, gorulen = [], []
        for ad, sayfa in w.pages.items():
            w.stack.setCurrentWidget(sayfa)
            for fn in ("refresh", "yenile", "_refresh"):
                if callable(getattr(sayfa, fn, None)):
                    try:
                        getattr(sayfa, fn)()
                    except TypeError:
                        pass
                    break
            app.processEvents()
            ihlal += [f"{ad}: {x}" for x in _ihlaller(sayfa)]
            if _gorunen_var(sayfa):
                gorulen.append(ad)
        assert not ihlal, ihlal
        # tarama bos gecmesin: isaretli metin gercekten ekranda (duz metin olarak) gorundu
        assert {"Takvim", "Bildirimler"} & set(gorulen), gorulen
    finally:
        w.close()
        oy.varsayilan().temizle()


def test_takvim_notu_duz_metin(servisler, app):
    from ui.pages.calendar_page import CalendarPage
    TakvimDeposu().add_note(date(2026, 12, 1), ISARET, ISARET, "genel", ISARET)
    p = CalendarPage(servisler)
    try:
        p._select_date(date(2026, 12, 1)) if hasattr(p, "_select_date") else None
        app.processEvents()
        assert not _ihlaller(p)
        assert sum(ISARET in l.text() for l in p.findChildren(QLabel)) >= 2      # baslik + icerik (+ ders)
    finally:
        p.close()


def test_planli_saat_hapi_ve_ipucu_duz_metin(servisler, app):
    from services.planli_saat_servisi import PlanliSaatServisi
    from ui.pages.program_saatleri import SaatlerKarti
    s = servisler
    ders = s.courses.create(ISARET, "#38bdf8")
    servis = PlanliSaatServisi.servislerden(s)
    servis.gunden_itibaren_kaydet(s.clock.now().date(), [(ders["id"], "15:00", "16:00")])

    class _Sayfa:
        _hafta = s.clock.now().date()

        @staticmethod
        def _renk(d):
            return d.get("color") or "#888888"

    k = SaatlerKarti(_Sayfa(), servis)
    k.yenile([{"id": ders["id"], "name": ISARET, "color": "#38bdf8"}], s.clock.now().date())
    haplar = [l for l in k.findChildren(QLabel) if l.text().startswith("15:00") and ISARET in l.text()]
    assert haplar and all(l.textFormat() == Qt.PlainText for l in haplar)
    assert all(l.toolTip() and not _html_yorumlanir(l.toolTip()) for l in haplar)   # ipucu duz gorunur
    assert not _ihlaller(k)


def test_seri_ipucu_duz_metin(servisler, app):
    from services.seri_servisi import SeriServisi
    from ui.seri_ayarlari import SeriBolumu
    SeriServisi.servislerden(servisler).ekle("Seri", 3, birim="video",
                                             videolar=[{"baslik": ISARET}, {"baslik": "b"}, {"baslik": "c"}])
    b = SeriBolumu(servisler)
    it = b.liste.item(0)
    assert it.toolTip() and ISARET not in it.toolTip()
    assert GuiQt.mightBeRichText(it.toolTip())                   # kacirilmis HTML: ekranda "<b>Zz</b>" harfi harfine


def test_gunluk_ay_etiket_satiri_ipucu_duz_metin(servisler, app):
    from ui.pages.daily_log_month import MonthOverview
    from ui.pages.gunluk_ortak import PALET
    o = MonthOverview(servisler, PALET)
    try:
        satir = o._tag_row(ISARET, 3, 1.0)
        ad, = [l for l in satir.findChildren(QLabel) if l.objectName() == "moTagName"]
        assert ad.toolTip() == ipucu_metni(f"#{ISARET}") and ISARET not in ad.toolTip()
        assert not _ihlaller(satir)
    finally:
        o.close()


def test_ayarlar_bolumu_kurulamazsa_ham_istisna_gosterilmez(servisler, app, caplog):
    from ui.pages.settings_page import SettingsPage
    sayfa = SettingsPage(servisler)

    class _Bolum:
        anahtar = "deneme_bozuk"
        baslik = "Deneme"

        @staticmethod
        def fabrika(services):
            raise RuntimeError(f"{ISARET} gizli ayrinti")

    try:
        w = sayfa._bolum_kur(_Bolum())
        assert isinstance(w, QLabel) and w.textFormat() == Qt.PlainText
        assert "gizli ayrinti" not in w.text() and "açılamadı" in w.text()
        assert "gizli ayrinti" in sayfa.bolum_hatalari["deneme_bozuk"] and "gizli ayrinti" in caplog.text
    finally:
        sayfa.close()


def test_baslangic_bolumu_kayit_defteri_hatasini_kayda_yazar(servisler, app, caplog):
    from ui.baslangic_ayarlari import BaslangicBolumu

    class _Bozuk:
        def oku(self):
            return None

        def yaz(self, deger):
            raise OSError("<b>izin</b> yok")

        def sil(self):
            raise OSError("<b>izin</b> yok")

    b = BaslangicBolumu(servisler, kayit=_Bozuk())
    b.chk_otomatik.setChecked(True)
    b.kaydet()
    assert "değiştirilemedi" in b.lbl.text() and "izin" not in b.lbl.text()
    assert "izin" in caplog.text


# ============================================================================ takvim deposu (database/)
class _IzliBaglanti:
    acik = 0

    def __init__(self, c):
        self._c = c
        _IzliBaglanti.acik += 1

    def close(self):
        _IzliBaglanti.acik -= 1
        self._c.close()

    def __getattr__(self, ad):
        return getattr(self._c, ad)

    def __setattr__(self, ad, deger):
        if ad == "_c":
            object.__setattr__(self, ad, deger)
        else:
            setattr(self._c, ad, deger)

    def __enter__(self):
        return self._c.__enter__()

    def __exit__(self, *a):
        return self._c.__exit__(*a)


def test_takvim_deposu_her_islemde_baglantiyi_kapatir(tmp_path, monkeypatch):
    from database import takvim_deposu as T
    gercek = sqlite3.connect
    monkeypatch.setattr(T.sqlite3, "connect", lambda *a, **k: _IzliBaglanti(gercek(*a, **k)))
    _IzliBaglanti.acik = 0
    d = T.TakvimDeposu(tmp_path / "k.db")
    g = date(2026, 12, 1)
    nid = d.add_note(g, "b", "i", "genel", None)
    d.update_note(nid, "b2", "i2", "genel", "Ders")
    d.add_todo(g, "gorev")
    tid = d.get_todos(g)[0]["id"]
    d.toggle_todo(tid, True)
    assert d.get_notes(g)[0]["title"] == "b2" and d.get_todos(g)[0]["completed"] == 1
    d.delete_note(nid)
    d.delete_todo(tid)
    assert d.get_notes(g) == [] and d.get_todos(g) == []
    assert _IzliBaglanti.acik == 0                            # hicbir baglanti cop toplayiciya birakilmadi


def test_takvim_deposu_hatali_yazmayi_geri_alir(tmp_path):
    d = TakvimDeposu(tmp_path / "k.db")
    with pytest.raises(sqlite3.IntegrityError):
        d.add_note(date(2026, 12, 1), "b", None, "genel", None)            # content NOT NULL
    assert d.get_notes(date(2026, 12, 1)) == []


def test_takvim_deposu_eski_dosyayi_yukseltir_ve_veriyi_korur(tmp_path):
    yol = tmp_path / "eski.db"
    c = sqlite3.connect(yol)
    c.execute("CREATE TABLE notes(id INTEGER PRIMARY KEY AUTOINCREMENT, note_date TEXT NOT NULL, "
              "content TEXT NOT NULL, updated_at TEXT)")
    c.execute("INSERT INTO notes(note_date, content) VALUES('2026-12-01', 'eski not')")
    c.commit()
    c.close()
    d = TakvimDeposu(yol)
    n, = d.get_notes(date(2026, 12, 1))
    assert n["content"] == "eski not" and n["title"] is None and "course" in n
    TakvimDeposu(yol)                                         # ikinci acilis: sutunlar zaten var, hata yok


def test_takvim_deposu_sema_hatasini_yutmaz(tmp_path, monkeypatch):
    from database import takvim_deposu as T
    yol = tmp_path / "eski.db"
    c = sqlite3.connect(yol)
    c.execute("CREATE TABLE notes(id INTEGER PRIMARY KEY, note_date TEXT NOT NULL, content TEXT NOT NULL)")
    c.execute("INSERT INTO notes(note_date, content) VALUES('2026-12-01', 'x')")
    c.commit()
    c.close()
    monkeypatch.setattr(T, "_EK_SUTUNLAR", (("title", "TEXT NOT NULL"),))  # varsayilansiz NOT NULL eklenemez
    with pytest.raises(sqlite3.OperationalError):
        T.TakvimDeposu(yol)


def test_takvim_deposu_ortam_degiskeni_ve_varsayilan_yol(tmp_path, monkeypatch):
    from database import takvim_deposu as T
    monkeypatch.setenv(T.ORTAM_DEGISKENI, str(tmp_path / "o.db"))
    assert T.TakvimDeposu().db_path == str(tmp_path / "o.db")
    monkeypatch.delenv(T.ORTAM_DEGISKENI)
    assert T.varsayilan_yol() == str(T.VARSAYILAN_YOL) and T.VARSAYILAN_YOL.name == "calendar_data.db"
    assert T.VARSAYILAN_YOL.parent == T.Path(__file__).resolve().parent.parent      # eski konum: proje koku
