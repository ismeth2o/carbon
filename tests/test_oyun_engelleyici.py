"""Oyun engelleyici eklentisi: karar kurali, uyari + geri sayim + kapatma, acil izin, gun_tamamlandi, seviye,
koruma listesi, kendi PID, erisim reddi tekrar siniri, ayar listesi, kapaliyken tarama yok, kayit/olay.
Surec listeleyici ve kapatici SAHTEDIR: testlerde GERCEK SUREC KAPATILMAZ. Gercek ctypes listeleyici yalniz LISTELER."""
import importlib
import os
import sys
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from core import eklenti_yukleyici as ey
from core import kilit_saglayicilari as kl
from core import olay_yolu as oy
from core.sistem_araci import sistem_araci
from database.db import Database
from database.migrations import migrate

from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr
from eklentiler.oyun_engelleyici.arayuz import AyarBolumu, EngelDenetleyici

KIMLIK = "oyun_engelleyici"
KENDI_PID = 4242


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def kayitlar():
    """Genel kayit listelerini ve olay yolunu test sonunda geri koyar."""
    from database import ekler
    from ui import ayar_bolumleri as ab
    liste = [(ab.AYAR_BOLUMLERI, list(ab.AYAR_BOLUMLERI)), (kl.SAGLAYICILAR, list(kl.SAGLAYICILAR)),
             (ekler.EK_SEMALAR, list(ekler.EK_SEMALAR))]
    yield
    for hedef, kopya in liste:
        hedef[:] = kopya
    oy.varsayilan().temizle()


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class SahteSurecler:
    """Gercek surece dokunmaz: listeyi ve kapatma cagrilarini bellekte tutar."""

    def __init__(self, liste=(), sonuc=None):
        self.liste = list(liste)
        self.sonuc = dict(sonuc or {})          # pid -> sonuc (varsayilan kapatildi)
        self.listele_sayisi = 0
        self.kapatilan = []

    def listele(self, adlar=None):
        self.listele_sayisi += 1
        return [(p, e) for p, e in self.liste if adlar is None or e.lower() in adlar]

    def kapat(self, pid, exe):
        self.kapatilan.append((pid, exe))
        r = self.sonuc.get(pid, sr.KAPATILDI)
        if r == sr.KAPATILDI:
            self.liste = [(p, e) for p, e in self.liste if p != pid]
        return r


def _motor(seviye="siki", hedef_dk=120, yapilan_dk=30, liste=(), sonuc=None, gun="2026-12-02", **ayar):
    durum = {"seviye": seviye, "hedef": {"hedef_dk": hedef_dk, "yapilan_dk": yapilan_dk}}
    ctx = SimpleNamespace(durum=durum, gun=[gun], saat=Saat(), surecler=SahteSurecler(liste, sonuc), olaylar=[],
                          satirlar=[], ayar=Ayar(**ayar))
    ctx.motor = mt.EngelMotoru(ctx.ayar, durum_f=lambda: ctx.durum, surecler=ctx.surecler,
                               bugun_f=lambda: ctx.gun[0], saat=ctx.saat, kendi_pid=KENDI_PID,
                               kayitci=ctx.satirlar.append, yayinci=lambda o, y: ctx.olaylar.append((o, y)))
    ctx.motor.degerlendir()
    return ctx


# ----------------------------------------------------------------------------- ana akis
def test_yuksek_hedef_bitmemis_uyari_10_sn_sonra_kapatir(app):
    c = _motor(liste=[(100, "steam.exe"), (200, "notepad.exe"), (300, "Steam.exe")])
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    assert c.motor.gerekli and d.timer.isActive() and d.timer.interval() == 3000
    d.tik()
    p = d.pencere
    assert p is not None and p.isVisible()
    assert p.windowFlags() & p.windowFlags().WindowStaysOnTopHint
    assert "Bugünkü hedefine 90 dk kaldı. Steam 10 sn içinde kapatılacak." == p.lbl_metin.text()
    assert "Önce hedefini bitirelim" in p.lbl_destek.text() and "15 dk" in p.btn_izin.text()
    assert set(c.motor.bekleyen) == {100, 300}           # buyuk/kucuk harf duyarsiz; notepad hedef degil
    for _ in range(9):
        p.saniye_gecti()
    assert c.surecler.kapatilan == [] and d.pencere is p
    p.saniye_gecti()                                      # 10. saniye
    assert sorted(c.surecler.kapatilan) == [(100, "steam.exe"), (300, "steam.exe")]
    assert d.pencere is None
    assert [(s["exe"], s["eylem"]) for s in c.satirlar] == [("steam.exe", "kapatildi")]   # program basina tek kayit
    assert c.olaylar == [(oy.UYGULAMA_ENGELLENDI, {"exe": "steam.exe", "pid": 100, "eylem": "kapatildi"})]
    assert c.motor.bugunku_sayi() == 1
    d.durdur()


