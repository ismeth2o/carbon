"""Depodaki izlenen dosyalarda sir taramasi (yalniz standart kutuphane; ag yok, hicbir sey yazmaz).

Iki tur bulgu:
  HATA  : depoya girmemesi gereken bir sey var (anahtar/token deseni, ozel anahtar, veritabani, imza dosyasi,
          .env, local.properties, APK). Cikis kodu 1: GitHub'daki is basarisiz olur.
  UYARI : sir degil ama kisisel iz (gercek bir Windows kullanici klasoru). Cikis kodunu degistirmez.

  python araclar/sir_tarama.py            # izlenen dosyalar (git ls-files)
  python araclar/sir_tarama.py --gecmis   # ayrica TUM git gecmisi (silinmis dosyalar dahil; yalniz rapor)

Bulgu satirinda sirrin kendisi YAZILMAZ: yalniz dosya, satir ve desen adi (CI kaydi da sizinti olmasin).
"""
import re
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent

# (ad, desen): gercek bir anahtarin bicimi. Test vektorleri (duz onaltilik) bu bicimlere uymaz.
DESENLER = [
    ("ozel anahtar", re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("Anthropic anahtari", re.compile(rb"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI anahtari", re.compile(rb"\bsk-(?:proj-)?[A-Za-z0-9]{32,}")),
    ("AWS anahtari", re.compile(rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API anahtari", re.compile(rb"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack token", re.compile(rb"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Hugging Face token", re.compile(rb"\bhf_[A-Za-z0-9]{30,}")),
    ("Telegram bot token", re.compile(rb"\b\d{8,10}:AA[A-Za-z0-9_-]{33}\b")),
    ("parola atamasi", re.compile(rb"""(?i)\b(?:password|passwd|parola|sifre|api_key|apikey|secret)\s*[:=]\s*["'][^"'\s]{8,}["']""")),
]

# Depoda hic bulunmamasi gereken dosyalar (.gitignore'un kacirdigi bir sey eklenirse yakalanir).
YASAK_ADLAR = re.compile(
    r"(?i)(?:^|/)(?:[^/]+\.(?:db|db-wal|db-shm|db-journal|sqlite3?|jks|keystore|p12|pfx|pem|key|apk|aab|hprof)"
    r"|\.env(?:\.[^/]*)?|local\.properties|keystore\.properties|google-services\.json|credentials[^/]*"
    r"|secrets?[^/]*\.(?:json|ya?ml|txt|ini))$")

# Kisisel iz: gercek bir Windows kullanici klasoru. Yer tutucu adlar sayilmaz.
KULLANICI_YOLU = re.compile(rb"(?i)(?:[a-z]:[\\/]+|//[a-z]/)Users[\\/]+([^\\/\s\"'*%$<>{}]+)")
YER_TUTUCU = {b"public", b"default", b"all users", b"ornek", b"kullanici", b"kullanc", b"user", b"username",
              b"ali", b"ad", b"x", b"<ad>", b"..."}

# Kendi desenlerini iceren dosyalar (bu dosya ve testi) desen taramasindan muaf.
MUAF = {"araclar/sir_tarama.py", "tests/test_sir_tarama.py"}


def izlenen_dosyalar():
    cikti = subprocess.run(["git", "ls-files", "-z"], cwd=KOK, capture_output=True, check=True).stdout
    return [p for p in cikti.decode("utf-8", "replace").split("\0") if p]


def icerik_tara(yol, veri):
    """(tur, satir, ad) listesi. tur: HATA | UYARI."""
    bulgular = []
    if yol in MUAF:
        return bulgular
    for ad, desen in DESENLER:
        for m in desen.finditer(veri):
            bulgular.append(("HATA", veri.count(b"\n", 0, m.start()) + 1, ad))
    for m in KULLANICI_YOLU.finditer(veri):
        if m.group(1).lower() not in YER_TUTUCU:
            bulgular.append(("UYARI", veri.count(b"\n", 0, m.start()) + 1, "kisisel kullanici klasoru"))
    return bulgular


def ad_tara(yol):
    return [("HATA", 0, "depoda olmamasi gereken dosya")] if YASAK_ADLAR.search(yol) else []


def depo_tara():
    """{yol: [(tur, satir, ad)]} - yalniz bulgusu olanlar."""
    sonuc = {}
    for yol in izlenen_dosyalar():
        b = ad_tara(yol)
        tam = KOK / yol
        if tam.is_file() and tam.stat().st_size <= 5_000_000:
            b += icerik_tara(yol, tam.read_bytes())
        if b:
            sonuc[yol] = b
    return sonuc


def gecmis_tara():
    """Tum gecmisteki dosya adlari ve eklenen satirlar: {(commit, yol): [(tur, satir, ad)]}. Yalniz rapor."""
    sonuc = {}
    adlar = subprocess.run(["git", "log", "--all", "--format=", "--name-only", "--diff-filter=A"], cwd=KOK,
                           capture_output=True, check=True).stdout.decode("utf-8", "replace").split("\n")
    for yol in sorted({a for a in adlar if a}):
        if ad_tara(yol):
            sonuc[("gecmis", yol)] = ad_tara(yol)
    yama = subprocess.run(["git", "log", "--all", "-p", "--format=@@COMMIT %h"], cwd=KOK, capture_output=True,
                          check=True).stdout
    commit, yol = "?", "?"
    for satir in yama.split(b"\n"):
        if satir.startswith(b"@@COMMIT "):
            commit = satir[9:].decode()
        elif satir.startswith(b"+++ b/"):
            yol = satir[6:].decode("utf-8", "replace")
        elif satir.startswith(b"+") and not satir.startswith(b"+++"):
            for b in icerik_tara(yol, satir):
                sonuc.setdefault((commit, yol), []).append((b[0], 0, b[2]))
    return sonuc


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    hata = 0
    for yol, bulgular in sorted(depo_tara().items()):
        for tur, satir, ad in bulgular:
            hata += tur == "HATA"
            print(f"[{tur}] {yol}" + (f":{satir}" if satir else "") + f"  {ad}")
    if "--gecmis" in argv:
        for (commit, yol), bulgular in sorted(gecmis_tara().items()):
            for tur, _, ad in sorted(set(bulgular)):
                print(f"[GECMIS {tur}] {commit} {yol}  {ad}")
    print(f"Sir taramasi: {'temiz' if hata == 0 else f'{hata} HATA'}")
    return 1 if hata else 0


if __name__ == "__main__":
    sys.exit(main())
