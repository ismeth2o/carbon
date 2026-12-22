"""Kalite turu (Dalga 2): P3 hedef/seri/kilit/borc, P5 oturum sonu/kapanis, P6 oneri/denge, P8 kamera ozeti, P10 eklenti
altyapisi ve uctan uca bir gunluk senaryo.

Gecen testler davranisi belgeler (regresyon korumasi). `xfail(strict=True)` olanlar bulunan hatalardir: duzeltilince
XPASS -> FAIL olur ve isaret kaldirilmalidir.

Uctan uca senaryonun gercek-veri varyanti, derslik.db'nin sqlite backup kopyasini kullanir (yol KALITE2_DB ortam
degiskeni; yoksa test atlanir). Asil derslik.db'ye hicbir sey yazilmaz: kopya tmp_path'e alinir.
"""
import ast
import io
import logging
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core import olay_yolu as oy
from core import eklenti_yukleyici as ey
from core.clock import Clock
from core.durum_api import ANAHTARLAR, DONEM_ANAHTARLARI, DurumAPI, HEDEF_ANAHTARLARI, KILIT_ANAHTARLARI, SERI_ANAHTARLARI
from core.kilit_saglayicilari import KayitTutanSaglayici, KilitKoordinatoru
from database.daily_log_repo import DailyLogRepo
from database.db import Database
from database.migrations import migrate
from services.cekirdek_olaylari import HedefOlaylari
from services.container import ServiceContainer
from services.denge_servisi import DengeServisi
from services.hedef_servisi import HedefServisi, etkin_hedef_hesapla
from services.kapanis_servisi import KapanisServisi, _birlestir
from services.program_servisi import ProgramServisi
from ui.dialogs import kapanis_dialog, niyet_dialog, oturum_sonu
from ui.main_window import MainWindow

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"
GIZLI = "GIZLI-NOT-7391"          # kisisel not yerine kullanilan sahte iz; hicbir yere sizmamali
GIZLI2 = "GIZLI-OTURUM-NOTU-5520"
# Gercek veri kopyasi yalniz KALITE2_DB ile verilir (kisisel klasor yolu depoda tutulmaz); yoksa test atlanir.
GERCEK_KOPYA = Path(os.environ.get("KALITE2_DB") or Path(tempfile.gettempdir()) / "kalite2" / "derslik_kopya.db")


# ----------------------------------------------------------------------------- ortak yardimcilar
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
def kayitlar():
    """Genel kayit listelerini (ayar bolumu, kenar sayfasi, yuva, kisitlama saglayicilari, ek semalar) test sonunda geri koyar."""
    from database import ekler
    from ui import ayar_bolumleri as ab, kenar_sayfalari as ks
    from ui.pages.ana import yuvalar as yv
    from core import kilit_saglayicilari as kl
    liste = [(ab.AYAR_BOLUMLERI, list(ab.AYAR_BOLUMLERI)), (ks.KENAR_SAYFALARI, list(ks.KENAR_SAYFALARI)),
             (yv.UST_YUVA, list(yv.UST_YUVA)), (yv.YAN_YUVA, list(yv.YAN_YUVA)),
             (kl.SAGLAYICILAR, list(kl.SAGLAYICILAR)), (ekler.EK_SEMALAR, list(ekler.EK_SEMALAR))]
    yield
    for hedef, kopya in liste:
        hedef[:] = kopya


def _ilerlet(s, ana, sn, adim=20):
    """Sahte saati adim adim ilerletir (tek buyuk ziplama oturum makinesinde uyku/askiya alma sayilir)."""
    while sn > 0:
        d = min(adim, sn)
        s.clock.advance(d)
        ana._yenile()
        sn -= d


def _db(tmp_path, ad="t.db"):
    db = Database(str(tmp_path / ad))
    migrate(db)
    return db


def _servisler(tmp_path, saat=datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ), plan=True):
    db = _db(tmp_path)
    clock = Clock()
    clock.set_fake(saat)
    s = ServiceContainer(db, clock)
    kim = s.courses.create("Kimya", "#38bdf8")
    mat = s.courses.create("Matematik", "#f59e0b")
    kim = kim["id"] if isinstance(kim, dict) else kim
    mat = mat["id"] if isinstance(mat, dict) else mat
    s._dersler = {"kimya": kim, "mat": mat}
    s.breaks.add_earned(0, 3600, reason="work")
    if plan:
        ProgramServisi.servislerden(s).sablon_kaydet({(g, c): 60 for g in range(7) for c in (kim, mat)}, "2026-10-26")
        # ServiceContainer plan yokken bugunun hedefini/borc baslangicini yazmisti: plana gore yeniden basla
        s.db.conn.execute("DELETE FROM hedef_gecmisi")
        s.db.conn.execute("DELETE FROM debts WHERE reason LIKE 'baslangic:%'")
        s.db.conn.commit()
        s.debts._son_islenen = None
    return s


def _oturum(s, ders_id, bas, sn, yoksay=None):
    bit = bas + timedelta(seconds=sn)
    cur = s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                            (ders_id, bas.isoformat(), bit.isoformat(), sn))
    sid = cur.lastrowid
    if yoksay is not None:
        s.db.conn.execute("INSERT INTO oturum_meta(session_id, yoksay) VALUES (?,?)", (sid, int(yoksay)))
    s.db.conn.commit()
    return sid


def _gecmis(s, gunler=14, dk=60, bitis=date(2026, 11, 30)):
    """bitis dahil geriye dogru `gunler` gun, her gun `dk` dk Kimya calismasi."""
    for i in range(gunler):
        g = bitis - timedelta(days=i)
        _oturum(s, s._dersler["kimya"], datetime(g.year, g.month, g.day, 15, 0, tzinfo=TZ), dk * 60)


def _hedef(s, bugun):
    return HedefServisi(s.db, s.settings, program=ProgramServisi.servislerden(s), bugun_fonksiyonu=lambda: bugun)


# ============================================================================= A) P3 hedef / seri / kilit / borc
def test_medyan_kenar_durumlari():
    # aktif gun (>= 5 dk) 4 tane: yeterli veri yok -> plan x 0.4 (420 -> 168 -> 170)
    r = etkin_hedef_hesapla([100, 100, 100, 100, 4.9, 0], 420)
    assert (r["yeterli_veri"], r["aktif_gun"], r["etkin_dk"]) == (False, 4, 170)
    # tam 5 aktif gun: medyan x 1.1 (80 x 1.1 = 88 -> 90)
    r = etkin_hedef_hesapla([60, 70, 80, 90, 100, 0, 0, 0], 500)
    assert (r["yeterli_veri"], r["medyan_dk"], r["etkin_dk"]) == (True, 80, 90)
    # cift sayida aktif gun: ortadaki ikisinin ortalamasi (110 x 1.1 = 121 -> 120)
    assert etkin_hedef_hesapla([60, 80, 100, 120, 140, 160], 500)["etkin_dk"] == 120
    # 0'lar medyana girmez: bos gunler hedefi cokertmez
    assert etkin_hedef_hesapla([100] * 6 + [0] * 8, 500)["etkin_dk"] == 110
    # cekirdek alt sinir, plan ust sinir
    assert etkin_hedef_hesapla([10] * 6, 500)["etkin_dk"] == 30
    assert etkin_hedef_hesapla([300] * 6, 200)["etkin_dk"] == 200
    # plan 0 (plansiz gun + genel hedef 0): hedef 0, cokmez
    assert etkin_hedef_hesapla([100] * 6, 0)["etkin_dk"] == 0
    # veri hic yok
    assert etkin_hedef_hesapla([], 420)["etkin_dk"] == 170