def test_birden_cok_baslatici_tek_pencerede(app):
    c = _motor(liste=[(101, "steam.exe"), (102, "epicgameslauncher.exe")])
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    d.tik()
    ilk = d.pencere
    c.surecler.liste.append((103, "battle.net.exe"))
    d.tik()
    assert d.pencere is ilk                               # ikinci pencere acilmadi
    assert "Steam, Epic Games ve Battle.net 10 sn içinde kapatılacak." in ilk.lbl_metin.text()
    d.durdur()


def test_surec_kendiliginden_kapanirsa_pencere_kapanir(app):
    c = _motor(liste=[(101, "steam.exe")])
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    d.tik()
    c.surecler.liste.clear()
    d.tik()
    assert d.pencere is None and c.surecler.kapatilan == []


def test_pid_baska_programa_gectiyse_kapatilmaz(app):
    c = _motor(liste=[(101, "steam.exe")])
    c.motor.tara()
    c.surecler.liste = [(101, "notepad.exe")]
    assert c.motor.bekleyenleri_kapat() == [] and c.surecler.kapatilan == []


# ----------------------------------------------------------------------------- acil izin
def test_acil_izin_gunde_bir_15_dk_ve_mantiksal_gun_sifirlanir(app):
    c = _motor(liste=[(101, "steam.exe")])
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    d.tik()
    assert c.motor.izin_kalan_hak() == 1
    d.pencere.btn_izin.click()
    assert d.pencere is None and c.surecler.kapatilan == []
    assert c.satirlar[-1]["eylem"] == "izin" and c.satirlar[-1]["exe"] == "steam.exe"
    assert c.motor.izin_aktif() and not c.motor.engel_aktif() and c.motor.izin_kalan_hak() == 0
    n = c.surecler.listele_sayisi
    c.saat.t += 14 * 60
    d.tik()
    assert c.surecler.listele_sayisi == n and d.pencere is None      # izin suresince tarama yok
    c.saat.t += 61                                                    # 15 dk doldu
    d.tik()
    assert d.pencere is not None
    assert not d.pencere.btn_izin.isEnabled() and "kullandın" in d.pencere.lbl_hak.text()
    assert c.motor.acil_izin_kullan() is False                        # gunde 1
    d._pencereyi_kapat()
    c.gun[0] = "2026-12-03"                                           # yeni mantiksal gun tek basina yenilemez
    assert c.motor.izin_kalan_hak() == 0                              # (guvenlik 7: saat dilimi oyunu)
    c.saat.t += 24 * 3600                                             # kullanimdan 24 saat sonra hak yenilenir
    assert c.motor.izin_kalan_hak() == 1 and c.motor.acil_izin_kullan() is True
    d.durdur()


def test_acil_izin_ayarlari(app):
    c = _motor(izin_dk=5, izin_hakki=2)
    assert c.motor.acil_izin_kullan()
    c.saat.t += 5 * 60
    assert not c.motor.izin_aktif() and c.motor.izin_kalan_hak() == 1
    assert c.motor.acil_izin_kullan() and c.motor.izin_kalan_hak() == 0


# ----------------------------------------------------------------------------- engelin kalkmasi
def test_gun_tamamlandi_engeli_kaldirir(app):
    c = _motor(liste=[(101, "steam.exe")])
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    d.tik()
    assert d.pencere is not None
    d.gun_tamamlandi({"tarih": "2026-12-02"})
    assert d.pencere is None and not d.timer.isActive() and not c.motor.engel_aktif()
    assert c.motor.bekleyenleri_kapat() == [] and c.surecler.kapatilan == []
    n = c.surecler.listele_sayisi
    assert c.motor.tara() == [] and c.surecler.listele_sayisi == n
    c.gun[0] = "2026-12-03"                                           # ertesi gun yeniden gecerli
    assert c.motor.engel_aktif()


