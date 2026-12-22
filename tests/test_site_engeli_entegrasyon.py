"""Site engeli UCTAN UCA: gercek Python motoru (motor.py + model.py + istemci.py + sunucu.py) ile gercek yardimci
(yardimci/opus_site_yardimci.ps1, powershell.exe 5.1) birlikte.

YALNIZ gecici klasorde: sahte veri klasoru (anahtar.txt + istek\\), sahte hosts, -FlushAtla. Saat iki tarafta ortak
sahte saattir (Python: saat=..., yardimci: -SaatSn). Gercek hosts'a, kayit defterine, ProgramData'ya dokunulmaz;
kur/kaldir betikleri calistirilmaz, gorev kaydedilmez.
"""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu

KOK = Path(__file__).resolve().parent.parent
BETIK = KOK / "eklentiler" / "site_engeli" / "yardimci" / "opus_site_yardimci.ps1"
PS = shutil.which("powershell.exe") or (Path(os.environ.get("SystemRoot", r"C:\Windows"))
                                       / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")

# CI'nin Windows yardimci isi CARBON_CI_PS51_ZORUNLU=1 verir: PowerShell 5.1 bulunamazsa testler sessizce atlanmaz, kirilir.
pytestmark = pytest.mark.skipif(not os.environ.get("CARBON_CI_PS51_ZORUNLU") and (os.name != "nt" or not Path(PS).exists()),
                                reason="Windows PowerShell 5.1 gerekli")

T0 = 1_800_000_000
ANAHTAR = "cd" * 32
# Blok disi: yorumlar, Latin-1 ve UTF-8 baytlari, karisik satir sonlari, sonda satir sonu YOK
ORIJINAL = (b"# Ornek hosts dosyasi (test verisi)\r\n#\r\n# \xe7\xf6\xfc \xc3\xa7\xc4\xb1 bayt\r\n"
            b"127.0.0.1 yerel.test\n\r\n192.168.1.5 nas.ev   # yorum\r\n\t# girintili\r\n# son satir")


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class Saat:
    def __init__(self, t=float(T0)):
        self.t = t

    def __call__(self):
        return self.t


class Ortam:
    """Gecici klasor + sahte hosts + gercek motor; yardimci tek tur calistirilir."""

    def __init__(self, tmp_path, hosts_icerik=ORIJINAL):
        self.klasor = tmp_path / "OpusSiteEngel"
        (self.klasor / "istek").mkdir(parents=True)
        (self.klasor / "anahtar.txt").write_text(ANAHTAR, encoding="ascii")
        self.hosts = tmp_path / "etc" / "hosts"
        self.hosts.parent.mkdir()
        self.hosts.write_bytes(hosts_icerik)
        self.saat = Saat()
        self.mod = "bos"
        self.ayar = Ayar()
        self.yeni_uygulama()

    def yeni_uygulama(self):
        """Uygulamanin (yeniden) acilmasi: yeni istemci + motor, ayni ayar ve klasor."""
        self.istemci = ist.YardimciIstemcisi(klasor=self.klasor, saat=self.saat)
        self.motor = mt.SiteEngelMotoru(self.ayar, istemci=self.istemci, saat=self.saat, mod_f=lambda: self.mod)
        self.sunucu = ListeSunucusu(self.motor)
        self.motor.uygula(zorla=True)                 # eklenti.kur() acilista boyle yapar
        return self.motor

    def ilerle(self, sn):
        self.saat.t += sn

    def yardimci(self, mod="-TekTur"):
        p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                            str(BETIK), "-Klasor", str(self.klasor), "-HostsYolu", str(self.hosts), "-FlushAtla",
                            "-SaatSn", str(int(self.saat.t)), mod], capture_output=True, timeout=120)
        assert p.returncode == 0, p.stderr.decode("utf-8", "replace") + p.stdout.decode("utf-8", "replace")
        return self.durum()

    def durum(self):
        return json.loads((self.klasor / "durum.json").read_text(encoding="utf-8-sig"))

    def blok(self):
        """hosts'taki OPUS blogunun 0.0.0.0 alanlari (blok yoksa None)."""
        metin = self.hosts.read_bytes().decode("latin-1")
        m = re.search(r"# OPUS-BEGIN[^\r\n]*\r\n(.*?)# OPUS-END\r\n", metin, re.S)
        if not m:
            return None
        return [s.split()[1] for s in m.group(1).splitlines() if s.startswith("0.0.0.0 ")]


