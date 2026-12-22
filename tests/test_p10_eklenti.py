"""P10 eklenti altyapisi: olay yolu, durum API, kilit saglayicilari, eklenti yukleyici, kenar cubugu/ayar/yuva kaydi,
gun_tamamlandi gunde bir kez, ornek eklentilerin islevsizligi."""
import ast
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sayac_yardimci import tik

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

from core import eklenti_yukleyici as ey
from core import kilit_saglayicilari as kl
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import ANAHTARLAR, DurumAPI, HEDEF_ANAHTARLARI, KILIT_ANAHTARLARI
from database.db import Database
from database.migrations import migrate
from services.cekirdek_olaylari import GunIzleyici, HedefOlaylari
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"
KOK = Path(__file__).resolve().parent.parent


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
    ey.etkin_yukleyici_ayarla(None)


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    c = s.courses.create("Kimya", "#38bdf8")
    s._ders = c["id"] if isinstance(c, dict) else c
    s.breaks.add_earned(0, 900, reason="work")
    return s


def _eklenti(klasor, ad, kod):
    d = klasor / ad
    d.mkdir(parents=True)
    (d / "__init__.py").write_text(kod, encoding="utf-8")


class _Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


# ----------------------------------------------------------------------------- olay yolu
def test_olay_yolu_hata_yalitimi():
    yol = oy.OlayYolu()
    gelen = []
    yol.abone_ol("x", lambda y: 1 / 0, sahip="bozuk")
    yol.abone_ol("x", lambda y: gelen.append(y["a"]))
    assert yol.yayinla("x", {"a": 1}) == 1           # hata disari sizmadi, ikinci dinleyici calisti
    assert gelen == [1]
    h = yol.sahip_hatalari("bozuk")
    assert len(h) == 1 and "ZeroDivisionError" in h[0]["hata"] and h[0]["olay"] == "x"


def test_olay_yolu_kopya_tekil_abonelik_ve_iptal():
    yol = oy.OlayYolu()
    gelen = []

    def degistiren(y):
        y["a"] = 99

    def f(y):
        gelen.append(y["a"])
    yol.abone_ol("x", degistiren)
    yol.abone_ol("x", f)
    yol.abone_ol("x", f)                                # ikinci kez eklenmez
    yol.yayinla("x", {"a": 1})
    assert gelen == [1] and yol.dinleyici_sayisi("x") == 2
    yol.abonelikten_cik("x", f)
    yol.abone_ol("y", f, sahip="e")
    yol.sahibin_aboneliklerini_kaldir("e")
    assert yol.dinleyici_sayisi("x") == 1 and yol.dinleyici_sayisi("y") == 0
    assert yol.yayinla("bilinmeyen") == 0


def test_standart_olaylar_ve_mod_gecisleri():
    assert len(oy.STANDART_OLAYLAR) == 19        # 17 çekirdek + koc_onerisi (Koç) + uygulama_engellendi (Oyun engelleyici)
    g = oy.mod_gecisi_olaylari
    assert [a for a, _ in g("CALISMA", "MOLA", sure_sn=600)] == [oy.MOLA_BASLADI]
    assert [a for a, _ in g("MOLA", "ASIM")] == [oy.MOLA_BITTI, oy.ASIM_BASLADI]
    assert g("ASIM", "CALISMA", asim_sn=40)[0] == (oy.ASIM_BITTI, {"ders_id": None, "asim_sn": 40})
    assert [a for a, _ in g("CALISMA", "DURAKLAMA")] == [oy.OTURUM_DURAKLATILDI]
    assert g("IHTIYAC", "CALISMA")[0][1]["tur"] == "ihtiyac"
    assert g("BOS", "BOS") == []


