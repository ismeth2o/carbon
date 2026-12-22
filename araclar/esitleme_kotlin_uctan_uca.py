"""Uctan uca esitleme denemesi: GERCEK Python PC sunucusu (eklentiler/telefon_esitleme; gecici veritabani, araclar/
saldiri/ortam.Ortam) <-> GERCEK telefon istemcisi (telefon/.../ag/WifiEsitleme.kt; gercek soketler, UDP kesif).

Adimlar:
1. Kotlin araclari bulunur: kotlin-compiler-embeddable, kotlin-stdlib, kotlinx-coroutines-core jar'lari (OPUS_KOTLIN_LIB
   klasoru ya da /opt/gradle-*/lib, ~/.gradle) + java/javac. Yoksa ATLANDI (cikis 77).
2. Telefonun kabul ettigi ozel (RFC 1918) bir yerel IPv4 bulunur. Yoksa ve Linux'ta root ise 10.77.0.1/32 gecici olarak
   lo'ya eklenir (netlink; bitince kaldirilir). Hicbiri olmazsa ATLANDI (77).
3. telefon/.../ag + veri (Android'e bagli birkac dosya haric) + araclar/kotlin_saf/android taklitleri + test kaynagi
   ag/PcUctanUca.kt derlenir (gecici klasor).
4. PC sunucusu o adreste acilir, kod uretilir; telefon iki adimli eslesince PC'de aday belirir, betik telefonun gosterecegi
   kodu dosyaya yazip PC'de "Onayla"r (kullanici gibi). Kotlin istemci kesif, eslesme, durum, oturum ve tam esitlemeyi
   dener; PC tarafinda da eslesmenin kesinlestigi, teyit edildigi ve oturumun yazildigi denetlenir.

Kullanim: python araclar/esitleme_kotlin_uctan_uca.py      (cikis 0 gecti, 1 kaldi, 77 atlandi)
Test: tests/test_esitleme_kotlin_uctan_uca.py (araclar yoksa atlanir).
"""
import glob
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

TELEFON = KOK / "telefon" / "app" / "src"
TAKLIT = KOK / "araclar" / "kotlin_saf" / "android"
ATLANDI = 77
# JVM'de derlenemeyen (Android API'si) ya da denemeye gerekmeyen dosyalar; yerlerine araclar/kotlin_saf/android.
HARIC = ("ag/AnahtarKasasi.kt", "ag/AndroidAgBaglayici.kt", "veri/AndroidKapanisGecmisi.kt",
         "veri/AndroidKorumaDeposu.kt", "veri/OrtakBildirim.kt")
DENEME_ADRESI = "10.77.0.1"


class Atlandi(Exception):
    """Deneme bu makinede yapilamaz (arac ya da uygun adres yok)."""


# ---------------------------------------------------------------- araclar
def _java(ad):
    """java/javac yolu: PATH, JAVA_HOME, Android Studio'nun kendi JDK'si (Windows). Yoksa None."""
    kokler = [os.environ.get("JAVA_HOME"), os.path.join(os.environ.get("ProgramFiles", ""), "Android", "Android Studio", "jbr")]
    return shutil.which(ad) or next((y for k in kokler if k and (y := shutil.which(ad, path=os.path.join(k, "bin")))), None)


def kotlin_araclari():
    """-> {"derleyici": [jar...], "stdlib": jar, "coroutines": jar} | Atlandi."""
    if not _java("java") or not _java("javac"):
        raise Atlandi("java/javac yok")
    klasorler = [os.environ["OPUS_KOTLIN_LIB"]] if os.environ.get("OPUS_KOTLIN_LIB") else []
    klasorler += sorted(glob.glob("/opt/gradle-*/lib"), reverse=True)
    klasorler += sorted(glob.glob(str(Path.home() / ".gradle" / "wrapper" / "dists" / "*" / "*" / "*" / "lib")),
                        reverse=True)
    for k in klasorler:
        derleyici = glob.glob(os.path.join(k, "kotlin-compiler-embeddable-*.jar"))
        stdlib = glob.glob(os.path.join(k, "kotlin-stdlib-[0-9]*.jar"))
        cor = glob.glob(os.path.join(k, "kotlinx-coroutines-core-jvm-*.jar"))
        if derleyici and stdlib and cor:
            return {"klasor": k, "stdlib": stdlib[0], "coroutines": cor[0]}
    raise Atlandi("kotlin derleyicisi bulunamadi (OPUS_KOTLIN_LIB ile verilebilir)")


