"""Son kalite turu: otomatik baslatma/tepsi, P9 (Haftam + Ayarlar dogrulama), test hizi.

Bulgularin hepsi duzeltildi; xfail kalmadi. Testler duzeltilmis davranisi dogrular. Gercek registry'ye yazilmaz,
gercek derslik.db'ye dokunulmaz (tmp_path)."""
import ctypes
import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from core import ayar_dogrulama as ad
from core import otomatik_baslatma as ob
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.haftalik_servis import HaftalikServis
from services.hedef_servisi import HedefServisi

TZ = timezone(timedelta(hours=3))
T0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=TZ)
KOK = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _modal_yok(monkeypatch):
    for a in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, a, staticmethod(lambda *x, **k: QMessageBox.Yes))


@pytest.fixture
def s(tmp_path, app):
    db = Database(str(tmp_path / "ks.db"))
    migrate(db)
    sv = ServiceContainer(db)
    sv.clock.set_fake(T0)
    yield sv
    db.close()


def _oturum(db, ders, gun, saat, dk):
    b = datetime.fromisoformat(f"{gun.isoformat()}T{saat}")
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders["id"], b.isoformat() + "+03:00", (b + timedelta(minutes=dk)).isoformat() + "+03:00", dk * 60))


# ====================================================================== A) otomatik baslatma / tepsi
@pytest.mark.skipif(sys.platform != "win32", reason="Windows'un kendi komut satiri ayristiricisi (CommandLineToArgvW)")
def test_run_degeri_turkce_ve_bosluklu_yolda_windows_gibi_uc_arguman_ayrisir(tmp_path):
    """Run degerini Windows'un kendi ayristiricisiyle (CommandLineToArgvW) boler: exe, betik, --arka-plan."""
    py = tmp_path / "Python 3.11 ğü" / "python.exe"
    py.parent.mkdir()
    py.write_bytes(b"")
    (py.parent / "pythonw.exe").write_bytes(b"")
    kok = Path(r"C:\Users\Örnek Kullanıcı\Belgeler\çalışma ğüşi\carbon kurulum")
    deger = ob.komut(kok, str(py))
    n = ctypes.c_int()
    fn = ctypes.windll.shell32.CommandLineToArgvW
    fn.restype = ctypes.POINTER(ctypes.c_wchar_p)
    argv = fn(deger, ctypes.byref(n))
    try:
        parcalar = [argv[i] for i in range(n.value)]
    finally:
        ctypes.windll.kernel32.LocalFree(argv)
    assert parcalar == [str(py.parent / "pythonw.exe"), str(kok / "baslat_sessiz.pyw"), "--arka-plan"]


class _Kayit:
    def __init__(self, d=None):
        self.d = d

    def oku(self):
        return self.d

    def yaz(self, x):
        self.d = x

    def sil(self):
        self.d = None


def test_senkron_yalniz_kendi_deger_adina_dokunur_eski_surum_kaydi_yok():
    """Eski 'cinlisayac - gelistirme' surumunun Run degeri yoktur (kodunda winreg yok); senkron yalniz DersTakipOpus
    adli degeri okur/yazar. Deger yoksa eklenir, baska deger adina dokunulmaz (sabit ad)."""
    assert ob.DEGER_ADI == "DersTakipOpus"
    k = _Kayit(None)
    assert ob.senkronla(True, k, KOK, r"C:\Python311\python.exe") == "eklendi"
    assert ob.senkronla(False, k) == "kaldirildi" and ob.senkronla(False, k) == "degisiklik yok"


def test_pythonw_yoksa_uyari_loglanir(tmp_path, caplog):
    py = tmp_path / "python.exe"
    py.write_bytes(b"")
    with caplog.at_level(logging.WARNING, logger="derstakip.otomatik_baslatma"):
        deger = ob.komut(KOK, str(py))
    assert "python.exe" in deger
    assert any("pythonw" in r.getMessage().lower() for r in caplog.records)