def test_kademeli_artis_yalniz_yukari_sinirlar():
    assert etkin_hedef_hesapla([300] * 6, 600, onceki_dk=100)["etkin_dk"] == 110      # +%10 tavan
    # dusus yumusatilir (PM karari): gunde en fazla %15 -> 300 x 0.85 = 255; eski beklenti 55 idi (dusus serbestti)
    assert etkin_hedef_hesapla([50] * 6, 600, onceki_dk=300)["etkin_dk"] == 255
    r = etkin_hedef_hesapla([300] * 6, 600, onceki_dk=100)
    assert r["kademeli_sinir"] is True


def test_kademeli_artis_tavani_5_dk_katlari():
    # onceki 190 -> tavan 209: docstring 'hedefler 5 dk'ya yuvarlanir (190 dk gibi okunur sayilar)' diyor
    assert etkin_hedef_hesapla([300] * 6, 600, onceki_dk=190)["etkin_dk"] % 5 == 0


def test_hedef_gecmisi_idempotent_ve_gun_degisimi(tmp_path):
    s = _servisler(tmp_path)
    _gecmis(s, gunler=14, dk=60)
    bugun = [date(2026, 12, 1)]
    h = HedefServisi(s.db, s.settings, program=ProgramServisi.servislerden(s), bugun_fonksiyonu=lambda: bugun[0])
    ilk = h.etkin_hedef()
    # gun icinde veri degisse bile hedef ziplamaz; ikinci/ucuncu okuma tek satir
    _oturum(s, s._dersler["kimya"], datetime(2026, 11, 30, 20, 0, tzinfo=TZ), 6 * 3600)
    assert h.etkin_hedef() == ilk and h.etkin_hedef() == ilk
    n = lambda: s.db.conn.execute("SELECT COUNT(*) FROM hedef_gecmisi").fetchone()[0]
    assert n() == 1
    # uygulama acikken gun degisti: yeni satir, dunku degismedi
    bugun[0] = date(2026, 12, 2)
    yeni = h.etkin_hedef()
    assert n() == 2
    assert s.db.conn.execute("SELECT etkin_dk FROM hedef_gecmisi WHERE tarih='2026-12-01'").fetchone()[0] == ilk
    assert yeni >= 30
    # geriye donuk yazma yok: ozelligin ilk gunu oncesi icin satir olusmaz
    h.etkin_hedef(date(2026, 11, 20))
    assert n() == 2


def test_seri_haftalik_dondurma_ve_iso_hafta_siniri(tmp_path):
    s = _servisler(tmp_path, plan=False)
    k = s._dersler["kimya"]

    def tuttu(*gunler):
        for g in gunler:
            _oturum(s, k, datetime.fromisoformat(f"{g}T15:00:00+03:00"), 31 * 60)
    # S1: Per-Cum-Cmt tuttu, Pazar (11-29, ISO hafta 48) bos -> dondurma; Pzt-Sal tuttu -> seri kopmaz (5 gun)
    tuttu("2026-11-26", "2026-11-27", "2026-11-28", "2026-11-30", "2026-12-01")
    h = _hedef(s, date(2026, 12, 2))
    o = h.seri_ozeti(date(2026, 12, 2))
    assert o["seri"] == 5 and o["dondurma_kullanildi"] and o["dondurma_tarihi"] == "2026-11-29"
    # Pazar dondurma hakki W48'i yedi; Pzt basi yeni ISO haftasinda hak yeniden dogar
    assert h.seri_ozeti(date(2026, 12, 2))["dondurma_hakki_var"] is True
    # S2: ayni ISO haftada ikinci bos gun seriyi sifirlar
    s2 = _servisler(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, plan=False)
    k2 = s2._dersler["kimya"]
    for g in ("2026-11-30", "2026-12-02"):                      # Pzt tuttu, Sal bos(dondurma), Car tuttu, Per bos -> sifir
        _oturum(s2, k2, datetime.fromisoformat(f"{g}T15:00:00+03:00"), 31 * 60)
    o2 = _hedef(s2, date(2026, 12, 4)).seri_ozeti(date(2026, 12, 4))
    assert o2["seri"] == 0 and o2["dondurma_kullanildi"] is False
    # ust uste iki bos gun (hafta degisse bile) seriyi sifirlar: Cmt tuttu, Paz bos, Pzt bos -> 0
    s3 = _servisler(tmp_path / "y" if (tmp_path / "y").mkdir() is None else tmp_path, plan=False)
    _oturum(s3, s3._dersler["kimya"], datetime(2026, 11, 28, 15, 0, tzinfo=TZ), 31 * 60)
    assert _hedef(s3, date(2026, 12, 2)).seri_ozeti(date(2026, 12, 2))["seri"] == 0


def test_bugun_henuz_tutmadiysa_seri_bozulmaz(tmp_path):
    s = _servisler(tmp_path, plan=False)
    for g in ("2026-11-29", "2026-11-30", "2026-12-01"):
        _oturum(s, s._dersler["kimya"], datetime.fromisoformat(f"{g}T15:00:00+03:00"), 40 * 60)
    h = _hedef(s, date(2026, 12, 2))
    assert h.seri_ozeti()["seri"] == 3 and h.seri_ozeti()["bugun_tuttu"] is False
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 2, 12, 0, tzinfo=TZ), 35 * 60)
    assert h.seri_ozeti()["seri"] == 4 and h.seri_ozeti()["bugun_tuttu"] is True


