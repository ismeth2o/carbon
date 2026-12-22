"""Guvenlik incelemesi duzeltme turu: DurumAPI yetki modeli (B1), ek sema guvenligi (B2), istege bagli izinler (B3),
kapatma/saglayici birakma (B4), kilit hata siniri (B5), Oyun engelleyici (C1-C3) ve yedek reparse noktalari (D1).
Gercek surec kapatilmaz, gercek claude cagrilmaz, gercek C:\\Beyin / registry / derslik.db'ye yazilmaz."""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from araclar import yedekle as y
from core import eklenti_yukleyici as ey
from core import kilit_saglayicilari as kl
from core import olay_yolu as oy
from core.clock import Clock
from core.sistem_araci import sistem_araci
from core.durum_api import DurumAPI
from database.db import Database
from database.migrations import migrate
from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr
from eklentiler.oyun_engelleyici.arayuz import EngelDenetleyici
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
GIZLI = "GIZLI-SERBEST-METIN-777"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz():
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()
    ey.etkin_yukleyici_ayarla(None)


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 20, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    c = s.courses.create("Kimya", "#38bdf8")
    s._ders = c["id"] if isinstance(c, dict) else c
    from services.kapanis_servisi import KapanisServisi
    KapanisServisi.servislerden(s)
    return s


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


def _oturum(s, saat="09:00", dk=30, konu=GIZLI + "-konu", sonuc="bitti"):
    with s.db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (s._ders, f"2026-12-01T{saat}:00+03:00", f"2026-12-01T{saat}:59+03:00", dk * 60))
        sid = cur.lastrowid
        cur.execute("INSERT INTO oturum_meta(session_id, konu, odak_puani, sonuc, yoksay) VALUES(?,?,?,?,0)",
                    (sid, konu, 4, sonuc))
        cur.execute("INSERT INTO oturum_notu(session_id, not_metni, olusturma_ts) VALUES(?,?,'')", (sid, GIZLI + "-oturum"))


def _kapanis(s):
    from services.kapanis_servisi import KapanisServisi
    KapanisServisi.servislerden(s).kapanis_kaydet("2026-12-01", bitti=[GIZLI + "-bitti"], yarim=["y"], zor=["z"],
                                                  yarin=GIZLI + "-yarin", ruh_hali=3)
    from database.daily_log_repo import DailyLogRepo
    r = DailyLogRepo(s.db)
    n = r.get_notes("2026-12-01")
    n["general_note"] = GIZLI + "-genel"
    r.upsert_notes("2026-12-01", {k: n.get(k, "") for k in
                                  ("learned", "incomplete", "difficulties", "tomorrow_plan", "general_note")})


# ============================================================================ B1: DurumAPI yetki modeli
def test_izinli_yalniz_kesisim_daraltir_genisletemez(servis):
    kok = DurumAPI(servis)
    a = kok.izinli({"ag_erisimi", "beyin_okuma"})
    assert a.izinler == {"ag_erisimi", "beyin_okuma"}
    assert a.izinli({"kisisel_notlar", "ag_erisimi"}).izinler == {"ag_erisimi"}              # genisletme yok
    assert a.izinli({"kisisel_notlar"}).izinler == frozenset() and not a.izinli({"kisisel_notlar"}).izin_var("kisisel_notlar")
    assert a.izinli(set()).izinli({"ag_erisimi"}).izinler == frozenset()
    assert DurumAPI(servis, izinler=("ag_erisimi",)).izinli({"kisisel_notlar"}).izinler == frozenset()
    assert kok.izinler == frozenset()                       # kok nesnenin kisisel izni yok


def test_ham_services_eklentiye_acik_degil(servis):
    api = DurumAPI(servis).izinli({"ag_erisimi"})
    assert not hasattr(api, "services") and not hasattr(api, "izinler_ham")
    assert api._services is servis                           # yalniz ozel (cekirdek) alan


