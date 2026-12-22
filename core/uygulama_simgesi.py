"""Carbon'un Windows'taki simgesi ve gorev cubugu kimligi (telefondaki simgeyle ayni cizim). Qt'siz."""
import logging
import sys
from pathlib import Path

SIMGE = Path("assets") / "icons" / "carbon.ico"
SIMGE_YOLU = Path(__file__).resolve().parent.parent / SIMGE
KIMLIK = "Carbon.DersSayaci"

log = logging.getLogger("derstakip.uygulama_simgesi")


def _windows_kimligi(kimlik):
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(kimlik))


def kimlik_ver(platform=None, ayarla=None):
    """Gorev cubugunda Python'un degil Carbon'un simgesi gorunsun; pencereden once cagrilir. Hata acilisi durdurmaz."""
    if (platform or sys.platform) != "win32":
        return False
    try:
        (ayarla or _windows_kimligi)(KIMLIK)
        return True
    except Exception as e:                          # noqa: BLE001
        log.warning("gorev cubugu kimligi verilemedi: %s", e)
        return False