def test_yoksay_oturumlar_hedef_seri_kilit_borc_ve_donemde_sayilmaz(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    k, m = s._dersler["kimya"], s._dersler["mat"]
    _gecmis(s, 14, 60)
    # dun: yalniz yoksay=1 isaretli 45 dk -> sayilmamali; bugun: 10 dk gercek + 31 dk yoksay
    _oturum(s, k, datetime(2026, 12, 1, 18, 0, tzinfo=TZ), 45 * 60, yoksay=1)
    _oturum(s, k, datetime(2026, 12, 2, 9, 0, tzinfo=TZ), 10 * 60)
    _oturum(s, m, datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 31 * 60, yoksay=1)
    prg = ProgramServisi.servislerden(s)
    h = prg.hedef
    assert h.yapilan_dk(date(2026, 12, 2)) == 10 and h.yapilan_dk(date(2026, 12, 1)) == 14 * 0 + 0
    assert h.cekirdek_tuttu(date(2026, 12, 2)) is False
    ozet = h.hedef_ozeti(date(2026, 12, 2))
    assert ozet["yapilan_dk"] == 10 and ozet["cekirdek_tuttu"] is False
    assert ozet["seri"] == 14 and ozet["dondurma_tarihi"] == "2026-12-01"   # dun yalniz yoksay = bos gun: dondurma harcandi
    ilr = prg.ilerleme(date(2026, 12, 2))
    assert ilr["sayilan_sn"] == 600 and ilr["kalan_sn"] == ilr["hedef_sn"] - 600
    api = DurumAPI(s)
    assert api.donem(7)["gunler"][-1]["dk"] == 10
    assert KapanisServisi.servislerden(s).bloklar(date(2026, 12, 2))[0]["net_sn"] == 600
    assert len(KapanisServisi.servislerden(s).bloklar(date(2026, 12, 2))) == 1


def test_orta_toplam_bazli_kilit_yuksek_ders_bazli(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    k, m = s._dersler["kimya"], s._dersler["mat"]
    prg = ProgramServisi.servislerden(s)
    hedef = prg.hedef.etkin_hedef(date(2026, 12, 2))          # az veri: plan 120 x 0.4 = 48 -> 50
    assert hedef == 50
    _oturum(s, k, datetime(2026, 12, 2, 9, 0, tzinfo=TZ), 50 * 60)       # tek derste 50 dk, digerinde 0
    orta = prg.kilit_ozeti(date(2026, 12, 2), seviye="orta")
    siki = prg.kilit_ozeti(date(2026, 12, 2), seviye="siki")
    assert orta["kilitli"] is False and orta["tamam"] is True            # toplam yetti
    assert siki["kilitli"] is True and siki["kalan_sn"] == int(25 * 60 * 1.2)   # Mat 25 dk x 1.2 = 30 dk eksik; Kimya fazlasi sayilmaz


def test_borc_toplam_bazli_yazilir_dersler_arasi_dagitilir_ve_cift_sayim_yok(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    k = s._dersler["kimya"]
    _gecmis(s, 14, 60)
    prg = ProgramServisi.servislerden(s)
    s.debts.baglan(prg)
    prg.hedef.etkin_hedef()                                   # ozelligin baslangici = 12-01
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (NULL,0,'baslangic:2026-12-01','x')")
    s.db.conn.commit()
    s.clock.set_fake(datetime(2026, 12, 3, 12, 0, tzinfo=TZ))
    hedef1 = prg.hedef.etkin_hedef(date(2026, 12, 1))
    _oturum(s, k, datetime(2026, 12, 1, 10, 0, tzinfo=TZ), 20 * 60)       # 20 dk yapildi; hedef1 dk
    eksik_beklenen = min(hedef1 * 60 - 20 * 60, 3600)
    borc = s.debts.carry_over(date(2026, 12, 1))
    assert abs(sum(borc.values()) - eksik_beklenen) <= len(borc) + 1       # toplam bazli (tek toplam, ders payina boluk)
    assert set(borc) == {s._dersler["kimya"], s._dersler["mat"]}          # plan payi: iki derse de
    satir = s.db.conn.execute("SELECT COUNT(*) FROM debts WHERE reason='deficit:2026-12-01'").fetchone()[0]
    assert s.debts.carry_over(date(2026, 12, 1)) is not None             # ikinci cagri: idempotent
    assert s.db.conn.execute("SELECT COUNT(*) FROM debts WHERE reason='deficit:2026-12-01'").fetchone()[0] == satir
    # ertesi gun: hedef = etkin + borc (bir kez); borcu kapatinca yeni borc yok
    ilr = prg.ilerleme(date(2026, 12, 2))
    assert ilr["borc_sn"] == sum(borc.values())
    assert ilr["hedef_sn"] == prg.hedef.etkin_hedef(date(2026, 12, 2)) * 60 + sum(borc.values())


def test_borc_tavani_uygulanir(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    prg = ProgramServisi.servislerden(s)
    s.debts.baglan(prg)
    s.settings.set("work.debt_max_minutes", 10)
    prg.hedef.etkin_hedef()
    s.db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (NULL,0,'baslangic:2026-12-01','x')")
    s.db.conn.commit()
    s.clock.set_fake(datetime(2026, 12, 3, 12, 0, tzinfo=TZ))
    borc = s.debts.carry_over(date(2026, 12, 1))                          # hic calisilmadi: eksik = hedef (>10 dk)
    assert sum(borc.values()) <= 600


# ============================================================================= B) P5 oturum sonu / kapanis
def test_kapanis_general_note_ve_mevcut_satirlar_korunur(tmp_path):
    s = _servisler(tmp_path)
    repo = DailyLogRepo(s.db)
    repo.upsert_notes("2026-12-01", {"general_note": GIZLI, "learned": "eski satır"})
    KapanisServisi.servislerden(s).kapanis_kaydet("2026-12-01", bitti=["Kimya · mol"], ruh_hali=3)
    n = repo.get_notes("2026-12-01")
    assert n["general_note"] == GIZLI and n["learned"].split("\n") == ["eski satır", "Kimya · mol"]
    # iki kez kaydetmek satiri cogaltmaz
    KapanisServisi.servislerden(s).kapanis_kaydet("2026-12-01", bitti=["Kimya · mol"], ruh_hali=4)
    assert repo.get_notes("2026-12-01")["learned"].count("Kimya · mol") == 1


def test_kapanis_mevcut_notun_bos_satirlarina_dokunmaz():
    assert _birlestir("birinci paragraf\n\nikinci paragraf", ["yeni"]).startswith("birinci paragraf\n\nikinci paragraf")


def test_yoksay_sonradan_baska_alan_yazilinca_geri_alinmaz(tmp_path):
    s = _servisler(tmp_path)
    sid = _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 9, 0, tzinfo=TZ), 30)
    s.oturum_meta.oturum_sonu_kaydet(sid, yoksay=True)
    s.oturum_meta.oturum_sonu_kaydet(sid, odak_puani=4, sonuc="bitti")
    assert s.oturum_meta.get(sid)["yoksay"] == 1


def test_kisa_oturum_siniri_60_sn(tmp_path, app, monkeypatch):
    s = _servisler(tmp_path)
    acilan = []
    monkeypatch.setattr(oturum_sonu.YanlislikDialog, "exec", lambda self: acilan.append("yanlis") or 0)
    monkeypatch.setattr(oturum_sonu.OturumSonuDialog, "exec", lambda self: acilan.append("sonu") or 0)
    sid = _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 9, 0, tzinfo=TZ), 59)
    oturum_sonu.oturum_sonu_al(None, {"id": sid, "ders_adi": "Kimya", "net_sn": 59}, s.oturum_meta, s.settings)
    assert acilan == ["yanlis", "sonu"]
    acilan.clear()
    oturum_sonu.oturum_sonu_al(None, {"id": sid, "ders_adi": "Kimya", "net_sn": 60}, s.oturum_meta, s.settings)
    assert acilan == ["sonu"]
    assert oturum_sonu.oturum_sonu_al(None, {"id": None, "net_sn": 5}, s.oturum_meta, s.settings) is None


def test_hatirlatma_mantiksal_gun_ve_gunde_bir_kez(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 0, 30, tzinfo=TZ))
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 1800)
    kap = KapanisServisi.servislerden(s)
    simdi = datetime(2026, 12, 2, 0, 30, tzinfo=TZ)
    assert kap.bugun() == date(2026, 12, 1)                                 # 00:30 -> mantiksal gun hala dun
    assert kap.hatirlatma_zamani_mi(simdi) is True
    assert kap.hatirlatma_zamani_mi(datetime(2026, 12, 1, 23, 29, tzinfo=TZ)) is False
    assert kap.hatirlatma_zamani_mi(datetime(2026, 12, 2, 3, 59, tzinfo=TZ)) is True
    assert kap.hatirlatma_zamani_mi(datetime(2026, 12, 2, 4, 0, tzinfo=TZ)) is False     # yeni gun, calisma yok
    kap.hatirlatildi_isaretle()
    assert kap.hatirlatma_zamani_mi(simdi) is False
    assert KapanisServisi.servislerden(s).hatirlatma_zamani_mi(simdi) is False           # yeniden aciliste de (ayara yazildi)
    # 00:30'da kapanis dune yazilir
    kap.kapanis_kaydet(None, bitti=["x"], ruh_hali=3)
    assert kap.kapanis_yapildi_mi("2026-12-01") and not kap.kapanis_yapildi_mi("2026-12-02")


def test_hatirlatma_yalniz_yoksay_calismada_cikmaz(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 30, yoksay=1)
    assert KapanisServisi.servislerden(s).hatirlatma_zamani_mi() is False
    s.settings.set("kapanis.hatirlat", False)
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 16, 0, tzinfo=TZ), 1800)
    assert KapanisServisi.servislerden(s).hatirlatma_zamani_mi() is False


@pytest.fixture
def pencere_2340(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 1800)
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    yield w
    w.close()