def test_gun_ozeti_detay_serbest_metin_yalniz_izinle(servis):
    _oturum(servis)
    _kapanis(servis)
    kok = DurumAPI(servis).izinli(set())
    d = kok.gun_ozeti_detay("2026-12-01")
    assert d["tarih"] == "2026-12-01" and d["yapilan_dk"] == 30 and d["oturum_sayisi"] == 1 and d["odak_ort"] == 4.0
    assert d["dersler"] == [{"ders": "Kimya", "dk": 30, "oturum": 1}] and d["blok_sayisi"] is not None
    assert set(d["mola"]) == {"adet", "dk", "ihtiyac_adet", "ihtiyac_dk"} and set(d["ceza"]) == {"adet", "dk"}
    assert d["oturumlar"] == [{"ders": "Kimya", "dk": 30, "sonuc": "bitti", "odak": 4}] and d["notlar"] is None
    assert d["kapanis"]["ruh_hali"] == 3 and d["kapanis"]["sayilar"] == {"bitti": 1, "yarim": 1, "zor": 1, "yarin_ilk_is": 1}
    assert "bitti" not in d["kapanis"] and GIZLI not in repr(d)
    izinli = DurumAPI(servis).izinli({"kisisel_notlar"}).gun_ozeti_detay("2026-12-01")
    assert izinli["oturumlar"][0]["konu"] == GIZLI + "-konu"
    assert izinli["kapanis"]["bitti"] == [GIZLI + "-bitti"] and izinli["kapanis"]["yarin_ilk_is"] == [GIZLI + "-yarin"]
    assert izinli["notlar"]["genel"] == [GIZLI + "-genel"] and izinli["notlar"]["oturum_notlari"] == [GIZLI + "-oturum"]
    with pytest.raises(ValueError):
        kok.gun_ozeti_detay("2026-13-99")
    with pytest.raises(ValueError):
        kok.gun_ozeti_detay("'; DROP TABLE x;--")
    assert kok.gun_ozeti_detay()["tarih"] == "2026-12-01"                       # tarihsiz = mantiksal bugun


def test_donem_ozeti_ve_kapanis_izi(servis):
    _oturum(servis)
    api = DurumAPI(servis).izinli(set())
    o = api.donem_ozeti(7)
    assert o["gun_sayisi"] == 7 and o["toplam_dk"] == 30 and o["dersler"] == [{"ders": "Kimya", "dk": 30}]
    assert api.donem_ozeti(9999)["gun_sayisi"] == 60 and api.donem_ozeti(0)["gun_sayisi"] == 1
    assert api.kapanis_izi() is None
    _kapanis(servis)
    assert api.kapanis_izi()[0] == "2026-12-01"
    assert api.bugun().isoformat() == "2026-12-01"


def test_baglam_ayarlari_yalniz_kendi_ad_alani():
    st = Ayar({"eklentiler.k.onayli_izinler": ["kisisel_notlar"], "eklentiler.k.etkin": True, "baska": 1})
    b = ey.EklentiBilgisi(kimlik="k", yol=None, izinler=[])
    g = ey.EklentiBaglami(b, oy.OlayYolu(), None, ey.ServisKaydi(), st)
    assert not hasattr(g.ayarlar, "_a") and not hasattr(g.ayarlar, "__dict__")
    g.ayarlar.set("x", 5)
    assert st["eklenti.k.x"] == 5 and g.ayarlar.get("x") == 5
    assert g.ayarlar.get("onayli_izinler") is None and g.ayarlar.get("etkin") is None      # onay kaydi gorunmez
    assert g.ayarlar.get("baska") is None
    for kotu in ("../baska", "..", "a/b", "", ".x", "x.", "a b", None, "x\n"):
        with pytest.raises(ValueError):
            g.ayarlar.get(kotu)
        with pytest.raises(ValueError):
            g.ayarlar.set(kotu, 1)
    assert st["eklentiler.k.onayli_izinler"] == ["kisisel_notlar"]


# ============================================================================ B2: ek sema guvenligi
def _baglam(servis, kimlik="k"):
    b = ey.EklentiBilgisi(kimlik=kimlik, yol=None)
    return ey.EklentiBaglami(b, oy.OlayYolu(), None, ey.ServisKaydi(), Ayar(), servis.db)


