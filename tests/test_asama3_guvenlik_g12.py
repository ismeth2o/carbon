"""Guvenlik G12 (Asama 3 kesit denetimi): gizlilik, kurallar ve test guvenligi otomatik denetlenir.

Qt'siz, saf Python; depoyu yalniz OKUR (git, dosya). Gercek derslik.db, ayarlar, C:\\Beyin, registry'ye dokunulmaz.
Denetlenen kurallar (CLAUDE.md, docs/ASAMA3_SOZLESME.md):
1. Asama 3 (TABAN commitinden beri) hassas alanlara dokunmaz. Kullanici onayli bir degisiklik gelirse bu liste bilerek
   guncellenir (CLAUDE.md: hassas alan degisikligi guvenlik incelemesi + kullanici onayi ister).
2. Depoda .bak/.orig/.rej dosyasi yok; Asama 3 testleri gercek veriye (derslik.db, Beyin) yazmaz.
3. core/ayar_gevsetme.py seviye/hedef/mola yoluna baglanmaz (yalniz onceden var olan oyun engelleyici kullanir).
4. Durtu verisi PC'ye yalniz saat basi sayi olarak gelir ve oyle saklanir; telefon logu yalniz istisna sinif adi yazar;
   telefon yerel durtu/koruma kayitlari yedek ve cihaz tasima disinda.
5. Yeni Android izni, yeni Python bagimliligi, internetten kod indirme yok.
6. Yeni kullaniciya gorunen metinler suclamaz; sozlesmedeki ortak metinler kodda aynen var.
"""
import ast
import json
import os
import re
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from core import guvenli_saat as gs
from services import durtu_ayna_servisi as da

KOK = Path(__file__).resolve().parent.parent
TELEFON = KOK / "telefon" / "app" / "src" / "main"
KOTLIN = TELEFON / "kotlin" / "com" / "opus" / "sayac"
# Taban kullanici onayiyla ilerletildi (16 Aralik 2026): 1bc09c2 (koc + oyun_engelleyici/surecler.py), telefon/app/
# build.gradle.kts (4c2ecaf, d4990a1) ve guvenlik 8 korumali dosya duzeltmeleri (koc, surecler.py, eklenti_yukleyici.py).
# 17 Aralik 2026: kullanici onayli Carbon isleri: koc saglayici birlesmesi ("Carbon'a birlestir"), koc metninde ad,
# koca kolay yapay zeka kurulumu ve gece guvenlik turu (1-3. dalga) duzeltmeleri (eklentiler/koc/), uygulama kimligi com.carbon.sayac
# (telefon/app/build.gradle.kts).
# 17 Aralik 2026 aksam: kullanici onayli ("Üçüne de evet") koc kisisel Beyin klasor adlarinin genel adlarla degismesi.
TABAN = "4fc7eb8"                                   # eskisi: 1c56b27, d829af5, 8cda752, 895b69f
TZ = timezone(timedelta(hours=3))

HASSAS = ("eklentiler/koc/", ".claude/", "CLAUDE.md", "core/eklenti_yukleyici.py",
          "eklentiler/oyun_engelleyici/surecler.py",
          # korumali dosyalardan tasinan kod (dosya bolme): ayni koruma
          "core/eklenti_sema.py", "core/eklenti_bilgisi.py", "core/eklenti_baglami.py",
          "eklentiler/oyun_engelleyici/surecler_yol.py", "eklentiler/oyun_engelleyici/surecler_klasor.py")

ASAMA3_PY = ("core/gevsetme_gunlugu.py", "database/ekler/takvim_acil.py", "eklentiler/site_engeli/acil_hak.py",
             "eklentiler/site_engeli/gorunum_tarayici.py", "eklentiler/site_engeli/tarayici_korumasi.py",
             "eklentiler/telefon_esitleme/takvim_acil.py", "services/durtu_ayna_servisi.py",
             "services/odak_baslangici.py", "ui/pages/ana/odak_baslangici_karti.py", "ui/pages/haftalik_ayna.py",
             "ui/pages/program_engel_saati.py")