def test_kapanis_oturum_sonu_penceresi_aciksa_ertelenir(pencere_2340, monkeypatch):
    w = pencere_2340
    acilan = []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda *a, **k: acilan.append(1))
    modal = [None]
    # exec yamali (gercek modal dongu yok): modal pencere varligi activeModalWidget ile taklit edilir
    monkeypatch.setattr(QApplication, "activeModalWidget", staticmethod(lambda: modal[0]))

    def sahte_exec(self):                                          # diyalog acikken zamanlayici tetiklenir
        modal[0] = self
        w.kapanis_kontrol()
        modal[0] = None
        return 0
    monkeypatch.setattr(oturum_sonu.OturumSonuDialog, "exec", sahte_exec)
    ana = w.pages[ANA]
    ana._start_session()
    ana.services.clock.advance(120)
    ana._stop_session()
    assert acilan == []
    w.kapanis_kontrol()                                            # modal kapandi: sonraki denemede kart acilir (ertelendi, atlanmadi)
    assert acilan == [1]


def test_hassas_veri_log_ve_cikti_icinde_yok(tmp_path, app, capfd, caplog):
    caplog.set_level(logging.DEBUG)
    s = _servisler(tmp_path, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    sid = _oturum(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 1800)
    s.oturum_meta.niyet_kaydet(sid, konu=GIZLI, eger_ise=GIZLI)
    s.oturum_meta.oturum_sonu_kaydet(sid, odak_puani=3, sonuc="takildim", not_metni=GIZLI2)
    kap = KapanisServisi.servislerden(s)
    kap.kapanis_kaydet("2026-12-01", bitti=[GIZLI], zor_metin=GIZLI2, yarin=GIZLI, ruh_hali=1)
    DailyLogRepo(s.db).upsert_notes("2026-12-01", {"general_note": GIZLI})
    api = DurumAPI(s, izinler=())
    ozet = api.ozet()
    assert GIZLI not in repr({k: v for k, v in ozet.items() if k != "niyet"}) and ozet["son_kapanis"]["notlar"] is None
    out = capfd.readouterr()
    assert GIZLI not in out.out + out.err and GIZLI2 not in out.out + out.err
    assert GIZLI not in caplog.text and GIZLI2 not in caplog.text


# ============================================================================= C) P6 oneri karti / denge
def test_oneri_ders_yoksa_kart_gizli_baslat_etkisiz(tmp_path, app):
    from ui.pages.ana.oneri_karti import OneriKarti
    db = _db(tmp_path)
    s = ServiceContainer(db, Clock())
    k = OneriKarti(DengeServisi.servislerden(s))
    assert k.oneri() is None and k.isHidden()
    gelen = []
    k.baslat_istendi.connect(lambda *a: gelen.append(a))
    k.btn_baslat.click()
    k.baska_oner()
    assert gelen == [] and k.oneri() is None


def test_baska_oner_dongusu_ve_tek_ders(tmp_path, app):
    from ui.pages.ana.oneri_karti import OneriKarti
    s = _servisler(tmp_path, plan=False)
    k = OneriKarti(DengeServisi.servislerden(s))
    ilk = k.oneri()["ders_id"]
    k.baska_oner()
    ikinci = k.oneri()["ders_id"]
    assert ikinci != ilk
    k.baska_oner()                                   # iki ders de gecildi: basa doner, kart kaybolmaz
    assert k.oneri() is not None
    s.courses.archive(s._dersler["mat"]) if hasattr(s.courses, "archive") else None
    # niyet penceresi iptal edilirse oturum baslamaz ve sure sizmaz (MainWindow'suz kisa dogrulama: sinyal degeri)
    gelen = []
    k.baslat_istendi.connect(lambda d, sure: gelen.append((d, sure)))
    k.btn_baslat.click()
    assert len(gelen) == 1 and gelen[0][1] >= 15


def test_denge_yoksay_oturumlari_saymaz(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    k, m = s._dersler["kimya"], s._dersler["mat"]
    _oturum(s, k, datetime(2026, 12, 2, 9, 0, tzinfo=TZ), 600)
    _oturum(s, m, datetime(2026, 12, 2, 10, 0, tzinfo=TZ), 55, yoksay=1)
    d = DengeServisi.servislerden(s)
    mat = [r for r in d.siralama() if r["ders_id"] == m][0]
    assert mat["gercek_pay"] == 0 and d.bugun_dk().get(m, 0) == 0


@pytest.fixture
def pencere(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ))
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    yield w
    w.close()


def test_oneri_asimda_tiklama_oturum_baslatmaz(pencere, monkeypatch):
    ana = pencere.pages[ANA]
    import ui.pages.program_mola_kilidi as K
    monkeypatch.setattr(K, "_seviye", lambda ayarlar=None: "hafif")
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    ana._start_session()
    sid = ana.active_session["id"]
    _ilerlet(pencere.services, ana, 300)
    ana._use_break()
    assert ana._break_mode
    _ilerlet(pencere.services, ana, ana._makine.durum.planlanan_sn + 60)
    assert ana._makine.durum.asim_suruyor()
    ana.oneri_ile_baslat(pencere.services._dersler["mat"], 20)
    assert ana.active_session["id"] == sid and ana._makine.durum.asim_suruyor()


def test_oneri_karti_calisirken_oturumu_sessizce_kapatmaz(pencere, monkeypatch):
    ana = pencere.pages[ANA]
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    biten = []
    oy.abone_ol(oy.OTURUM_BITTI, biten.append)
    ana._start_session()
    ilk = ana.active_session["id"]
    pencere.services.clock.advance(600)
    ana.oneri_karti._oneri = {"ders_id": pencere.services._dersler["mat"], "ad": "Matematik", "sure_dk": 20, "gerekce": "", "renk": None}
    ana.oneri_karti.btn_baslat.click()
    # beklenen: ya dugme/kart pasif (tiklama etkisiz) ya da eski oturum duzgun bitirilir (oturum_bitti yayinlanir)
    assert ana.active_session["id"] == ilk or biten


# ============================================================================= D) P8 kamera ozeti / bildirimler
def _ozetler(s):
    return [n for n in s.notifications.list_all() if n["notif_type"] == "camera_ozet"]


def test_kamera_ozeti_oturum_basina_tek_ve_bitince(pencere, monkeypatch):
    ana, s = pencere.pages[ANA], pencere.services
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    s.notifications.kamera_olayi_say("phone_seen")            # oturum disi olay: basladi'da sifirlanir
    ana._start_session()
    for _ in range(3):
        s.notifications.kamera_olayi_say("phone_seen")
    ana._pause_session()
    ana._resume_session()
    assert _ozetler(s) == []                                  # duraklat/devam ozet yazmaz
    ana._stop_session()
    assert len(_ozetler(s)) == 1 and "3 telefon" in _ozetler(s)[0]["message"]
    ana._start_session()                                      # ikinci oturum olaysiz: yeni ozet yok
    ana._stop_session()
    assert len(_ozetler(s)) == 1


def test_onemli_filtresi_eski_bildirimleri_silmez_ve_hepsi_okundu(tmp_path):
    s = _servisler(tmp_path)
    for i in range(5):
        s.db.conn.execute("INSERT INTO notifications(notif_type, category, title, message, is_read, created_at) "
                          "VALUES('camera_telefon_algilandi','camera','K','x',0,?)", (f"2026-11-30T10:0{i}:00",))
    s.db.conn.commit()
    s.notifications.create("break_bitti", "break", "Mola bitti", "m", is_important=True)
    assert len(s.notifications.list_onemli()) == 1 and len(s.notifications.list_all()) == 6
    s.notifications.mark_all_read()
    assert s.notifications.unread_count() == 0 and len(s.notifications.list_all()) == 6


def test_asim_otomatik_donus_acikken_tek_ceza(pencere, monkeypatch):
    ana, s = pencere.pages[ANA], pencere.services
    import ui.pages.program_mola_kilidi as K
    monkeypatch.setattr(K, "_seviye", lambda ayarlar=None: "hafif")
    s.settings.set("camera.asim_otomatik_donus", True)
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: None)
    ana._start_session()
    _ilerlet(s, ana, 300)
    ana._use_break()
    _ilerlet(s, ana, ana._makine.durum.planlanan_sn + 240)     # 4 dk asim (2 dk tolerans uzerinde)
    assert ana._makine.durum.asim_suruyor()
    ceza_say = lambda: s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0]
    onceki = ceza_say()
    s.db.conn.executemany("INSERT INTO camera_events(event_type, consumed) VALUES (?,0)" if False else
                          "INSERT INTO camera_events(event_type, ts, consumed) VALUES (?,?,0)",
                          [("person_seen", s.clock.now_iso())] * 1)
    s.db.conn.commit()
    ana._process_camera_events()
    assert not ana._makine.durum.asim_suruyor() and ceza_say() == onceki + 1
    s.db.conn.execute("INSERT INTO camera_events(event_type, ts, consumed) VALUES ('person_seen', ?, 0)", (s.clock.now_iso(),))
    s.db.conn.commit()
    ana._process_camera_events()
    ana._resume_session()                                     # elle Devam da ikinci ceza yazmaz
    assert ceza_say() == onceki + 1