@pytest.mark.parametrize("sql", [
    "CREATE TABLE IF NOT EXISTS settings(a)",                                # cekirdek tablo adi / onek yok
    "CREATE TABLE IF NOT EXISTS work_sessions(a)",
    "CREATE TABLE IF NOT EXISTS ek_baska_x(a)",                              # baska eklentinin oneki
    "CREATE TABLE IF NOT EXISTS ek_k_(a)",                                   # yalniz onek
    "CREATE TABLE ek_k_x(a)",                                                # IF NOT EXISTS yok
    "DROP TABLE settings",
    "DROP TABLE IF EXISTS ek_k_x",
    "ALTER TABLE ek_k_x ADD COLUMN b",
    "INSERT INTO ek_k_x VALUES(1)",
    "CREATE TABLE IF NOT EXISTS ek_k_x(a); DROP TABLE settings",
    "CREATE TABLE IF NOT EXISTS ek_k_x(a); INSERT INTO settings VALUES(1,2)",
    "ATTACH DATABASE 'x.db' AS x",
    "PRAGMA foreign_keys=OFF",
    "CREATE TABLE IF NOT EXISTS ek_k_x AS SELECT * FROM settings",
    "CREATE TABLE IF NOT EXISTS ek_k_x(a CHECK (a IN (SELECT 1)))",
    "CREATE TABLE IF NOT EXISTS ek_k_x(a REFERENCES settings(key))",
    "CREATE INDEX IF NOT EXISTS ix ON ek_k_x(a)",                            # indeks adi onekli degil
    "CREATE INDEX IF NOT EXISTS ek_k_ix ON settings(key)",                   # baska tabloya indeks
    "CREATE TRIGGER IF NOT EXISTS ek_k_t AFTER INSERT ON ek_k_x BEGIN DELETE FROM settings; END",
    "CREATE VIEW IF NOT EXISTS ek_k_v AS SELECT 1",
    "CREATE TABLE IF NOT EXISTS ek_k_x(a); -- x\n/* yorum */ DELETE FROM settings",
    "", "   ;  ",
])
def test_sema_reddi(servis, sql):
    g = _baglam(servis)
    from database import ekler
    onceki = list(ekler.EK_SEMALAR)
    with pytest.raises((ValueError, TypeError)):
        g.ek_sema_kaydet(sql)
    assert ekler.EK_SEMALAR == onceki                                        # hicbir sey kaydedilmedi
    assert not servis.db.conn.execute("SELECT 1 FROM sqlite_master WHERE name LIKE 'ek\\_k\\_%' ESCAPE '\\'").fetchone()


def test_sema_callable_reddedilir(servis):
    with pytest.raises(TypeError):
        _baglam(servis).ek_sema_kaydet(lambda db: db.conn.execute("DROP TABLE settings"))


def test_sema_gecerli_ve_satir_erisimi(servis):
    g = _baglam(servis)
    sema = ("CREATE TABLE IF NOT EXISTS ek_k_kayit(id INTEGER PRIMARY KEY AUTOINCREMENT, ad TEXT DEFAULT 'a;b', n INTEGER);\n"
            "-- yorum\nCREATE UNIQUE INDEX IF NOT EXISTS ek_k_ix ON ek_k_kayit(ad);")
    try:
        g.ek_sema_kaydet(sema)
        assert servis.db.conn.execute("SELECT 1 FROM sqlite_master WHERE name='ek_k_ix'").fetchone()
        rid = g.ek_satir_ekle("ek_k_kayit", {"ad": "x", "n": 1})
        assert rid == 1 and g.ek_satirlar("ek_k_kayit", {"ad": "x"})[0]["n"] == 1
        for tablo in ("settings", "work_sessions", "ek_baska_tablo", "ek_k_baska", "sqlite_master"):
            with pytest.raises(PermissionError):
                g.ek_satir_ekle(tablo, {"a": 1})
            with pytest.raises(PermissionError):
                g.ek_satirlar(tablo)
        with pytest.raises(ValueError):
            g.ek_satir_ekle("ek_k_kayit", {"ad; DROP": 1})
        with pytest.raises(ValueError):
            g.ek_satirlar("ek_k_kayit", {"ad\"": 1})
        # baska eklentinin baglami ayni tabloya erisemez
        diger = _baglam(servis, "d")
        with pytest.raises(PermissionError):
            diger.ek_satirlar("ek_k_kayit")
    finally:
        g.geri_al()
    from database import ekler
    assert sema not in ekler.EK_SEMALAR


def test_oyun_engelleyici_yeni_tablo_adi_ve_eski_tablo_dokunulmaz(servis):
    from eklentiler.oyun_engelleyici import eklenti as oe
    assert oe.TABLO == "ek_oyun_engelleyici_oyun_engel_kaydi"
    servis.db.conn.execute("CREATE TABLE IF NOT EXISTS oyun_engel_kaydi(eski INTEGER)")
    servis.db.conn.execute("INSERT INTO oyun_engel_kaydi VALUES (7)")
    servis.db.conn.commit()
    g = _baglam(servis, "oyun_engelleyici")
    try:
        g.ek_sema_kaydet(oe.SEMA)
        assert servis.db.conn.execute("SELECT eski FROM oyun_engel_kaydi").fetchone()[0] == 7      # yeniden adlandirilmadi
        assert servis.db.conn.execute(f"SELECT COUNT(*) FROM {oe.TABLO}").fetchone()[0] == 0
    finally:
        g.geri_al()


# ============================================================================ B3: istege bagli izinler
def _eklenti(klasor, ad, kod):
    d = klasor / ad
    d.mkdir(parents=True)
    (d / "__init__.py").write_text(kod, encoding="utf-8")


