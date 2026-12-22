"""Site engeli yardimcisi (eklentiler/site_engeli/yardimci/*.ps1) testleri.

Betik powershell.exe (5.1) alt sureciyle, YALNIZ gecici klasorde calistirilir: sahte hosts + sahte veri klasoru,
-TekTur / -YalnizTemizle, -FlushAtla, -SaatSn. Gercek hosts'a, kayit defterine, ProgramData'ya dokunulmaz; kur/kaldir
betikleri calistirilmaz, yalniz sozdizimi denetlenir.
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from eklentiler.site_engeli import alanlar as al
from eklentiler.site_engeli import istemci as ist

KOK = Path(__file__).resolve().parent.parent
YARDIMCI = KOK / "eklentiler" / "site_engeli" / "yardimci"
BETIK = YARDIMCI / "opus_site_yardimci.ps1"
PS = shutil.which("powershell.exe") or (Path(os.environ.get("SystemRoot", r"C:\Windows"))
                                       / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")

# CI'nin Windows yardimci isi CARBON_CI_PS51_ZORUNLU=1 verir: PowerShell 5.1 bulunamazsa testler sessizce atlanmaz, kirilir.
pytestmark = pytest.mark.skipif(not os.environ.get("CARBON_CI_PS51_ZORUNLU") and (os.name != "nt" or not Path(PS).exists()),
                                reason="Windows PowerShell 5.1 gerekli")

T0 = 1_800_000_000          # sabit saat (epoch sn); betige -SaatSn ile verilir
ANAHTAR = "ab" * 32

# Blok disi: yorumlar, Latin-1/UTF-8 baytlari, karisik satir sonlari, sonda satir sonu YOK
ORIJINAL = (b"# Ornek hosts dosyasi (test verisi)\r\n#\r\n# \xe7\xf6\xfc \xc3\xa7 bayt testi\r\n"
            b"127.0.0.1 yerel.test\n\r\n192.168.1.5 nas.ev   # yorum\r\n\t# girintili\r\n# son satir")


@pytest.fixture
def ortam(tmp_path):
    klasor = tmp_path / "OpusSiteEngel"
    (klasor / "istek").mkdir(parents=True)
    (klasor / "anahtar.txt").write_text(ANAHTAR, encoding="ascii")
    hosts = tmp_path / "etc" / "hosts"
    hosts.parent.mkdir()
    hosts.write_bytes(ORIJINAL)
    return klasor, hosts


def calistir(ortam, saat=T0, mod="-TekTur"):
    klasor, hosts = ortam
    p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(BETIK),
                        "-Klasor", str(klasor), "-HostsYolu", str(hosts), "-FlushAtla", "-SaatSn", str(saat), mod],
                       capture_output=True, timeout=120)
    assert p.returncode == 0, p.stderr.decode("utf-8", "replace") + p.stdout.decode("utf-8", "replace")
    return p


def durum(ortam):
    return json.loads((ortam[0] / "durum.json").read_text(encoding="utf-8-sig"))


def istemci(ortam, saat=T0):
    return ist.YardimciIstemcisi(klasor=ortam[0], saat=lambda: saat)


def elle_istek(ortam, sira, komut, bitis, alanlar, anahtar=ANAHTAR, imza=None):
    if imza is None:
        metin = ist.imza_metni(1, sira, komut, bitis, alanlar).encode("utf-8")      # ASCII disi alan testleri icin
        imza = hmac.new(bytes.fromhex(anahtar), metin, hashlib.sha256).hexdigest()
    d = {"surum": 1, "sira": sira, "komut": komut, "bitis": bitis, "alanlar": alanlar, "imza": imza}
    (ortam[0] / "istek" / "istek.json").write_text(json.dumps(d), encoding="ascii")


def blok_alanlari(hosts):
    metin = hosts.read_bytes().decode("latin-1")
    m = re.search(r"# OPUS-BEGIN[^\r\n]*\r\n(.*?)# OPUS-END\r\n", metin, re.S)
    if not m:
        return None
    return [s.split()[1] for s in m.group(1).splitlines() if s.startswith("0.0.0.0 ")]


# ---------------------------------------------------------------- engelle / temizle, bayt korumasi

def test_engelle_blok_ekler_temizle_bayt_bayt_geri_alir(ortam):
    klasor, hosts = ortam
    assert istemci(ortam).engelle(["youtube.com", "x.com"], 180)
    calistir(ortam)
    icerik = hosts.read_bytes()
    assert icerik.startswith(ORIJINAL)                     # blok disi aynen korunur
    alanlar = blok_alanlari(hosts)
    assert alanlar == al.genislet(["youtube.com", "x.com"])
    assert b":: youtube.com\r\n" in icerik and b"0.0.0.0 www.youtube.com\r\n" in icerik
    d = durum(ortam)
    assert d["aktif"] is True and d["bitis"] == T0 + 180 and d["alan_sayisi"] == len(alanlar) and d["son_hata"] is None
    assert (klasor / "hosts.onceki").read_bytes() == ORIJINAL   # [IO.File]::Replace yedegi

    assert istemci(ortam, T0 + 5).temizle()
    calistir(ortam, T0 + 5)
    assert blok_alanlari(hosts) == alanlar                 # temizle suren engeli kaldirmaz (sahte temizle kacisi yok)
    d = durum(ortam)
    assert d["aktif"] is True and d["son_hata"] is None and d["son_sira"] > T0 * 1000
    calistir(ortam, T0 + 180)                              # sure dolunca kalkar
    assert hosts.read_bytes() == ORIJINAL                  # sonda satir sonu yoktu: o da geri alindi
    assert durum(ortam)["aktif"] is False


def test_satir_sonuyla_biten_hosts_ve_mevcut_blok_degistirilir(ortam):
    klasor, hosts = ortam
    orijinal = b"127.0.0.1 a.test\n# sonda LF var\n"
    hosts.write_bytes(orijinal)
    istemci(ortam).engelle(["tiktok.com"], 180)
    calistir(ortam)
    assert hosts.read_bytes().startswith(orijinal + b"# OPUS-BEGIN\r\n")
    istemci(ortam, T0 + 1).engelle(["instagram.com"], 180)    # yeni liste eklenir; eski alan kendi bitisine kadar kalir
    calistir(ortam, T0 + 1)
    assert blok_alanlari(hosts) == al.genislet(["instagram.com", "tiktok.com"])   # once istek, sonra suren eski
    assert hosts.read_bytes().count(b"# OPUS-BEGIN") == 1
    calistir(ortam, T0 + 180)                                     # tiktok'un suresi doldu, instagram suruyor
    assert blok_alanlari(hosts) == al.genislet(["instagram.com"])
    assert hosts.read_bytes().count(b"# OPUS-BEGIN") == 1
    calistir(ortam, T0 + 181)
    assert hosts.read_bytes() == orijinal


def test_icerik_ayniysa_hosts_yazilmaz(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 300)
    calistir(ortam)
    (klasor / "hosts.onceki").unlink()
    once = hosts.stat().st_mtime_ns
    calistir(ortam, T0 + 10)                               # yeni istek yok, sure dolmadi
    assert not (klasor / "hosts.onceki").exists()
    assert hosts.stat().st_mtime_ns == once
    # temizken temizle: hosts'a hic dokunulmaz
    calistir(ortam, T0 + 300)                              # sure doldu, blok kalkti
    assert hosts.read_bytes() == ORIJINAL
    (klasor / "hosts.onceki").unlink()
    istemci(ortam, T0 + 310).temizle()
    calistir(ortam, T0 + 310)
    calistir(ortam, T0 + 311)
    assert not (klasor / "hosts.onceki").exists() and hosts.read_bytes() == ORIJINAL


def test_bozuk_blok_temkinli_kaldirilir(ortam):
    klasor, hosts = ortam
    hosts.write_bytes(b"# ust\r\n# OPUS-BEGIN\r\n0.0.0.0 eski.com\r\n:: eski.com\r\n10.0.0.1 kullanici.satiri\r\n")
    calistir(ortam, mod="-YalnizTemizle")
    assert hosts.read_bytes() == b"# ust\r\n10.0.0.1 kullanici.satiri\r\n"


def test_hosts_yoksa_olusturulur_ve_bos_kalinca_silinmez(ortam):
    klasor, hosts = ortam
    hosts.unlink()
    calistir(ortam)
    assert not hosts.exists()                              # bos durum: dosya yaratilmaz
    istemci(ortam).engelle(["youtube.com"], 120)
    calistir(ortam)
    assert hosts.read_bytes().startswith(b"# OPUS-BEGIN\r\n")
    calistir(ortam, T0 + 120)
    assert hosts.read_bytes() == b""


# ---------------------------------------------------------------- imza / sira

def test_yanlis_imza_reddedilir(ortam):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, ["youtube.com"], anahtar="cd" * 32)
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL
    d = durum(ortam)
    assert d["aktif"] is False and "imza" in d["son_hata"]
    # imzali metin degistirilmis (alan eklenmis) istek de reddedilir
    imza = ist.imzala(bytes.fromhex(ANAHTAR), ist.imza_metni(1, T0 * 1000 + 1, "engelle", T0 + 100, ["youtube.com"]))
    elle_istek(ortam, T0 * 1000 + 1, "engelle", T0 + 100, ["youtube.com", "ornek.com"], imza=imza)
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL


def test_anahtar_yoksa_reddedilir(ortam):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, ["youtube.com"])
    (klasor / "anahtar.txt").write_text("kisa", encoding="ascii")
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL and "anahtar" in durum(ortam)["son_hata"]


def test_sira_yeniden_oynatma_ve_saat_reddi(ortam):
    klasor, hosts = ortam
    sira = T0 * 1000
    elle_istek(ortam, sira, "engelle", T0 + 100, ["youtube.com"])
    calistir(ortam)
    assert durum(ortam)["aktif"] is True
    # ayni sira, farkli (gecerli imzali) icerik: reddedilir
    elle_istek(ortam, sira, "temizle", 0, [])
    calistir(ortam, T0 + 1)
    d = durum(ortam)
    assert d["aktif"] is True and "sira" in d["son_hata"]
    # daha eski sira
    elle_istek(ortam, sira - 5, "temizle", 0, [])
    calistir(ortam, T0 + 1)
    assert durum(ortam)["aktif"] is True
    # saatten 120 sn'den uzak sira (ileri ve geri)
    elle_istek(ortam, (T0 + 200) * 1000, "temizle", 0, [])
    calistir(ortam, T0 + 2)
    assert durum(ortam)["aktif"] is True and "saat" in durum(ortam)["son_hata"]
    # gecerli yeni sira kabul edilir (suren engel yine de sure dolunca kalkar)
    elle_istek(ortam, (T0 + 3) * 1000, "temizle", 0, [])
    calistir(ortam, T0 + 3)
    d = durum(ortam)
    assert d["aktif"] is True and d["son_hata"] is None and d["son_sira"] == (T0 + 3) * 1000
    calistir(ortam, T0 + 100)
    assert durum(ortam)["aktif"] is False and hosts.read_bytes() == ORIJINAL


# ---------------------------------------------------------------- engel istekle kisaltilamaz

def test_sahte_temizle_suren_engeli_kaldirmaz(ortam):
    """anahtar.txt okunabilir: kullanici kendi imzali temizle istegini yazsa da engel suresi dolmadan kalkmaz."""
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com", "x.com"], 180)
    calistir(ortam)
    beklenen = blok_alanlari(hosts)
    for i in range(1, 4):
        elle_istek(ortam, (T0 + i) * 1000, "temizle", 0, [])
        calistir(ortam, T0 + i)
        assert blok_alanlari(hosts) == beklenen and durum(ortam)["aktif"] is True
    calistir(ortam, T0 + 179)
    assert blok_alanlari(hosts) == beklenen
    calistir(ortam, T0 + 180)
    assert hosts.read_bytes() == ORIJINAL


def test_kisa_engelle_sureyi_ve_alanlari_azaltamaz(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com", "x.com"], 600)
    calistir(ortam)
    # tek alanli, 2 sn'lik yeni istek: x.com dusmez, youtube.com'un bitisi geri cekilmez
    elle_istek(ortam, (T0 + 1) * 1000, "engelle", T0 + 3, ["youtube.com"])
    calistir(ortam, T0 + 1)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com", "x.com"])
    calistir(ortam, T0 + 10)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com", "x.com"])
    d = durum(ortam)
    assert d["aktif"] is True and d["bitis"] == T0 + 600
    calistir(ortam, T0 + 600)
    assert hosts.read_bytes() == ORIJINAL


def test_yenilemede_cikarilan_alan_kendi_bitisinde_kalkar(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com", "x.com"], 180)
    calistir(ortam)
    istemci(ortam, T0 + 60).engelle(["youtube.com"], 180)       # x.com listeden cikti
    calistir(ortam, T0 + 60)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com", "x.com"])
    calistir(ortam, T0 + 180)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com"])
    d = durum(ortam)
    assert d["aktif"] is True and d["bitis"] == T0 + 240
    ic = json.loads((klasor / "ic_durum.json").read_text(encoding="utf-8-sig"))
    assert ic["alan_bitisleri"] == [T0 + 240] * len(ic["alanlar"])
    calistir(ortam, T0 + 240)
    assert hosts.read_bytes() == ORIJINAL


def test_cop_alanlarla_doldurma_suren_alani_dusuremez(ortam):
    """Toplam alan siniri dolunca yeni alan eklenmez; suresi dolmamis eski alan hic erken dusmez."""
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 600)
    calistir(ortam)
    for i in (1, 2, 3):
        elle_istek(ortam, (T0 + i) * 1000, "engelle", T0 + 100, [f"c{i}-{j}.ornek.com" for j in range(600)])
        calistir(ortam, T0 + i)
        alanlar = blok_alanlari(hosts)
        assert "youtube.com" in alanlar and "www.youtube.com" in alanlar and len(alanlar) <= 1200
    assert durum(ortam)["alan_sayisi"] == 1200
    calistir(ortam, T0 + 100)                              # cop alanlarin suresi doldu, youtube suruyor
    assert blok_alanlari(hosts) == al.genislet(["youtube.com"])


def test_eski_surum_ic_durumu_tek_bitisle_okunur(ortam):
    """Guncellemeden once yazilmis ic_durum.json (alan_bitisleri yok): tum alanlar ortak bitisle surer."""
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 300)
    calistir(ortam)
    yol = klasor / "ic_durum.json"
    ic = json.loads(yol.read_text(encoding="utf-8-sig"))
    del ic["alan_bitisleri"]
    yol.write_text(json.dumps(ic), encoding="utf-8")
    calistir(ortam, T0 + 10)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com"]) and durum(ortam)["bitis"] == T0 + 300
    calistir(ortam, T0 + 300)
    assert hosts.read_bytes() == ORIJINAL


def test_saat_geri_alininca_sira_kilidi_cozulur_tekrar_oynatma_yine_red(ortam):
    klasor, hosts = ortam
    ileri = T0 + 86_400                                    # saat yanlislikla 1 gun ileriydi
    istemci(ortam, ileri).engelle(["youtube.com"], 180)
    calistir(ortam, ileri)
    assert durum(ortam)["son_sira"] == ileri * 1000
    # saat duzeltildi: dogru saatli yeni istek kabul edilmeli (son_sira sifirlanir)
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, ["x.com"])
    calistir(ortam, T0)
    d = durum(ortam)
    assert d["son_hata"] is None and d["aktif"] is True and d["son_sira"] == T0 * 1000
    # ileri saatle yazilmis engel kisaltilmaz ama en cok izin suresi (900 sn) kadar surer, gunlerce kalmaz
    assert blok_alanlari(hosts) == ["x.com"] + al.genislet(["youtube.com"])
    assert d["bitis"] == T0 + 900
    # ayni sira yeniden: yine red (kilit gercek tekrar oynatmada calisir)
    elle_istek(ortam, T0 * 1000, "temizle", 0, [])
    calistir(ortam, T0 + 1)
    assert "sira" in durum(ortam)["son_hata"] and durum(ortam)["aktif"] is True
    # tolerans icindeki ileri son_sira sifirlanmaz (eski sira yine red)
    elle_istek(ortam, T0 * 1000 + 60_000, "temizle", 0, [])
    calistir(ortam, T0 + 1)
    elle_istek(ortam, T0 * 1000 + 30_000, "engelle", T0 + 100, ["x.com"])
    calistir(ortam, T0 + 1)
    assert "sira" in durum(ortam)["son_hata"]
    calistir(ortam, T0 + 900)
    assert hosts.read_bytes() == ORIJINAL


def test_kilitli_istek_dosyasi_son_hatayi_kirletmez(ortam):
    """Istek tam o an yaziliyor/kilitliyse yardimci sessizce bir sonraki tura birakir."""
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 180)
    yol = klasor / "istek" / "istek.json"
    import msvcrt
    with open(yol, "r+b") as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)    # bayt kilidi: okuma IOException verir
        try:
            calistir(ortam)
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    d = durum(ortam)
    assert d["son_hata"] is None and d["aktif"] is False
    calistir(ortam, T0 + 1)                                # kilit kalkinca islenir
    d = durum(ortam)
    assert d["son_hata"] is None and d["aktif"] is True
    assert "okunamadi" in (klasor / "kayit.log").read_text(encoding="utf-8")


def test_ayni_istek_dosyasi_ikinci_kez_islenmez(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 100)
    calistir(ortam)
    calistir(ortam, T0 + 1)                                # dosya hala orada: hata uretmez
    assert durum(ortam)["son_hata"] is None


# ---------------------------------------------------------------- komut / alan / bitis denetimi

@pytest.mark.parametrize("alanlar", [
    ["microsoft.com"], ["update.microsoft.com"], ["windowsupdate.com"], ["localhost"], ["1.2.3.4"],
    ["YouTube.com"], ["google.com"], ["www.google.com"], ["a..com"], ["-a.com"], ["youtube"], ["ornek.c0m"],
    ["youtube.com", "evil.com\r\n1.2.3.4 bank.com"], ["xn--.com"], ["ornek.com:80"], ["*.ornek.com"],
    ["\u212aornek.com"], [""], [],
    # alt alanlar: korumali sonekler ve paylasilan altyapi (izin listesi disi) varsayilan red
    ["dl.google.com"], ["update.googleapis.com"], ["mmg.whatsapp.net"], ["download.mozilla.org"],
    ["accounts.google.com"], ["ocsp.pki.goog"], ["x.azureedge.net"], ["rr1.googlevideo.com"], ["m.youtubei.googleapis.com"],
    ["tr.pool.ntp.org"], ["update.avira.com"], ["brave.com"], ["ocsp.kamusm.gov.tr"],
])
def test_kotu_alan_istegi_tamamen_reddedilir(ortam, alanlar):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, alanlar)
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL
    d = durum(ortam)
    assert d["aktif"] is False and "alan" in d["son_hata"]       # imza gecerli; red alan denetiminden


def test_paylasilan_altyapinin_belirli_alt_alani_kabul(ortam):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, ["youtubei.googleapis.com", "yt3.ggpht.com", "xn--bcher-kva.de"])
    calistir(ortam)
    assert blok_alanlari(hosts) == ["youtubei.googleapis.com", "yt3.ggpht.com", "xn--bcher-kva.de"]


def test_cok_fazla_alan_reddedilir(ortam):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, [f"s{i}.ornek.com" for i in range(601)])
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL and durum(ortam)["son_hata"]
    elle_istek(ortam, T0 * 1000 + 1, "engelle", T0 + 100, [f"s{i}.ornek.com" for i in range(600)])
    calistir(ortam)
    assert durum(ortam)["alan_sayisi"] == 600


@pytest.mark.parametrize("komut,bitis", [("engelle", T0 + 901), ("engelle", T0), ("engelle", T0 - 5),
                                         ("ENGELLE", T0 + 100), ("yonlendir", T0 + 100), ("calistir", T0 + 100)])
def test_bitis_ve_komut_denetimi(ortam, komut, bitis):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, komut, bitis, ["youtube.com"])
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL and durum(ortam)["son_hata"]


@pytest.mark.parametrize("ham", [b"{bozuk", b"[1,2]", b"\x00\xff", b'{"surum":2}',
                                 b'{"surum":1,"sira":"1","komut":"temizle","bitis":0,"alanlar":[],"imza":"00"}'])
def test_bozuk_istek_reddedilir(ortam, ham):
    klasor, hosts = ortam
    (klasor / "istek" / "istek.json").write_bytes(ham)
    calistir(ortam)
    assert hosts.read_bytes() == ORIJINAL and durum(ortam)["son_hata"]


def test_buyuk_istek_okunmaz(ortam):
    klasor, hosts = ortam
    (klasor / "istek" / "istek.json").write_bytes(b" " * 300_000)
    calistir(ortam)
    assert "buyuk" in durum(ortam)["son_hata"]


# ---------------------------------------------------------------- sureli izin, acilis temizligi

def test_sure_dolunca_blok_kalkar(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 180)
    calistir(ortam)
    calistir(ortam, T0 + 179)
    assert blok_alanlari(hosts) and durum(ortam)["aktif"] is True
    calistir(ortam, T0 + 180)
    assert hosts.read_bytes() == ORIJINAL
    d = durum(ortam)
    assert d["aktif"] is False and d["bitis"] is None


def test_yenileme_sureyi_uzatir(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 180)
    calistir(ortam)
    istemci(ortam, T0 + 60).engelle(["youtube.com"], 180)
    calistir(ortam, T0 + 60)
    calistir(ortam, T0 + 200)
    assert durum(ortam)["aktif"] is True
    calistir(ortam, T0 + 240)
    assert hosts.read_bytes() == ORIJINAL


def test_acilis_temizligi_blogu_kaldirir_siray_korur(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 600)
    calistir(ortam)
    assert blok_alanlari(hosts)
    calistir(ortam, T0 + 1, mod="-YalnizTemizle")
    assert hosts.read_bytes() == ORIJINAL
    d = durum(ortam)
    assert d["aktif"] is False and d["son_sira"] == T0 * 1000
    calistir(ortam, T0 + 2)                                # ayni istek dosyasi tekrar islenmez, blok geri gelmez
    assert hosts.read_bytes() == ORIJINAL


def test_hosts_disaridan_silinen_blok_aktifken_geri_yazilir(ortam):
    klasor, hosts = ortam
    istemci(ortam).engelle(["youtube.com"], 300)
    calistir(ortam)
    hosts.write_bytes(ORIJINAL)
    calistir(ortam, T0 + 5)
    assert blok_alanlari(hosts) == al.genislet(["youtube.com"])


def test_kayit_ve_durum_kucuk_kalir(ortam):
    klasor, hosts = ortam
    elle_istek(ortam, T0 * 1000, "engelle", T0 + 100, [f"s{i}.ornek.com" for i in range(600)])
    calistir(ortam)
    assert (klasor / "durum.json").stat().st_size < 65536   # istemci.durum() siniri
    assert istemci(ortam).durum()["alan_sayisi"] == 600
    assert (klasor / "kayit.log").exists()


def test_dongu_modu_acilista_temizler_ve_istegi_isler(ortam):
    """Varsayilan (gorev) modu: acilis temizligi + 1 sn yoklama; gercek saat. Gecici klasorde kisa sure calisir."""
    import time
    klasor, hosts = ortam
    hosts.write_bytes(ORIJINAL + b"\r\n# OPUS-BEGIN\r\n0.0.0.0 eski.com\r\n# OPUS-END\r\n")
    p = subprocess.Popen([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(BETIK),
                          "-Klasor", str(klasor), "-HostsYolu", str(hosts), "-FlushAtla", "-AraSn", "1"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def bekle(kosul, sure=30):
        son = time.time() + sure
        while time.time() < son:
            try:
                if kosul():
                    return True
            except OSError:                                # hosts tam o an degistiriliyor olabilir
                pass
            time.sleep(0.2)
        return False

    try:
        assert bekle(lambda: hosts.read_bytes() == ORIJINAL + b"\r\n")
        assert ist.YardimciIstemcisi(klasor=klasor).engelle(["youtube.com"], 8)
        assert bekle(lambda: blok_alanlari(hosts) == al.genislet(["youtube.com"]))
        assert ist.YardimciIstemcisi(klasor=klasor).temizle()     # suren engeli kaldirmaz; en az 30 sn dolunca kalkar
        assert bekle(lambda: hosts.read_bytes() == ORIJINAL + b"\r\n", sure=60)
        assert p.poll() is None                            # hala calisiyor
    finally:
        p.kill()
        p.wait(timeout=30)


def test_sozdizimi_denetimi_hatayi_yakalar(tmp_path):
    bozuk = tmp_path / "bozuk.ps1"
    bozuk.write_text("function f { if ($true) { ", encoding="ascii")
    assert _sozdizimi(bozuk).returncode != 0


# ---------------------------------------------------------------- tutarlilik ve sozdizimi

def test_guvenli_konum_denetimi_salt_okuma(tmp_path):
    """kur/kaldir'in 'yalniz yonetici yazar' denetimi (yalniz ACL OKUR): kullanici klasoru (bu proje, gecici klasor)
    reddedilir, System32 kabul edilir. Iki betikteki blok birebir ayni olmali."""
    kur = (YARDIMCI / "kur_site_yardimci.ps1").read_text(encoding="utf-8-sig")
    kaldir = (YARDIMCI / "kaldir_site_yardimci.ps1").read_text(encoding="utf-8-sig")

    def blok(metin):
        return metin[metin.index("$TRUSTED_INSTALLER_SID ="):metin.index("function Get-GuvenliKonumOnerisi")]

    assert blok(kur) == blok(kaldir)
    assert "0x40000000L" in blok(kur) and "0x10000000L" in blok(kur)
    sistem = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    betik = tmp_path / "konum.ps1"
    betik.write_text(
        "$SYSTEM_SID = New-Object Security.Principal.SecurityIdentifier 'S-1-5-18'\n"
        "$ADMINS_SID = New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544'\n" + blok(kur) +
        f"\n'proje=' + (Test-GuvenliKonum '{YARDIMCI}' @('{YARDIMCI / 'kur_site_yardimci.ps1'}'))"
        f"\n'gecici=' + (Test-GuvenliKonum '{tmp_path}' @())"
        f"\n'sistem=' + (Test-GuvenliKonum '{sistem}' @('{sistem / 'notepad.exe'}'))\n",
        encoding="utf-8-sig")
    p = subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(betik)],
                       capture_output=True, timeout=120)
    cikti = p.stdout.decode("utf-8", "replace")
    assert p.returncode == 0, cikti + p.stderr.decode("utf-8", "replace")
    assert "proje=False" in cikti and "gecici=False" in cikti
    if (sistem / "notepad.exe").exists():
        assert "sistem=True" in cikti


@pytest.mark.parametrize("ad", ["opus_site_yardimci.ps1", "kur_site_yardimci.ps1", "kaldir_site_yardimci.ps1"])
def test_betik_sozdizimi_ve_kodlama(ad):
    yol = YARDIMCI / ad
    bayt = yol.read_bytes()
    # PowerShell 5.1 BOM'suz dosyayi ANSI okur: ASCII disi karakter varsa UTF-8 BOM sart
    assert bayt.isascii() or bayt.startswith(b"\xef\xbb\xbf")
    p = _sozdizimi(yol)
    assert p.returncode == 0, p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")


def _sozdizimi(yol):
    """Betigi CALISTIRMADAN PowerShell 5.1 ayristiricisindan gecirir."""
    komut = ("$h=$null; $t=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('" + str(yol)
             + "', [ref]$t, [ref]$h); if ($h) { $h | ForEach-Object { $_.ToString() }; exit 1 }")
    return subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-Command", komut], capture_output=True, timeout=120)