# ============================================================================= E) P10 eklenti altyapisi
class _Ayar:
    def __init__(self, **d):
        self.d = dict(d)

    def get(self, k, v=None):
        return self.d.get(k, v)

    def set(self, k, v):
        self.d[k] = v


def _eklenti(klasor, ad, govde, izinler=(), bilgi=None):
    d = Path(klasor) / ad
    d.mkdir(parents=True)
    bilgi = bilgi if bilgi is not None else f'{{"ad": "{ad}", "surum": "1", "aciklama": "x", "izinler": {list(izinler)!r}}}'
    (d / "__init__.py").write_text(f"EKLENTI = {bilgi}\n{govde}\n", encoding="utf-8")
    return d


@pytest.fixture
def yukleyici_kur(tmp_path, kayitlar):
    olusanlar = []

    def kur(**ayar):
        klasor = tmp_path / f"ekl{len(olusanlar)}"
        klasor.mkdir()
        y = ey.EklentiYukleyici(ayarlar=_Ayar(**ayar), klasor=klasor, yol=oy.OlayYolu())
        olusanlar.append(y)
        return y, klasor
    yield kur
    for y in olusanlar:
        for ad in [a for a in sys.modules if a.startswith(y.paket)]:
            sys.modules.pop(ad, None)


def test_kapali_ve_izin_bekleyen_eklenti_import_edilmez(yukleyici_kur, tmp_path):
    y, klasor = yukleyici_kur(**{"eklentiler.b.etkin": True})       # b etkin ama izin onayi yok
    iz = tmp_path / "iz.txt"
    kod = f"open({str(iz)!r}, 'a').write('x')\ndef kur(baglam): pass"
    _eklenti(klasor, "a", kod)                                      # kapali
    _eklenti(klasor, "b", kod, izinler=["ag_erisimi"])              # etkin, izin yok
    y.yukle_hepsi()
    assert not iz.exists()
    assert y.bilgiler["a"].durum == ey.KAPALI and y.bilgiler["b"].durum == ey.IZIN_BEKLIYOR
    assert not any(a.endswith((".a", ".b")) for a in sys.modules if a.startswith(y.paket))
    # kismi onay yeterli degil
    y2, k2 = yukleyici_kur(**{"eklentiler.c.etkin": True, "eklentiler.c.onayli_izinler": ["ag_erisimi"]})
    _eklenti(k2, "c", kod, izinler=["ag_erisimi", "surec_izleme"])
    y2.yukle_hepsi()
    assert y2.bilgiler["c"].durum == ey.IZIN_BEKLIYOR and not iz.exists()
    # onay + etkin: simdi calisir
    y2.izinleri_onayla("c", ["ag_erisimi", "surec_izleme"])
    y2.yukle("c")
    assert y2.bilgiler["c"].durum == ey.YUKLENDI and iz.exists()


def test_eklenti_bilgisi_ast_ile_kod_calistirmadan_okunur(tmp_path):
    iz = tmp_path / "iz.txt"
    d = tmp_path / "p"
    d.mkdir()
    (d / "__init__.py").write_text(f"open({str(iz)!r}, 'w').write('calisti')\nEKLENTI = {{'ad': 'p', 'surum': '1', "
                                   f"'aciklama': 'a', 'izinler': ['ag_erisimi']}}\n", encoding="utf-8")
    assert ey.bilgi_oku(d / "__init__.py")["izinler"] == ["ag_erisimi"] and not iz.exists()
    # sabit olmayan ifade (fonksiyon cagrisi) reddedilir ve calistirilmaz
    (d / "__init__.py").write_text(f"EKLENTI = dict(ad=open({str(iz)!r}, 'w').write('x'))\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ey.bilgi_oku(d / "__init__.py")
    assert not iz.exists()
    for kotu in ("EKLENTI = 5", "EKLENTI = {'ad': 'x'}", "EKLENTI = {'ad':'x','surum':'1','aciklama':'a','izinler':'ag'}", "x = 1"):
        (d / "__init__.py").write_text(kotu + "\n", encoding="utf-8")
        with pytest.raises(ValueError):
            ey.bilgi_oku(d / "__init__.py")


def test_hatali_eklenti_gecersiz_olur_uygulama_durmaz(yukleyici_kur):
    y, klasor = yukleyici_kur()
    (klasor / "bozuk").mkdir()
    (klasor / "bozuk" / "__init__.py").write_text("def (:\n", encoding="utf-8")
    _eklenti(klasor, "iyi", "def kur(baglam): pass")
    y.tara()
    assert y.bilgiler["bozuk"].durum == ey.GECERSIZ and y.bilgiler["iyi"].durum == ey.KAPALI
    y.etkinlestir("bozuk")
    assert y.yukle("bozuk").durum == ey.GECERSIZ


def test_kur_hatasinda_tum_kayitlar_geri_alinir(yukleyici_kur, kayitlar):
    from core import kilit_saglayicilari as kl
    from ui import ayar_bolumleri as ab, kenar_sayfalari as ks
    from ui.pages.ana import yuvalar as yv
    y, klasor = yukleyici_kur(**{"eklentiler.x.etkin": True})
    _eklenti(klasor, "x", (
        "from core.kilit_saglayicilari import KayitTutanSaglayici\n"
        "def kur(b):\n"
        "    b.olay_yolu.abone_ol('oturum_bitti', lambda y: None)\n"
        "    b.ayar_bolumu_kaydet('a', 'Baslik', lambda s: None)\n"
        "    b.kenar_sayfasi_kaydet('XSayfa', lambda s, p: None)\n"
        "    b.ust_yuva_kaydet(lambda s: None); b.yan_yuva_kaydet(lambda s: None)\n"
        "    b.kilit_saglayici_kaydet(KayitTutanSaglayici())\n"
        "    b.servis_kaydet('xs', object())\n"
        "    raise RuntimeError('kur patladi')\n"))
    nb, ns, nu, ny, nk = len(ab.AYAR_BOLUMLERI), len(ks.KENAR_SAYFALARI), len(yv.UST_YUVA), len(yv.YAN_YUVA), len(kl.SAGLAYICILAR)
    y.yukle_hepsi()
    b = y.bilgiler["x"]
    assert b.durum == ey.HATA and "kur patladi" in b.hata
    assert y.yol.dinleyici_sayisi("oturum_bitti") == 0 and y.servisler.adlar() == []
    assert (len(ab.AYAR_BOLUMLERI), len(ks.KENAR_SAYFALARI), len(yv.UST_YUVA), len(yv.YAN_YUVA), len(kl.SAGLAYICILAR)) == (nb, ns, nu, ny, nk)
    assert "kur patladi" in " ".join(y.hatalar("x"))


def test_kur_hatasinda_ek_sema_geri_alinir(yukleyici_kur, kayitlar):
    """KALITE2-E1 (duzeltildi): kur() hatasinda ek sema global EK_SEMALAR'dan geri alinir."""
    from database import ekler
    y, klasor = yukleyici_kur(**{"eklentiler.s.etkin": True})
    sema = "CREATE TABLE IF NOT EXISTS ek_s_hayalet(id INTEGER);"
    _eklenti(klasor, "s", f"def kur(b):\n    b.ek_sema_kaydet({sema!r})\n    raise RuntimeError('x')\n")
    y.yukle_hepsi()
    assert sema not in ekler.EK_SEMALAR


def test_saglayici_kayit_geri_alinirken_kisitlama_birakilir(yukleyici_kur, kayitlar):
    from core import kilit_saglayicilari as kl
    y, klasor = yukleyici_kur(**{"eklentiler.k.etkin": True})
    _eklenti(klasor, "k", ("from core.kilit_saglayicilari import KayitTutanSaglayici\n"
                           "def kur(b):\n    b.servis_kaydet('sg', b.kilit_saglayici_kaydet(KayitTutanSaglayici()))\n"))
    y.yukle_hepsi()
    sg = y.servisler.al("sg")
    koord = KilitKoordinatoru(y.yol).bagla()
    y.yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "x", "seviye": "orta", "kalan_sn": 5})
    assert sg.durum()["etkin"] is True
    y.kaldir_hepsi()
    assert sg.durum()["etkin"] is False
    koord.kes()


