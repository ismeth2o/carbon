"""Oyun engelleyici: bilinen oyun kutuphanesi klasorlerinin bulunmasi (Steam, Epic ... ve sabit suruculer)."""
import os
import re

import ntpath
from .surecler_yol import _yol_normal


# Bilinen oyun kutuphaneleri (varsayilan kurulum yerleri). Bu klasorlerin ALTINDAN calisan her surec (oyunun kendi exe'si,
# baslatici kapandiktan sonra da calisan oyun, yeniden adlandirilmis bir kopya) engel suresince hedeftir: eslesme yalniz
# exe adina dayanmaz. Yol yalniz ctypes yolunda okunur (tasklist yedeginde bilinmez: o yol bu denetimi yapmaz).
OYUN_KLASORLERI = (
    ("ProgramFiles(x86)", r"Steam\steamapps\common"), ("ProgramFiles", r"Steam\steamapps\common"),
    ("ProgramFiles", "Epic Games"), ("ProgramFiles", "Riot Games"), ("SystemDrive", "Riot Games"),
    ("ProgramFiles(x86)", r"GOG Galaxy\Games"), ("ProgramFiles", "EA Games"),
    ("ProgramFiles(x86)", r"Ubisoft\Ubisoft Game Launcher\games"), ("SystemDrive", "XboxGames"),
)
STEAM_KUTUPHANE_LISTESI = (("ProgramFiles(x86)", r"Steam\steamapps\libraryfolders.vdf"),
                           ("ProgramFiles", r"Steam\steamapps\libraryfolders.vdf"))
_VDF_YOL = re.compile(r'"path"\s+"((?:[^"\\]|\\.)+)"', re.IGNORECASE)
KLASOR_ETIKET = "oyun klasöründen çalışan"


def _ortam_koku(ortam, ad):
    v = (ortam.get(ad) or "").strip()
    if ad == "SystemDrive" and v and not v.endswith("\\"):
        v += "\\"
    return v


# Her surucude bakilan yaygin kutuphane / Steam kurulum yerleri (B1: oyun ya da Steam C: disinda kurulu olabilir)
SURUCU_KUTUPHANELERI = (r"SteamLibrary\steamapps\common", r"Steam\steamapps\common", r"Games\Steam\steamapps\common",
                        r"Program Files (x86)\Steam\steamapps\common", r"Program Files\Steam\steamapps\common",
                        "Epic Games", "XboxGames", r"GOG Games", "Riot Games")
SURUCU_STEAM_LISTELERI = (r"Steam\steamapps\libraryfolders.vdf", r"SteamLibrary\steamapps\libraryfolders.vdf",
                          r"Games\Steam\steamapps\libraryfolders.vdf",
                          r"Program Files (x86)\Steam\steamapps\libraryfolders.vdf")
DRIVE_FIXED = 3                     # GetDriveTypeW: yerel sabit disk (ag/cikarilabilir/CD degil)


def sabit_suruculer(adaylar, tur_f):
    """Yalniz yerel sabit diskler. Ag surucusu (baglantisi kopmus eslenmis surucu dahil), cikarilabilir disk ve CD
    taranmaz: oyun koku kesfi arayuz is parcaciginda calisir ve kopuk bir SMB surucusunde isdir/open onlarca saniye
    bekleyebilir (tur 3 bulgu 6). tur_f(kok) -> GetDriveTypeW degeri; hata veren surucu atlanir."""
    sonuc = []
    for kok in adaylar:
        try:
            if tur_f(kok) == DRIVE_FIXED:
                sonuc.append(kok)
        except Exception:                              # noqa: BLE001
            continue
    return tuple(sonuc)


def _surucu_adaylari():
    """Surucu harfleri, diske dokunmadan: Python 3.12+ os.listdrives, oncesinde GetLogicalDrives bit maskesi
    (eskiden her harf icin os.path.isdir yapiliyordu; ag surucusunde bekletebilir)."""
    listele = getattr(os, "listdrives", None)
    if listele is not None:
        return tuple(listele())
    import ctypes
    maske = int(ctypes.windll.kernel32.GetLogicalDrives())
    return tuple(f"{chr(65 + i)}:\\" for i in range(26) if maske >> i & 1)