def test_ana_sayfa_olaylari_yayinlar(servis, app, monkeypatch):
    from ui.pages.main_page import MainPage
    gelen = []
    for ad in oy.STANDART_OLAYLAR:
        oy.abone_ol(ad, lambda y, ad=ad: gelen.append((ad, y)))
    page = MainPage(servis)
    page.timer.stop()
    page.current_course_id = servis._ders
    page._start_session()
    sid = page.active_session["id"]
    page._pause_session()
    page._resume_session()
    page._use_break()
    page._break_remaining = 0
    page._makine.kaydirma += 1
    tik(page)                                       # mola doldu -> asim
    page._makine.kaydirma += 30
    tik(page)
    page._resume_session()                             # asim biter, ceza yazilir
    page._handle_camera_event("phone_seen")
    servis.clock.advance(60)
    page._stop_session()
    adlar = [a for a, _ in gelen]
    for beklenen in ("oturum_basladi", "oturum_duraklatildi", "mola_basladi", "mola_bitti", "asim_basladi",
                     "ceza_yazildi", "asim_bitti", "kamera_olayi", "oturum_bitti"):
        assert beklenen in adlar, beklenen
    yuk = dict(gelen)
    assert yuk["oturum_basladi"]["oturum_id"] == sid and yuk["oturum_basladi"]["ders_id"] == servis._ders
    assert yuk["oturum_bitti"]["oturum_id"] == sid and "net_sn" in yuk["oturum_bitti"]
    assert yuk["mola_basladi"]["tur"] == "mola" and yuk["mola_basladi"]["sure_sn"] == 900
    assert yuk["ceza_yazildi"]["neden"] == "asim" and yuk["ceza_yazildi"]["sn"] >= 30
    assert yuk["kamera_olayi"]["olay"] == "phone_seen"
    assert all("zaman" in y for _, y in gelen)


def test_dinleyici_hatasi_uygulamayi_durdurmaz(servis, app):
    from ui.pages.main_page import MainPage
    oy.abone_ol(oy.OTURUM_BASLADI, lambda y: (_ for _ in ()).throw(RuntimeError("bozuk")), sahip="kotu")
    page = MainPage(servis)
    page.timer.stop()
    page.current_course_id = servis._ders
    page._start_session()
    assert page.active_session
    assert oy.varsayilan().sahip_hatalari("kotu")


# ----------------------------------------------------------------------------- gun_tamamlandi / cekirdek
def test_gun_tamamlandi_gunde_bir_kez_ve_kalici():
    ayar = _Ayar()
    yol = oy.OlayYolu()
    gelen = []
    yol.abone_ol(oy.GUN_TAMAMLANDI, lambda y: gelen.append(("tamam", y["tarih"])))
    yol.abone_ol(oy.CEKIRDEK_TUTULDU, lambda y: gelen.append(("cekirdek", y["tarih"])))
    h = HedefOlaylari(None, ayar, yol)

    def oz(t, yapilan, hedef=60):
        return {"tarih": t, "yapilan_dk": yapilan, "hedef_dk": hedef, "etkin_dk": hedef, "cekirdek_dk": 30,
                "cekirdek_tuttu": yapilan >= 30}
    h.denetle(oz("2026-12-01", 10))
    h.denetle(oz("2026-12-01", 35))
    h.denetle(oz("2026-12-01", 61))
    h.denetle(oz("2026-12-01", 90))
    HedefOlaylari(None, ayar, yol).denetle(oz("2026-12-01", 95))   # yeniden acilis: tekrar yok
    h.denetle(oz("2026-12-02", 70))
    assert gelen == [("cekirdek", "2026-12-01"), ("tamam", "2026-12-01"), ("cekirdek", "2026-12-02"),
                     ("tamam", "2026-12-02")]


def test_gun_tamamlandi_uctan_uca_oturumla(servis, app):
    from ui.main_window import MainWindow
    servis.settings.set("work.daily_goal_minutes", 30)       # plansiz gun: ust sinir 30 dk -> hedef 30
    gelen = []
    oy.abone_ol(oy.GUN_TAMAMLANDI, gelen.append)
    w = MainWindow(servis)
    ana = w.pages[ANA]
    ana.timer.stop()
    hedef = ana.hedef_seridi.ozet["hedef_dk"]
    assert hedef == 30
    for _ in range(2):
        ana.current_course_id = servis._ders
        ana._start_session()
        servis.clock.advance(31 * 60)
        ana._stop_session()
    w._periyodik_denetim()
    assert len(gelen) == 1 and gelen[0]["etkin_dk"] == 30 and gelen[0]["yapilan_dk"] >= 30
    w.close()


def test_gun_izleyici():
    gun = ["2026-12-01"]
    yol = oy.OlayYolu()
    gelen = []
    yol.abone_ol(oy.GUN_DEGISTI, gelen.append)
    g = GunIzleyici(None, yol, bugun_f=lambda: gun[0])
    assert not g.denetle() and not g.denetle()
    gun[0] = "2026-12-02"
    assert g.denetle()
    assert [(x["onceki"], x["yeni"]) for x in gelen] == [("2026-12-01", "2026-12-02")]