def test_tepsi_modunda_cikis_aboutToQuit_kapanis_kaydini_yazar(tmp_path, app):
    """Tepsi modunda (pencere gizli) tepsiden 'Cikis': closeEvent -> quit -> aboutToQuit -> kapanis_kaydi calisir ve
    aktif_durum'a SON canli an yazilir (app/main.py ile ayni baglanti)."""
    from database.ekler.aktif_durum import AktifDurumDeposu
    from ui.main_window import MainWindow
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    sv = ServiceContainer(db)
    sv.clock.set_fake(T0)
    c = sv.courses.create("Mat", "#38bdf8")
    sv.breaks.add_earned(0, 900, reason="work")
    w = MainWindow(sv)

    class SahteTepsi:
        kullanilabilir, simge = True, None

        def ilk_balon(self):
            return False

        def goster(self):
            pass

    w.tepsi = SahteTepsi()
    ana = w.pages["Ana Menü"]
    ana.current_course_id = c["id"] if isinstance(c, dict) else c
    ana._start_session()
    ilk = AktifDurumDeposu(db).oku()["guncelleme_ts"]
    sv.clock.advance(20)                                    # kalp atisi (15 sn) beklenmeden kapanis
    w.hide()
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(ana.kapanis_kaydi)
    QTimer.singleShot(0, w.cikis_yap)
    QTimer.singleShot(8000, app.quit)                       # bekci: takilirsa testi dondurmasin
    try:
        app.exec()
    finally:
        app.aboutToQuit.disconnect(ana.kapanis_kaydi)
        app.setQuitOnLastWindowClosed(True)
    son = AktifDurumDeposu(db).oku()["guncelleme_ts"]
    assert w._kapandi and son == pytest.approx((T0 + timedelta(seconds=20)).timestamp()) and son > ilk
    db.close()


# ====================================================================== B) P9 dogrulama
def test_dogrulayici_kenar_durumlari_gecer():
    assert ad.tam_sayi("1,0", 0, 10) == 1 and ad.tam_sayi(" 5 ", 0, 10) == 5
    for kotu in ("", None, "abc", "nan", "1.5", True, "0x10"):
        with pytest.raises(ValueError):
            ad.tam_sayi(kotu, 0, 10)
    with pytest.raises(ValueError):
        ad.ondalik("inf", 0.5, 3.0)
    for kotu in ("24:00", "7:00", "12:60", "", None, "12.30", "23:30:00"):
        with pytest.raises(ValueError):
            ad.saat_dogrula(kotu)
    for kotu in ("2027-02-30", "2027-6-19", "19.06.2027", "2027-13-01"):
        with pytest.raises(ValueError):
            ad.tarih_dogrula(kotu)
    assert ad.tarih_dogrula("  ") == "" and ad.sinav_geri_sayim("2026-12-02", date(2026, 12, 2)) == "TYT bugün"


def test_tam_sayi_sonsuz_deger_valueerror_verir():
    with pytest.raises(ValueError):
        ad.tam_sayi("1e999", 0, 10)


def test_saat_dogrula_ascii_disi_rakam_reddeder():
    with pytest.raises(ValueError):
        ad.saat_dogrula("0\u0663:3\u0660")


def test_yatis_penceresi_gun_baslangici_sifirken_gunduz_degildir():
    assert ad.yatis_penceresinde_mi(datetime(2026, 12, 2, 15, 0), "00:30", 0) is False


def test_yatis_saati_gun_baslangicina_esitse_tum_gun_pencere_olmaz():
    assert ad.yatis_penceresinde_mi(datetime(2026, 12, 2, 15, 0), "04:00", 4) is False


def test_yatis_penceresi_gece_yarisini_asar_ve_normal_durumda_dogru():
    f = ad.yatis_penceresinde_mi
    assert f(datetime(2026, 12, 2, 23, 59), "23:30", 4) and f(datetime(2026, 12, 3, 3, 59), "23:30", 4)
    assert not f(datetime(2026, 12, 3, 4, 0), "23:30", 4) and not f(datetime(2026, 12, 2, 23, 29), "23:30", 4)
    assert f(datetime(2026, 12, 3, 0, 30), "00:30", 4) and not f(datetime(2026, 12, 3, 0, 29), "00:30", 4)


def test_hafta_siniri_cekirdegin_altina_inmez_ve_plan_modunda_yok_sayilir(s):
    s.settings.set("hedef.cekirdek_dk", 30)
    hs = HedefServisi(s.db, s.settings, None, bugun_fonksiyonu=lambda: date(2026, 12, 1), clock=s.clock)
    pazartesi = date(2026, 12, 7)
    hf = HaftalikServis.servislerden(s)
    hf.hedef = hs
    hs.db.conn.execute('INSERT INTO hafta_ozeti(hafta_baslangic, secilen_hedef_dk, "not", ts) VALUES (?,?,NULL,?)',
                       (pazartesi.isoformat(), 10, "x"))
    hs.db.conn.commit()
    assert hs.hafta_siniri(pazartesi + timedelta(days=3)) == 10
    assert hs.hesapla(pazartesi, plan={1: 120})["etkin_dk"] == 30         # max(cekirdek, sinir)
    s.settings.set("hedef.mod", "plan")
    assert hs.hafta_siniri(pazartesi) is None