# ---------------------------------------------------------------- yerel ozel adres
def _ozel_mi(ip):
    a = [int(x) for x in ip.split(".")]
    return a[0] == 10 or (a[0] == 172 and 16 <= a[1] <= 31) or (a[0] == 192 and a[1] == 168)


def _baglanabilir(ip):
    s = socket.socket()
    try:
        s.bind((ip, 0))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _yerel_adresler():
    """Linux: /proc/net/fib_trie'deki yerel (/32 host LOCAL) IPv4 adresleri; Windows: bilgisayar adinin adresleri."""
    try:
        satirlar = Path("/proc/net/fib_trie").read_text().splitlines()
    except OSError:
        try:
            return socket.gethostbyname_ex(socket.gethostname())[2]
        except OSError:
            return []
    adresler = []
    for i, s in enumerate(satirlar):
        if "/32 host LOCAL" in s and i > 0:
            ip = satirlar[i - 1].strip().split()[-1]
            if ip not in adresler:
                adresler.append(ip)
    return adresler


def _netlink_adres(ip, ekle):
    """lo'ya ip/32 ekler (ekle=True) ya da kaldirir. Donus: hata kodu (0 basari, -17 zaten var)."""
    s = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 0)
    try:
        s.bind((0, 0))
        ipb = socket.inet_aton(ip)

        def rta(tur, veri):
            n = 4 + len(veri)
            return struct.pack("HH", n, tur) + veri + b"\0" * ((4 - n % 4) % 4)
        govde = struct.pack("BBBBI", socket.AF_INET, 32, 0, 0, socket.if_nametoindex("lo")) + rta(1, ipb) + rta(2, ipb)
        tur, bayrak = (20, 0x1 | 0x4 | 0x400 | 0x200) if ekle else (21, 0x1 | 0x4)
        s.send(struct.pack("IHHII", 16 + len(govde), tur, bayrak, 1, 0) + govde)
        return struct.unpack("i", s.recv(4096)[16:20])[0]
    finally:
        s.close()


def ozel_adres():
    """-> (ip, eklendi_mi) | Atlandi."""
    for ip in _yerel_adresler():
        if _ozel_mi(ip) and _baglanabilir(ip):
            return ip, False
    if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
        try:
            hata = _netlink_adres(DENEME_ADRESI, True)
        except OSError as e:
            raise Atlandi(f"deneme adresi eklenemedi: {e}") from None
        if hata in (0, -17) and _baglanabilir(DENEME_ADRESI):
            return DENEME_ADRESI, hata == 0
    raise Atlandi("telefonun kabul ettigi ozel bir yerel IPv4 yok (root ile 10.77.0.1 eklenebilirdi)")