def yerel_suruculer(adaylar_f=None, tur_f=None):
    """Bu bilgisayardaki YEREL SABIT surucu kokleri (C:\\ ...). Windows disinda (enjekte edilmedikce) bos."""
    if os.name != "nt" and (adaylar_f is None or tur_f is None):
        return ()
    try:
        adaylar = (adaylar_f or _surucu_adaylari)()
        if tur_f is None:
            import ctypes
            tur_f = ctypes.windll.kernel32.GetDriveTypeW
        return sabit_suruculer(adaylar, tur_f)
    except Exception:                                  # noqa: BLE001 - liste okunamazsa ortam degiskenleri yeter
        return ()


def steam_kurulum_yolu():
    """Steam'in kayit defterindeki kurulum klasoru (yalniz okunur; HKCU\\Software\\Valve\\Steam\\SteamPath) | None."""
    if os.name != "nt":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return str(winreg.QueryValueEx(k, "SteamPath")[0]) or None
    except OSError:
        return None


def oyun_kokleri(ortam=None, metin_oku=None, suruculer=yerel_suruculer, steam_yolu=steam_kurulum_yolu):
    """Bilinen oyun kutuphanesi klasorleri (normalize, tekrarsiz). Steam'in ek kutuphaneleri (libraryfolders.vdf)
    dahil; Steam ya da oyunlar baska surucudeyse de bulunur (her surucude yaygin yerler + Steam'in kendi kurulum
    yolu). ortam: os.environ benzeri; metin_oku(yol) -> str | None; suruculer() -> surucu kokleri;
    steam_yolu() -> str | None. Hata olursa o kaynak atlanir."""
    ortam = os.environ if ortam is None else ortam
    if metin_oku is None:
        def metin_oku(yol):
            try:
                with open(yol, "r", encoding="utf-8", errors="replace") as f:
                    return f.read(1 << 20)
            except OSError:
                return None
    kokler = []

    def ekle(yol):
        y = _yol_normal(yol)
        if y and ntpath.isabs(y) and ntpath.splitdrive(y)[0] and y not in kokler:
            kokler.append(y)
    for degisken, alt in OYUN_KLASORLERI:
        kok = _ortam_koku(ortam, degisken)
        if kok:
            ekle(ntpath.join(kok, alt))
    listeler = []
    for degisken, alt in STEAM_KUTUPHANE_LISTESI:
        kok = _ortam_koku(ortam, degisken)
        if kok:
            listeler.append(ntpath.join(kok, alt))
    try:
        surucu_listesi = tuple(suruculer() or ()) if suruculer else ()
    except Exception:                                  # noqa: BLE001 - surucu listesi okunamazsa varsayilanlar yeter
        surucu_listesi = ()
    for surucu in surucu_listesi:
        for alt in SURUCU_KUTUPHANELERI:
            ekle(ntpath.join(surucu, alt))
        listeler += [ntpath.join(surucu, alt) for alt in SURUCU_STEAM_LISTELERI]
    try:
        steam = steam_yolu() if steam_yolu else None
    except Exception:                                  # noqa: BLE001
        steam = None
    if steam:
        ekle(ntpath.join(steam, r"steamapps\common"))
        listeler.append(ntpath.join(steam, r"steamapps\libraryfolders.vdf"))
    for yol in dict.fromkeys(_yol_normal(x) for x in listeler):
        try:
            icerik = metin_oku(yol)
        except Exception:                              # noqa: BLE001 - okunamayan liste atlanir
            icerik = None
        for ham in _VDF_YOL.findall(icerik or ""):
            ekle(ntpath.join(ham.replace("\\\\", "\\"), r"steamapps\common"))
    return tuple(kokler)


def oyun_klasorunde_mi(yol, kokler):
    """Tam yolu `yol` olan surec bilinen bir oyun kutuphanesinin ALTINDA mi? Yol/kok bilinmiyorsa False."""
    if not yol or not kokler:
        return False
    y = _yol_normal(yol)
    return any(y.startswith(k + "\\") for k in kokler)