def test_hedefe_ulasildiysa_ve_hedef_yoksa_engel_yok():
    assert not _motor(hedef_dk=60, yapilan_dk=60).motor.gerekli
    assert not _motor(hedef_dk=0, yapilan_dk=0).motor.gerekli
    c = _motor()
    c.durum["hedef"] = None
    c.gun[0] = "2026-12-03"                                           # yeni gun ve hedef hic okunamadi: engel yok
    assert not c.motor.degerlendir() and c.motor.neden == "Bugünkü hedef okunamadı."


def test_ayni_gun_hedef_okunamazsa_son_bilinen_duruma_gore_engel_surer():
    """Fail-closed (ayni gun): bitmemis hedef bir kez okunduysa gecici okuma / servis hatasi engeli kaldirmaz."""
    c = _motor(hedef_dk=120, yapilan_dk=30)
    assert c.motor.gerekli
    for bozuk in (None, {}, {"hedef_dk": "abc"}, "bozuk"):
        c.durum["hedef"] = bozuk
        assert c.motor.degerlendir() and c.motor.kalan_dk == 90, bozuk
    c.durum["hedef"] = {"hedef_dk": 120, "yapilan_dk": 120}           # hedef gercekten bitti: engel kalkar
    assert not c.motor.degerlendir()
    c.durum["hedef"] = None                                           # sonra okunamasa da son bilinen = bitti
    assert not c.motor.degerlendir()


def test_son_bilinen_durum_ertesi_gune_tasinmaz():
    c = _motor(hedef_dk=120, yapilan_dk=30)
    c.durum["hedef"] = None
    c.gun[0] = "2026-12-03"
    assert not c.motor.degerlendir()


def test_seviye_orta_ve_dusuk_engel_yok_ayara_gore_orta(app):
    c = _motor(seviye="orta", liste=[(101, "steam.exe")])
    assert not c.motor.gerekli
    assert c.motor.tara() == [] and c.surecler.listele_sayisi == 0   # engel yokken listeleme yok
    c.motor.yalniz_yuksek_ayarla(False)
    assert c.motor.gerekli and c.motor.tara() == [(101, "steam.exe")]
    c.durum["seviye"] = "hafif"
    assert not c.motor.degerlendir()
    assert c.motor.degerlendir(seviye="siki")                         # olaydan gelen seviye


def test_saglayici_ve_koordinator(app):
    c = _motor(seviye="orta")
    s = mt.OyunEngelSaglayici(c.motor)
    yol = oy.OlayYolu()
    k = kl.KilitKoordinatoru(yol, liste=lambda: [s]).bagla()
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "x", "seviye": "orta"})
    assert s.durum()["etkin"] is False
    c.durum["seviye"] = "siki"
    yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": False, "sebep": "", "seviye": "siki"})
    assert s.durum() == {"etkin": True, "neden": "Bugünkü hedef henüz bitmedi."}
    c.motor.gun_tamamlandi({"tarih": "2026-12-02"})
    assert s.durum()["etkin"] is False
    k.kes()


# ----------------------------------------------------------------------------- koruma
@pytest.mark.parametrize("ad", ["explorer.exe", "svchost.exe", "csrss.exe", "winlogon.exe", "lsass.exe",
                                "services.exe", "System", "system.exe", "smss.exe", "dwm.exe", "python.exe",
                                "Python3.11.exe", "pythonw.exe", "pythonw3.exe", "claude.exe", "C:\\Oyun\\oyun.exe",
                                "oyun", "", "../x.exe"])
def test_korumali_ya_da_gecersiz_ad_reddedilir(ad):
    c = _motor()
    ok, mesaj = c.motor.hedef_ekle(ad)
    assert not ok and mesaj and ad.lower() not in c.motor.hedefler()


def test_korumali_ad_ayar_elle_bozulsa_da_hedef_olmaz():
    c = _motor(hedefler=["explorer.exe", "steam.exe", "python.exe"],
               liste=[(10, "explorer.exe"), (11, "python.exe"), (12, "steam.exe")])
    assert c.motor.hedefler() == ["steam.exe"]
    assert c.motor.tara() == [(12, "steam.exe")]


