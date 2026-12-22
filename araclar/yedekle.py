"""Proje yedegi: proje klasorunu `..\\opus_surumler\\otomatik_<YYYYMMDD-HHMMSS>\\` altina kopyalar.

Kullanim:  python araclar/yedekle.py
- Haric: __pycache__, .pytest_cache, sanal ortamlar (.venv, venv; kamera paketleriyle 3-4 GB), .git, derleme
  ciktilari (build, .gradle, .cxx, node_modules), *.pt, *.task, *.tflite, *.lock, SQLite *-wal/-shm yan dosyalari.
  Kullanici verisi (derslik.db, veri_aktarim, koc/oneriler, kayitlar) yedege GIRER.
- Toplam boyut BOYUT_SINIRI'ni (2 GB) asarsa yedek durur, yarim klasor silinir (haric listesi bir seyi kacirmis demektir).
- SQLite veritabanlari (*.db; derslik.db DAHIL) dosya kopyasi degil sqlite3 yedekleme API'siyle tutarli kopyalanir
  (kaynak salt okunur acilir; derslik.db'ye yazilmaz).
- Son 10 otomatik yedek tutulur; daha eskileri silinir, ama YALNIZ adi `otomatik_YYYYMMDD-HHMMSS` kalibina uyan
  klasorler silinir (elle alinmis surumler ve baska klasorlere dokunulmaz).
- Sembolik baglantilar, Windows kavsaklari (junction) ve diger reparse noktalari izlenmez (atlanir).
"""
import fnmatch
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent
VARSAYILAN_HEDEF = PROJE_KOKU.parent / "opus_surumler"
ONEK = "otomatik_"
KALIP = re.compile(r"^otomatik_\d{8}-\d{6}$")
TUT = 10
HARIC_KLASORLER = ("__pycache__", ".pytest_cache", ".venv", "venv", ".git", "build", ".gradle", ".cxx", "node_modules",
                   ".idea", ".mypy_cache", ".ruff_cache")
BOYUT_SINIRI = 2 * 1024 ** 3                       # bayt; asilirsa yedek iptal (yarim klasor silinir)
HARIC_DESENLER = ("*.pt", "*.task", "*.tflite", "*.lock", "*.db-wal", "*.db-shm", "*.db-journal")


FILE_ATTRIBUTE_REPARSE_POINT = 0x400
IO_REPARSE_TAG_CLOUD = 0x9000001A          # bulut dosyasi (OneDrive) yer tutucusu; 0x9000X01A ailesi


def _yonlendirme_mi(yol):
    """Sembolik baglanti, Windows kavsagi (junction) ya da herhangi bir reparse point mi? (izlenmez, atlanir)"""
    try:
        if os.path.islink(yol):
            return True
        st = os.lstat(yol)
    except OSError:
        return False
    if not getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        return False
    # OneDrive "Dosyalar istek uzerine" yer tutuculari (bulut etiketi) normal dosyadir: yedege alinir.
    return (getattr(st, "st_reparse_tag", 0) & 0xF0000FFF) != IO_REPARSE_TAG_CLOUD


def _haric_mi(ad, klasor):
    if klasor:
        return ad in HARIC_KLASORLER
    return any(fnmatch.fnmatch(ad.lower(), d) for d in HARIC_DESENLER)


class YedekBoyutHatasi(Exception):
    """Yedek BOYUT_SINIRI'ni asti: buyuk bir klasor haric listesinde yok (sanal ortam, derleme ciktisi...)."""


class YedekDogrulamaHatasi(Exception):
    """SQLite yedegi kaynakla uyusmuyor. sqlite3.Error DEGIL: duz kopyaya dusulmez, tum yedek geri alinir."""


def ro_uri(yol):
    """Salt okunur SQLite URI'si. as_uri `#`, `?` ve `%` karakterlerini kodlar (f"file:{yol}" kesilip yan dosya acar)."""
    return Path(yol).resolve().as_uri() + "?mode=ro"


