"""Program sayfasi (salt-okunur gorunum) testleri - gercek SQLite + ProgramServisi + StatsService ile."""
import os
import re
import sqlite3
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from services.program_servisi import ProgramServisi  # noqa: F401
from services.stats_service import StatsService
from ui.pages.program_page import RENK, ProgramPage, dk_yaz, hafta_etiketi, kalan_yaz, kontrast

app = QApplication.instance() or QApplication([])
app.setStyleSheet("QWidget { background: #2E2E2E; color: #DEDEE0; } QPushButton { background: #434345; }")   # en kotu durum temas\u0131

from tests.ortam_program import (BIY, BUGUN, DERSLER, FIZ, KIM, MAT, MOCKUP_PLAN, TAR, TUR, _Ayar,  # noqa: F401,E402
                                _DB, _Dersler, _Gecici, _ortam, _Saat, _Servisler)


def _sayfa(s, genislik=1280, **kw):
    p = ProgramPage(s, program=s.prg, ayarlar=_Gecici(), **kw)
    p.resize(genislik, 1700)
    p.show()
    app.processEvents()
    app.processEvents()
    return p


def _hucreler(p):
    """Tablo izgarasindan {(satir, sutun): metin}. Kapsayici hucrelerde ic QLabel metinleri '\n' ile birlesir."""
    g, out = p.tablo_izgara, {}
    for i in range(g.count()):
        w = g.itemAt(i).widget()
        if w is None:
            continue
        if isinstance(w, QLabel):
            metin = w.text()
        else:
            metin = "\n".join(l.text() for l in w.findChildren(QLabel) if l.text())
            if not metin:
                continue
        r, c, _, _ = g.getItemPosition(i)
        out[(r, c)] = metin
    return out


def _tum_metinler(w):
    return [l.text() for l in w.findChildren(QLabel)]


@pytest.fixture
def mockup():
    s = _ortam(plan=MOCKUP_PLAN, calisma=[(KIM, BUGUN.isoformat(), 2400)])
    return s, _sayfa(s)


# ----------------------------------------------------------------------------- yardimci fonksiyonlar
def test_dk_ve_kalan_yaz():
    assert [dk_yaz(x) for x in (0, 45, 60, 150, 1230)] == ["\u2014", "45 dk", "1 sa", "2 sa 30 dk", "20 sa 30 dk"]
    assert kalan_yaz(13800) == "3 sa 50 dk" and kalan_yaz(59) == "1 dk" and kalan_yaz(0) == "\u2014"


def test_hafta_etiketi():
    assert hafta_etiketi(date(2026, 11, 9)) == "9 \u2013 15 Kas\u0131m"
    assert hafta_etiketi(date(2026, 11, 30)) == "30 Kas \u2013 6 Ara"


# ----------------------------------------------------------------------------- gorunum: mockup ile ayni sayilar
def test_baslik_ve_hafta(mockup):
    s, p = mockup
    assert p.lbl_hafta.text() == "9 \u2013 15 Kas\u0131m"
    assert p.btn_bu_hafta.isEnabled() is False                       # zaten bu haftadayiz
    assert p.btn_duzenle.text() == "Program\u0131 d\u00fczenle"


def test_tablo_hucreleri_plana_esit(mockup):
    s, p = mockup
    h = _hucreler(p)
    adlar = {r: t for (r, c), t in h.items() if c == 0}
    satir_of = {ad: r for r, ad in adlar.items()}
    for (gun, cid), dk in MOCKUP_PLAN.items():
        ad = DERSLER[cid - 1][0]
        assert h[(satir_of[ad], gun + 1)] == f"{dk} dk", (ad, gun)
    # plansiz hucre: soluk nokta
    assert h[(satir_of["K\u0130MYA"], 2)] == "\u00b7"                          # Sali KIMYA yok
    assert h[(satir_of["Tarih"], 1)] == "\u00b7"


def test_tablo_toplamlari_mockup_ile_ayni(mockup):
    s, p = mockup
    h = _hucreler(p)
    son = max(r for (r, c) in h)
    assert [h[(son, c)] for c in range(1, 8)] == ["4 sa 30 dk", "3 sa 15 dk", "2 sa 45 dk", "3 sa 45 dk", "3 sa 15 dk", "3 sa", "\u2014"]
    assert h[(son, 8)] == "20 sa 30 dk"
    assert "20 sa 30 dk" in p.lbl_haftalik_toplam.text()
    # ders bazli hafta toplami
    r = {t: rr for (rr, c), t in h.items() if c == 0}
    assert h[(r["Matematik"], 8)] == "7 sa 30 dk" and h[(r["K\u0130MYA"], 8)] == "3 sa" and h[(r["T\u00fcrk\u00e7e"], 8)] == "1 sa 45 dk"