def test_kendi_pid_hicbir_zaman_hedeflenmez():
    c = _motor(liste=[(KENDI_PID, "steam.exe"), (4, "steam.exe"), (7, "steam.exe")])
    assert c.motor.tara() == [(7, "steam.exe")]
    c.motor.bekleyen[KENDI_PID] = "steam.exe"                         # elle eklense bile kapatilmaz
    c.motor.bekleyenleri_kapat()
    assert c.surecler.kapatilan == [(7, "steam.exe")]


def test_erisim_reddi_ayni_pid_30_sn_tekrar_denenmez(app):
    c = _motor(liste=[(9, "steam.exe")], sonuc={9: sr.ERISIM_REDDI})
    c.motor.tara()
    assert c.motor.bekleyenleri_kapat() == [(9, "steam.exe", sr.ERISIM_REDDI)]
    assert c.satirlar[-1]["eylem"] == "kapatilamadi"
    c.saat.t += 20
    assert c.motor.tara() == [] and c.surecler.kapatilan == [(9, "steam.exe")]
    c.saat.t += 11                                                    # 31 sn sonra bir deneme daha
    assert c.motor.tara() == [(9, "steam.exe")]


def test_kapatici_istisnasi_yalitilir(app):
    c = _motor(liste=[(9, "steam.exe")])
    c.surecler.kapat = lambda pid, exe: 1 / 0
    c.motor.tara()
    assert c.motor.bekleyenleri_kapat() == [(9, "steam.exe", sr.HATA)]
    c.surecler.listele = lambda adlar=None: 1 / 0
    d = EngelDenetleyici(c.motor)
    d.tik()                                                           # hata loglanir, disari sizmaz


# ----------------------------------------------------------------------------- ayarlar
def test_ayar_bolumu_liste_duzenleme(app):
    c = _motor(seviye="orta")
    d = EngelDenetleyici(c.motor)
    w = AyarBolumu(c.motor, d)
    adlar = [w.liste.item(i).text() for i in range(w.liste.count())]
    assert adlar == list(mt.VARSAYILAN_HEDEFLER) and "steam.exe" in adlar and "upc.exe" in adlar
    w.txt_ekle.setText("Oyunum.EXE")
    w.btn_ekle.click()
    assert "oyunum.exe" in c.motor.hedefler() and c.ayar["hedefler"][-1] == "oyunum.exe"
    assert w.lbl_mesaj.isHidden()
    w.txt_ekle.setText("explorer.exe")
    w.btn_ekle.click()
    assert not w.lbl_mesaj.isHidden() and "sistem programı" in w.lbl_mesaj.text()
    assert "explorer.exe" not in c.motor.hedefler()
    w.liste.setCurrentRow(0)
    w.btn_cikar.click()
    assert "steam.exe" not in c.motor.hedefler()
    w.btn_sifirla.click()
    assert c.motor.hedefler() == list(mt.VARSAYILAN_HEDEFLER)
    w.spn_uyari.setValue(20)
    w.spn_izin.setValue(30)
    w.spn_hak.setValue(2)
    assert (c.motor.sayi("uyari_sn"), c.motor.sayi("izin_dk"), c.motor.sayi("izin_hakki")) == (20, 30, 2)
    assert "Orta ya da Yüksek" not in w.lbl_durum.text() and "engel yok" in w.lbl_durum.text()
    w.chk_yuksek.setChecked(False)                                    # Orta'da da calis
    assert c.motor.gerekli and d.timer.isActive() and "engel açık" in w.lbl_durum.text()
    assert w.lbl_bekleyen.isHidden()
    w.chk_acik.setChecked(False)                                      # engel surerken kapatma: hedef bitince gecerli
    assert c.motor.gerekli and d.timer.isActive() and c.motor.acik()
    assert not w.lbl_bekleyen.isHidden() and w.lbl_bekleyen.text() == mt.BEKLEYEN_METNI
    d.gun_tamamlandi({"tarih": "2026-12-02"})
    assert not c.motor.acik() and not c.motor.gerekli and not d.timer.isActive() and w.lbl_bekleyen.isHidden()
    d.durdur()