@pytest.fixture
def o(tmp_path):
    return Ortam(tmp_path)


def _beklenen_pc(o):
    # Oturumda azaltma oturum sonunda gecerli (kullanici karari A): yardimciya giden liste motorun etkin listesidir;
    # oturum disinda liste.pc_alanlari() ile aynidir.
    return o.motor.etkin_alanlar()


# ---------------------------------------------------------------- ders basla / bit

def test_ders_baslayinca_pc_siteleri_engellenir_telefon_hedefli_youtube_girmez(o):
    o.yardimci()
    assert o.blok() is None and o.hosts.read_bytes() == ORIJINAL      # acilistaki temizle: blok yok

    o.ilerle(1)
    assert o.motor.oturum_basladi() is True
    d = o.yardimci()
    blok = o.blok()
    assert blok == _beklenen_pc(o) and blok                         # Python'un listesi aynen hosts'ta
    for a in ("instagram.com", "www.instagram.com", "x.com", "twitter.com", "tiktok.com", "m.tiktok.com"):
        assert a in blok
    assert not any("youtube" in a or "ytimg" in a or "youtu.be" in a for a in blok)   # YouTube telefon hedefli
    assert d["aktif"] is True and d["son_hata"] is None and d["alan_sayisi"] == len(blok)
    assert d["bitis"] == int(o.saat.t) + mt.SURELI_IZIN_SN
    assert o.istemci.durum() == d                                    # Python istemcisi durum.json'u okuyabiliyor
    assert o.hosts.read_bytes().startswith(ORIJINAL)                 # blok disi bayt bayt korunur

    o.ilerle(30)
    o.motor.oturum_bitti()
    d = o.yardimci()
    assert o.blok() == blok and d["son_hata"] is None             # temizle suren engeli kisaltmaz (sahte temizle kacisi)
    o.ilerle(mt.SURELI_IZIN_SN)                                    # en gec sureli izin dolunca kalkar
    d = o.yardimci()
    assert o.blok() is None and o.hosts.read_bytes() == ORIJINAL
    assert d["aktif"] is False and d["bitis"] is None and d["son_hata"] is None


def test_hazir_gruplarin_hepsi_pc_ye_alininca_yardimci_kabul_eder(o):
    """Yardimci tek gecersiz alanda istegin TAMAMINI reddeder: Python'un urettigi her alan yardimcidan gecmeli."""
    for k in al.HAZIR_GRUPLAR:
        assert o.motor.liste.hedef_ayarla(k, al.HEDEF_PC)
    assert o.sunucu.ekle("Turkce", "çiçekçi.com.tr, ÖRNEK-site.ORG, https://www.ornek.co.uk/yol", al.HEDEF_PC)[0]
    o.motor.oturum_basladi()
    d = o.yardimci()
    assert d["son_hata"] is None and d["aktif"] is True
    assert o.blok() == _beklenen_pc(o)
    assert "youtube.com" in o.blok() and "youtubei.googleapis.com" in o.blok() and "yt3.ggpht.com" in o.blok()
    idna = al.normalize("çiçekçi.com.tr")
    assert idna.startswith("xn--") and idna in o.blok() and al.normalize("ÖRNEK-site.ORG") in o.blok() and "ornek.co.uk" in o.blok()


# ---------------------------------------------------------------- sureli izin