def test_ders_sirasi_ders_listesi_sirasi(mockup):
    s, p = mockup
    h = _hucreler(p)
    sirali = [t for (r, c), t in sorted(h.items()) if c == 0 and t in {d[0] for d in DERSLER}]
    assert sirali == [d[0] for d in DERSLER]


def test_bugunun_programi_ve_kilit_mockup_ile_ayni(mockup):
    s, p = mockup
    assert p.lbl_bugun_tarih.text() == "9 Kas\u0131m, Pazartesi"
    assert p.lbl_kalan_buyuk.text() == "3 sa 50 dk" and p.lbl_kalan_alt.text() == "kald\u0131 \u00b7 %15"
    assert p.bugun_cubuk.yuzde() == 15
    t = _tum_metinler(p.bugun_karti)
    assert "40 / 60 dk" in t and "0 / 90 dk" in t and "0 / 45 dk" in t
    assert p.lbl_kilit_baslik.text() == "Mola kilitli"
    assert p.lbl_kilit_metin.text() == "Program bitince a\u00e7\u0131l\u0131r. Kalan 3 sa 50 dk."
    assert p.lbl_seviye.text() == "Orta"
    assert p.durum["kilitli"] is True


def test_bugun_sutunu_vurgulu_yalniz_bu_haftada(mockup):
    s, p = mockup
    assert [f for f in p.tablo_ic.findChildren(type(p.hafta_karti)) if f.objectName() == "pBugunTint"]
    h = _hucreler(p)
    assert any(v.startswith("Bug\u00fcn") for v in h.values())
    p.hafta_kaydir(1)
    assert not [f for f in p.tablo_ic.findChildren(type(p.hafta_karti)) if f.objectName() == "pBugunTint"]
    assert not any(v.startswith("Bug\u00fcn") for v in _hucreler(p).values())


# ----------------------------------------------------------------------------- hafta gezintisi
def test_hafta_gezintisi(mockup):
    s, p = mockup
    p.btn_sonraki.click()
    assert p.lbl_hafta.text() == "16 \u2013 22 Kas\u0131m" and p.btn_bu_hafta.isEnabled()
    h = _hucreler(p)
    assert "20 sa 30 dk" in p.lbl_haftalik_toplam.text()                 # sabit plan: her hafta ayni
    p.btn_onceki.click(); p.btn_onceki.click()
    assert p.lbl_hafta.text() == "2 \u2013 8 Kas\u0131m"
    assert "\u2014" in _hucreler(p).values() and "20 sa 30 dk" not in p.lbl_haftalik_toplam.text()   # sablondan ONCE: plan yok
    p.btn_bu_hafta.click()
    assert p.lbl_hafta.text() == "9 \u2013 15 Kas\u0131m" and p.btn_bu_hafta.isEnabled() is False


def test_ok_tuslari_hafta_degistirir(mockup):
    s, p = mockup
    p.activateWindow()
    app.processEvents()
    p.setFocus(Qt.MouseFocusReason)                 # sayfaya tiklamis gibi
    app.processEvents()
    QTest.keyClick(p, Qt.Key_Right)
    app.processEvents()
    assert p.lbl_hafta.text() == "16 \u2013 22 Kas\u0131m"
    QTest.keyClick(p, Qt.Key_Left)
    app.processEvents()
    assert p.lbl_hafta.text() == "9 \u2013 15 Kas\u0131m"
    p.btn_sonraki.setFocus(Qt.TabFocusReason)       # klavye ile bir dugmedeyken de calisir
    app.processEvents()
    QTest.keyClick(p.btn_sonraki, Qt.Key_Right)
    app.processEvents()
    assert p.lbl_hafta.text() == "16 \u2013 22 Kas\u0131m"


def test_gecmis_hafta_eski_plani_gosterir_ve_duzenlenemez():
    s = _ortam(plan=None)
    s.prg.sablon_kaydet({(0, MAT): 30}, date(2026, 10, 26))             # eski surum
    s.prg.sablon_kaydet({(0, MAT): 90, (1, FIZ): 60}, date(2026, 11, 9))     # bu hafta yeni surum
    p = _sayfa(s)
    p.btn_onceki.click()                                                 # 2 - 8 Kasim: eski surum
    h = _hucreler(p)
    assert "30 dk" in h.values() and "90 dk" not in h.values()
    assert p.btn_duzenle.isEnabled() is False and "Ge\u00e7mi\u015f" in p.btn_duzenle.toolTip()
    p.btn_bu_hafta.click()
    assert p.btn_duzenle.isEnabled() is True and "90 dk" in _hucreler(p).values()
    p.btn_sonraki.click()
    assert p.btn_duzenle.isEnabled() is True                             # gelecek hafta duzenlenebilir