def _ozet(conn):
    """{tablo: satir sayisi} (dogrulama icin)."""
    tablolar = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    return {t: conn.execute('SELECT COUNT(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tablolar}


def _sqlite_kopya(kaynak, hedef):
    """Tutarli kopya (WAL icindekiler dahil). Kaynak salt okunur acilir.
    Kopyadan sonra tablo ve satir sayilari kaynakla karsilastirilir; uyusmazsa yarim dosya silinir, hata verilir."""
    src = sqlite3.connect(ro_uri(kaynak), uri=True, isolation_level=None)
    try:
        src.execute("BEGIN")                             # ozet ve kopya ayni anlik goruntuden
        k = _ozet(src)
        dst = sqlite3.connect(str(hedef))
        try:
            src.backup(dst)
            h = _ozet(dst)
        finally:
            dst.close()
        if k != h:
            raise YedekDogrulamaHatasi(f"{Path(kaynak).name}: yedek kaynakla uyuşmuyor "
                                       f"({len(k)} tablo / {sum(k.values())} satır, yedekte "
                                       f"{len(h)} tablo / {sum(h.values())} satır)")
    except BaseException:
        try:
            Path(hedef).unlink()                         # yarim kopyayi birakma
        except OSError:
            pass
        raise
    finally:
        src.close()


def _kopyala(kaynak, hedef, sonuc):
    hedef.mkdir(parents=True, exist_ok=True)
    for ad in sorted(os.listdir(kaynak)):
        k = Path(kaynak) / ad
        if _yonlendirme_mi(k):
            sonuc["atlanan"].append(str(k))
            continue
        if k.is_dir():
            if _haric_mi(ad, True):
                continue
            _kopyala(k, hedef / ad, sonuc)
        elif k.is_file():
            if _haric_mi(ad, False):
                continue
            sonuc["bayt"] = sonuc.get("bayt", 0) + k.stat().st_size
            sinir = sonuc.get("sinir", BOYUT_SINIRI)
            if sinir and sonuc["bayt"] > sinir:
                raise YedekBoyutHatasi(f"yedek {sinir // 1024 ** 2} MB sınırını aştı ({k}); büyük klasörü "
                                       "HARIC_KLASORLER'e ekle")
            if ad.lower().endswith(".db"):
                try:
                    _sqlite_kopya(k, hedef / ad)
                    sonuc["sqlite"].append(ad)
                    continue
                except sqlite3.Error:                    # SQLite degilse (bozuk/baska) duz kopya
                    pass
            shutil.copy2(k, hedef / ad)
            sonuc["dosya"] += 1


def eski_yedekleri_sil(hedef_kok, tut=TUT):
    """Yalniz `otomatik_YYYYMMDD-HHMMSS` kalibindaki klasorlerden en yeni `tut` tanesi kalir; donus: silinenler."""
    adaylar = sorted(d.name for d in Path(hedef_kok).iterdir()
                     if d.is_dir() and not _yonlendirme_mi(d) and KALIP.fullmatch(d.name))
    silinen = []
    for ad in adaylar[:max(0, len(adaylar) - tut)]:
        shutil.rmtree(Path(hedef_kok) / ad)
        silinen.append(ad)
    return silinen


def yedekle(kaynak=None, hedef_kok=None, simdi=None, tut=TUT, boyut_siniri=BOYUT_SINIRI):
    kaynak = Path(kaynak) if kaynak is not None else PROJE_KOKU
    hedef_kok = Path(hedef_kok) if hedef_kok is not None else VARSAYILAN_HEDEF
    kaynak_g, hedef_g = kaynak.resolve(), hedef_kok.resolve()
    if hedef_g == kaynak_g or kaynak_g in hedef_g.parents:
        raise ValueError("yedek klasörü proje klasörünün içinde olamaz")
    hedef_kok.mkdir(parents=True, exist_ok=True)
    simdi = simdi or datetime.now()
    hedef = hedef_kok / f"{ONEK}{simdi:%Y%m%d-%H%M%S}"
    if hedef.exists():
        raise FileExistsError(f"{hedef} zaten var")
    sonuc = {"hedef": str(hedef), "dosya": 0, "sqlite": [], "atlanan": [], "silinen": [], "bayt": 0,
             "sinir": boyut_siniri}
    try:
        _kopyala(kaynak, hedef, sonuc)
    except BaseException:
        shutil.rmtree(hedef, ignore_errors=True)         # yarim kalan yedegi birakma
        raise
    sonuc["silinen"] = eski_yedekleri_sil(hedef_kok, tut)
    return sonuc


def main():
    try:
        s = yedekle()
    except Exception as e:                               # noqa: BLE001
        print(f"Yedek alınamadı: {e}")
        return 1
    print(f"Yedek alındı: {s['hedef']}")
    print(f"  {s['dosya']} dosya kopyalandı; SQLite (tutarlı kopya): {', '.join(s['sqlite']) or '-'}")
    if s["atlanan"]:
        print(f"  Sembolik bağlantı/kavşak olduğu için atlanan: {len(s['atlanan'])}")
    print(f"  Silinen eski otomatik yedekler: {', '.join(s['silinen']) or 'yok'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