def test_uyari_suresi_ayari_pencereye_yansir(app):
    c = _motor(liste=[(101, "steam.exe")], uyari_sn=5)
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    d.tik()
    assert "5 sn içinde" in d.pencere.lbl_metin.text()
    for _ in range(5):
        d.pencere.saniye_gecti()
    assert c.surecler.kapatilan == [(101, "steam.exe")]


# ----------------------------------------------------------------------------- kapaliyken tarama yok
def test_ic_anahtar_kapaliyken_tarama_yok(app):
    c = _motor(liste=[(101, "steam.exe")], acik=False)
    d = EngelDenetleyici(c.motor)
    d.durumu_uygula()
    assert not d.timer.isActive()
    d.tik()
    assert c.motor.tara() == [] and c.surecler.listele_sayisi == 0 and d.pencere is None


def test_eklenti_kapaliyken_kodu_hic_calismaz(tmp_path, monkeypatch):
    cagri = []
    monkeypatch.setattr(sr.WindowsSurecleri, "listele", lambda self, adlar=None: cagri.append(1) or [])
    y = ey.EklentiYukleyici(ayarlar=Ayar(), yol=oy.OlayYolu())
    b = {x.kimlik: x for x in y.yukle_hepsi()}
    assert b[KIMLIK].durum == ey.KAPALI and b[KIMLIK].izinler == ["surec_izleme", "surec_kapatma"]
    assert y.servisler.al("oyun_engelleyici") is None and cagri == []
    # etkin ama izin onaylanmamis: yine kurulmaz
    y2 = ey.EklentiYukleyici(ayarlar=Ayar(**{f"eklentiler.{KIMLIK}.etkin": True,
                                             f"eklentiler.{KIMLIK}.onayli_izinler": ["surec_izleme"]}),
                             yol=oy.OlayYolu())
    y2.yukle_hepsi()
    assert y2.bilgiler[KIMLIK].durum == ey.IZIN_BEKLIYOR and cagri == []


def test_izin_aciklamalari_turkce():
    assert ey.IZIN_ACIKLAMALARI["surec_izleme"] == "Açık programların adlarını görür."
    assert ey.IZIN_ACIKLAMALARI["surec_kapatma"] == "Listedeki oyun başlatıcılarını kapatır."
    assert "uygulama_engellendi" in oy.STANDART_OLAYLAR


# ----------------------------------------------------------------------------- yukleyici + baglam ile kurulum
class _Api:
    services = None

    def __init__(self, seviye="siki", hedef=None):
        self._s = seviye
        self._h = hedef if hedef is not None else {"hedef_dk": 100, "yapilan_dk": 40}

    def seviye(self):
        return self._s

    def bugun(self):
        from datetime import date
        return date(2026, 12, 2)

    def hedef(self):
        return self._h

    def izinli(self, izinler):
        return self