# ----------------------------------------------------------------------------- bugun / kilit durumlari
def test_program_tamamlaninca_mola_acilir():
    s = _ortam(plan={(0, MAT): 30, (0, FIZ): 30}, calisma=[(MAT, BUGUN.isoformat(), 1800), (FIZ, BUGUN.isoformat(), 1800)])
    p = _sayfa(s)
    assert p.lbl_kilit_baslik.text() == "Mola a\u00e7\u0131k" and p.lbl_kilit_metin.text() == "Program tamamland\u0131."
    assert p.lbl_kalan_buyuk.text() == "Tamam" and p.bugun_cubuk.yuzde() == 100
    assert p.durum["kilitli"] is False


def test_iptal_edilen_gun():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    assert p.durum["kilitli"] is True and p.btn_iptal.isEnabled()
    s.prg.gunu_iptal_et(BUGUN, "Hastal\u0131k")
    p.yenile()
    assert p.lbl_kilit_baslik.text() == "Mola a\u00e7\u0131k" and p.lbl_kilit_metin.text() == "Bug\u00fcn iptal edildi."
    assert "Sebep: Hastal\u0131k" in p.lbl_bugun_bos.text() and p.btn_iptal.isEnabled() is False
    assert p.lbl_kalan_buyuk.text() == "\u0130ptal"
    assert any("iptal" in v for v in _hucreler(p).values())              # gun basliginda isaret


def test_plan_yoksa_kilit_yok_ve_bos_durum():
    s = _ortam(plan=None)
    p = _sayfa(s)
    assert p.lbl_kilit_baslik.text() == "Mola a\u00e7\u0131k" and p.lbl_kilit_metin.text() == "Bug\u00fcn i\u00e7in plan yok."
    assert p.lbl_kalan_buyuk.text() == "\u2014" and "Bug\u00fcn i\u00e7in plan yok" in p.lbl_bugun_bos.text()
    assert p.btn_iptal.isEnabled() is False and p.lbl_haftalik_toplam.text().endswith("\u2014</b>") or "\u2014" in p.lbl_haftalik_toplam.text()


def test_gece_yarisi_gecince_bugun_degisir():
    s = _ortam(plan={(0, MAT): 30, (1, MAT): 45}, calisma=[(MAT, BUGUN.isoformat(), 1800)])
    p = _sayfa(s)
    assert p.durum["kilitli"] is False and p.lbl_bugun_tarih.text().startswith("9 Kas\u0131m")
    s.saat.d = BUGUN + timedelta(days=1)                                 # saat gece yarisini gecti
    p.yenile()
    assert p.lbl_bugun_tarih.text().startswith("10 Kas\u0131m") and p.durum["kilitli"] is True
    assert p.lbl_kalan_buyuk.text() == "45 dk"


def test_ihtiyac_molasi_kilitliyken_de_calisir():
    cagrilar = []
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s, ihtiyac_molasi=lambda: cagrilar.append(1))
    assert p.durum["kilitli"] is True and p.btn_ihtiyac.isEnabled()
    QTest.mouseClick(p.btn_ihtiyac, Qt.LeftButton)
    assert cagrilar == [1]
    p2 = _sayfa(s)
    assert p2.btn_ihtiyac.isEnabled() is False                           # baglanmamissa pasif (cokme yok)


# ----------------------------------------------------------------------------- olcek, tasma, erisilebilirlik
def test_cok_ders_asagi_dogru_uzar_ve_kesilmez():
    s = _ortam(ders_sayisi=6, plan=MOCKUP_PLAN)
    for i in range(3):
        s.db.conn.execute("INSERT INTO courses(name, color) VALUES (?,?)", (f"\u00c7ok Uzun Bir Ders Ad\u0131 Numara {i}", "#ABCDEF"))
    s.db.conn.commit()
    plan = dict(MOCKUP_PLAN)
    for cid in (7, 8, 9):
        for g in range(5):
            plan[(g, cid)] = 20
    s.prg.sablon_kaydet(plan, BUGUN)
    p = _sayfa(s)
    p.resize(900, 1700)
    app.processEvents()
    yukseklik9 = p.tablo_ic.height()
    s6 = _ortam(ders_sayisi=6, plan=MOCKUP_PLAN)
    p6 = _sayfa(s6)
    assert yukseklik9 > p6.tablo_ic.height() + 3 * 48                    # 3 ders = en az 3 x 48 px daha uzun
    fm = QFontMetrics(p.font())
    for l in p.tablo_ic.findChildren(QLabel):
        if l.text().startswith("\u00c7ok Uzun"):
            assert l.width() >= fm.horizontalAdvance(l.text()) - 1, "ders adi kesildi"
    assert sum(1 for (r, c), t in _hucreler(p).items() if c == 1 and t.endswith("dk")) >= 5      # Pzt: >= 5 ders