ASAMA3_KT = ("ag/AcilProtokol.kt", "ag/DersSonu.kt", "ag/DurtuGonderimi.kt", "engel/BaglantiKorumasi.kt",
             "engel/DurtuSinyali.kt", "ui/ana/DirencKarti.kt", "ui/ana/DurtuHatirlatma.kt", "ui/ana/DurtuKarti.kt",
             "ui/ana/DurtuKurallari.kt", "ui/bildirim/OdakBaslangici.kt", "ui/engel/AcilHak.kt",
             "ui/engel/BaglantiMetni.kt", "ui/engel/BaglantiSatiri.kt", "ui/engel/AcilGorunurluk.kt",
             "ui/istatistik/DurtuHaritasi.kt", "ui/istatistik/DurtuHaritasiHesap.kt",
             "ui/program/EngelSaatiAnahtari.kt", "veri/AcilHak.kt",
             "veri/BaglantiEngeli.kt", "veri/Durtu.kt", "veri/OdakKurali.kt")
# Tur 2 (B10): Koruma kartı ölü koduyla birlikte silindi (KorumaKarti, KorumaOkuyucu, KorumaDenetimi,
# AndroidKorumaDeposu); REQUEST_IGNORE_BATTERY_OPTIMIZATIONS ve <queries> da kalktı.

IZINLI_ANDROID = {
    "android.permission.INTERNET", "android.permission.ACCESS_NETWORK_STATE", "android.permission.ACCESS_WIFI_STATE",
    "android.permission.FOREGROUND_SERVICE", "android.permission.FOREGROUND_SERVICE_SYSTEM_EXEMPTED",
    "android.permission.POST_NOTIFICATIONS", "android.permission.RECEIVE_BOOT_COMPLETED",
    # bulgu 4 (20 Aralık): saatli engel sınır alarmı kesin; izin yoksa (Android 14+ varsayılan) pencereli alarma düşer
    "android.permission.SCHEDULE_EXACT_ALARM",
}
BAGIMLILIKLAR = {"pyside6", "opencv-python", "mediapipe", "ultralytics", "pytest"}

# suclayan / utandiran sozcukler (kucuk harf); kullaniciya gorunen yeni metinlerde olmamali
SUCLAYAN = ("tembel", "bahane", "başaramadın", "beceriksiz", "disiplinsiz", "ayıp", "utan", "yine mi", "pes ettin",
            "zayıf irade", "kandırdın", "hile yaptın", "suçlu", "rezil", "yenildin", "kaybettin", "aferin değil")
ORTAK_METINLER = ("Acil hak her gün 00:00'da yenilenir.", "Dürtü dalga gibi, birkaç dakikada geçer.",
                  "Bağlantı kopunca engel en çok 90 dk sürer, sonra kendiliğinden kalkar.", "Yarın 00:00'da geçerli",
                  "Hemen geçerli", "Acil hak kullan (bugün 1 kaldı)", "Bugünkü acil hakkın kullanıldı")


