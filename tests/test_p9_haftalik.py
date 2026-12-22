"""P9: Haftam servisi (7 mantiksal gun, yoksay haric, hedef onayi) ve sayfa (tmp DB, offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core import olay_yolu as oy
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.haftalik_servis import HaftalikServis
from services.hedef_servisi import HedefServisi

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 1)           # sali; mantiksal hafta: 25 Kas - 1 Ara


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "p9.db"))
    migrate(db)
    s = ServiceContainer(db)
    s.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    s._kimya = s.courses.create("Kimya", "#35C987", work_minutes=20)
    s._mat = s.courses.create("Matematik", "#4DC8C0", work_minutes=60)
    yield s
    db.close()


def _oturum(db, ders, gun, saat, dk, odak=None, yoksay=0):
    b = datetime.fromisoformat(f"{gun.isoformat()}T{saat}")
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders["id"], b.isoformat() + "+03:00", (b + timedelta(minutes=dk)).isoformat() + "+03:00", dk * 60))
        sid = cur.lastrowid
        if odak is not None or yoksay:
            cur.execute("INSERT INTO oturum_meta(session_id, odak_puani, yoksay) VALUES(?,?,?)", (sid, odak, yoksay))
    return sid


def _haftalik(s):
    return HaftalikServis.servislerden(s)


# ----------------------------------------------------------------------------- servis
def test_gunluk_net_yoksay_haric_ve_mantiksal_gun_siniri(ortam):
    s = ortam
    _oturum(s.db, s._kimya, BUGUN, "10:00:00", 30)
    _oturum(s.db, s._kimya, BUGUN, "11:00:00", 20, yoksay=1)                    # yoksay: sayilmaz
    _oturum(s.db, s._mat, date(2026, 11, 30), "03:00:00", 45)                   # 03:00 -> mantiksal 29 Kas
    _oturum(s.db, s._mat, date(2026, 11, 25), "03:00:00", 99)                   # mantiksal 24 Kas: pencere disi
    _oturum(s.db, s._mat, date(2026, 12, 2), "03:30:00", 15)                    # 03:30 -> mantiksal 1 Ara
    g = {x["tarih"]: x["net_dk"] for x in _haftalik(s).gunler(BUGUN)}
    assert list(g)[0] == "2026-11-25" and list(g)[-1] == "2026-12-01" and len(g) == 7
    assert g["2026-12-01"] == 45                                                  # 30 + 15 (yoksay 20 haric)
    assert g["2026-11-29"] == 45 and g["2026-11-30"] == 0
    assert "2026-11-24" not in g
    assert sum(g.values()) == 90


def test_canli_oturum_sayilmaz(ortam):
    s = ortam
    with s.db.cursor() as cur:                                                    # bitmemis oturum: net_seconds NULL
        cur.execute("INSERT INTO work_sessions(course_id, started_at) VALUES(?,?)",
                    (s._kimya["id"], "2026-12-01T11:00:00+03:00"))
    assert sum(x["net_dk"] for x in _haftalik(s).gunler(BUGUN)) == 0


def test_gunluk_hedef_etkin(ortam):
    s = ortam
    h = _haftalik(s)
    gunler = h.gunler(BUGUN)
    assert all(g["hedef_dk"] >= 0 for g in gunler) and len(gunler) == 7


def test_odak_trend_en_verimli_saat_bloklar(ortam):
    s = ortam
    for i, puan in enumerate((2, 2, 4, 5)):
        _oturum(s.db, s._kimya, BUGUN - timedelta(days=3 - i), "15:00:00", 60, odak=puan)
    _oturum(s.db, s._kimya, BUGUN, "16:30:00", 30, odak=5, yoksay=1)             # yoksay: odak ortalamasina girmez
    h = _haftalik(s)
    odak = h.odak(BUGUN)
    assert odak["adet"] == 4 and odak["ortalama"] == 3.2 and odak["trend"] == "yukari"
    saat = h.en_verimli_saat(BUGUN)
    assert saat == {"bas": "15:00", "bit": "17:00", "dk": 240}
    b = h.bloklar(BUGUN)
    assert b == {"adet": 4, "medyan_dk": 60}


def test_basari_cumlesi_ders_farki(ortam):
    s = ortam
    _oturum(s.db, s._kimya, BUGUN - timedelta(days=8), "15:00:00", 10)           # gecen hafta
    _oturum(s.db, s._kimya, BUGUN - timedelta(days=1), "15:00:00", 50)           # bu hafta
    o = _haftalik(s).ozet(BUGUN)
    assert o["basari"] == "Kimya dersine geçen haftadan 40 dk fazla çalıştın."
    assert o["basari"] != o["basari"].upper()                                     # bagiran buyuk harf yok


def test_basari_cumlesi_veri_yok_destekleyici(ortam):
    assert "küçük bir adımla" in _haftalik(ortam).ozet(BUGUN)["basari"]


def test_ders_paylari_ve_seri(ortam):
    s = ortam
    _oturum(s.db, s._mat, BUGUN - timedelta(days=1), "15:00:00", 60)
    o = _haftalik(s).ozet(BUGUN)
    adlar = {p["ad"]: p for p in o["ders_paylari"]}
    assert adlar["Matematik"]["gercek_pay"] == 1.0 and adlar["Kimya"]["gercek_pay"] == 0.0
    assert set(o["seri"]) == {"seri", "dondurma_kullanilan", "dondurma_hakki_var"}
    assert "not" not in o and not any("not" in k for k in o)


def test_hedef_onerisi_ve_onayi(ortam):
    s = ortam
    h = _haftalik(s)
    gunler = [{"tarih": f"2026-11-{25 + i}", "net_dk": 90, "hedef_dk": 100} for i in range(7)]
    oneri, ort = h.oneri_hesapla(gunler)
    assert ort == 100 and oneri == 100                                            # medyan 90 x 1,1 = 99 -> 100; ust sinir ort
    assert h.oneri_hesapla([{"tarih": "x", "net_dk": 0, "hedef_dk": 0}]) == (None, None)
    assert h.gelecek_hafta_baslangici(BUGUN) == date(2026, 12, 7)
    assert h.hedef_onayla(120, BUGUN) == 120
    assert h.onayli_hedef(date(2026, 12, 7)) == 120
    h.hedef_onayla(90, BUGUN)                                                     # ayni hafta: guncellenir, tek satir
    assert s.db.conn.execute("SELECT COUNT(*), MAX(secilen_hedef_dk) FROM hafta_ozeti").fetchone()[:] == (1, 90)
    for gecersiz in (0, 4, 1441, "abc", None):
        with pytest.raises(ValueError):
            h.hedef_onayla(gecersiz, BUGUN)
    assert h.ozet(BUGUN)["gelecek_hafta"]["onayli_dk"] == 90


def test_onayli_hedef_hedef_servisinde_ust_sinir(ortam):
    s = ortam
    s.settings.set("work.daily_goal_minutes", 600)
    s.db.conn.execute("DELETE FROM hedef_gecmisi")                                # kademeli artis referansi olmasin
    s.db.conn.commit()
    hs = HedefServisi(s.db, s.settings, bugun_fonksiyonu=lambda: BUGUN, clock=s.clock)
    pazartesi, sonraki = date(2026, 12, 8), date(2026, 12, 15)
    onceki = hs.hesapla(pazartesi)["etkin_dk"]
    assert onceki == 240 and hs.hafta_siniri(pazartesi) is None                  # kayit yok: eski davranis
    HaftalikServis(s.db, s.settings, s.clock, s.courses, hedef=hs).hedef_onayla(100, BUGUN)
    h = hs.hesapla(pazartesi)
    assert hs.hafta_siniri(pazartesi) == 100 and h["etkin_dk"] == 100 and h["hafta_siniri"] is True
    assert hs.hesapla(sonraki)["etkin_dk"] == 240                                # baska hafta etkilenmez
    assert hs.hesapla(date(2026, 12, 6))["etkin_dk"] == 240                      # onceki hafta etkilenmez
    s.settings.set("hedef.mod", "plan")                                           # plan modunda sinir uygulanmaz
    assert hs.hafta_siniri(pazartesi) is None
    s.settings.set("hedef.mod", "uyarlanir")
    s.settings.set("hedef.cekirdek_dk", 120)                                      # sinir cekirdegin altina inmez
    assert hs.hesapla(pazartesi)["etkin_dk"] == 120


def test_hafta_ozeti_tablosu_sema(ortam):
    kol = {r[1] for r in ortam.db.conn.execute("PRAGMA table_info(hafta_ozeti)")}
    assert kol == {"hafta_baslangic", "secilen_hedef_dk", "not", "ts"}


# ----------------------------------------------------------------------------- sayfa
def _etiketler(w):
    return " | ".join(l.text() for l in w.findChildren(QLabel))


def test_sayfa_olusur_ve_onaylar(ortam, app):
    from ui.pages.haftalik_page import HaftalikPage
    s = ortam
    _oturum(s.db, s._kimya, BUGUN - timedelta(days=1), "15:00:00", 50, odak=4)
    with s.db.cursor() as cur:                                                    # kisisel not: sayfada GORUNMEZ
        cur.execute('INSERT INTO hafta_ozeti(hafta_baslangic, secilen_hedef_dk, "not", ts) VALUES(?,?,?,?)',
                    ("2026-11-30", 90, "cok-gizli-kisisel-not", "x"))
    p = HaftalikPage(s)
    metin = _etiketler(p)
    assert "Haftam" in metin and "Bu haftanın başarısı" in metin and "Gelecek hafta hedefi" in metin
    assert "cok-gizli-kisisel-not" not in metin
    assert p.cubuklar.gunler and len(p.cubuklar.gunler) == 7
    assert p.lbl_basari.text() and p.lbl_basari.text() == p.lbl_basari.text().strip()
    assert "Ders payları" in metin and "Odak puanı" in metin and "En verimli saatler" in metin
    assert p.btn_onayla.text() == "Onayla" and p.btn_degistir.text() == "Değiştir"
    p.grab()                                                                      # paintEvent calisir
    # Onayla: onerilen deger kaydedilir (oneri yoksa dugme pasif)
    p.onerilen_dk = 120
    p.btn_onayla.setEnabled(True)
    assert p.hedef_onayla() == 120
    assert p.servis.onayli_hedef(p.servis.gelecek_hafta_baslangici()) == 120
    assert "120" in p.lbl_onay.text()
    assert p.hedef_kaydet(2) is None and p.servis.onayli_hedef(p.servis.gelecek_hafta_baslangici()) == 120
    assert p.hedef_kaydet(75) == 75                                               # Degistir yolu


def test_kenar_cubugunda_istatistiklerden_sonra(ortam, app):
    from ui.main_window import MainWindow
    w = MainWindow(ortam)
    w.pages["Ana Menü"].timer.stop()
    adlar = list(w.pages)
    assert adlar[adlar.index("İstatistikler") + 1] == "Haftam"
    assert [w.sidebar.item(i).text() for i in range(w.sidebar.count())] == adlar
    w.close()
