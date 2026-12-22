"""Koc: Beyin kasasindaki ek klasor (Core.md, Kurallar.md) adi ayardan gelir; kisisel ad kodda sabit degil.
Qt gerektirmez (claude_istemci saf Python)."""
import os

import pytest

from eklentiler.koc import claude_istemci as ci

EXE = r"C:\x\claude.exe" if os.name == "nt" else "/x/claude.exe"
ESKI_SONEK = "".join(("850", "-Companion"))                 # eski surumde kodda sabit olan ad soneki
ESKI_AD = "🔮 " + ESKI_SONEK


@pytest.mark.parametrize("ad", ["Companion", "🔮 Arkadaş", "Koç notları", "  Ek  "])
def test_gecerli_ek_klasor_adlari(ad):
    assert ci.ek_klasor_gecerli(ad) == ad.strip()


@pytest.mark.parametrize("ad", ["", "   ", None, ".", "..", ".claude", "notes", "NOTES", "a\\b", "a/b", "C:x",
                                "..\\..\\Windows", "a*", "a?", 'a"', "a<b", "a|b", "a\nb", "x" * 81])
def test_gecersiz_ek_klasor_adlari(ad):
    assert ci.ek_klasor_gecerli(ad) is None


def _kasa(tmp_path, ek):
    kasa = tmp_path / "Beyin"
    (kasa / "notes" / "ders-takip").mkdir(parents=True)
    (kasa / ek).mkdir()
    (kasa / "AGENTS.md").write_text("x")
    return kasa


def test_ayardaki_ek_klasor_add_dir_e_girer(tmp_path):
    kasa = _kasa(tmp_path, "Ozel Klasor")
    assert ci.beyin_alt_klasorleri(kasa, "Ozel Klasor") == [str(kasa / "notes" / "ders-takip"),
                                                             str(kasa / "Ozel Klasor")]
    assert ci.beyin_alt_klasorleri(kasa) == [str(kasa / "notes" / "ders-takip")]          # varsayilan ad yok
    assert ci.beyin_alt_klasorleri(kasa, "..") == [str(kasa / "notes" / "ders-takip")]    # gecersiz ad: eklenmez
    assert ci.beyin_alt_klasorleri(kasa, None) == [str(kasa / "notes" / "ders-takip")]


def test_komut_yalniz_ayarli_ek_klasoru_kabul_eder(tmp_path):
    kasa = _kasa(tmp_path, "Ozel")
    klasorler = ci.beyin_alt_klasorleri(kasa, "Ozel")
    a = ci.komut_olustur(EXE, beyin_klasorleri=klasorler, ek_klasor="Ozel")
    i = a.index("--add-dir")
    assert [os.path.basename(x) for x in a[i + 1:i + 3]] == ["ders-takip", "Ozel"]
    ci.komutu_dogrula(a, ek_klasor="Ozel")
    with pytest.raises(ValueError):                         # baska ad (ya da ad yok) ile ayni komut reddedilir
        ci.komutu_dogrula(a, ek_klasor="Companion")
    with pytest.raises(ValueError):
        ci.komutu_dogrula(a, ek_klasor=None)
    with pytest.raises(ValueError):                         # komut olusturulurken de denetlenir
        ci.komut_olustur(EXE, beyin_klasorleri=klasorler + [str(kasa / "notes" / "baska")], ek_klasor="Ozel")


def test_eski_850_sonek_artik_kendiliginden_kabul_edilmez(tmp_path):
    kasa = _kasa(tmp_path, ESKI_AD)
    with pytest.raises(ValueError):
        ci.komut_olustur(EXE, beyin_klasorleri=[str(kasa / "notes" / "ders-takip"), str(kasa / ESKI_AD)])
    a = ci.komut_olustur(EXE, beyin_klasorleri=ci.beyin_alt_klasorleri(kasa, ESKI_AD), ek_klasor=ESKI_AD)
    assert str(kasa / ESKI_AD) in a


def test_gunluk_kayitlari_her_ek_klasorde_kapali():
    deny = ci.ayar_icerigi(r"C:\Beyin", None, ek_klasor="Ozel")["permissions"]["deny"]
    for ad in ("Journal*", "Last-Session*", "Threads*"):
        assert f"Read(//c/Beyin/**/{ad})" in deny                       # adi ne olursa olsun kasanin her yerinde
        assert f"Read(//c/Beyin/Ozel/{ad})" in deny
        assert f"Read(//c/Beyin/{ci.COMPANION_KLASORU}/{ad})" in deny
    deny = ci.ayar_icerigi(r"C:\Beyin", None, ek_klasor="..")["permissions"]["deny"]
    assert not any("/../" in k for k in deny)                            # gecersiz ad kurala girmez

