"""araclar/sir_tarama.py: desenler yakalar, yer tutucuya takilmaz, depo bugun temiz."""
import pytest

from araclar import sir_tarama as st


def _turler(veri, yol="x.py"):
    return [(b[0], b[2]) for b in st.icerik_tara(yol, veri)]


@pytest.mark.parametrize("veri, ad", [
    (b"-----BEGIN RSA PRIVATE KEY-----", "ozel anahtar"),
    (b"t = 'ghp_" + b"a" * 36 + b"'", "GitHub token"),
    (b"k = 'sk-ant-" + b"b" * 40 + b"'", "Anthropic anahtari"),
    (b"AKIA" + b"ABCDEFGHIJKLMNOP", "AWS anahtari"),
    (b"AIza" + b"c" * 35, "Google API anahtari"),
    (b'password = "' + b"d" * 12 + b'"', "parola atamasi"),
])
def test_desen_yakalar(veri, ad):
    assert ("HATA", ad) in _turler(veri)


def test_test_vektoru_ve_olagan_kod_yakalanmaz():
    assert _turler(b'"anahtar": "' + b"ab12" * 16 + b'"') == []
    assert _turler(b"parola = girdi.text()") == []
    assert _turler(b"BASLIK_IMZA = 'X-Opus-Imza'") == []


def test_kullanici_klasoru_uyari_yer_tutucu_degil():
    assert _turler(rb'r"C:\Users\birisi\AppData"') == [("UYARI", "kisisel kullanici klasoru")]
    assert _turler(rb"Read(//c/Users/birisi/x.db)") == [("UYARI", "kisisel kullanici klasoru")]
    assert _turler(rb'r"C:\Users\ornek\AppData"') == []
    assert _turler(rb"%USERPROFILE%\x") == []


@pytest.mark.parametrize("yol", ["derslik.db", "a/b/derslik.db-wal", "telefon/app/release.jks", ".env",
                                 "telefon/local.properties", "app-debug.apk", "x/google-services.json",
                                 "keystore.properties"])
def test_yasak_dosya(yol):
    assert st.ad_tara(yol)


@pytest.mark.parametrize("yol", ["database/db.py", "tests/vektorler/kripto_v2.json", "ui/tokens.py",
                                 "telefon/app/src/main/kotlin/com/opus/sayac/ag/AnahtarKasasi.kt"])
def test_olagan_dosya(yol):
    assert not st.ad_tara(yol)


def test_depo_bugun_hatasiz():
    hatalar = {y: b for y, b in st.depo_tara().items() if any(t == "HATA" for t, _, _ in b)}
    assert hatalar == {}