IB = '''EKLENTI = {"ad": "IB", "surum": "1", "aciklama": "a", "izinler": ["ag_erisimi"],
           "istege_bagli_izinler": ["kisisel_notlar", "beyin_yazma"]}
def kur(baglam):
    baglam.servis_kaydet("ib", baglam)
'''


@pytest.fixture
def ib_klasoru(tmp_path):
    k = tmp_path / "ekl"
    _eklenti(k, "ib", IB)
    yield k
    for m in [m for m in sys.modules if m.startswith("_eklenti_")]:
        sys.modules.pop(m, None)


def test_bilgi_oku_istege_bagli_izinler(tmp_path):
    f = tmp_path / "__init__.py"
    f.write_text('EKLENTI = {"ad": "a", "surum": "1", "aciklama": "b", "izinler": ["x"], "istege_bagli_izinler": ["y"]}\n')
    assert ey.bilgi_oku(f)["istege_bagli_izinler"] == ["y"]
    f.write_text('EKLENTI = {"ad": "a", "surum": "1", "aciklama": "b", "izinler": ["x"]}\n')
    assert ey.bilgi_oku(f).get("istege_bagli_izinler", []) == []
    f.write_text('EKLENTI = {"ad": "a", "surum": "1", "aciklama": "b", "izinler": ["x"], "istege_bagli_izinler": ["x"]}\n')
    with pytest.raises(ValueError):
        ey.bilgi_oku(f)
    f.write_text('EKLENTI = {"ad": "a", "surum": "1", "aciklama": "b", "izinler": [], "istege_bagli_izinler": "y"}\n')
    with pytest.raises(ValueError):
        ey.bilgi_oku(f)


def test_istege_bagli_izin_yuklemeyi_engellemez_ve_izin_var(ib_klasoru, servis):
    ayar = Ayar({"eklentiler.ib.etkin": True})
    yk = ey.EklentiYukleyici(ayarlar=ayar, klasor=ib_klasoru, yol=oy.OlayYolu())
    yk.tara()
    b = yk.bilgiler["ib"]
    assert b.izinler == ["ag_erisimi"] and b.istege_bagli == ["kisisel_notlar", "beyin_yazma"]
    assert yk.yukle("ib", DurumAPI(servis), servis.db).durum == ey.IZIN_BEKLIYOR            # zorunlu onaysiz
    yk.zorunlu_izinleri_onayla("ib")
    assert yk.yukle("ib", DurumAPI(servis), servis.db).durum == ey.YUKLENDI
    g = yk.servisler.al("ib")
    assert g.izinler == ("ag_erisimi",) and g.izin_var("ag_erisimi") and not g.izin_var("kisisel_notlar")
    assert g.durum_api.izinler == {"ag_erisimi"}
    yk.kaldir_hepsi()
    yk.istege_bagli_izin_ayarla("ib", "kisisel_notlar", True)
    assert yk.onayli_izinler("ib") == {"ag_erisimi", "kisisel_notlar"}
    assert yk.yukle("ib", DurumAPI(servis), servis.db).durum == ey.YUKLENDI
    g = yk.servisler.al("ib")
    assert g.izin_var("kisisel_notlar") and not g.izin_var("beyin_yazma") and g.durum_api.izin_var("kisisel_notlar")
    yk.istege_bagli_izin_ayarla("ib", "kisisel_notlar", False)
    assert yk.onayli_izinler("ib") == {"ag_erisimi"}
    for kotu in ("ag_erisimi", "yok_izin"):
        with pytest.raises(ValueError):
            yk.istege_bagli_izin_ayarla("ib", kotu, True)
    yk.kaldir_hepsi()


def test_ayarlar_satiri_izinler_tek_tek(ib_klasoru, servis, app):
    from ui.eklenti_ayarlari import EklentilerBolumu
    yk = ey.EklentiYukleyici(ayarlar=servis.settings, klasor=ib_klasoru, yol=oy.OlayYolu())
    yk.tara()
    bolum = EklentilerBolumu(servis, yk)
    s = bolum.satirlar["ib"]
    assert set(s.chk_izinler) == {"kisisel_notlar", "beyin_yazma"} and not any(c.isChecked() for c in s.chk_izinler.values())
    assert "Zorunlu izinler" in s.lbl_izinler.text() and "nternete" in s.lbl_izinler.text()
    sorulan = []
    s.izin_onayi_iste = lambda: sorulan.append(1) or True
    s.chk_etkin.setChecked(True)                                    # zorunlu: toplu onay istenir
    assert sorulan == [1] and yk.etkin_mi("ib") and yk.onayli_izinler("ib") == {"ag_erisimi"}
    s.chk_izinler["beyin_yazma"].setChecked(True)                    # isteğe bagli: ayri onay
    assert yk.onayli_izinler("ib") == {"ag_erisimi", "beyin_yazma"}
    s.chk_izinler["beyin_yazma"].setChecked(False)
    assert yk.onayli_izinler("ib") == {"ag_erisimi"}
    s.chk_izinler["kisisel_notlar"].setChecked(True)
    s.chk_etkin.setChecked(False)
    s.chk_etkin.setChecked(True)                                    # onay zaten var: tekrar sorulmaz
    assert sorulan == [1] and yk.onayli_izinler("ib") == {"ag_erisimi", "kisisel_notlar"}