# ----------------------------------------------------------------------------- kilit saglayicilari
def test_kilit_koordinatoru_seviye_ve_hata_yalitimi(monkeypatch):
    monkeypatch.setattr(kl, "SAGLAYICILAR", [])
    yol = oy.OlayYolu()
    siki = kl.saglayici_kaydet(kl.KayitTutanSaglayici(seviyeler=("siki",)))
    her = kl.saglayici_kaydet(kl.KayitTutanSaglayici())

    class Bozuk(kl.KisitlamaSaglayici):
        def etkinlestir(self, neden):
            raise RuntimeError("bozuk")
    kl.saglayici_kaydet(Bozuk(), sahip="e1")
    with pytest.raises(TypeError):
        kl.saglayici_kaydet(object())
    k = kl.KilitKoordinatoru(yol).bagla()
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "orta"})
    assert siki.kayitlar == [("devre_disi_birak", None)] and her.kayitlar == [("etkinlestir", "s")]
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "siki"})
    assert siki.durum() == {"etkin": True, "neden": "s"}
    yol.yayinla(oy.GUN_TAMAMLANDI, {"tarih": "x"})
    assert siki.durum()["etkin"] and her.durum()["etkin"]           # Yuksek: gun_tamamlandi birakmaz (E3)
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": False, "sebep": "", "seviye": "siki"})
    assert not siki.durum()["etkin"] and not her.durum()["etkin"]   # birakma kilit durumuna bagli
    # Orta seviyede mevcut davranis: gun_tamamlandi birakir
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "orta"})
    assert her.durum()["etkin"]
    yol.yayinla(oy.GUN_TAMAMLANDI, {"tarih": "x"})
    assert not her.durum()["etkin"]
    assert k.hatalar and k.hatalar[0]["sahip"] == "e1"
    k.kes()
    assert yol.dinleyici_sayisi(oy.KILIT_DEGISTI) == 0


def test_ana_sayfa_kilit_degisti_yayinlar(servis, app):
    from ui.pages.main_page import MainPage
    gelen = []
    oy.abone_ol(oy.KILIT_DEGISTI, gelen.append)
    page = MainPage(servis)
    page.timer.stop()
    page._update_buttons()
    assert len(gelen) == 1 and set(gelen[0]) >= {"kilitli", "sebep", "seviye", "kalan_sn"}


# ----------------------------------------------------------------------------- durum API
def test_durum_api_anahtar_seti_sabit(servis, app):
    api = DurumAPI(servis)
    o = api.ozet()
    assert tuple(o) == ANAHTARLAR
    assert tuple(o["hedef"]) == HEDEF_ANAHTARLARI and tuple(o["kilit"]) == KILIT_ANAHTARLARI
    assert set(o["seri"]) == {"gun", "bugun_tuttu", "dondurma_kullanildi"}
    assert set(o["son_7_gun"]) == {"gun_sayisi", "toplam_dk", "aktif_gun", "ortalama_dk", "gunler"}
    assert len(o["son_14_gun"]["gunler"]) == 14 and o["mod"] == "bos" and o["aktif_ders"] is None


def test_durum_api_bozuk_kaynakta_da_anahtarlar_var():
    class Bozuk:
        db = None
        settings = None
        courses = None
    o = DurumAPI(Bozuk(), program=lambda: (_ for _ in ()).throw(RuntimeError("yok"))).ozet()
    assert tuple(o) == ANAHTARLAR and o["hedef"] is None and o["mod"] == "bos"


def test_durum_api_canli_oturum(servis, app, monkeypatch):
    from ui.dialogs import niyet_dialog
    from ui.pages.main_page import MainPage
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda *a, **k: {"konu": "mol", "hedef_dk": 25,
                                                                       "eger_ise": None, "hizli": False})
    page = MainPage(servis)
    page.timer.stop()
    page.current_course_id = servis._ders
    page._start_session()
    kok = DurumAPI(servis, ana_sayfa=lambda: page)
    o = kok.ozet()
    assert o["mod"] == "calisma" and o["aktif_ders"]["ad"] == "Kimya"
    assert o["niyet"] == {"konu": "", "hedef_dk": 25, "eger_ise": None}        # serbest metin (konu): izin gerekir
    assert kok.izinli({"kisisel_notlar"}).ozet()["niyet"]["konu"] == "mol"