# ---------------------------------------------------------------- derleme
def derle(araclar, hedef):
    """Kotlin alt kumesini + uctan uca kosucusunu hedef/sinif'a derler. Hata: RuntimeError (derleyici ciktisiyla)."""
    hedef = Path(hedef)
    java_cikti = hedef / "android"
    java_cikti.mkdir(parents=True, exist_ok=True)
    javalar = [str(p) for p in (TAKLIT / "java").rglob("*.java")]
    r = subprocess.run([_java("javac"), "-nowarn", "-d", str(java_cikti), *javalar], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("javac: " + r.stderr[-2000:])
    # Kaynak kopyasi: Kotlin 2.0.21 (Gradle'in gomulu derleyicisi) ikincil kurucuda ortuk alicili runCatching'i
    # cozemiyor (uygulamanin kendi Kotlin surumunde sorun yok); yalniz kopyada nitelenir.
    kaynak = hedef / "kaynak"
    main = TELEFON / "main" / "kotlin" / "com" / "opus" / "sayac"
    debug = TELEFON / "debug" / "kotlin" / "com" / "opus" / "sayac"     # sahteler yalniz debug kaynak kumesinde
    dosyalar = []
    for kok, alt in ((main, "ag"), (main, "veri"), (main, "veri/sahte"), (debug, "veri/sahte")):
        for p in sorted((kok / alt).glob("*.kt")):
            goreli = p.relative_to(kok).as_posix()
            if goreli in HARIC:
                continue
            k = kaynak / goreli
            k.parent.mkdir(parents=True, exist_ok=True)
            metin = p.read_text(encoding="utf-8")
            if goreli == "ag/WifiEsitleme.kt":
                metin = metin.replace("kurulumMs = { runCatching {", "kurulumMs = { kotlin.runCatching {")
            k.write_text(metin, encoding="utf-8")
            dosyalar.append(str(k))
    dosyalar.append(str(TELEFON / "test" / "kotlin" / "com" / "opus" / "sayac" / "ag" / "PcUctanUca.kt"))
    dosyalar += [str(p) for p in (TAKLIT / "kotlin").glob("*.kt")]
    sinif = hedef / "sinif"
    cp = os.pathsep.join([str(java_cikti), araclar["stdlib"], araclar["coroutines"]])
    r = subprocess.run([_java("java"), "-Xmx2g", "-cp", os.path.join(araclar["klasor"], "*"),
                        "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect", "-jvm-target", "17",
                        "-nowarn", "-cp", cp, "-d", str(sinif), *dosyalar], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("kotlinc: " + (r.stderr or r.stdout)[-4000:])
    return os.pathsep.join([str(sinif), str(java_cikti), araclar["stdlib"], araclar["coroutines"]])


# ---------------------------------------------------------------- deneme
def _onaylayici(o, sas_dosyasi, dur, kayit):
    """PC kullanicisi gibi: aday belirince telefonun gosterecegi kodu (PC'nin turettigi) dosyaya yazar ve onaylar."""
    while not dur.is_set():
        aday = o.d.aday
        if aday is not None:
            sas = aday["dogrulama"]
            Path(sas_dosyasi).write_text(sas, encoding="ascii")
            kayit["onay"] = o.d.kopru.cagir(lambda: o.d.onayla(sas))
            return
        time.sleep(0.05)


def kos(yaz=print, zaman_asimi=180):
    """Tum deneme. Donus: (basarili_mi, cikti_metni). Atlandi firlatabilir."""
    araclar = kotlin_araclari()
    ip, eklendi = ozel_adres()
    gecici = Path(tempfile.mkdtemp(prefix="opus-e2e-"))
    try:
        t0 = time.monotonic()
        cp = derle(araclar, gecici)
        yaz(f"derlendi ({time.monotonic() - t0:.0f} sn), PC adresi {ip}")
        from araclar.saldiri.ortam import Ortam
        with Ortam(adres=ip) as o:
            kod = o.kod_al()
            sas_dosyasi = gecici / "sas.txt"
            dur, kayit = threading.Event(), {}
            onay = threading.Thread(target=_onaylayici, args=(o, sas_dosyasi, dur, kayit), daemon=True)
            onay.start()
            ortam = dict(os.environ, OPUS_E2E_ADRES=f"{ip}:{o.port}", OPUS_E2E_KOD=kod,
                         OPUS_E2E_SAS_DOSYASI=str(sas_dosyasi), OPUS_E2E_KESIF_PORTU=str(o.kesif_port))
            r = subprocess.run([_java("java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", cp,
                                "com.opus.sayac.ag.PcUctanUcaKosucu"], env=ortam, capture_output=True,
                               timeout=zaman_asimi, text=True, encoding="utf-8")
            dur.set()
            cikti = r.stdout + r.stderr
            # PC tarafi: eslesme kesinlesti ve teyit edildi (yoklama disi istek geldi), oturum yazildi.
            pc = {
                "onay": kayit.get("onay") is True,
                "esli": o.d.esli_mi(),
                "cihaz": o.d.cihaz_adi() == "E2E Telefon · Ayşe",
                "kesinlesti": not o.d.kesinlesme_bekliyor() and not o.d.teyit_bekliyor(),
                "anahtar_diskte": bool(o.ayar.get("anahtar_v2_dpapi")),
                "telefon_oturumu": len(o.s.baglam.ek_satirlar("ek_telefon_esitleme_oturum", None, 10)) == 1,
            }
            cikti += "\nPC tarafi: " + json.dumps(pc, ensure_ascii=False)
            return r.returncode == 0 and all(pc.values()), cikti
    finally:
        shutil.rmtree(gecici, ignore_errors=True)
        if eklendi:
            try:
                _netlink_adres(ip, False)
            except OSError:
                pass


def main():
    try:
        tamam, cikti = kos()
    except Atlandi as e:
        print(f"ATLANDI: {e}")
        return ATLANDI
    print(cikti)
    print("SONUC:", "GECTI" if tamam else "KALDI")
    return 0 if tamam else 1


if __name__ == "__main__":
    sys.exit(main())