# ============================================================================ B4: kapatma / saglayici birakma
def test_eklenti_calisirken_kapatilinca_saglayici_birakilir_ve_temizlik_calisir(tmp_path, monkeypatch):
    monkeypatch.setattr(kl, "SAGLAYICILAR", [])
    k = tmp_path / "ekl"
    _eklenti(k, "sg", ("from core.kilit_saglayicilari import KayitTutanSaglayici\n"
                       "EKLENTI = {'ad': 'S', 'surum': '1', 'aciklama': 'a', 'izinler': []}\n"
                       "def kur(b):\n"
                       "    s = b.kilit_saglayici_kaydet(KayitTutanSaglayici())\n"
                       "    b.servis_kaydet('sg', s)\n"
                       "    b.servis_kaydet('temizlik', [])\n"
                       "    b.temizlik_kaydet(lambda: b.servisler.al('temizlik').append('durdu'))\n"
                       "    b.olay_yolu.abone_ol('oturum_bitti', lambda y: None)\n"))
    yol = oy.OlayYolu()
    yk = ey.EklentiYukleyici(ayarlar=Ayar({"eklentiler.sg.etkin": True}), klasor=k, yol=yol)
    try:
        yk.yukle_hepsi()
        sg, temizlik = yk.servisler.al("sg"), yk.servisler.al("temizlik")
        koord = kl.KilitKoordinatoru(yol).bagla()
        yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "x", "seviye": "orta", "kalan_sn": 5})
        assert sg.durum()["etkin"] and yk.bilgiler["sg"].durum == ey.YUKLENDI
        assert yk.kapat("sg") is True                                # yeniden baslatma yok
        assert not sg.durum()["etkin"] and sg.kayitlar[-1] == ("devre_disi_birak", None)
        assert temizlik == ["durdu"] and not kl.SAGLAYICILAR and yol.dinleyici_sayisi("oturum_bitti") == 0
        assert yk.bilgiler["sg"].durum == ey.KAPALI and yk.servisler.al("sg") is None
        assert yk.kapat("sg") is False
        koord.kes()
    finally:
        yk.kaldir_hepsi()
        for m in [m for m in sys.modules if m.startswith("_eklenti_")]:
            sys.modules.pop(m, None)


def test_ayarlardan_kapatinca_calisan_eklenti_durur(ib_klasoru, servis, app):
    from ui.eklenti_ayarlari import EklentilerBolumu
    servis.settings.set("eklentiler.ib.etkin", True)
    servis.settings.set("eklentiler.ib.onayli_izinler", ["ag_erisimi"])
    yk = ey.EklentiYukleyici(ayarlar=servis.settings, klasor=ib_klasoru, yol=oy.OlayYolu())
    yk.yukle_hepsi(DurumAPI(servis), servis.db)
    assert yk.bilgiler["ib"].durum == ey.YUKLENDI
    bolum = EklentilerBolumu(servis, yk)
    s = bolum.satirlar["ib"]
    s.chk_etkin.setChecked(False)
    assert yk.bilgiler["ib"].durum == ey.KAPALI and not yk.etkin_mi("ib") and yk.servisler.al("ib") is None
    assert "Kapatıldı;" in s.lbl_durum.text()
    yk.kaldir_hepsi()


# ============================================================================ B5 / E3
def test_kilit_hata_listesi_50_ile_sinirli():
    class Kotu(kl.KayitTutanSaglayici):
        def etkinlestir(self, neden):
            raise RuntimeError("hep patlar")
    yol = oy.OlayYolu()
    kk = kl.KilitKoordinatoru(yol, liste=lambda: [Kotu()]).bagla()
    for i in range(200):
        yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": str(i), "seviye": "orta", "kalan_sn": 1})
    assert len(kk.hatalar) == 50 == kl.HATA_UST_SINIR
    kk.kes()