def test_yukleyici_ile_kurulum_ve_geri_alma(app, tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    y = ey.EklentiYukleyici(ayarlar=Ayar(**{f"eklentiler.{KIMLIK}.etkin": True,
                                            f"eklentiler.{KIMLIK}.onayli_izinler": ["surec_izleme", "surec_kapatma"]}),
                            yol=oy.OlayYolu())
    y.tara()
    y.yukle(KIMLIK, None, db)                                         # durum API yok: hedef okunamaz -> engel yok
    try:
        assert y.bilgiler[KIMLIK].durum == ey.YUKLENDI, y.bilgiler[KIMLIK].hata
        d = y.servisler.al("oyun_engelleyici")
        assert d is not None and not d.timer.isActive()
        assert any(getattr(s, "ad", "") == "oyun_engelleyici" for s in kl.SAGLAYICILAR)
        from ui import ayar_bolumleri as ab
        assert any(b.anahtar == f"{KIMLIK}.ayarlar" for b in ab.AYAR_BOLUMLERI)
        assert db.fetch_one("SELECT name FROM sqlite_master WHERE name='ek_oyun_engelleyici_oyun_engel_kaydi'")
        y.yol.yayinla(oy.KILIT_DEGISTI, {"kilitli": True, "sebep": "s", "seviye": "siki", "kalan_sn": 1})
        assert not d.timer.isActive()                                 # hedef bilinmiyor: guvenli taraf
    finally:
        y.kaldir_hepsi()
    assert not any(getattr(s, "ad", "") == "oyun_engelleyici" for s in kl.SAGLAYICILAR)
    assert y.yol.dinleyici_sayisi(oy.GUN_TAMAMLANDI) == 0
    db.close()


def test_baglam_db_kaydi_ve_olay(app, tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    yol = oy.OlayYolu()
    bilgi = ey.EklentiBilgisi(kimlik=KIMLIK, yol=tmp_path, izinler=["surec_izleme", "surec_kapatma"])
    baglam = ey.EklentiBaglami(bilgi, yol, _Api(), ey.ServisKaydi(), Ayar(), db)
    sahte = SahteSurecler([(55, "steam.exe")])
    gelen = []
    yol.abone_ol(oy.UYGULAMA_ENGELLENDI, gelen.append)
    eklenti = importlib.import_module("eklentiler.oyun_engelleyici.eklenti")
    d = eklenti.kur(baglam, surecler=sahte, saat=Saat())
    try:
        assert d.timer.isActive() and d.motor.kalan_dk == 60
        d.tik()
        for _ in range(10):
            d.pencere.saniye_gecti()
        assert sahte.kapatilan == [(55, "steam.exe")]
        r = baglam.ek_satirlar("ek_oyun_engelleyici_oyun_engel_kaydi")
        assert len(r) == 1 and r[0]["exe"] == "steam.exe" and r[0]["eylem"] == "kapatildi" and r[0]["pid"] == 55
        assert d.motor.bugunku_sayi() == 1
        assert gelen and gelen[0]["eylem"] == "kapatildi" and gelen[0]["exe"] == "steam.exe"
        with pytest.raises(PermissionError):                         # yalniz kendi tablosu
            baglam.ek_satir_ekle("settings", {"key": "x", "value": "y"})
        with pytest.raises(ValueError):
            baglam.ek_satir_ekle("ek_oyun_engelleyici_oyun_engel_kaydi", {"exe; DROP": 1})
        yol.yayinla(oy.GUN_TAMAMLANDI, {"tarih": d.motor.bugun(), "yapilan_dk": 100, "etkin_dk": 100})
        assert not d.timer.isActive()
        yol.yayinla(oy.SEVIYE_DEGISTI, {"onceki": "siki", "yeni": "orta"})
        assert not d.timer.isActive()
    finally:
        baglam.geri_al()
    assert not d.timer.isActive() and yol.dinleyici_sayisi(oy.GUN_TAMAMLANDI) == 0
    db.close()


# ----------------------------------------------------------------------------- yedek yol (sahte calistirici)
def test_tasklist_taskkill_yedegi_liste_argumanla_shell_yok(monkeypatch):
    monkeypatch.setenv("USERNAME", "ogrenci")
    cagrilar = []

    def calistir(arg, **k):
        cagrilar.append((arg, k))
        if arg[0] == sistem_araci("tasklist"):
            return SimpleNamespace(returncode=0, stdout='"Steam.exe","1234","Console","1","50.000 K"\n'
                                                        '"notepad.exe","99","Console","1","1 K"\n')
        return SimpleNamespace(returncode=1, stdout="")

    assert sr.tasklist_listele(frozenset({"steam.exe"}), calistir=calistir) == [(1234, "steam.exe")]
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=calistir) == sr.ERISIM_REDDI
    for arg, k in cagrilar:
        assert isinstance(arg, list) and k["shell"] is False and k["timeout"] > 0
    assert cagrilar[1][0][:3] == [sistem_araci("taskkill"), "/PID", "1234"]


# ----------------------------------------------------------------------------- gercek listeleyici (YALNIZ listeleme)
@pytest.mark.skipif(sys.platform != "win32", reason="yalniz Windows")
def test_gercek_ctypes_listeleyici_yalniz_listeler():
    w = sr._Win32()
    hepsi = w.listele()
    assert len(hepsi) >= 1
    assert any(pid == os.getpid() for pid, _ in hepsi)                # bu python sureci ayni oturumda
    assert all(isinstance(p, int) and isinstance(e, str) and e == e.lower() for p, e in hepsi)
    assert all(e == "zzz_olmayan.exe" for _, e in w.listele(frozenset({"zzz_olmayan.exe"})))