def _git(*args):
    if shutil.which("git") is None or not (KOK / ".git").exists():
        pytest.skip("git yok")
    r = subprocess.run(["git", "-C", str(KOK), *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        pytest.skip(f"git calismadi: {r.stderr.strip()[:80]}")
    return r.stdout


def _degisenler():
    _git("cat-file", "-e", f"{TABAN}^{{commit}}")
    return [s for s in _git("diff", "--name-only", TABAN, "HEAD").splitlines() if s]


def _oku(p):
    return Path(p).read_text(encoding="utf-8-sig")


def _dizeler_py(yol):
    """Python dosyasindaki docstring olmayan dize sabitleri."""
    agac = ast.parse(_oku(yol))
    doc = set()
    for d in ast.walk(agac):
        if isinstance(d, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and d.body:
            ilk = d.body[0]
            if isinstance(ilk, ast.Expr) and isinstance(ilk.value, ast.Constant):
                doc.add(id(ilk.value))
    return [d.value for d in ast.walk(agac)
            if isinstance(d, ast.Constant) and isinstance(d.value, str) and id(d) not in doc]


def _dizeler_kt(yol):
    """Kotlin dosyasindaki yorum disi "..." dizeleri (kaba; tek satirlik dizeler)."""
    metin = re.sub(r"/\*.*?\*/", "", _oku(yol), flags=re.S)
    metin = "\n".join(re.sub(r"(^|\s)//.*$", "", s) for s in metin.splitlines())
    return re.findall(r'"((?:[^"\\\n]|\\.)*)"', metin)


# ---------------------------------------------------------------- 1. hassas alanlar
def test_asama3_hassas_alanlara_dokunmaz():
    dokunulan = [y for y in _degisenler() if y.startswith(HASSAS)]
    assert dokunulan == [], f"hassas alan degisti (guvenlik incelemesi + kullanici onayi gerekir): {dokunulan}"


# ---------------------------------------------------------------- 2. test guvenligi
def _dosyalar(kok, atla=("build", ".gradle", ".git", "__pycache__")):
    """rglob gibi, ama derleme klasorlerine hic girmez (Gradle ciktisi degisir, yolu Windows sinirini asabilir)."""
    for klasor, alt, adlar in os.walk(kok):
        alt[:] = [a for a in alt if a not in atla]
        yield from (Path(klasor) / a for a in adlar)


def test_depoda_yedek_artigi_dosya_yok():
    kotu = []
    for p in _dosyalar(KOK):
        if (p.suffix.lower() in (".bak", ".orig", ".rej") or p.name.endswith("~")):
            kotu.append(str(p.relative_to(KOK)))
    assert kotu == []


@pytest.mark.parametrize("dosya", sorted(p for p in (KOK / "tests").glob("test_asama3_*.py")
                                         if p.name != Path(__file__).name), ids=lambda p: p.name)
def test_asama3_testleri_gercek_veriye_dokunmaz(dosya):
    for d in _dizeler_py(dosya):
        k = d.lower()
        assert "derslik.db" not in k and "beyin" not in k, f"gercek veri yolu: {d!r}"
    agac = ast.parse(_oku(dosya))
    for c in ast.walk(agac):
        if isinstance(c, ast.Call):
            ad = getattr(c.func, "id", None) or getattr(c.func, "attr", None)
            if ad == "Database":                     # varsayilan yol = gercek derslik.db
                assert c.args or c.keywords, f"{dosya.name}:{c.lineno} Database() yolsuz"
            if ad == "SettingsManager":
                assert c.args, f"{dosya.name}:{c.lineno} SettingsManager() DB'siz"
        if isinstance(c, ast.Attribute) and c.attr == "DEFAULT":
            assert getattr(c.value, "id", "") not in ("db", "database"), f"{dosya.name}:{c.lineno} DEFAULT"


def test_asama3_kodu_seviye_hedef_molayi_ertelemez():
    """Asama 3'un 'yarin gecerli' mantigi yalniz saatli engel icindir: yeni modullerde seviye/hedef/mola anahtarlarina
    bekleyen yazim yok."""
    for y in ASAMA3_PY:
        metin = _oku(KOK / y)
        assert "bekleyen_ayar" not in metin, y
        assert not re.search(r"(seviye|gunluk_hedef|daily_goal|mola_hak)\w*\s*.{0,40}(yarin|ertele)", metin), y


# ---------------------------------------------------------------- 4. gizlilik
class _Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


def _ayna():
    ayar = _Ayar()
    an = datetime(2026, 12, 12, 20, 0, tzinfo=TZ).timestamp()
    return ayar, da.DurtuAynaServisi.eklentiden(ayar, iki_saat=gs.TekSaat(lambda: an))


@pytest.mark.parametrize("fazla", [{"uygulama": "com.google.android.youtube"}, {"an": 1765558800},
                                   {"paket": "x"}, {"icerik": "shorts"}])
def test_pc_durtu_ayna_uygulama_adi_ve_an_almaz(fazla):
    ayar, ayna = _ayna()
    gun = {"tarih": "2026-12-12", "saatler": [0] * 20 + [2, 0, 0, 0], "derse_donen": 1}
    durum, cevap = ayna.al(json.dumps({"gunler": [{**gun, **fazla}]}).encode())
    assert (durum, cevap) == (400, {"hata": "gecersiz"}) and ayar == {}
    durum, _ = ayna.al(json.dumps({"gunler": [gun], **fazla}).encode())
    assert durum == 400 and ayar == {}


def test_pc_durtu_ayna_yalniz_sayi_saklar():
    ayar, ayna = _ayna()
    gun = {"tarih": "2026-12-11", "saatler": [1] * 24, "derse_donen": 3}
    assert ayna.al(json.dumps({"gunler": [gun]}).encode())[0] == 200
    kayit = ayar[da.AYAR]
    assert set(kayit) == {"gunler", "son"}
    for t, k in kayit["gunler"].items():
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", t) and set(k) == {"s", "d"}
        assert all(type(x) is int for x in k["s"]) and type(k["d"]) is int


def test_telefon_durtu_govdesi_yalniz_sayi_gonderir():
    metin = _oku(KOTLIN / "ag" / "Protokol.kt")
    m = re.search(r"fun durtulerGovdesi\(.*?\n    \)\.toByteArray", metin, re.S)
    assert m, "durtulerGovdesi bulunamadi"
    anahtarlar = set(re.findall(r'"([a-z_]+)" to', m.group(0)))
    assert anahtarlar == {"gunler", "tarih", "saatler", "derse_donen"}


def test_gevsetme_gunlugu_yalniz_tur_an_kaynak_tutar():
    from core.gevsetme_gunlugu import ACIL, AYAR, GevsetmeGunlugu
    ayar = _Ayar()
    GevsetmeGunlugu(ayar, saat=lambda: 1765558800).ekle(ACIL, "telefon", "x" * 500)
    (k,) = ayar[AYAR]
    assert set(k) == {"an", "tur", "kaynak", "aciklama"} and len(k["aciklama"]) <= 80


YUTULAN_HATA_SATIRI = 'HataGunlugu.yazici = { yer, tur -> Log.w("Carbon", "Yutulan hata: $yer $tur") }'


def test_telefon_yutulan_hata_gunlugu_yalniz_sabit_etiket_alir():
    """HataGunlugu'na giden yer etiketi (ve olay kodu) her cagrida sabit metindir; istisnadan yalniz sinif adi yazilir."""
    cagri = re.compile(r"(?:HataGunlugu\.(yaz|olay)|\.(gunlukle)|\b(yutVeGunlukle))\(([^)]*)")
    sabit = r'"[A-Za-z0-9_.]+"'
    sayi = 0
    for p in KOTLIN.rglob("*.kt"):
        metin = _oku(p)
        if p.name == "HataGunlugu.kt":
            assert "fun yaz(yer: String, hata: Throwable) = olay(yer, hata.javaClass.simpleName)" in metin
            continue
        for m in cagri.finditer(metin):
            sayi += 1
            desen = sabit + r",\s*" + sabit if m.group(1) == "olay" else sabit + r"(,.*)?"
            assert re.fullmatch(desen, m.group(4).strip(), re.S), f"{p.name}: {m.group(0)}"
    assert sayi > 5


def test_telefon_loglari_yalniz_istisna_sinifi():
    """Log.x(...) satirlari yalniz sabit metin ve istisna sinif adi tasir (uygulama adi, an, adres, icerik yok)."""
    for p in KOTLIN.rglob("*.kt"):
        for no, satir in enumerate(_oku(p).splitlines(), 1):
            if not re.search(r"\bLog\.[vdiwe]\(", satir):
                continue
            if satir.strip() == YUTULAN_HATA_SATIRI:      # yer/tur'un ne tasidigini asagidaki test denetler
                continue
            ara = re.findall(r"\$\{([^}]*)\}|\$([A-Za-z_]\w*)", satir)
            for blok, ad in ara:
                assert (blok or ad).endswith("javaClass.simpleName"), f"{p.name}:{no}: {satir.strip()}"
            assert not re.search(r"Log\.[vdiwe]\([^,]+,[^)]*,\s*\w+\s*\)", satir), f"{p.name}:{no} yigin izi"
    for p in KOTLIN.rglob("*.kt"):
        assert "println(" not in _oku(p), p.name


def test_telefon_durtu_ve_koruma_kayitlari_yedek_disi():
    kurallar = _oku(TELEFON / "res" / "xml" / "data_extraction_rules.xml")
    for bolum in ("cloud-backup", "device-transfer"):
        m = re.search(rf"<{bolum}>(.*?)</{bolum}>", kurallar, re.S)
        assert m, bolum
        icerik = m.group(1)
        assert '<exclude domain="file" path="durtuler.json" />' in icerik, bolum
        assert '<exclude domain="sharedpref" path="opus_koruma.xml" />' in icerik, bolum
    manifest = _oku(TELEFON / "AndroidManifest.xml")
    assert 'android:allowBackup="false"' in manifest
    assert "durtuler.json" in _oku(KOTLIN / "OpusUygulama.kt")


# ---------------------------------------------------------------- 5. izin, bagimlilik, internet
def test_android_izinleri_genislemedi():
    manifest = _oku(TELEFON / "AndroidManifest.xml")
    izinler = set(re.findall(r'<uses-permission[^>]*android:name="([^"]+)"', manifest))
    assert izinler == IZINLI_ANDROID
    alicilar = re.findall(r"<receiver\s+android:name=\"(\.ui\.[^\"]+)\"\s+android:exported=\"(\w+)\"", manifest)
    for ad, disa in alicilar:
        if "Durtu" in ad or "OdakBaslangici" in ad:
            assert disa == "false", ad


def test_python_bagimliliklari_degismedi():
    adlar = set()
    for satir in _oku(KOK / "requirements.txt").splitlines():
        satir = satir.split("#")[0].strip()
        if satir:
            adlar.add(re.split(r"[<>=!~\[ ;]", satir, maxsplit=1)[0].lower())
    assert adlar == BAGIMLILIKLAR


def test_asama3_derleme_ve_bagimlilik_dosyalarina_dokunmaz():
    yasak = re.compile(r"(\.gradle(\.kts)?|\.toml|requirements[^/]*\.txt|pyproject\.toml|setup\.(py|cfg))$")
    assert [y for y in _degisenler() if yasak.search(y)] == []


_AG_MODULLERI = {"requests", "urllib.request", "http.client", "ftplib", "socket", "httpx", "aiohttp", "subprocess"}


@pytest.mark.parametrize("yol", ASAMA3_PY)
def test_asama3_python_internete_cikmaz(yol):
    for d in ast.walk(ast.parse(_oku(KOK / yol))):
        if isinstance(d, ast.Import):
            adlar = {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom):
            adlar = {d.module or ""} | {f"{d.module}.{a.name}" for a in d.names}
        else:
            continue
        assert not adlar & _AG_MODULLERI, f"{yol}: {adlar & _AG_MODULLERI}"
        assert "importlib" not in adlar and "pip" not in adlar, yol
    metin = _oku(KOK / yol)
    assert not re.search(r"\b(exec|eval|__import__)\(", metin), yol


@pytest.mark.parametrize("yol", ASAMA3_KT)
def test_asama3_kotlin_kod_indirmez(yol):
    metin = _oku(KOTLIN / yol)
    for yasak in ("HttpURLConnection", "URL(", "DexClassLoader", "PathClassLoader", "Runtime.getRuntime",
                  "ProcessBuilder", "http://", "https://"):
        assert yasak not in metin, f"{yol}: {yasak}"


# ---------------------------------------------------------------- 6. metinler
def _yeni_dizeler():
    for y in ASAMA3_PY:
        yield y, _dizeler_py(KOK / y)
    for y in ASAMA3_KT:
        yield y, _dizeler_kt(KOTLIN / y)


def test_yeni_metinler_suclamaz():
    for yol, dizeler in _yeni_dizeler():
        for d in dizeler:
            k = d.lower()
            for s in SUCLAYAN:
                assert s not in k, f"{yol}: {d!r}"


def test_sozlesme_ortak_metinleri_kodda():
    hepsi = "\n".join(d for _, dizeler in _yeni_dizeler() for d in dizeler)
    hepsi += "\n" + "\n".join(_oku(p) for p in (KOTLIN / "ui").rglob("*.kt"))
    for m in ORTAK_METINLER:
        assert m in hepsi, m