def test_gun_tamamlandi_yuksekte_kilit_suruyorken_saglayici_birakmaz(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    prg = ProgramServisi.servislerden(s)
    yol = oy.OlayYolu()
    sg = KayitTutanSaglayici(seviyeler=("siki",))
    koord = KilitKoordinatoru(yol, liste=lambda: [sg]).bagla()
    _oturum(s, s._dersler["kimya"], datetime(2026, 12, 2, 9, 0, tzinfo=TZ), 50 * 60)     # toplam hedef (50 dk) doldu, Mat 0
    kilit = prg.kilit_ozeti(date(2026, 12, 2), seviye="siki")
    assert kilit["kilitli"] is True
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": kilit["sebep"], "seviye": "siki", "kalan_sn": kilit["kalan_sn"]})
    assert sg.durum()["etkin"] is True
    HedefOlaylari(prg.hedef, s.settings, yol).denetle()                                    # gun_tamamlandi yayinlanir
    assert sg.durum()["etkin"] == prg.kilit_ozeti(date(2026, 12, 2), seviye="siki")["kilitli"]
    koord.kes()


def test_kilit_koordinatoru_hata_listesi_sinirli():
    class Kotu(KayitTutanSaglayici):
        def etkinlestir(self, neden):
            raise RuntimeError("hep patlar")
    yol = oy.OlayYolu()
    kk = KilitKoordinatoru(yol, liste=lambda: [Kotu()]).bagla()
    for _ in range(300):
        yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "x", "seviye": "orta", "kalan_sn": 1})
    assert len(kk.hatalar) == 50


def test_olay_yolu_hata_yalitimi_ve_siniri():
    yol = oy.OlayYolu()
    gelen = []
    yol.abone_ol("a", lambda y: (_ for _ in ()).throw(ValueError("patla")), sahip="kotu")
    yol.abone_ol("a", gelen.append, sahip="iyi")
    assert yol.yayinla("a", {"k": 1}) == 1 and gelen[0]["k"] == 1 and "zaman" in gelen[0]
    assert yol.sahip_hatalari("kotu")[0]["hata"].startswith("ValueError")
    for _ in range(80):
        yol.yayinla("a")
    assert len(yol.hatalar) == oy.HATA_LISTESI_UST_SINIR
    yol.abone_ol("b", lambda y: yol.abonelikten_cik("b", gelen.append))          # yayin sirasinda abonelik degisimi guvenli
    assert yol.yayinla("b") == 1
    yol.sahibin_aboneliklerini_kaldir("kotu")
    assert yol.dinleyici_sayisi("a") == 1


def test_olay_yolu_performansi():
    yol = oy.OlayYolu()
    sayac = [0]
    for _ in range(5):
        yol.abone_ol("p", lambda y: sayac.__setitem__(0, sayac[0] + 1))
        yol.abone_ol("p", lambda y, _=_: None)
    t = time.perf_counter()
    for _ in range(5000):
        yol.yayinla("p", {"a": 1})
    assert time.perf_counter() - t < 1.0
    t = time.perf_counter()
    for _ in range(20000):
        yol.yayinla("dinleyicisiz")
    assert time.perf_counter() - t < 1.0


def test_durum_api_anahtar_seti_sabit_ve_hata_sizdirmaz(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    _gecmis(s, 5, 40)
    o = DurumAPI(s).ozet()
    assert tuple(o) == ANAHTARLAR
    assert tuple(o["hedef"]) == HEDEF_ANAHTARLARI and tuple(o["kilit"]) == KILIT_ANAHTARLARI
    assert tuple(o["seri"]) == SERI_ANAHTARLARI and tuple(o["son_7_gun"]) == DONEM_ANAHTARLARI
    assert len(o["son_14_gun"]["gunler"]) == 14 and o["mod"] == "bos" and o["aktif_ders"] is None
    # kaynaklar bozuksa anahtar seti yine ayni; degerler None / bos
    s.db.close()
    bozuk = DurumAPI(s, program=lambda: None).ozet()
    assert tuple(bozuk) == ANAHTARLAR


def test_durum_api_kisisel_notlar_yalniz_izinle(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    DailyLogRepo(s.db).upsert_notes("2026-12-01", {"general_note": GIZLI, "learned": "ogr"})
    KapanisServisi.servislerden(s).kapanis_kaydet("2026-12-01", bitti=["x"], ruh_hali=2)
    assert DurumAPI(s, izinler=("ag_erisimi", "surec_izleme")).son_kapanis()["notlar"] is None
    iz = DurumAPI(s, izinler=("kisisel_notlar",)).son_kapanis()
    assert iz["notlar"]["genel"] == GIZLI and iz["kotu_gun"] is True
    assert set(iz["notlar"]) == {"ogrenilen", "yarim_kalan", "zorluk", "yarin_plani", "genel"}


def test_durum_api_izinli_izin_genisletemez(tmp_path):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 12, 0, tzinfo=TZ))
    DailyLogRepo(s.db).upsert_notes("2026-12-01", {"general_note": GIZLI})
    KapanisServisi.servislerden(s).kapanis_kaydet("2026-12-01", bitti=["x"], ruh_hali=2)
    kisitli = DurumAPI(s, izinler=("ag_erisimi",))
    sizdi = kisitli.izinli({"kisisel_notlar"}).son_kapanis()
    assert sizdi["notlar"] is None


