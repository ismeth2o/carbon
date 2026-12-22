"""7. guvenlik taramasi (2026-12-12): oyun engelleyici (ajan07 B1, B3, B4; PoC: tarama/ajan07/poc_oyun.py).

- B1: engel gerekliyken GEVSETEN ayar (eklentiyi bu ekrandan kapatma, yalniz_yuksek, uyari/izin dk/hak artirma, listeden
  oyun cikarma, varsayilana donmenin cikardigi adlar) hemen uygulanmaz; `bekleyen` olarak tutulur ve engel bitince
  (hedef bitti / seviye degisti) ya da sonraki mantiksal gunde uygulanir. SIKILASTIRMA hemen gecerli.
- B3: "kapatilamiyor" muafiyeti program ADINA degil PID'e bagli: yonetici olarak acilan Steam kapatilamasa da sonra
  normal acilan Steam yine engellenir.
- B4: acil izin hakki saat dilimi/tarih oyunuyla yenilenmez: epoch zamanla son 24 saatte sayilir.
Qt'siz (yalniz motor); gercek surece dokunulmaz.
"""
from types import SimpleNamespace

from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr

T0 = 1_800_000_000.0                       # 2027-01-15 08:00 UTC (11:00 +03:00)


class Ayar(dict):
    def get(self, k, v=None):
        return dict.get(self, k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class Surecler:
    def __init__(self):
        self.calisan, self.yukseltilmis, self.kapatilan = {}, set(), []

    def listele(self, adlar=None):
        return [(p, e) for p, e in self.calisan.items() if adlar is None or e in adlar]

    def kapat(self, pid, exe):
        if pid in self.yukseltilmis:
            return sr.ERISIM_REDDI
        self.calisan.pop(pid, None)
        self.kapatilan.append(pid)
        return sr.KAPATILDI


def _ortam(seviye="siki", hedef_dk=240, yapilan_dk=30, gun="2027-01-15", **ayar):
    c = SimpleNamespace(durum={"seviye": seviye, "hedef": {"hedef_dk": hedef_dk, "yapilan_dk": yapilan_dk}},
                        gun=[gun], saat=Saat(), s=Surecler(), ay=Ayar(**ayar))
    c.m = mt.EngelMotoru(c.ay, durum_f=lambda: c.durum, surecler=c.s, bugun_f=lambda: c.gun[0], saat=c.saat,
                         kendi_pid=1)
    c.m.degerlendir()
    return c


# ============================================================== B1: gevsetme bekler, sikilastirma hemen
def test_poc_engel_surerken_kapatma_ve_hak_artirma_hemen_gecerli_olmaz():
    c = _ortam()
    assert c.m.engel_aktif()
    c.m.sayi_ayarla("izin_hakki", 5)
    c.m.sayi_ayarla("izin_dk", 120)
    c.m.sayi_ayarla("uyari_sn", 120)
    assert c.m.izin_kalan_hak() == 1 and c.m.sayi("izin_dk") == 15 and c.m.sayi("uyari_sn") == 10
    c.m.acik_ayarla(False)
    assert c.m.engel_aktif() and c.m.acik()
    c.m.yalniz_yuksek_ayarla(False)                               # sikilastirma: hemen
    assert not c.m.yalniz_yuksek()
    assert c.m.bekleyen_ayar() == {"izin_hakki": 5, "izin_dk": 120, "uyari_sn": 120, "acik": False}
    assert c.m.istenen("acik") is False and c.m.istenen("izin_dk") == 120
    assert c.m.bekleyen_var() and mt.BEKLEYEN_METNI == "Bu değişiklik bugünkü hedef bitince geçerli olur."


def test_listeden_cikarma_bekler_ekleme_hemen():
    c = _ortam()
    c.s.calisan[100] = "steam.exe"
    assert c.m.hedef_cikar("steam.exe")                           # istek kabul edildi ...
    assert "steam.exe" in c.m.hedefler()                          # ... ama engel bitene dek gecerli degil
    assert "steam.exe" not in c.m.istenen_hedefler()
    assert c.m.tara() == [(100, "steam.exe")]
    ok, _ = c.m.hedef_ekle("oyunum.exe")                          # ekleme hemen
    assert ok and "oyunum.exe" in c.m.hedefler() and "steam.exe" in c.m.hedefler()
    assert "oyunum.exe" in c.m.istenen_hedefler() and "steam.exe" not in c.m.istenen_hedefler()
    assert c.m.hedef_cikar("oyunum.exe")                          # yeni ekleneni cikarmak da bekler
    assert "oyunum.exe" in c.m.hedefler()
    ok, _ = c.m.hedef_ekle("steam.exe")                           # istenen listeye geri eklemek bekleyeni iptal eder
    assert ok and "steam.exe" in c.m.istenen_hedefler()


def test_varsayilana_donmek_ozel_adi_hemen_dusurmez():
    c = _ortam()
    c.m.hedef_ekle("oyunum.exe")
    c.m.hedefleri_sifirla()
    assert "oyunum.exe" in c.m.hedefler() and "oyunum.exe" not in c.m.istenen_hedefler()
    c.durum["hedef"]["yapilan_dk"] = 240                          # hedef bitti: bekleyen uygulanir
    c.m.degerlendir()
    assert c.m.hedefler() == list(mt.VARSAYILAN_HEDEFLER) and not c.m.bekleyen_var()


def test_sikilastirma_bekleyeni_iptal_eder_ve_hemen_gecer():
    c = _ortam(izin_dk=30)
    c.m.sayi_ayarla("izin_dk", 60)                                # gevsetme: bekler
    assert c.m.sayi("izin_dk") == 30 and c.m.bekleyen_ayar() == {"izin_dk": 60}
    c.m.sayi_ayarla("izin_dk", 10)                                # sikilastirma: hemen, bekleyen silinir
    assert c.m.sayi("izin_dk") == 10 and c.m.bekleyen_ayar() == {}
    c.m.acik_ayarla(False)
    c.m.acik_ayarla(True)                                         # vazgecti: bekleyen kalmaz
    assert c.m.acik() and c.m.bekleyen_ayar() == {}


def test_hedef_bitince_bekleyenler_uygulanir():
    c = _ortam()
    c.m.acik_ayarla(False)
    c.m.sayi_ayarla("izin_hakki", 3)
    assert c.m.engel_aktif()
    c.m.gun_tamamlandi({"tarih": "2027-01-15"})
    assert not c.m.acik() and c.m.sayi("izin_hakki") == 3 and not c.m.bekleyen_var()
    assert not c.m.engel_aktif() and c.m.neden == "Oyun engelleyici kapalı."


def test_seviye_dusunce_engel_biter_bekleyen_uygulanir():
    c = _ortam()
    c.m.acik_ayarla(False)
    c.durum["seviye"] = "orta"
    c.m.degerlendir()
    assert not c.m.acik() and not c.m.bekleyen_var()


def test_engel_yokken_gevsetme_hemen():
    c = _ortam(seviye="orta")
    assert not c.m.gerekli
    c.m.sayi_ayarla("izin_hakki", 4)
    c.m.acik_ayarla(False)
    assert c.m.sayi("izin_hakki") == 4 and not c.m.acik() and not c.m.bekleyen_var()


def test_sonraki_mantiksal_gunde_uygulanir_saat_dilimi_oyunuyla_erken_uygulanmaz():
    c = _ortam()
    c.m.acik_ayarla(False)
    c.gun[0] = "2027-01-16"                                       # saat dilimi kaydirildi: gun degisti gibi ...
    c.saat.t += 60                                                # ... ama gercekte 1 dk gecti
    assert c.m.engel_aktif() and c.m.acik() and c.m.bekleyen_var()
    c.gun[0] = "2027-01-15"
    c.saat.t = T0 + 20 * 3600                                     # ertesi gun 07:00 (+03:00)
    c.gun[0] = "2027-01-16"
    c.m.degerlendir()
    assert not c.m.acik() and not c.m.bekleyen_var() and not c.m.engel_aktif()


def test_hedef_okunamayinca_bekleyen_uygulanmaz():
    c = _ortam()
    c.m.acik_ayarla(False)
    c.durum["hedef"] = None
    c.m.degerlendir()
    assert c.m.acik() and c.m.bekleyen_var()


def test_bozuk_bekleyen_kaydi_yok_sayilir():
    c = _ortam(bekleyen_ayar="bozuk")
    assert c.m.bekleyen_ayar() == {} and c.m.engel_aktif()
    c = _ortam(bekleyen_ayar={"degerler": {"acik": False, "korumali": 1}, "gun": "2027-01-15", "zaman": T0})
    assert c.m.bekleyen_ayar() == {"acik": False}


# ============================================================== B3: muafiyet PID'e bagli
def test_poc_yonetici_olarak_acilan_steam_sonra_normal_acilinca_yine_engellenir():
    c = _ortam()
    c.s.calisan[100] = "steam.exe"
    c.s.yukseltilmis.add(100)
    for _ in range(4):
        c.m.tara()
        c.m.bekleyenleri_kapat()
        c.saat.t += 31
    assert c.m.kapatilamiyor_mi("steam.exe") and c.m.bilgi_al() == ["Steam"]
    assert c.m.tara() == []                                       # ayni (yukseltilmis) surec tekrar uyarilmaz
    c.s.calisan.clear()
    c.s.yukseltilmis.clear()
    c.s.calisan[200] = "steam.exe"                                # normal acilan Steam
    assert c.m.tara() == [(200, "steam.exe")]
    assert not c.m.kapatilamiyor_mi("steam.exe")
    c.saat.t += 31
    assert c.m.bekleyenleri_kapat() == [(200, "steam.exe", sr.KAPATILDI)]


def test_kapanan_reddeden_pid_unutulur():
    c = _ortam()
    c.s.calisan[100] = "steam.exe"
    c.s.yukseltilmis.add(100)
    for _ in range(3):
        c.m.tara()
        c.m.bekleyenleri_kapat()
        c.saat.t += 31
    assert c.m.kapatilamiyor_mi("steam.exe")
    c.s.calisan.clear()
    c.m.tara()
    assert not c.m.kapatilamiyor_mi("steam.exe")


# ============================================================== B4: 24 saatlik kayan pencere
def test_poc_saat_dilimi_ile_acil_izin_yenilenmez():
    c = _ortam()
    izinler = 0
    for g in ["2027-01-15", "2027-01-16", "2027-01-15", "2027-01-16", "2027-01-15"]:
        c.gun[0] = g
        c.m.degerlendir()
        c.saat.t += 16 * 60                                       # onceki izin bitti
        if c.m.acil_izin_kullan():
            izinler += 1
    assert izinler == 1


def test_acil_izin_24_saat_sonra_yenilenir():
    c = _ortam(izin_hakki=2, izin_dk=5)
    assert c.m.acil_izin_kullan()
    c.saat.t += 5 * 60
    assert c.m.izin_kalan_hak() == 1 and c.m.acil_izin_kullan()
    c.saat.t += 5 * 60
    assert c.m.izin_kalan_hak() == 0 and not c.m.acil_izin_kullan()
    c.saat.t = T0 + 86400 - 1
    assert c.m.izin_kalan_hak() == 0
    c.saat.t = T0 + 86400 + 1
    assert c.m.izin_kalan_hak() == 1
    c.saat.t = T0 + 86400 + 5 * 60 + 1
    assert c.m.izin_kalan_hak() == 2


def test_saat_geri_alininca_hak_yenilenmez():
    c = _ortam()
    assert c.m.acil_izin_kullan()
    c.saat.t = T0 - 3 * 86400                                     # saat geri alindi
    assert c.m.izin_kalan_hak() == 0


def test_eski_kayit_bugun_kullanilan_sayilir():
    c = _ortam(izin_tarih="2027-01-15", izin_kullanilan=1)
    assert c.m.izin_kalan_hak() == 0 and not c.m.acil_izin_kullan()
    c = _ortam(izin_tarih="2027-01-14", izin_kullanilan=1)
    assert c.m.izin_kalan_hak() == 1
