"""Baslat menusu kisayolu (core/baslat_kisayolu.py): gercek PowerShell calistirilmaz, sahte calistirici kullanilir."""
from types import SimpleNamespace

from core import baslat_kisayolu as bk


def _sahte(kayit, kod=0):
    def calistir(ortam):
        kayit.append(ortam)
        return SimpleNamespace(returncode=kod, stderr="hata metni" if kod else "")
    return calistir


def test_kisayol_baslat_menusune_carbon_adiyla_yazilir(tmp_path):
    kayit = []
    ortam = {"APPDATA": str(tmp_path)}
    yol = bk.olustur(proje_koku=tmp_path / "opus geliştirme", ortam=ortam, calistir=_sahte(kayit))
    assert yol == tmp_path / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Carbon.lnk"
    assert yol.parent.is_dir()
    o = kayit[0]
    assert o["CARBON_KISAYOL"] == str(yol)
    assert o["CARBON_BETIK"].endswith("baslat_sessiz.pyw")
    assert o["CARBON_KLASOR"] == str(tmp_path / "opus geliştirme")


def test_yollar_komut_metnine_gomulmez():
    assert "$env:CARBON_HEDEF" in bk.PS_BETIGI and "$env:CARBON_KISAYOL" in bk.PS_BETIGI
    assert "opus" not in bk.PS_BETIGI.lower() and ":\\" not in bk.PS_BETIGI


def test_acilista_yalniz_eksikse_eklenir(tmp_path):
    kayit = []
    ortam = {"APPDATA": str(tmp_path)}
    kok = tmp_path / "proje"
    assert bk.senkronla(kok, ortam=ortam, calistir=_sahte(kayit), platform="win32") == "eklendi"
    bk.kisayol_yolu(ortam).write_bytes(b"lnk")
    assert bk.senkronla(kok, ortam=ortam, calistir=_sahte(kayit), platform="win32") == "degisiklik yok"
    assert len(kayit) == 1


def test_windows_disinda_ve_yedek_kopyada_dokunulmaz(tmp_path):
    kayit = []
    ortam = {"APPDATA": str(tmp_path)}
    assert bk.senkronla(tmp_path, ortam=ortam, calistir=_sahte(kayit), platform="linux") == "atlandi"
    yedek = tmp_path / "opus_surumler" / "kopya"
    assert bk.senkronla(yedek, ortam=ortam, calistir=_sahte(kayit), platform="win32") == "atlandi"
    assert kayit == []


def test_hata_uygulamayi_durdurmaz(tmp_path):
    ortam = {"APPDATA": str(tmp_path)}
    assert bk.senkronla(tmp_path / "p", ortam=ortam, calistir=_sahte([], kod=1), platform="win32") == "hata"
    assert bk.senkronla(tmp_path / "p", ortam={}, calistir=_sahte([]), platform="win32") == "atlandi"


def test_kaldir(tmp_path):
    ortam = {"APPDATA": str(tmp_path)}
    assert bk.kaldir(ortam) is False
    y = bk.kisayol_yolu(ortam); y.parent.mkdir(parents=True); y.write_bytes(b"lnk")
    assert bk.kaldir(ortam) is True and not y.exists()



def test_kisayol_carbon_simgesini_gosterir(tmp_path):
    kayit = []
    bk.olustur(proje_koku=tmp_path / "p", ortam={"APPDATA": str(tmp_path)}, calistir=_sahte(kayit))
    assert kayit[0]["CARBON_SIMGE"] == str(tmp_path / "p" / "assets" / "icons" / "carbon.ico")
    assert "IconLocation = $env:CARBON_SIMGE" in bk.PS_BETIGI


def test_masaustu_secenegi_iki_kisayolu_da_yazar_ve_kaldirir(tmp_path, monkeypatch):
    kayit, masa = [], tmp_path / "Masaustu" / "Carbon.lnk"
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setattr(bk, "masaustu_yolu", lambda: masa)
    monkeypatch.setattr(bk, "kanonik_mi", lambda k: True)
    monkeypatch.setattr(bk, "_ps_calistir", _sahte(kayit))
    assert bk._ana([]) == 0
    assert [k["CARBON_KISAYOL"] for k in kayit] == [str(bk.kisayol_yolu())]        # istenmedikce masaustune dokunulmaz
    assert bk._ana(["--masaustu"]) == 0
    assert kayit[-1]["CARBON_KISAYOL"] == str(masa)
    for y in (bk.kisayol_yolu(), masa):
        y.write_bytes(b"lnk")
    assert bk._ana(["--kaldir"]) == 0
    assert not masa.exists() and not bk.kisayol_yolu().exists()