def test_durum_api_kisisel_notlar_yalniz_izinle(servis):
    from services.kapanis_servisi import KapanisServisi
    gizli = "GIZLI-NOT-METNI-123"
    KapanisServisi.servislerden(servis).kapanis_kaydet("2026-12-01", bitti=["Kimya"], zor_metin=gizli, ruh_hali=4)
    api = DurumAPI(servis)
    o = api.ozet()
    assert o["son_kapanis"]["tarih"] == "2026-12-01" and o["son_kapanis"]["notlar"] is None
    assert gizli not in repr(o)
    izinli = api.izinli({"kisisel_notlar"}).ozet()
    assert gizli in izinli["son_kapanis"]["notlar"]["zorluk"]
    assert tuple(izinli) == ANAHTARLAR


# ----------------------------------------------------------------------------- eklenti yukleyici
IYI = '''EKLENTI = {"ad": "Iyi", "surum": "1", "aciklama": "a", "izinler": []}
def kur(baglam):
    baglam.olay_yolu.abone_ol("oturum_basladi", lambda y: None)
    baglam.ayarlar.set("x", 1)
'''
KAPALI = '''import builtins
builtins._p10_kapali_calisti = True
EKLENTI = {"ad": "Kapali", "surum": "1", "aciklama": "a", "izinler": []}
def kur(baglam):
    pass
'''
HATALI = '''EKLENTI = {"ad": "Hatali", "surum": "1", "aciklama": "a", "izinler": []}
def kur(baglam):
    baglam.olay_yolu.abone_ol("oturum_basladi", lambda y: None)
    baglam.kenar_sayfasi_kaydet("HataliSayfa", lambda s, p: None)
    raise RuntimeError("kur patladi")
'''
SOZDIZIMI = 'EKLENTI = {"ad": "S", "surum": "1", "aciklama": "a", "izinler": []}\ndef kur(baglam:\n'
GECERSIZ = 'def kur(baglam):\n    pass\n'
IMPORT_HATA = ('EKLENTI = {"ad": "I", "surum": "1", "aciklama": "a", "izinler": []}\n'
               'raise RuntimeError("ice aktarma patladi")\n')
IZINLI = '''EKLENTI = {"ad": "Izinli", "surum": "1", "aciklama": "a", "izinler": ["kisisel_notlar"]}
def kur(baglam):
    baglam.servis_kaydet("izinli_api", baglam.durum_api)
'''
DINLEYICI_BOZUK = '''EKLENTI = {"ad": "D", "surum": "1", "aciklama": "a", "izinler": []}
def kur(baglam):
    def f(y):
        raise ValueError("dinleyici bozuk")
    baglam.olay_yolu.abone_ol("uygulama_acildi", f)
'''


@pytest.fixture
def eklenti_klasoru(tmp_path):
    k = tmp_path / "eklentiler_t"
    for ad, kod in (("iyi", IYI), ("kapali", KAPALI), ("hatali", HATALI), ("sozdizimi", SOZDIZIMI),
                    ("gecersiz", GECERSIZ), ("izinli", IZINLI), ("dinleyici", DINLEYICI_BOZUK),
                    ("importhata", IMPORT_HATA)):
        _eklenti(k, ad, kod)
    yield k
    for m in [m for m in sys.modules if m.startswith("_eklenti_")]:
        sys.modules.pop(m, None)


def test_eklenti_yukleme_kapali_hatali_izin(eklenti_klasoru, monkeypatch):
    from ui import kenar_sayfalari as ks
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    ayar = _Ayar()
    for ad in ("iyi", "hatali", "sozdizimi", "izinli", "dinleyici", "importhata"):
        ayar[f"eklentiler.{ad}.etkin"] = True
    yol = oy.OlayYolu()
    y = ey.EklentiYukleyici(ayarlar=ayar, klasor=eklenti_klasoru, yol=yol)
    b = {x.kimlik: x for x in y.yukle_hepsi()}
    assert b["iyi"].durum == ey.YUKLENDI and ayar["eklenti.iyi.x"] == 1
    assert b["kapali"].durum == ey.KAPALI and not hasattr(__import__("builtins"), "_p10_kapali_calisti")
    assert b["hatali"].durum == ey.HATA and "kur patladi" in b["hatali"].hata
    assert b["sozdizimi"].durum == ey.GECERSIZ and "SyntaxError" in b["sozdizimi"].hata   # kod calistirilmadan
    assert b["importhata"].durum == ey.HATA and "ice aktarma patladi" in b["importhata"].hata
    assert b["gecersiz"].durum == ey.GECERSIZ
    assert b["izinli"].durum == ey.IZIN_BEKLIYOR
    # hatali eklentinin kayitlari geri alindi; iyi eklentininki duruyor
    assert yol.dinleyici_sayisi("oturum_basladi") == 1 and ks.KENAR_SAYFALARI == []
    yol.yayinla("uygulama_acildi")
    assert any("dinleyici bozuk" in h for h in y.hatalar("dinleyici"))
    assert y.hatalar("hatali") and y.hatalar("iyi") == []