@pytest.mark.parametrize("seviye,birakir", [("siki", False), ("orta", True), ("hafif", True), (None, True)])
def test_gun_tamamlandi_birakma_karari_seviyeye_bagli(seviye, birakir):
    yol = oy.OlayYolu()
    sg = kl.KayitTutanSaglayici()
    kk = kl.KilitKoordinatoru(yol, liste=lambda: [sg]).bagla()
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": seviye})
    assert sg.durum()["etkin"]
    yol.yayinla(oy.GUN_TAMAMLANDI, {"tarih": "x"})
    assert sg.durum()["etkin"] is (not birakir)
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": False, "sebep": "", "seviye": seviye})
    assert not sg.durum()["etkin"]                                          # kilit kalkinca her durumda birakilir
    kk.kes()


# ============================================================================ C1: erisim reddi siniri
class Saat:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Sahte:
    def __init__(self, liste=(), sonuc=None):
        self.liste, self.sonuc, self.kapatilan = list(liste), dict(sonuc or {}), []

    def listele(self, adlar=None):
        return [(p, e) for p, e in self.liste if adlar is None or e.lower() in adlar]

    def kapat(self, pid, exe):
        self.kapatilan.append((pid, exe))
        r = self.sonuc.get(pid, sr.KAPATILDI)
        if r == sr.KAPATILDI:
            self.liste = [(p, e) for p, e in self.liste if p != pid]
        return r


def _motor(liste=(), sonuc=None, **ayar):
    c = SimpleNamespace(gun=["2026-12-02"], saat=Saat(), surecler=Sahte(liste, sonuc), satirlar=[], olaylar=[],
                        ayar=Ayar(**ayar))
    c.motor = mt.EngelMotoru(c.ayar, durum_f=lambda: {"seviye": "siki", "hedef": {"hedef_dk": 100, "yapilan_dk": 10}},
                             surecler=c.surecler, bugun_f=lambda: c.gun[0], saat=c.saat, kendi_pid=4242,
                             kayitci=c.satirlar.append, yayinci=lambda o, y: c.olaylar.append((o, y)))
    c.motor.degerlendir()
    return c


def test_uc_erisim_reddi_kapatilamiyor_isaretler_tek_bilgi_tek_kayit_yok():
    c = _motor(liste=[(9, "steam.exe"), (10, "steam.exe")], sonuc={9: sr.ERISIM_REDDI, 10: sr.ERISIM_REDDI})
    for i in range(3):
        assert c.motor.tara() and not c.motor.kapatilamiyor_mi("steam.exe") or i == 2
        c.motor.bekleyenleri_kapat()
        c.saat.t += 31                                                      # 30 sn tekrar sinirini gec
    assert c.motor.kapatilamiyor_mi("steam.exe")
    assert c.motor.bilgi_al() == ["Steam"] and c.motor.bilgi_al() == []     # kullaniciya BIR kez
    kayit = len(c.satirlar)
    assert kayit == 3 and all(s["eylem"] == "kapatilamadi" for s in c.satirlar)
    for _ in range(5):                                                      # sonrasi: tarama yok, uyari yok, kayit yok
        c.saat.t += 31
        assert c.motor.tara() == [] and c.motor.bekleyen == {}
        assert c.motor.bekleyenleri_kapat() == []
    assert len(c.satirlar) == kayit and c.motor.bilgi_al() == []
    assert len([k for k in c.surecler.kapatilan]) == 6                      # 3 tur x 2 surec, sonra deneme yok
    c.gun[0] = "2026-12-03"                                                 # yeni gun: sayac sifirlanir
    c.saat.t += 31
    assert not c.motor.kapatilamiyor_mi("steam.exe") and c.motor.tara()


def test_iki_red_yetmez_baska_program_etkilenmez():
    c = _motor(liste=[(9, "steam.exe"), (20, "epicgameslauncher.exe")], sonuc={9: sr.ERISIM_REDDI})
    for _ in range(2):
        c.motor.tara()
        c.motor.bekleyenleri_kapat()
        c.saat.t += 31
    assert not c.motor.kapatilamiyor_mi("steam.exe") and c.motor.bilgi_al() == []


def test_denetleyici_pencere_tekrar_acilmaz_bilgi_bir_kez(app):
    c = _motor(liste=[(9, "steam.exe")], sonuc={9: sr.ERISIM_REDDI})
    d = EngelDenetleyici(c.motor)
    bilgiler = []
    d.bilgi_goster = bilgiler.append
    d.durumu_uygula()
    for tur in range(3):
        d.tik()
        assert d.pencere is not None, tur
        for _ in range(10):
            d.pencere.saniye_gecti() if d.pencere is not None else None
        c.saat.t += 31
    assert len(bilgiler) == 1 and "Steam" in bilgiler[0] and "kapatılamıyor" in bilgiler[0]
    for _ in range(4):
        d.tik()
        c.saat.t += 31
        assert d.pencere is None
    assert len(bilgiler) == 1
    d.durdur()