def test_sureli_izin_her_yenilemede_uzar(o):
    o.motor.oturum_basladi()
    o.yardimci()
    for _ in range(5):                                               # 5 dk boyunca her 60 sn yenileme
        o.ilerle(mt.YENILEME_SN)
        assert o.motor.yenile() is True
        d = o.yardimci()
        assert d["aktif"] is True and d["bitis"] == int(o.saat.t) + mt.SURELI_IZIN_SN
        assert o.blok() == _beklenen_pc(o)
    # ilk izin (T0+180) coktan gecti; yenilemeler sayesinde blok duruyor
    assert o.saat.t > T0 + mt.SURELI_IZIN_SN


def test_uygulama_olunce_en_gec_3_dk_da_blok_kalkar(o):
    o.motor.oturum_basladi()
    o.yardimci()
    o.ilerle(60)
    o.motor.yenile()
    o.yardimci()
    son_yenileme = int(o.saat.t)
    # uygulama oldu: artik ne yenileme ne temizle gelir
    o.ilerle(mt.SURELI_IZIN_SN - 1)
    assert o.yardimci()["aktif"] is True and o.blok()
    o.ilerle(1)
    d = o.yardimci()
    assert int(o.saat.t) - son_yenileme <= 180
    assert o.blok() is None and o.hosts.read_bytes() == ORIJINAL
    assert d["aktif"] is False


def test_uygulama_yeniden_acilinca_suren_oturumda_engel_geri_gelir(o):
    o.motor.oturum_basladi()
    o.yardimci()
    o.ilerle(200)                                                    # coktu; izin doldu
    o.yardimci()
    assert o.blok() is None
    o.mod = "calisiyor"                                              # P1: kalici oturum suruyor
    o.yeni_uygulama()                                                # yeni istemci: _son_sira sifirdan
    o.motor.uygulama_acildi()
    d = o.yardimci()
    assert d["son_hata"] is None and o.blok() == _beklenen_pc(o)


# ---------------------------------------------------------------- erken kapatma (30 sn + onay)

def test_30_sn_ve_onayla_erken_kapatma_blogu_kaldirir_oturum_boyunca_geri_gelmez(o):
    o.motor.oturum_basladi()
    o.yardimci()
    assert o.sunucu.kapatma_baslat()
    o.ilerle(mt.KAPATMA_BEKLEME_SN - 1)
    assert o.sunucu.kapatma_onayla() is False                        # sure dolmadan olmaz
    o.yardimci()
    assert o.blok() == _beklenen_pc(o)
    o.ilerle(1)
    assert o.sunucu.kapatma_onayla() is True
    o.yardimci()
    assert o.blok()                                                  # temizle gitti; blok sureli izin dolunca kalkar
    o.ilerle(60)
    o.motor.yenile()                                                 # zamanlayici engeli uzatmaz
    o.yardimci()
    o.ilerle(mt.SURELI_IZIN_SN)
    o.motor.yenile()
    d = o.yardimci()
    assert o.blok() is None and o.hosts.read_bytes() == ORIJINAL and d["aktif"] is False
    o.motor.oturum_bitti()
    o.ilerle(5)
    o.motor.oturum_basladi()                                         # sonraki oturumda engel yeniden gelir
    o.yardimci()
    assert o.blok() == _beklenen_pc(o)


# ---------------------------------------------------------------- liste degisikligi