@pytest.mark.parametrize("w", [480, 560, 720, 899, 900, 1100, 1280, 2400])
def test_sayfa_yatay_kaymaz(w):
    s = _ortam(plan=MOCKUP_PLAN, calisma=[(KIM, BUGUN.isoformat(), 2400)])
    p = _sayfa(s, genislik=w)
    assert p.kaydirma.horizontalScrollBar().maximum() == 0


def test_dar_pencerede_tablo_kendi_kutusunda_kayar():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s, genislik=480)
    assert p.tablo_kaydirma.horizontalScrollBar().maximum() > 0
    assert p.tablo_ic.width() >= 760 and p.kaydirma.horizontalScrollBar().maximum() == 0
    p.resize(1400, 1700); app.processEvents()
    assert p.tablo_kaydirma.horizontalScrollBar().maximum() == 0


def test_ders_renkleri_okunur_kayitli_renk_degismez(mockup):
    s, p = mockup
    for d in s.courses.list_active():
        assert kontrast(p._renk(d), RENK["kart"]) >= 4.5, d["name"]
    assert kontrast("#EAB308", RENK["kart"]) < 4.5                       # ham renk acik Kâğıt kartta okunmazdi
    assert s.db.conn.execute("SELECT color FROM courses WHERE name='Fizik'").fetchone()[0] == "#EAB308"
    assert s.db.conn.execute("SELECT color FROM courses WHERE name='K\u0130MYA'").fetchone()[0] == "#1E3A8A"


def test_sayfa_veritabanina_yazmaz(mockup):
    s, p = mockup
    once = [tuple(r) for t in ("program_sablon", "program_istisna", "program_iptal", "work_sessions") for r in s.db.conn.execute(f"SELECT * FROM {t}")]
    for _ in range(3):
        p.yenile(); p.hafta_kaydir(1)
    p.bu_haftaya_don()
    sonra = [tuple(r) for t in ("program_sablon", "program_istisna", "program_iptal", "work_sessions") for r in s.db.conn.execute(f"SELECT * FROM {t}")]
    assert once == sonra


def test_kontroller_klavye_odagi_ve_erisilebilirlik(mockup):
    s, p = mockup
    dugmeler = p.findChildren(QPushButton)
    assert dugmeler and all(b.focusPolicy() == Qt.TabFocus for b in dugmeler)     # focus-visible: yalniz klavye
    assert "20 sa 30 dk" in p.tablo_kaydirma.accessibleDescription()
    assert p.kilit_karti.accessibleName() == "Mola kilidi: kilitli"
    assert p.btn_onceki.toolTip() and p.btn_sonraki.toolTip()


def test_yenileme_zamanlayicisi_yalniz_gorunurken(mockup):
    s, p = mockup
    assert p._zamanlayici.isActive()
    p.hide()
    assert not p._zamanlayici.isActive()


def test_ekranda_12px_alti_yazi_yok(mockup):
    from stil_yardimci import agac_yazi_boyutlari
    _s, p = mockup
    boyutlar = agac_yazi_boyutlari(p)
    assert boyutlar and min(boyutlar) >= 12, sorted(boyutlar)


@pytest.mark.parametrize("w", [480, 720, 1000, 1280])
@pytest.mark.parametrize("ders_sayisi", [6, 9])
def test_tablonun_tum_satirlari_gorunur(w, ders_sayisi):
    """Tablo kutusu icerige uzar: Gunluk toplam dahil HICBIR satir kesilmez (gorunen yukseklik >= icerik)."""
    s = _ortam(ders_sayisi=6, plan=MOCKUP_PLAN)
    for i in range(ders_sayisi - 6):
        s.db.conn.execute("INSERT INTO courses(name, color) VALUES (?,?)", (f"Ders {i}", "#ABCDEF"))
    s.db.conn.commit()
    p = _sayfa(s, genislik=w)
    gorunen = p.tablo_kaydirma.viewport().height()
    assert gorunen >= p.tablo_ic.sizeHint().height() - 1, (gorunen, p.tablo_ic.sizeHint().height())
    # alt toplam satirinin etiketi gercekten gorunur alanin icinde
    son = [l for l in p.tablo_ic.findChildren(QLabel) if l.text() == "G\u00fcnl\u00fck toplam"][0]
    alt = son.mapTo(p.tablo_ic, son.rect().bottomLeft()).y()
    assert alt <= gorunen