def test_izin_onayi_ve_durum_api_izni(eklenti_klasoru, servis):
    ayar = _Ayar({"eklentiler.izinli.etkin": True})
    y = ey.EklentiYukleyici(ayarlar=ayar, klasor=eklenti_klasoru, yol=oy.OlayYolu())
    y.tara()
    assert y.yukle("izinli", DurumAPI(servis)).durum == ey.IZIN_BEKLIYOR and y.servisler.al("izinli_api") is None
    y.izinleri_onayla("izinli", ["kisisel_notlar"])
    assert y.yukle("izinli", DurumAPI(servis)).durum == ey.YUKLENDI
    assert y.servisler.al("izinli_api").izinler == {"kisisel_notlar"}
    ayar["eklentiler.iyi.etkin"] = True
    y.yukle("iyi", DurumAPI(servis))
    assert y.bilgiler["iyi"].durum == ey.YUKLENDI
    y.kaldir_hepsi()
    assert y.servisler.al("izinli_api") is None


def test_ayarlar_eklentiler_bolumu_izin_onayi(eklenti_klasoru, servis, app):
    from ui.eklenti_ayarlari import EklentilerBolumu
    y = ey.EklentiYukleyici(ayarlar=servis.settings, klasor=eklenti_klasoru, yol=oy.OlayYolu())
    y.tara()
    bolum = EklentilerBolumu(servis, y)
    satir = bolum.satirlar["izinli"]
    assert "Günlük kapanış notlarının" in satir.lbl_izinler.text() and not satir.chk_etkin.isChecked()
    satir.izin_onayi_iste = lambda: False
    satir.chk_etkin.setChecked(True)
    assert not satir.chk_etkin.isChecked() and not y.etkin_mi("izinli")
    satir.izin_onayi_iste = lambda: True
    satir.chk_etkin.setChecked(True)
    assert y.etkin_mi("izinli") and y.onayli_izinler("izinli") == {"kisisel_notlar"}
    servis.settings.set("eklentiler.hatali.etkin", True)
    y.yukle("hatali")
    bolum.satirlar["hatali"].yenile()
    assert "kur patladi" in bolum.satirlar["hatali"].lbl_hata.text()
    assert not bolum.satirlar["hatali"].lbl_hata.isHidden()
    assert not bolum.satirlar["gecersiz"].chk_etkin.isEnabled()


# ----------------------------------------------------------------------------- kenar cubugu / ayar / yuva kaydi
ESKI_SIRA = ["Ana Menü", "Dersler", "Program", "Molalar", "Takvim", "Günlük Kayıt Defteri", "İstatistikler",
             "Haftam", "Kamera", "Bildirimler", "Koç", "Ayarlar"]      # Koç: her zaman gorunen kapi (ui/koc_kapisi)


def test_kenar_cubugu_kayittan_cekirdek_sirasi_ayni(servis, app):
    from ui.main_window import MainWindow
    w = MainWindow(servis)
    w.pages[ANA].timer.stop()
    assert [w.sidebar.item(i).text() for i in range(w.sidebar.count())] == ESKI_SIRA == list(w.pages)
    w.close()