def test_oturumda_liste_degisince_blok_guncellenir(o):
    o.motor.oturum_basladi()
    o.yardimci()
    onceki = o.blok()

    o.ilerle(1)
    assert o.sunucu.ekle("Haber", "ornekhaber.com", al.HEDEF_PC)[0]
    o.yardimci()
    assert "ornekhaber.com" in o.blok() and "www.ornekhaber.com" in o.blok()

    o.ilerle(1)
    assert o.sunucu.hedef_ayarla("youtube", al.HEDEF_IKISI)
    o.yardimci()
    assert "youtube.com" in o.blok()

    # Azaltan degisiklikler (pasif / hedef telefon) oturum surerken blogu KUCULTMEZ; oturum bitince gecerli olur
    o.ilerle(1)
    assert o.sunucu.aktif_ayarla("instagram", False)
    o.yardimci()
    assert "instagram.com" in o.blok() and o.blok() == _beklenen_pc(o)

    o.ilerle(1)
    assert o.sunucu.hedef_ayarla("x", al.HEDEF_TELEFON)
    o.yardimci()
    assert "x.com" in o.blok() and o.blok() == _beklenen_pc(o)
    assert o.blok() != onceki
    assert o.hosts.read_bytes().count(b"# OPUS-BEGIN") == 1
    assert o.hosts.read_bytes().startswith(ORIJINAL)

    # tum PC siteleri kapatilsa da oturum boyunca blok kalir; oturum bitince kalkar, sonraki oturumda gelmez
    for s in o.motor.liste.siteler():
        o.motor.liste.aktif_ayarla(s["kimlik"], False)
    o.ilerle(1)
    o.motor.liste_degisti()
    o.yardimci()
    assert o.blok() == _beklenen_pc(o) and "instagram.com" in o.blok()
    o.ilerle(1)
    o.motor.oturum_bitti()
    o.ilerle(1)
    o.motor.oturum_basladi()
    o.yardimci()
    o.ilerle(mt.SURELI_IZIN_SN)                     # eski blok kendi suresinde kalkar; yeni oturum PC sitesi istemez
    o.motor.yenile()
    o.yardimci()
    assert o.blok() is None and o.hosts.read_bytes() == ORIJINAL


def test_iki_yoklama_arasinda_birden_cok_degisiklik_son_durum_uygulanir(o):
    """Yardimci 2 sn'de bir okur; arada birden cok istek yazilirsa sonuncusu gecerli olmali."""
    o.motor.oturum_basladi()
    o.sunucu.ekle("A", "ornek-a.com", al.HEDEF_PC)
    o.sunucu.aktif_ayarla("tiktok", False)
    o.yardimci()
    # tiktok oturumda pasif yapildi: oturum bitene dek engelli kalir (kullanici karari A)
    assert o.blok() == _beklenen_pc(o) and "ornek-a.com" in o.blok() and "tiktok.com" in o.blok()
    o.motor.oturum_bitti()
    o.motor.oturum_basladi()
    o.motor.oturum_bitti()
    o.ilerle(mt.SURELI_IZIN_SN)
    o.yardimci()
    assert o.blok() is None


# ---------------------------------------------------------------- bayt korumasi

@pytest.mark.parametrize("icerik", [ORIJINAL, ORIJINAL + b"\r\n", b"", b"127.0.0.1 a.test\n# yalniz LF\n",
                                    b"\xff\xfe\x00\x01 ikili\r\n\x80\x81"])
def test_tam_dongu_sonunda_hosts_bayt_bayt_ayni(tmp_path, icerik):
    o = Ortam(tmp_path, icerik)
    o.yardimci()
    assert o.hosts.read_bytes() == icerik
    o.motor.oturum_basladi()
    o.yardimci()
    assert o.blok() == _beklenen_pc(o)
    assert o.hosts.read_bytes().startswith(icerik)
    o.ilerle(60)
    o.motor.yenile()
    o.sunucu.ekle("B", "ornek-b.com", al.HEDEF_PC)
    o.yardimci()
    assert o.hosts.read_bytes().startswith(icerik)
    o.motor.uygulama_kapaniyor()                  # oturumda kapanis: engel hemen kalkmaz (kullanici karari)
    o.yardimci()
    assert o.blok()
    o.ilerle(mt.SURELI_IZIN_SN)                     # sureli izin dolunca yardimci kendisi kaldirir
    o.yardimci()
    assert o.hosts.read_bytes() == icerik


# ---------------------------------------------------------------- yardimci acilis temizligi (dongu modu, gercek saat)

def _bekle(kosul, sure=30):
    son = time.time() + sure
    while time.time() < son:
        try:
            if kosul():
                return True
        except OSError:
            pass
        time.sleep(0.2)
    return False


