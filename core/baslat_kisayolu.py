"""Windows Baslat menusu kisayolu: %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Carbon.lnk.

Yalniz mevcut kullanici (yonetici yetkisi yok). .lnk dosyasini Windows'un kendi WScript.Shell nesnesiyle PowerShell
uzerinden yazar; yollar komut metnine gomulmez, ortam degiskeniyle verilir (tirnak/ozel karakter sorunu olmaz).
Uygulama her acilista `senkronla()` cagirir: kisayol yoksa ekler, varsa dokunmaz. Elle kurmak ya da yenilemek icin:
    python -m core.baslat_kisayolu            (ekler ya da yeniler)
    python -m core.baslat_kisayolu --masaustu (Baslat menusuyle birlikte masaustune de)
    python -m core.baslat_kisayolu --kaldir   (ikisini de kaldirir)
Calistirma (subprocess) ve klasor enjekte edilebilir; testler gercek PowerShell calistirmaz.
"""
import logging
import os
import subprocess
import sys
from pathlib import Path

from core.otomatik_baslatma import BASLATICI, PROJE_KOKU, _pythonw, kanonik_mi
from core.uygulama_simgesi import SIMGE

UYGULAMA_ADI = "Carbon"
KISAYOL_ADI = UYGULAMA_ADI + ".lnk"
ACIKLAMA = "Carbon: ders sayacı"

log = logging.getLogger("derstakip.baslat_kisayolu")

PS_BETIGI = (
    "$k = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CARBON_KISAYOL); "
    "$k.TargetPath = $env:CARBON_HEDEF; "
    "$k.Arguments = '\"' + $env:CARBON_BETIK + '\"'; "
    "$k.WorkingDirectory = $env:CARBON_KLASOR; "
    "$k.Description = $env:CARBON_ACIKLAMA; "
    "$k.IconLocation = $env:CARBON_SIMGE + ',0'; "
    "$k.Save()"
)


def menu_klasoru(ortam=None):
    """Baslat menusu Programlar klasoru | None (APPDATA yoksa)."""
    appdata = (ortam if ortam is not None else os.environ).get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def kisayol_yolu(ortam=None):
    k = menu_klasoru(ortam)
    return k / KISAYOL_ADI if k else None


def masaustu_yolu():
    """Masaustundeki kisayolun yolu | None. Klasor kayit defterinden okunur: OneDrive masaustunu tasimis olabilir."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as a:
            klasor = Path(os.path.expandvars(winreg.QueryValueEx(a, "Desktop")[0]))
    except (ImportError, OSError):
        return None
    return klasor / KISAYOL_ADI if klasor.is_dir() else None


def _powershell_yolu():
    kok = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return str(Path(kok) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def _ps_calistir(ortam_ek):
    ortam = dict(os.environ)
    ortam.update(ortam_ek)
    bayrak = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(       # tam yol: proje ya da python klasorune birakilan sahte powershell.exe calismasin
        [_powershell_yolu(), "-NoProfile", "-NonInteractive", "-Command", PS_BETIGI],
        env=ortam, capture_output=True, text=True, timeout=30, creationflags=bayrak)


def olustur(proje_koku=None, yorumlayici=None, ortam=None, calistir=None, yol=None):
    """Kisayolu yazar (varsa uzerine); yol verilmezse Baslat menusune. Donus: kisayol yolu. Hata: RuntimeError (Turkce mesaj)."""
    kok = Path(proje_koku) if proje_koku else PROJE_KOKU
    if not kanonik_mi(kok):
        raise RuntimeError("Bu bir yedek kopya; Başlat menüsü kısayolu yalnızca asıl klasörden eklenir.")
    yol = yol or kisayol_yolu(ortam)
    if yol is None:
        raise RuntimeError("Başlat menüsü klasörü bulunamadı (APPDATA tanımlı değil).")
    yol.parent.mkdir(parents=True, exist_ok=True)
    sonuc = (calistir or _ps_calistir)({
        "CARBON_KISAYOL": str(yol),
        "CARBON_HEDEF": str(_pythonw(yorumlayici)),
        "CARBON_BETIK": str(kok / BASLATICI),
        "CARBON_KLASOR": str(kok),
        "CARBON_ACIKLAMA": ACIKLAMA,
        "CARBON_SIMGE": str(kok / SIMGE),
    })
    if getattr(sonuc, "returncode", 1) != 0:
        hata = (getattr(sonuc, "stderr", "") or "").strip()[:300]
        raise RuntimeError("Kısayol yazılamadı: " + (hata or "PowerShell hata verdi"))
    return yol


def kaldir(ortam=None, masaustu=None):
    """Baslat menusundeki (ve verilirse masaustundeki) kisayolu siler. Donus: silindiyse True."""
    var = [y for y in (kisayol_yolu(ortam), masaustu) if y is not None and y.exists()]
    for yol in var:
        yol.unlink()
    return bool(var)


def senkronla(proje_koku=None, yorumlayici=None, ortam=None, calistir=None, platform=None):
    """Acilista: Windows'ta, asil klasorde ve kisayol yoksa ekler. Hata uygulamayi durdurmaz. Donus: yapilan islem."""
    if (platform or sys.platform) != "win32":
        return "atlandi"
    if not kanonik_mi(proje_koku):
        return "atlandi"
    try:
        yol = kisayol_yolu(ortam)
        if yol is None:
            return "atlandi"
        if yol.exists():
            return "degisiklik yok"
        olustur(proje_koku, yorumlayici, ortam, calistir)
        log.info("Baslat menusu kisayolu eklendi: %s", yol)
        return "eklendi"
    except Exception as e:
        log.warning("Baslat menusu kisayolu eklenemedi: %s", e)
        return "hata"


def _ana(argumanlar):
    try:  # Türkçe olmayan bir konsolda (ör. cp1252) yazamadığı harf yüzünden çökmesin
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    try:
        if "--kaldir" in argumanlar:
            print("Carbon kısayolları kaldırıldı." if kaldir(masaustu=masaustu_yolu()) else "Kaldırılacak kısayol yoktu.")
        else:
            yol = olustur()
            print(f"Carbon artık Başlat menüsünde: {yol}")
            if "--masaustu" in argumanlar:
                masa = masaustu_yolu()
                if masa is None:
                    raise RuntimeError("Masaüstü klasörü bulunamadı.")
                print(f"Carbon artık masaüstünde: {olustur(yol=masa)}")
        return 0
    except Exception as e:
        print(f"Olmadı: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(_ana(sys.argv[1:]))