def test_eklenti_sayfasi_ayar_bolumu_ve_yuva(servis, app, monkeypatch):
    from ui import ayar_bolumleri as ab, kenar_sayfalari as ks
    from ui.main_window import MainWindow
    from ui.pages.ana import yuvalar as yv
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    monkeypatch.setattr(yv, "UST_YUVA", [])
    ks.kenar_sayfasi_kaydet("Deneme", lambda s, p: QLabel("deneme-sayfa"), sahip="x")
    ks.kenar_sayfasi_kaydet("Bozuk", lambda s, p: 1 / 0, sahip="x")
    ab.ayar_bolumu_kaydet("deneme", "Deneme bölümü", lambda s: QLabel("deneme-ayar"))
    ab.ayar_bolumu_kaydet("bozuk", "Bozuk bölüm", lambda s: 1 / 0)
    yv.ust_yuva_kaydet(lambda sayfa: QLabel("deneme-yuva"), sira=30)
    try:
        w = MainWindow(servis)
        w.pages[ANA].timer.stop()
        adlar = list(w.pages)
        assert adlar.index("Deneme") == adlar.index("Ayarlar") - 1 and "Bozuk" not in adlar
        assert "ZeroDivisionError" in w.sayfa_hatalari["Bozuk"]
        ayarlar = w.pages["Ayarlar"]
        assert "eklentiler" in ayarlar.bolumler and "deneme" in ayarlar.bolumler and "bozuk" in ayarlar.bolum_hatalari
        assert ayarlar.tema_secici and ayarlar.goal_spin.value() == 240        # eski ayarlar yerinde
        ana = w.pages[ANA]
        metinler = [x.text() for x in ana._ust_ogeler if isinstance(x, QLabel)]
        assert metinler == ["deneme-yuva"] and ana._ust_ogeler[-1].text() == "deneme-yuva"   # eklenti cekirdekten sonra
        assert ana._ders_alti_ogeler == [ana.oneri_karti]                                   # oneri ders secicinin altinda
        w.close()
    finally:
        ab.AYAR_BOLUMLERI[:] = [b for b in ab.AYAR_BOLUMLERI if b.anahtar not in ("deneme", "bozuk")]


def test_baglam_kayitlari_geri_alinir(servis, monkeypatch):
    from ui import ayar_bolumleri as ab, kenar_sayfalari as ks
    from ui.pages.ana import yuvalar as yv
    monkeypatch.setattr(ks, "KENAR_SAYFALARI", [])
    monkeypatch.setattr(yv, "UST_YUVA", [])
    monkeypatch.setattr(yv, "YAN_YUVA", [])
    monkeypatch.setattr(kl, "SAGLAYICILAR", [])
    b = ey.EklentiBilgisi(kimlik="t", yol=Path("."))
    yol = oy.OlayYolu()
    g = ey.EklentiBaglami(b, yol, None, ey.ServisKaydi(), _Ayar(), servis.db)
    g.kenar_sayfasi_kaydet("S", lambda s, p: None)
    g.ust_yuva_kaydet(lambda s: None)
    g.yan_yuva_kaydet(lambda s: None)
    g.ayar_bolumu_kaydet("a", "A", lambda s: None)
    g.kilit_saglayici_kaydet(kl.KayitTutanSaglayici())
    g.olay_yolu.abone_ol("x", lambda y: None)
    g.ek_sema_kaydet("CREATE TABLE IF NOT EXISTS ek_t_deneme(id INTEGER PRIMARY KEY);")
    assert servis.db.conn.execute("SELECT 1 FROM sqlite_master WHERE name='ek_t_deneme'").fetchone()
    assert ks.KENAR_SAYFALARI and yv.UST_YUVA and yv.YAN_YUVA and kl.SAGLAYICILAR
    assert any(x.anahtar == "t.a" for x in ab.AYAR_BOLUMLERI)
    g.geri_al()
    assert not ks.KENAR_SAYFALARI and not yv.UST_YUVA and not yv.YAN_YUVA and not kl.SAGLAYICILAR
    assert not any(x.anahtar == "t.a" for x in ab.AYAR_BOLUMLERI) and yol.dinleyici_sayisi("x") == 0
    from database import ekler
    assert "CREATE TABLE IF NOT EXISTS ek_t_deneme(id INTEGER PRIMARY KEY);" not in ekler.EK_SEMALAR   # geri alindi


def test_uygulama_acildi_ve_kapaniyor(servis, app):
    from ui.main_window import MainWindow
    gelen = []
    oy.abone_ol(oy.UYGULAMA_ACILDI, lambda y: gelen.append("acildi"))
    oy.abone_ol(oy.UYGULAMA_KAPANIYOR, lambda y: gelen.append("kapaniyor"))
    w = MainWindow(servis)
    w.pages[ANA].timer.stop()
    w.close()
    w.close()
    assert gelen == ["acildi", "kapaniyor"]
    assert oy.varsayilan().dinleyici_sayisi(oy.SEVIYE_DEGISTI) == 0        # pencere aboneligi kaldirildi


