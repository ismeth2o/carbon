"""Oyun engelleyici: Windows yol karsilastirmasi ve guvenilir sistem kokleri (saf)."""
import ntpath


def _yol_normal(yol):
    y = str(yol or "").strip().replace("/", "\\")
    for onek in ("\\\\?\\", "\\??\\"):
        if y.startswith(onek):
            y = y[len(onek):]
    return ntpath.normcase(ntpath.normpath(y)) if y else ""


def guvenilir_kokler(windir):
    """Sistem adlarinin mesru bulundugu yerler: (dogrudan_klasorler, alt_agaclar). windir API'den gelir (ortam
    degiskeninden DEGIL). Kullanicinin yazabildigi Windows alt klasorleri (Temp, Tasks, spool\\...\\color) GUVENILIR
    DEGIL: yalniz Windows klasorunun kendisi, System32/SysWOW64 (ve PowerShell klasorleri) dogrudan; SystemApps,
    WinSxS ve Program Files\\WindowsApps alt agac olarak. Bilinmiyorsa bos (hicbir surec sahte sayilmaz)."""
    w = _yol_normal(windir)
    surucu = ntpath.splitdrive(w)[0] if w else ""
    if not w or not surucu or not ntpath.isabs(w):
        return ()
    dogrudan = tuple(_yol_normal(w + alt) for alt in (
        "", "\\System32", "\\SysWOW64", "\\System32\\WindowsPowerShell\\v1.0", "\\SysWOW64\\WindowsPowerShell\\v1.0"))
    agac = tuple(_yol_normal(x) for x in (w + "\\SystemApps", w + "\\WinSxS", surucu + "\\Program Files\\WindowsApps"))
    return (dogrudan, agac)


def sistem_konumunda_mi(yol, kokler):
    if not kokler:
        return False
    dogrudan, agac = kokler
    y = _yol_normal(yol)
    return ntpath.dirname(y) in dogrudan or any(y.startswith(k + "\\") for k in agac)