def test_orneklerin_izinleri_dogru_ve_kurulum_yalniz_kayit(yukleyici_kur, kayitlar):
    kok = Path(__file__).resolve().parent.parent / "eklentiler"
    bil = {p.parent.name: ey.bilgi_oku(p) for p in kok.glob("_*/__init__.py")}
    assert bil["_ornek_asistan"]["izinler"] == ["ag_erisimi"] and bil["_ornek_uygulama_engelleyici"]["izinler"] == ["surec_izleme"]
    y = ey.EklentiYukleyici(ayarlar=_Ayar(**{f"eklentiler.{k}.etkin": True for k in bil} |
                                           {f"eklentiler.{k}.onayli_izinler": v["izinler"] for k, v in bil.items()}),
                            yol=oy.OlayYolu())
    y.yukle_hepsi()
    try:
        assert all(b.durum == ey.YUKLENDI for b in y.bilgiler.values() if b.kimlik in bil)
        from core import kilit_saglayicilari as kl
        sg = y.servisler.al("ornek_uygulama_engelleyici")
        assert sg.seviyeler == ("siki",) and sg.durum() == {"etkin": False, "neden": None}
        k = KilitKoordinatoru(y.yol).bagla()
        y.yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "siki", "kalan_sn": 1})
        assert sg.durum()["etkin"] is True and sg.gecmis == [("etkinlestir", "s")]       # yalniz durum tutar
        y.yol.yayinla(oy.GUN_TAMAMLANDI, {})
        assert sg.durum()["etkin"] is True                                   # Yuksek: birakma kilit durumuna bagli (E3)
        y.yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": False, "sebep": "", "seviye": "siki", "kalan_sn": 0})
        assert sg.durum()["etkin"] is False
        k.kes()
    finally:
        y.kaldir_hepsi()
        for ad in ("_ornek_asistan", "_ornek_uygulama_engelleyici"):
            sys.modules.pop(f"eklentiler.{ad}", None)


def test_gun_tamamlandi_ve_cekirdek_gunde_bir_kez_kalici():
    yol = oy.OlayYolu()
    st = _Ayar()
    gelen = []
    for o in (oy.CEKIRDEK_TUTULDU, oy.GUN_TAMAMLANDI):
        yol.abone_ol(o, lambda y, o=o: gelen.append((o, y["tarih"])))
    ozet = {"tarih": "2026-12-02", "yapilan_dk": 60, "cekirdek_dk": 30, "cekirdek_tuttu": True, "hedef_dk": 50}
    h = HedefOlaylari(None, st, yol)
    for _ in range(30):
        h.denetle(dict(ozet))
    HedefOlaylari(None, st, yol).denetle(dict(ozet))                  # yeniden acilis: ayar kalici
    assert gelen == [(oy.CEKIRDEK_TUTULDU, "2026-12-02"), (oy.GUN_TAMAMLANDI, "2026-12-02")]
    h.denetle(dict(ozet, tarih="2026-12-03"))
    assert len(gelen) == 4
    h.denetle(dict(ozet, tarih="2026-12-04", yapilan_dk=20, cekirdek_tuttu=False))         # tutmayan gun: olay yok
    assert len(gelen) == 4


def test_kilit_degisti_sik_yayinlanmaz(pencere):
    import ui.pages.program_mola_kilidi as K
    ana = pencere.pages[ANA]
    gelen = []
    oy.abone_ol(oy.KILIT_DEGISTI, gelen.append)
    for _ in range(40):
        ana._yenile()                                     # 250 ms'lik yenileme
        pencere._periyodik_denetim()                      # 10 sn'lik denetim
        K.mola_dugmesini_guncelle(ana)
    assert gelen == []                                    # durum (kilitli, seviye) degismedi: yeni olay yok


# ============================================================================= F) uctan uca gunluk senaryo
def _senaryo(s, tmp_path, monkeypatch, capfd, caplog, ders_mat_ad=None):
    """16:00 acilis -> oneri kartindan basla -> 30 dk -> mola -> asim 3 dk -> Devam -> 20 dk -> Durdur -> oturum sonu ->
    23:30 kapanis -> ertesi gun 05:00."""
    import ui.pages.program_mola_kilidi as K
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(K, "_seviye", lambda ayarlar=None: "hafif")              # mola acik; gercek QSettings'e dokunma
    s.clock.set_fake(datetime(2026, 12, 2, 16, 0, tzinfo=TZ))
    olaylar = []
    for ad in oy.STANDART_OLAYLAR:
        oy.abone_ol(ad, lambda y, ad=ad: olaylar.append((ad, y)))
    DailyLogRepo(s.db).upsert_notes("2026-12-02", {"general_note": GIZLI})
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    ana = w.pages[ANA]
    ana._program_servisi.seviye_saglayici = lambda: "hafif"
    # Borc devri ayri bir ProgramServisi kullanir (ServiceContainer -> s.debts.program); onun seviyesi de gercek
    # QSettings'ten ('program/zorlama_seviyesi') okunuyordu. Kullanici 'siki' secince borc ders bazli yazildi
    # (kimya 38 dk hedef, 0 calisma -> 2280 sn) ve test makineye bagli kirildi. Senaryo 'hafif' (toplam bazli:
    # 75*60 - 50*60 = 1500 sn) icin yazildi; borc tarafini da sabitle.
    if getattr(s.debts, "program", None) is not None:
        monkeypatch.setattr(s.debts.program, "seviye_saglayici", lambda: "hafif")
    h = ana._program_servisi.hedef
    seri_once = h.seri_ozeti(date(2026, 12, 2))["seri"]
    hedef_gun = h.hedef_ozeti(date(2026, 12, 2))["etkin_dk"]

    # oneri kartindan basla (niyet penceresi sure_dk ile)
    oneri = ana.oneri_karti.oneri()
    assert oneri is not None
    niyetler = []
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda p, d, sv, st, sure_dk=None: niyetler.append((d["id"], sure_dk)) or
                        {"konu": GIZLI, "hedef_dk": sure_dk, "eger_ise": None, "hizli": False})
    ana.oneri_karti.btn_baslat.click()
    assert niyetler == [(oneri["ders_id"], oneri["sure_dk"])]
    assert ana.active_session and ana.active_session["course_id"] == oneri["ders_id"]
    sid1 = ana.active_session["id"]
    assert s.oturum_meta.get(sid1)["hedef_dk"] == oneri["sure_dk"]

    _ilerlet(s, ana, 30 * 60)
    canli_yapilan = h.hedef_ozeti(date(2026, 12, 2))["yapilan_dk"]
    ana._use_break()                                                                # mola
    assert ana._break_mode
    _ilerlet(s, ana, ana._makine.durum.planlanan_sn + 180)                           # 3 dk asim
    assert ana._makine.durum.asim_suruyor()
    ceza_once = s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0]
    ana._resume_session()                                                           # Devam
    ceza_sonra = s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0]
    _ilerlet(s, ana, 20 * 60)
    monkeypatch.setattr(oturum_sonu.OturumSonuDialog, "exec", lambda self: (
        self.odak_dugmeleri[4].click(), self.sonuc_dugmeleri["bitti"].click(), self.not_alani.setText(GIZLI2),
        self.btn_kaydet.click(), 1)[4])
    ana._stop_session()                                                             # Durdur -> oturum sonu
    meta = s.oturum_meta.get(sid1)
    net = s.db.conn.execute("SELECT net_seconds FROM work_sessions WHERE id=?", (sid1,)).fetchone()[0]
    ozet_gun = h.hedef_ozeti(date(2026, 12, 2))

    # 23:30 kapanis (kotu gun -> yarin cekirdek hedef kadar, 30 dk)
    s.clock.set_fake(datetime(2026, 12, 2, 23, 30, tzinfo=TZ))
    monkeypatch.setattr(kapanis_dialog.KapanisDialog, "exec", lambda self: (
        [b.click() for b in self.bitti_dugmeleri[:1]], self.ruh_dugmeleri[2].click(), self.btn_kaydet.click(),
        self.btn_cekirdek.click(), 1)[4])
    kapanis = w.kapanis_kontrol()
    kapanis_tekrar = w.kapanis_kontrol()

    # gun degisimi: 03:59 hala dun, 04:00 yeni gun (uygulama acik)
    s.clock.set_fake(datetime(2026, 12, 3, 3, 59, tzinfo=TZ))
    w._periyodik_denetim()
    gd_once = [o for o in olaylar if o[0] == oy.GUN_DEGISTI]
    s.clock.set_fake(datetime(2026, 12, 3, 5, 0, tzinfo=TZ))
    w._periyodik_denetim()
    w._periyodik_denetim()
    yeni = h.hedef_ozeti(date(2026, 12, 3))
    sonuc = dict(olaylar=olaylar, w=w, ana=ana, h=h, seri_once=seri_once, hedef_gun=hedef_gun, canli_yapilan=canli_yapilan,
                 ceza=(ceza_once, ceza_sonra), meta=meta, net=net, ozet_gun=ozet_gun, kapanis=kapanis,
                 kapanis_tekrar=kapanis_tekrar, gd_once=gd_once, yeni=yeni)
    out = capfd.readouterr()
    sonuc["cikti"] = out.out + out.err + caplog.text
    return sonuc


