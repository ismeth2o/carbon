"""Genel > Uygulama bölümü: saf işlevler (Qt gerekmez)."""
from ui import uygulama_ayarlari as u
from ui.ayar_kategorileri import kategori_bul


def test_dosyalar_var_ve_okunur():
    assert "Opus" in u.metin_oku(u.KILAVUZ) or len(u.metin_oku(u.KILAVUZ)) > 1000
    assert "Apache" in u.metin_oku(u.LISANSLAR)


def test_eksik_ve_buyuk_dosya_not_dondurur(tmp_path):
    assert "açılamadı" in u.metin_oku(tmp_path / "yok.md")
    b = tmp_path / "buyuk.md"
    b.write_text("x" * 100, encoding="utf-8")
    assert "açılamadı" in u.metin_oku(b, en_fazla=10)
    bozuk = tmp_path / "bozuk.md"
    bozuk.write_bytes(b"\xff\xfe\xfa")
    assert "açılamadı" in u.metin_oku(bozuk)


def test_yalniz_https_baglanti():
    assert u.guvenli_baglanti_mi("https://www.apache.org/licenses/LICENSE-2.0")
    for kotu in ("file:///C:/x", "javascript:alert(1)", "http://a", "docs/KULLANIM.md", ""):
        assert not u.guvenli_baglanti_mi(kotu)


def test_genel_kategoride():
    assert kategori_bul("uygulama") == "genel"


def test_kilavuz_telefon_bes_dakika():
    m = u.metin_oku(u.KILAVUZ)
    assert "5 dakika" in m and "Sürümü güncelle" in m