def test_yardimci_acilista_eski_blogu_temizler_sonra_motorun_istegini_isler(tmp_path):
    """Onceki oturumdan (bilgisayar kapanmadan once) kalan blok + 'aktif' ic durum: yardimci baslar baslamaz kaldirir;
    sonra calisan uygulamanin motoru gercek saatle engel ister ve dongu onu uygular."""
    o = Ortam(tmp_path)
    o.saat = time.time                                               # gercek saat (dongu modu -SaatSn almaz)
    o.yeni_uygulama()
    o.motor.oturum_basladi()
    # once eski bir blok olustur (tek tur, gercek saat)
    p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(BETIK),
                        "-Klasor", str(o.klasor), "-HostsYolu", str(o.hosts), "-FlushAtla", "-TekTur"],
                       capture_output=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert o.blok() == _beklenen_pc(o)
    assert json.loads((o.klasor / "ic_durum.json").read_text(encoding="utf-8-sig"))["aktif"] is True

    # yeniden baslatma: istek dosyasi ayni kalir (zaten islenmis), yardimci acilis temizligi yapmali
    dongu = subprocess.Popen([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                              str(BETIK), "-Klasor", str(o.klasor), "-HostsYolu", str(o.hosts), "-FlushAtla",
                              "-AraSn", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert _bekle(lambda: o.hosts.read_bytes() == ORIJINAL)
        assert _bekle(lambda: (o.istemci.durum() or {}).get("aktif") is False)
        time.sleep(2.5)                                              # birkac tur: eski istek blogu geri getirmemeli
        assert o.hosts.read_bytes() == ORIJINAL
        o.motor.yenile()                                             # uygulamanin 60 sn'lik yenilemesi
        assert _bekle(lambda: o.blok() == _beklenen_pc(o))
        assert dongu.poll() is None                                  # temizle sureli izni bekler (<=3 dk): burada bitti
    finally:
        dongu.kill()
        dongu.wait(timeout=30)


# ---------------------------------------------------------------- dosya yarisi (yardimci istek.json'u okurken)

def _paylasimli_ac(yol):
    """Yardimcinin yaptigi gibi istek.json'u FileShare.ReadWrite|Delete ile acik tutar (ctypes CreateFileW)."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]
    h = k32.CreateFileW(str(yol), 0x80000000, 0x1 | 0x2 | 0x4, None, 3, 0x80, None)   # GENERIC_READ, paylasim RWD
    assert h not in (None, wintypes.HANDLE(-1).value), ctypes.get_last_error()
    return lambda: k32.CloseHandle(wintypes.HANDLE(h))


def test_yardimci_istegi_okurken_gelen_temizle_kaybolmamali(o):
    """Yardimci 2 sn'de bir istek.json'u birkac ms acik tutar. Tam o anda oturum biterse os.replace WinError 5 alir.
    Beklenen: temizle sonradan yine ulasir (istemci yeniden dener ya da motor sonraki yenilemede tekrar gonderir);
    blok sureli izin dolana (<=3 dk) kadar kalmamali."""
    o.motor.oturum_basladi()
    o.yardimci()
    assert o.blok()
    kapat = _paylasimli_ac(o.istemci.istek_yolu)
    try:
        o.ilerle(5)
        o.motor.oturum_bitti()                                   # tam yardimcinin okuma anina denk geldi
    finally:
        kapat()
    o.ilerle(mt.YENILEME_SN)
    o.motor.yenile()                                             # bir sonraki zamanlayici turu
    o.yardimci()
    assert o.istemci.son_hata is None and o.motor._temizle_bekliyor is False, "temizle kayboldu"
    assert o.durum()["son_sira"] == o.istemci._son_sira   # yardimci son temizle istegini kabul etti
    o.ilerle(mt.SURELI_IZIN_SN)                                  # engel kendi suresinde kalkar
    o.yardimci()
    assert o.blok() is None