def _kontroller(s, r):
    ad = [o[0] for o in r["olaylar"]]
    ilk = lambda a: ad.index(a)
    # olay yolu sirasi
    assert ilk(oy.UYGULAMA_ACILDI) < ilk(oy.OTURUM_BASLADI) < ilk(oy.MOLA_BASLADI) < ilk(oy.ASIM_BASLADI) < ilk(oy.ASIM_BITTI) < ilk(oy.OTURUM_BITTI)
    assert ilk(oy.MOLA_BITTI) < ilk(oy.ASIM_BASLADI) and ilk(oy.ASIM_BASLADI) < ilk(oy.CEZA_YAZILDI) < ilk(oy.OTURUM_BITTI)
    assert ad.count(oy.OTURUM_BASLADI) == 1 and ad.count(oy.OTURUM_BITTI) == 1 and ad.count(oy.CEZA_YAZILDI) == 1
    assert ad.count(oy.CEKIRDEK_TUTULDU) == 1 and ilk(oy.CEKIRDEK_TUTULDU) > ilk(oy.OTURUM_BITTI)      # yalniz biten oturum sayilir
    assert ad.count(oy.GUN_TAMAMLANDI) <= 1
    assert ad.count(oy.GUN_DEGISTI) == 1 and r["gd_once"] == []
    assert r["olaylar"][ad.index(oy.GUN_DEGISTI)][1] == {"onceki": "2026-12-02", "yeni": "2026-12-03", "zaman": r["olaylar"][ad.index(oy.GUN_DEGISTI)][1]["zaman"]}
    assert [y["neden"] for a, y in r["olaylar"] if a == oy.HEDEF_GUNCELLENDI][-1] == "yeni_gun"
    # oturum
    assert r["ceza"][1] == r["ceza"][0] + 1
    assert 49 * 60 <= r["net"] <= 51 * 60                                    # 30 + 20 dk (mola ve asim sayilmaz)
    assert r["meta"]["odak_puani"] == 4 and r["meta"]["sonuc"] == "bitti" and r["meta"]["yoksay"] in (0, None)
    assert s.oturum_meta.oturum_notu(r["meta"]["session_id"]) == GIZLI2
    assert r["ozet_gun"]["yapilan_dk"] == 50 and r["ozet_gun"]["cekirdek_tuttu"] is True
    # kapanis: bir kez, daily_notes'ta general_note korundu
    assert r["kapanis"] and r["kapanis"]["cekirdek_kabul"] and r["kapanis_tekrar"] is None
    g = s.db.fetch_one("SELECT * FROM gun_ozeti WHERE tarih='2026-12-02'")
    assert g["kotu_gun"] == 1 and g["ruh_hali"] == 2 and g["kapanis_ts"] and g["yarin_hedef_dk"] == 30      # cekirdek hedeften (8b; eskiden sabit 20)
    assert DailyLogRepo(s.db).get_notes("2026-12-02")["general_note"] == GIZLI
    assert s.db.fetch_one("SELECT COUNT(*) AS n FROM gun_ozeti WHERE tarih='2026-12-03'")["n"] == 0     # ertesi gune yazilmadi
    # ertesi gun: yeni mantiksal gun, tek hedef kaydi, seri bir artti, borc yazildi (tavanli) ve tek
    assert r["yeni"]["tarih"] == "2026-12-03" and r["yeni"]["seri"] == r["seri_once"] + 1
    assert s.db.conn.execute("SELECT COUNT(*) FROM hedef_gecmisi WHERE tarih IN ('2026-12-02','2026-12-03')").fetchone()[0] == 2
    assert s.db.conn.execute("SELECT COUNT(*) FROM seri_kaydi WHERE tarih='2026-12-02'").fetchone()[0] <= 1
    eksik = max(0, r["hedef_gun"] * 60 - 50 * 60)
    borc = s.db.conn.execute("SELECT COALESCE(SUM(amount),0) FROM debts WHERE reason='deficit:2026-12-02'").fetchone()[0]
    assert abs(borc - min(eksik, 3600)) <= 5
    assert s.db.conn.execute("SELECT COUNT(*) FROM debts WHERE reason='deficit:2026-12-02' AND course_id IS NULL").fetchone()[0] == 0 or borc == 0
    # hassas veri disari sizmadi
    assert GIZLI not in r["cikti"] and GIZLI2 not in r["cikti"]
    assert GIZLI not in repr(DurumAPI(s).ozet().get("son_kapanis"))


def test_uctan_uca_gun_senaryosu_sentetik(tmp_path, app, monkeypatch, capfd, caplog):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 16, 0, tzinfo=TZ))
    _gecmis(s, 14, 70, bitis=date(2026, 12, 1))
    s.breaks.add_earned(0, 3600, reason="work")
    r = _senaryo(s, tmp_path, monkeypatch, capfd, caplog)
    try:
        _kontroller(s, r)
        # PM karari (canli oturum hedefe yansir): 30 dk calisildiktan sonra (oturum hala acik) gorunen yapilan 30 dk idi;
        # eskiden 0 bekleniyordu (net_seconds NULL oldugu icin calisan oturum sayilmiyordu). Olaylar/seri/borc yine
        # yalniz biten oturumlara gore (_kontroller: cekirdek_tutuldu, OTURUM_BITTI'den sonra).
        assert r["canli_yapilan"] == 30
    finally:
        r["w"].close()


@pytest.mark.skipif(not GERCEK_KOPYA.exists(), reason="gercek veri kopyasi yok (KALITE2_DB)")
def test_uctan_uca_gun_senaryosu_gercek_db_kopyasi(tmp_path, app, monkeypatch, capfd, caplog):
    hedef = tmp_path / "kopya.db"
    src = sqlite3.connect(Path(GERCEK_KOPYA).resolve().as_uri() + "?mode=ro", uri=True)       # kopya zaten yedek; yine de salt okunur ac
    dst = sqlite3.connect(str(hedef))
    src.backup(dst)
    dst.close()
    src.close()
    db = Database(str(hedef))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 2, 16, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    assert s.courses.list_active(), "gercek kopyada ders yok"
    s._dersler = {"kimya": s.courses.list_active()[0]["id"], "mat": s.courses.list_active()[-1]["id"]}
    r = _senaryo(s, tmp_path, monkeypatch, capfd, caplog)
    try:
        _kontroller(s, r)
        # gercek veri makullugu: bugunku etkin hedef cekirdek ile plan arasinda; borc tavanin altinda
        assert r["h"].cekirdek_dk() <= r["hedef_gun"] <= max(r["h"].plan_dk(date(2026, 12, 2)), 30)
    finally:
        r["w"].close()