# ============================================================================ C2: korumali liste ve riskli programlar
@pytest.mark.parametrize("ad", ["cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe",
                                "applicationframehost.exe", "textinputhost.exe", "msedgewebview2.exe", "lockapp.exe",
                                "sihost.exe", "ctfmon.exe", "startmenuexperiencehost.exe", "searchhost.exe",
                                "shellexperiencehost.exe", "runtimebroker.exe", "taskmgr.exe", "CMD.EXE", "PowerShell.exe"])
def test_yeni_korumali_adlar_hedef_olamaz(ad):
    assert sr.korumali_mi(ad)
    ok, mesaj = sr.hedef_ad_dogrula(ad)
    assert not ok and "sistem programı" in mesaj
    c = _motor(hedefler=[ad.lower(), "steam.exe"], liste=[(11, ad.lower()), (12, "steam.exe")])
    assert c.motor.hedefler() == ["steam.exe"] and c.motor.tara() == [(12, "steam.exe")]


def test_uygulamanin_kendi_exe_adi_korunur(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\Programlar\DersTakipim.EXE" if os.name == "nt"
                        else "/opt/Programlar/DersTakipim.EXE")
    assert sr.kendi_exe_adi() == "derstakipim.exe" and sr.korumali_mi("derstakipim.exe")
    assert not sr.hedef_ad_dogrula("DersTakipim.exe")[0]
    monkeypatch.setattr(sys, "executable", "")
    assert not sr.korumali_mi("") and sr.hedef_ad_dogrula("oyunum.exe")[0]


@pytest.mark.parametrize("ad", ["chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "discord.exe",
                                "teams.exe", "whatsapp.exe", "telegram.exe", "zoom.exe", "code.exe", "devenv.exe",
                                "pycharm64.exe", "PyCharm.exe"])
def test_riskli_program_onayli_uyari(ad):
    assert sr.riskli_mi(ad) and not sr.korumali_mi(ad)
    c = _motor()
    sorulan = []
    ok, mesaj = c.motor.hedef_ekle(ad)                                      # onay yolu yok: eklenmez
    assert not ok and mesaj == "Bu program ders için de gerekebilir; emin misin?" and ad.lower() not in c.motor.hedefler()
    ok, _ = c.motor.hedef_ekle(ad, onay_f=lambda u: sorulan.append(u) or False)
    assert not ok and sorulan == ["Bu program ders için de gerekebilir; emin misin?"] and ad.lower() not in c.motor.hedefler()
    ok, _ = c.motor.hedef_ekle(ad, onay_f=lambda u: True)
    assert ok and ad.lower() in c.motor.hedefler()
    assert not sr.riskli_mi("oyunum.exe") and not sr.riskli_mi("steam.exe")


def test_ayar_bolumu_riskli_programda_onay_sorar(app):
    from eklentiler.oyun_engelleyici.arayuz import AyarBolumu
    c = _motor()
    d = EngelDenetleyici(c.motor)
    w = AyarBolumu(c.motor, d)
    sorulan = []
    w.onay_iste = lambda u: sorulan.append(u) or False
    w.txt_ekle.setText("chrome.exe")
    w.btn_ekle.click()
    assert sorulan and "chrome.exe" not in c.motor.hedefler() and "eklenmedi" in w.lbl_mesaj.text()
    w.onay_iste = lambda u: True
    w.btn_ekle.click()
    assert "chrome.exe" in c.motor.hedefler()
    d.durdur()


# ============================================================================ C3: surecler
class _Kernel:
    def __init__(self):
        self.sonlandirilan = []

    def OpenProcess(self, *a):
        return 55

    def TerminateProcess(self, h, kod):
        self.sonlandirilan.append(h)
        return 1

    def CloseHandle(self, h):
        return 1


def _win32(ad):
    w = object.__new__(sr._Win32)
    w.k = _Kernel()
    w._goruntu_adi = lambda h: ad
    w._tam_yol = lambda h: ("C:\\Oyunlar\\" + ad) if ad else None     # guvenlik 8: kapat yolu tam yoldan okur
    return w


def test_goruntu_adi_okunamazsa_surec_atlanir():
    w = _win32(None)
    assert w.kapat(300, "steam.exe") == sr.YOK and w.k.sonlandirilan == []
    w = _win32("notepad.exe")
    assert w.kapat(300, "steam.exe") == sr.YOK and w.k.sonlandirilan == []
    w = _win32("steam.exe")
    assert w.kapat(300, "steam.exe") == sr.KAPATILDI and w.k.sonlandirilan == [55]