# ----------------------------------------------------------------------------- ornek eklentiler
ORNEKLER = ("_ornek_uygulama_engelleyici", "_ornek_asistan")


def test_ornekler_varsayilan_kapali_ve_onekli(servis):
    y = ey.EklentiYukleyici(ayarlar=servis.settings, yol=oy.OlayYolu())
    b = {x.kimlik: x for x in y.yukle_hepsi()}
    for ad in ORNEKLER:
        assert ad.startswith("_") and b[ad].durum == ey.KAPALI and b[ad].ornek_mi()
    assert b["_ornek_uygulama_engelleyici"].izinler == ["surec_izleme"]
    assert b["_ornek_asistan"].izinler == ["ag_erisimi"]


def test_ornekler_etkinken_surec_ve_ag_cagrisi_yok(servis, app, monkeypatch):
    import http.client
    import socket
    import subprocess
    import urllib.request
    from ui.main_window import MainWindow
    cagrilar = []

    def yasak(ad):
        def f(*a, **k):
            cagrilar.append(ad)
            raise AssertionError(f"yasak cagri: {ad}")
        return f
    monkeypatch.setattr(subprocess, "Popen", yasak("Popen"))
    monkeypatch.setattr(subprocess, "run", yasak("run"))
    monkeypatch.setattr(os, "system", yasak("system"))
    if hasattr(os, "startfile"):
        monkeypatch.setattr(os, "startfile", yasak("startfile"))
    monkeypatch.setattr(socket.socket, "connect", yasak("connect"))
    monkeypatch.setattr(socket, "create_connection", yasak("create_connection"))
    monkeypatch.setattr(urllib.request, "urlopen", yasak("urlopen"))
    monkeypatch.setattr(http.client.HTTPConnection, "request", yasak("http"))
    st = servis.settings
    st.set("eklentiler._ornek_uygulama_engelleyici.etkin", True)
    st.set("eklentiler._ornek_uygulama_engelleyici.onayli_izinler", ["surec_izleme"])
    st.set("eklentiler._ornek_asistan.etkin", True)
    st.set("eklentiler._ornek_asistan.onayli_izinler", ["ag_erisimi"])
    w = MainWindow(servis)
    w.pages[ANA].timer.stop()
    try:
        assert w.eklentiler.bilgiler["_ornek_uygulama_engelleyici"].durum == ey.YUKLENDI
        assert w.eklentiler.bilgiler["_ornek_asistan"].durum == ey.YUKLENDI
        assert "Asistan" in w.pages and list(w.pages).index("Asistan") == len(w.pages) - 2
        asistan = w.pages["Asistan"]
        assert "Bugünkü hedef" in asistan.baglam_etiketi.text()
        eng = w.eklentiler.servisler.al("ornek_uygulama_engelleyici")
        w.olay_yolu.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "orta"})
        assert not eng.durum()["etkin"]                                  # yalniz Yuksek seviyede
        w.olay_yolu.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "siki"})
        assert eng.durum() == {"etkin": True, "neden": "s"}
        w.olay_yolu.yayinla(oy.GUN_TAMAMLANDI, {"tarih": "2026-12-01", "yapilan_dk": 1, "etkin_dk": 1})
        assert eng.durum()["etkin"]                                      # Yuksek: birakma kilit durumuna bagli (E3)
        w.olay_yolu.yayinla(oy.KILIT_DEGISTI, {"kilitli": False, "sebep": "", "seviye": "siki", "kalan_sn": 0})
        assert not eng.durum()["etkin"]
        ana = w.pages[ANA]
        ana.current_course_id = servis._ders
        ana._start_session()
        ana._stop_session()
        assert w.eklentiler.hatalar("_ornek_asistan") == [] and w.eklentiler.hatalar("_ornek_uygulama_engelleyici") == []
    finally:
        w.close()
    assert cagrilar == []
    assert "Asistan" not in [k.ad for k in __import__("ui.kenar_sayfalari", fromlist=["x"]).KENAR_SAYFALARI]
    assert not any(isinstance(s, sys.modules["eklentiler._ornek_uygulama_engelleyici"].OrnekEngelleyici)
                   for s in kl.SAGLAYICILAR)