def test_hedef_onayla_cekirdek_altini_reddeder(s):
    hf = HaftalikServis.servislerden(s)
    assert hf._cekirdek_dk() == 30
    with pytest.raises(ValueError):
        hf.hedef_onayla(10)


def test_haftam_hata_mesaji_gorunur(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    p = HaftalikPage(s)
    assert p.hedef_kaydet(5000) is None
    assert p.lbl_onay.text() and not p.lbl_onay.isHidden()


def test_hedef_plandan_kucukse_hedefi_bitirmek_cekirdegi_de_tutar(s):
    class Prg:
        def etkin_plan(self, gun):
            return {1: 20}

        def canli_sn(self, gun):
            return {}

    gun = date(2026, 12, 1)
    ders = s.courses.create("Kimya", "#35C987", work_minutes=20)
    _oturum(s.db, ders, gun, "10:00:00", 20)
    hs = HedefServisi(s.db, s.settings, Prg(), bugun_fonksiyonu=lambda: gun, clock=s.clock)
    o = hs.hedef_ozeti(gun)
    assert o["hedef_dk"] == 20 and o["tamam"] is True
    assert o["cekirdek_tuttu"] is True and hs.seri_ozeti(gun)["bugun_tuttu"] is True


def test_hafta_siniri_hedef_yazildiktan_sonra_gecmis_gunleri_degistirmez(s):
    """Yazilmis hedef_gecmisi satiri degismez: sinir yalniz yeni hesaplanan gunlerde etkili (belgelenen davranis)."""
    hs = HedefServisi(s.db, s.settings, None, bugun_fonksiyonu=lambda: date(2026, 12, 7), clock=s.clock)
    # Servis kabi kurulurken (sahte saat daha ayarlanmadan) GERCEK bugunun satirini yazar; o satir baslangici
    # gercek tarihe cekip 7 Aralik'i "yazilamaz" yapiyordu (test 7 Aralik'tan sonra kendiliginden kiriliyordu).
    s.db.conn.execute("DELETE FROM hedef_gecmisi")
    s.db.conn.commit()
    s.settings.set("work.daily_goal_minutes", 200)
    g = date(2026, 12, 7)
    once = hs.etkin_hedef(g)
    assert hs._kayit(g) is not None                                       # satir gercekten yazildi
    s.db.conn.execute('INSERT INTO hafta_ozeti(hafta_baslangic, secilen_hedef_dk, "not", ts) VALUES (?,?,NULL,?)',
                      (g.isoformat(), 40, "x"))
    s.db.conn.commit()
    assert hs.etkin_hedef(g) == once


# ---- Ayarlar kaydedilince servislerin yeni degeri gorme zamani
def test_gun_baslangici_degisikligi_hemen_gecerli_ve_metin_gercegi_soyler(s, app, monkeypatch):
    """KARAR: general.day_start_hour her yerde canli okunur; davranis degismez, METIN gercege uyar. Gerekce: 'yarin
    itibariyla' vaadi kodla tutmuyordu (kaydedilir kaydedilmez mantiksal bugun degisir); vaat yerine gercek soylenir."""
    from core.gun import mantiksal_bugun
    from ui.p9_ayarlari import GUN_UYARI_METNI
    from ui.pages.settings_page import SettingsPage
    assert GUN_UYARI_METNI == "Değişiklik hemen geçerli olur; bugünün kayıtları kayabilir."
    s.clock.set_fake(datetime(2026, 12, 2, 2, 0, tzinfo=TZ))             # 02:00; sinir 4 -> mantiksal bugun 1 Ara
    assert mantiksal_bugun(s.clock, s.settings) == date(2026, 12, 1)
    mesajlar = []
    monkeypatch.setattr(QMessageBox, "information",
                        staticmethod(lambda *x, **k: mesajlar.append(x[2]) or QMessageBox.Yes))
    sayfa = SettingsPage(s)
    g = sayfa.bolumler["gun"]
    g.alanlar["general.day_start_hour"].setValue(0)
    assert g.lbl_uyari.text() == GUN_UYARI_METNI and not g.lbl_uyari.isHidden()
    assert sayfa._save() is True
    assert mantiksal_bugun(s.clock, s.settings) == date(2026, 12, 2)    # anında: bugun yeni sinira gore
    assert GUN_UYARI_METNI in mesajlar[-1] and "yarın" not in mesajlar[-1].lower()

def test_sinav_tarihi_kaydedilince_ana_ekran_hemen_guncellenir(s, app):
    from ui.main_window import MainWindow
    w = MainWindow(s)
    ana = w.pages["Ana Menü"]
    ayar = w.pages["Ayarlar"]
    ayar.bolumler["sinav"].alanlar["general.sinav_tarihi"].setText("2027-06-19")
    assert ayar._save() is True
    assert ana.hedef_seridi.lbl_sinav.text() != ""
    w.close()


# ---- Haftam bos / tek gun / cok ders
def test_haftam_bos_veride_cokmez(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    p = HaftalikPage(s)
    assert p.ozet["toplam_dk"] == 0 and p.ozet["odak"] is None and p.ozet["en_verimli_saat"] is None
    assert p.lbl_basari.text() and p.lbl_oneri.text()
    assert p.grab().width() > 0


def test_haftam_tek_gun_veri_ve_cok_ders(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    dersler = [s.courses.create(f"Ders {i}", "#4DC8C0", work_minutes=10) for i in range(30)]
    _oturum(s.db, dersler[0], date(2026, 12, 1), "15:10:00", 40)
    p = HaftalikPage(s)
    assert p.ozet["toplam_dk"] == 40 and sum(1 for g in p.ozet["gunler"] if g["net_dk"]) == 1
    assert len(p.ozet["ders_paylari"]) == 30
    assert p.ozet["en_verimli_saat"] == {"bas": "15:00", "bit": "17:00", "dk": 40}
    assert p.paylar_alani.count() >= 30
    p.yenile()                                                             # ikinci yenileme eski satirlari birikmez
    p.setObjectName("x")
    assert p.grab().height() > 0


# ====================================================================== C) test hizi
# ====================================================================== D) son tur kararlari
def test_yatis_saati_yalniz_2000_ile_0359_arasi():
    for iyi in ("20:00", "23:59", "00:00", "03:59", "00:30"):
        assert ad.yatis_saati_dogrula(iyi) == iyi
    for kotu in ("19:59", "04:00", "12:00", "xx", None):
        with pytest.raises(ValueError):
            ad.yatis_saati_dogrula(kotu)


def test_yatis_penceresi_sekiz_saatten_uzunsa_ya_da_bossa_kapali():
    f = ad.yatis_penceresinde_mi
    assert f(datetime(2026, 12, 2, 23, 40), "23:30", 0) and not f(datetime(2026, 12, 3, 0, 0), "23:30", 0)
    assert f(datetime(2026, 12, 2, 21, 0), "20:00", 4) and not f(datetime(2026, 12, 2, 21, 0), "19:00", 4)  # 9 sa
    assert not f(datetime(2026, 12, 3, 1, 0), "00:30", 0) and not f(datetime(2026, 12, 3, 0, 40), "00:30", 0)


def test_ayarlar_yatis_saati_araligi_ve_cekirdek_gunlukten_buyuk_olamaz(s, app):
    from ui.pages.settings_page import SettingsPage
    sayfa = SettingsPage(s)
    sayfa.bolumler["yatis"].alanlar["general.yatis_saati"].setText("12:00")
    assert sayfa.bolumler["yatis"].dogrula() and sayfa._save() is False
    sayfa.bolumler["yatis"].alanlar["general.yatis_saati"].setText("00:30")
    sayfa.goal_spin.setValue(60)
    sayfa.bolumler["hedef"].alanlar["hedef.cekirdek_dk"].setValue(90)
    assert sayfa._alanlar_arasi_hatalar() and sayfa._save() is False
    sayfa.bolumler["hedef"].alanlar["hedef.cekirdek_dk"].setValue(60)
    assert sayfa._save() is True


def test_cekirdek_esigi_hedefle_sinirli_gecmis_gunlerde_de(s):
    """Plansiz gun, work.daily_goal_minutes=20 < cekirdek 30: 20 dk calisan gun cekirdek tutmus sayilir, seri artar."""
    s.settings.set("work.daily_goal_minutes", 20)
    gun = date(2026, 12, 3)
    ders = s.courses.create("Fizik", "#35C987", work_minutes=20)
    for g in (gun - timedelta(days=2), gun - timedelta(days=1)):
        _oturum(s.db, ders, g, "10:00:00", 20)
    hs = HedefServisi(s.db, s.settings, None, bugun_fonksiyonu=lambda: gun, clock=s.clock)
    assert hs.seri_ozeti(gun)["seri"] == 2 and hs.cekirdek_tuttu(gun - timedelta(days=1)) is True


def test_haftam_oneri_gercek_calismaya_dayanir_ve_sinirlidir(s):
    h = HaftalikServis.servislerden(s)
    gunler = [{"tarih": f"2026-11-{25 + i}", "net_dk": dk, "hedef_dk": 100}
              for i, dk in enumerate((0, 60, 60, 80, 0, 0, 0))]
    assert h.oneri_hesapla(gunler) == (65, 100)                          # medyan 60 x 1,1 -> 66 -> 65
    yuksek = [{"tarih": "x", "net_dk": 200, "hedef_dk": 100}] * 3
    assert h.oneri_hesapla(yuksek) == (100, 100)                         # ust sinir: etkin hedef ortalamasi
    dusuk = [{"tarih": "x", "net_dk": 6, "hedef_dk": 100}] * 3
    assert h.oneri_hesapla(dusuk) == (30, 100)                           # alt sinir: cekirdek
    assert h.oneri_hesapla([{"tarih": "x", "net_dk": 0, "hedef_dk": 100}] * 7) == (None, 100)


def test_haftam_etiketi_en_fazla(s, app):
    from ui.pages.haftalik_page import HaftalikPage
    g = date(2026, 12, 1)
    ders = s.courses.create("Mat", "#35C987", work_minutes=20)
    for i in range(1, 4):
        _oturum(s.db, ders, g - timedelta(days=i), "10:00:00", 60)
    p = HaftalikPage(s)
    assert p.lbl_oneri.text().startswith("Gelecek hafta en fazla günde ") and p.lbl_oneri.text().endswith(" dk")


def test_run_degeri_yedek_kopyadan_yazilmaz(caplog, tmp_path):
    kok = tmp_path / "Masaüstü" / "opus_surumler" / "anlik_2026" / "carbon kopya"   # platformun kendi yolu
    k = _Kayit(None)
    with caplog.at_level(logging.WARNING, logger="derstakip.otomatik_baslatma"):
        assert ob.senkronla(True, k, kok, r"C:\Python311\python.exe") == "atlandi"
    assert k.d is None and any("opus_surumler" in r.getMessage() for r in caplog.records)
    k.d = "eski"
    assert ob.senkronla(False, k, kok) == "atlandi" and k.d == "eski"
    with pytest.raises(RuntimeError):
        ob.etkinlestir(k, kok)
    assert ob.senkronla(True, _Kayit(None), KOK, r"C:\Python311\python.exe") == "eklendi"


def test_baslangic_kaydet_registry_basarisizsa_ayar_kaydedilmez(s, app):
    from ui.baslangic_ayarlari import BaslangicBolumu

    class Bozuk(_Kayit):
        def yaz(self, x):
            raise OSError("izin yok")

    b = BaslangicBolumu(s, kayit=Bozuk(None))
    b.chk_otomatik.setChecked(True)
    onceki = s.settings.get("general.otomatik_baslat")
    degisen = b.kaydet()
    assert "general.otomatik_baslat" not in degisen and s.settings.get("general.otomatik_baslat") == onceki
    assert "değiştirilemedi" in b.lbl.text()
    # Kayit defteri hatasi yalniz otomatik baslatmayi etkiler; tepsi ayari yine kaydedilir.
    b.chk_tepsi.setChecked(not b.chk_tepsi.isChecked())
    b.kaydet()
    assert s.settings.get("general.kapatinca_tepsiye") == b.chk_tepsi.isChecked()


def test_pencereyi_goster_maximize_korunur(s, app):
    from ui.main_window import MainWindow
    w = MainWindow(s)
    w.showMaximized()
    w.hide()
    w.pencereyi_goster()
    assert w.isMaximized()
    w.close()