def test_taskkill_pid_ile_birlikte_ad_suzgeci():
    cagrilar = []

    def calistir(arg, **k):
        cagrilar.append((arg, k))
        if "tasklist" in arg[0]:                                     # guvenlik 8: kapatma tasklist ile dogrulanir
            return SimpleNamespace(returncode=0, stdout="INFO: No tasks are running which match the specified criteria.")
        return SimpleNamespace(returncode=0, stdout="SUCCESS: The process with PID 1234 has been terminated.")
    assert sr.taskkill_kapat(1234, "Steam.EXE", calistir=calistir, bekle=lambda s: None) == sr.KAPATILDI
    arg, k = cagrilar[0]
    assert arg == [sistem_araci("taskkill"), "/PID", "1234", "/FI", "IMAGENAME eq steam.exe", "/F"] and k["shell"] is False
    assert sr.taskkill_kapat(1, "steam.exe", calistir=lambda a, **k: SimpleNamespace(returncode=128, stdout="")) == sr.YOK
    sayi = len(cagrilar)
    assert sr.taskkill_kapat(1234, 'x.exe" /F', calistir=calistir) == sr.HATA and len(cagrilar) == sayi    # ad dogrulanir


def test_tasklist_yedegi_username_bossa_kullanilmaz(monkeypatch):
    cagrilar = []
    monkeypatch.setenv("USERNAME", "")
    assert sr.tasklist_listele(None, calistir=lambda *a, **k: cagrilar.append(1)) == [] and cagrilar == []
    monkeypatch.delenv("USERNAME")
    assert sr.tasklist_listele(None, calistir=lambda *a, **k: cagrilar.append(1)) == [] and cagrilar == []
    monkeypatch.setenv("USERNAME", "ogrenci")
    arglar = []

    def calistir(arg, **k):
        arglar.append(arg)
        return SimpleNamespace(returncode=0, stdout='"Steam.exe","12","Console","1","1 K"\n')
    assert sr.tasklist_listele(None, calistir=calistir) == [(12, "steam.exe")]
    assert arglar[0][-2:] == ["/FI", "USERNAME eq ogrenci"]


# ============================================================================ D1: yedek reparse noktalari
def _kavsak(link, hedef):
    try:
        os.symlink(hedef, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        return subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(hedef)], capture_output=True).returncode == 0
    return False


def test_yedek_kavsak_ve_reparse_noktalarini_atlar(tmp_path):
    disarda = tmp_path / "disarda"
    disarda.mkdir()
    (disarda / "gizli.txt").write_text("proje disi", encoding="utf-8")
    kok = tmp_path / "proje"
    kok.mkdir()
    (kok / "a.txt").write_text("1", encoding="utf-8")
    if not _kavsak(kok / "kavsak", disarda):
        pytest.skip("kavşak/sembolik bağlantı oluşturulamadı")
    s = y.yedekle(kok, tmp_path / "yedek", simdi=datetime(2026, 12, 2, 10, 0, 0))
    d = tmp_path / "yedek" / "otomatik_20261202-100000"
    assert (d / "a.txt").is_file() and not (d / "kavsak").exists()
    assert str(kok / "kavsak") in s["atlanan"]
    assert (disarda / "gizli.txt").read_text(encoding="utf-8") == "proje disi"          # hedefe dokunulmadi


def test_reparse_nokta_ayirimi(tmp_path, monkeypatch):
    f = tmp_path / "x.txt"
    f.write_text("1")

    def sahte(nitelik, etiket=0):
        return lambda p, **k: SimpleNamespace(st_file_attributes=nitelik, st_reparse_tag=etiket, st_mode=0o100644)
    gercek = os.lstat
    monkeypatch.setattr(y.os, "lstat", sahte(0x400, 0xA0000003))                         # mount point / kavsak
    assert y._yonlendirme_mi(f) is True
    monkeypatch.setattr(y.os, "lstat", sahte(0x400, 0xA000000C))                         # sembolik baglanti
    assert y._yonlendirme_mi(f) is True
    monkeypatch.setattr(y.os, "lstat", sahte(0x400 | 0x20, 0))                           # bilinmeyen reparse
    assert y._yonlendirme_mi(f) is True
    monkeypatch.setattr(y.os, "lstat", sahte(0x400, 0x9000701A))                         # OneDrive yer tutucusu: normal dosya
    assert y._yonlendirme_mi(f) is False
    monkeypatch.setattr(y.os, "lstat", sahte(0x20))                                      # duz dosya
    assert y._yonlendirme_mi(f) is False
    monkeypatch.setattr(y.os, "lstat", gercek)
    assert y._yonlendirme_mi(tmp_path / "yok") is False
