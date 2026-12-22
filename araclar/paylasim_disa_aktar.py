"""Paylasim icin temiz kopya: gecmissiz, kisisel veri, veritabani, model ve APK olmadan.

Yalniz git'in izledigi dosyalar alinir (`git archive`): derslik.db, modeller, APK, gunlukler ve .gitignore'daki her
sey zaten disarida kalir. Ayrica:
  - DISARIDA listesindeki gelistirme notlari cikarilir,
  - telefonun "Surumu guncelle" adresi ve yayin dali yeni depoya gore degistirilir (--depo, --dal),
  - cikti kisisel veri icin taranir; bulunursa kopya SILINMEZ ama komut hata koduyla biter ve bulunanlari yazar.

Kullanim (proje klasorunde):
  python araclar/paylasim_disa_aktar.py --hedef ..\\carbon-paylasim --depo KULLANICI/carbon [--dal main]
      [--yasak BILGISAYAR_ADI --yasak baska_kelime]
--yasak ile verilen kelimeler (bilgisayar adi, kullanici adi gibi) koda yazilmaz; yalniz bu calistirmada aranir.
Depoyu olusturmaz, git init yapmaz, hicbir yere gondermez. Yalniz standart kutuphane.
"""
import argparse
import io
import re
import subprocess
import sys
import tarfile
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
ESKI_DEPO = "ismeth2o/carbon"
ESKI_DAL = "telefon-bagimsiz"

# Gelistirme surecine ait, paylasimda anlamsiz, kisiye yazilmis ya da kapanmamis zayif noktalari siralayan notlar
DISARIDA = ("DONUS_OZETI.md", "docs/GUVENLIK_TUR7.md", "docs/GUVENLIK_TUR8.md")

# Her zaman aranan kaliplar (kisiye ozel deger icermez)
KALIPLAR = {
    "kisisel e-posta": re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|yandex)\.[a-z.]+", re.I),
    "Windows kullanici klasoru": re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+(?!Public\b)(?!<)[A-Za-z0-9._-]{2,}", re.I),
    "ozel anahtar": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "erisim belirteci": re.compile(r"\b(?:ghp|gho|ghs|github_pat|sk-ant|sk-proj|xox[abp])[-_][A-Za-z0-9_-]{16,}"),
}
# Testlerdeki uydurma ornek degerler (gercek kisi degil)
ORNEKLER = {"ornek", "ogrenci", "ali", "birisi", "ali.veli@gmail.com", "ali@gmail.com"}
# Sir taramasinin kendi testi sahte anahtar metni icerir
ORNEK_DOSYALAR = {"ozel anahtar": {"tests/test_sir_tarama.py"}}
YASAK_UZANTILAR = (".db", ".sqlite", ".sqlite3", ".apk", ".aab", ".jks", ".keystore", ".pt", ".pth", ".onnx",
                   ".task", ".tflite", ".safetensors", ".p12", ".pfx", ".pem", ".key", ".log")


def _metin_mi(veri: bytes) -> bool:
    return b"\0" not in veri[:8192]


def disa_aktar(hedef: Path, depo: str, dal: str, yasaklar: list[str], ref: str = "HEAD") -> list[str]:
    if hedef.exists() and any(hedef.iterdir()):
        raise SystemExit(f"Hedef klasor bos degil: {hedef}")
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", depo):
        raise SystemExit("--depo KULLANICI/DEPO biciminde olmali")
    arsiv = subprocess.run(["git", "-C", str(KOK), "archive", "--format=tar", ref], check=True, capture_output=True).stdout
    hedef.mkdir(parents=True, exist_ok=True)
    kok = hedef.resolve()
    bulgular: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(arsiv)) as tar:
        for uye in tar.getmembers():
            ad = uye.name
            if not uye.isfile() or ad in DISARIDA:
                continue
            yol = (kok / ad).resolve()
            if kok not in yol.parents:
                raise SystemExit(f"Guvensiz yol: {ad}")
            veri = tar.extractfile(uye).read()
            if ad.lower().endswith(YASAK_UZANTILAR):
                bulgular.append(f"{ad}: paylasilmamasi gereken dosya turu")
                continue
            if _metin_mi(veri):
                metin = veri.decode("utf-8", errors="surrogateescape")
                yeni = metin.replace(ESKI_DEPO, depo)
                if ad == ".github/workflows/telefon.yml":
                    yeni = yeni.replace(ESKI_DAL, dal)
                for neden, kalip in KALIPLAR.items():
                    if ad in ORNEK_DOSYALAR.get(neden, ()):
                        continue
                    for m in kalip.finditer(yeni):
                        deger = m.group(0)
                        if deger.lower() in ORNEKLER or re.split(r"[\\/]+", deger)[-1].lower() in ORNEKLER:
                            continue
                        bulgular.append(f"{ad}: {neden}: {deger[:60]}")
                for y in yasaklar:
                    if y and y.lower() in yeni.lower():
                        bulgular.append(f"{ad}: yasak kelime: {y}")
                if yeni != metin:
                    veri = yeni.encode("utf-8", errors="surrogateescape")
            yol.parent.mkdir(parents=True, exist_ok=True)
            yol.write_bytes(veri)
            if uye.mode & 0o111:
                yol.chmod(0o755)
    return bulgular


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hedef", required=True, help="bos ya da olmayan cikti klasoru (proje klasorunun disinda)")
    p.add_argument("--depo", required=True, help="yeni depo, KULLANICI/DEPO")
    p.add_argument("--dal", default="main", help="yayinin calisacagi dal (varsayilan main)")
    p.add_argument("--yasak", action="append", default=[], help="ciktida gecmemesi gereken kelime (birden cok verilebilir)")
    p.add_argument("--ref", default="HEAD")
    a = p.parse_args(argv)
    hedef = Path(a.hedef).resolve()
    if hedef == KOK or KOK in hedef.parents:
        raise SystemExit("Hedef proje klasorunun disinda olmali")
    bulgular = disa_aktar(hedef, a.depo, a.dal, a.yasak, a.ref)
    if bulgular:
        print("Kisisel veri olabilecek yerler bulundu; paylasmadan once bak:")
        for b in bulgular:
            print("  -", b)
        return 1
    print(f"Temiz kopya hazir: {hedef}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
