"""Surec listeleme / kapatma (yalniz Windows'un kendi araclari; ek paket YOK).

Birincil yol ctypes ile Win32 API:
  listeleme : CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS) + Process32FirstW/Process32NextW
              ProcessIdToSessionId ile yalniz bu oturumun (mevcut kullanicinin) surecleri
  kapatma   : OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION)
              + QueryFullProcessImageNameW (PID yeniden kullanildiysa kapatma) + TerminateProcess + CloseHandle
Yedek yol (ctypes hata verirse): `tasklist /FO CSV /NH /FI "USERNAME eq <kullanici>"` ve `taskkill /PID <pid> /F`
(subprocess liste argumanla, shell=False, timeout).
Yonetici yetkisi ISTENMEZ: baska kullanicinin/sistemin surecleri zaten acilamaz (erisim reddi) ve listelenmez.

Koruma: sistem/kritik surecler (explorer, svchost, csrss, ... python, claude) hicbir zaman hedef olamaz.

Sahte sistem adi (guvenlik 8): KORUMALI ada guvenmek, bir oyunun "explorer.exe" gibi bir ADLA yeniden adlandirilip
engelden kacmasina izin veriyordu. Gercek kopyasi YALNIZ Windows sistem klasorlerinde (GetSystemWindowsDirectoryW;
ortam degiskenine bakilmaz; kullanicinin yazabildigi Temp vb. alt klasorler sayilmaz, bkz. guvenilir_kokler) bulunan
adlar (SISTEM_KONUMLU) icin surecin TAM YOLU okunur; bu klasorlerin DISINDAN calisan "explorer.exe" sahte sayilir ve
engel suresince (uyaridan sonra) kapatilir.
Yol okunamazsa / Windows klasoru bilinmiyorsa surec sahte SAYILMAZ (guvenli taraf: gercek sistem sureci kapatilmaz).
Kapatma ayni tutamac uzerinden yol yeniden dogrulanarak yapilir (PID yeniden kullanimi gercek sureci vuramaz).
python/claude gibi kullanici klasorunden de mesru calisan adlar bu denetime girmez (yolla ayirt edilemez).
"""
import csv
import io
import logging
import ntpath
import os
import re
import subprocess
import sys
import time

from core.sistem_araci import sistem_araci
from .surecler_yol import _yol_normal, guvenilir_kokler, sistem_konumunda_mi
from .surecler_klasor import (  # noqa: F401
    OYUN_KLASORLERI, STEAM_KUTUPHANE_LISTESI, _VDF_YOL, KLASOR_ETIKET, _ortam_koku, SURUCU_KUTUPHANELERI,
    SURUCU_STEAM_LISTELERI, DRIVE_FIXED, sabit_suruculer, _surucu_adaylari, yerel_suruculer, steam_kurulum_yolu,
    oyun_kokleri, oyun_klasorunde_mi)

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")

# Sonuclar
KAPATILDI, ERISIM_REDDI, YOK, HATA = "kapatildi", "erisim_reddi", "yok", "hata"

KORUMALI = frozenset({
    "explorer.exe", "svchost.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "system", "system.exe",
    "smss.exe", "dwm.exe", "claude.exe", "wininit.exe", "lsaiso.exe", "conhost.exe", "sihost.exe", "fontdrvhost.exe",
    "taskmgr.exe", "registry", "memory compression", "secure system", "system idle process", "taskhostw.exe",
    "ctfmon.exe", "runtimebroker.exe", "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    # komut satiri / terminal / kabuk bilesenleri
    "cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "applicationframehost.exe",
    "textinputhost.exe", "msedgewebview2.exe", "lockapp.exe",
})
_EXE_RE = re.compile(r"^[a-z0-9][a-z0-9 ._()+\-]{0,95}\.exe$")
# Gercek Python yorumlayici adlari (python.exe, pythonw.exe, python3.exe, python3.11.exe, python3.13t.exe, python_d.exe).
# Eskiden "python" ile baslayan HER ad korunuyordu: "pythonoyun.exe" adli bir oyun listeye eklenemiyordu.
_PYTHON_RE = re.compile(r"^pythonw?(\d+(\.\d+)*)?[tw]?(_d)?(\.exe)?$")

# Gercek kopyasi yalniz Windows klasorunde (System32, SysWOW64, SystemApps ...) ya da Program Files\WindowsApps'te
# bulunan korumali adlar. Bu adla bu klasorlerin DISINDAN calisan surec sahtedir (yeniden adlandirilmis program).
# claude/python/pwsh/windowsterminal/wt/msedgewebview2 bilerek YOK: mesru kopyalari baska klasorlerde de olur.
SISTEM_KONUMLU = frozenset({
    "explorer.exe", "svchost.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "system.exe",
    "smss.exe", "dwm.exe", "wininit.exe", "lsaiso.exe", "conhost.exe", "sihost.exe", "fontdrvhost.exe",
    "taskmgr.exe", "taskhostw.exe", "ctfmon.exe", "runtimebroker.exe", "searchhost.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "cmd.exe", "powershell.exe",
    "applicationframehost.exe", "textinputhost.exe", "lockapp.exe",
})
SAHTE_ETIKET = "Windows klasörü dışından çalışan"

# Listeye eklenmesi korumali degil ama "ders icin de gerekebilir" diye ONAY ISTENEN programlar
RISKLI_ADLAR = {
    "tarayici": frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe"}),
    "iletisim": frozenset({"discord.exe", "teams.exe", "ms-teams.exe", "whatsapp.exe", "telegram.exe", "zoom.exe"}),
    "gelistirici": frozenset({"code.exe", "devenv.exe"}),
}
RISKLI_ONEKLER = ("pycharm",)
RISKLI_UYARI = "Bu program ders için de gerekebilir; emin misin?"


def ad_normalize(exe):
    return str(exe or "").strip().lower()


def kendi_exe_adi():
    """Uygulamanin kendi calistirilabilir adi (sys.executable'in adi, kucuk harf)."""
    return os.path.basename(sys.executable or "").lower()


def riskli_mi(exe):
    """Tarayici / iletisim / gelistirici araci mi? (Evet ise listeye eklerken onayli uyari gosterilir.)"""
    ad = ad_normalize(exe)
    return any(ad in grup for grup in RISKLI_ADLAR.values()) or ad.startswith(RISKLI_ONEKLER)


def korumali_mi(exe):
    ad = ad_normalize(exe)
    if ad in KORUMALI or (ad and ad == kendi_exe_adi()):
        return True
    if _PYTHON_RE.match(ad):                                         # python.exe, python3.11.exe, pythonw.exe ...
        return True
    kok = ad[:-4] if ad.endswith(".exe") else ad
    return kok in ("system", "claude")


def sahte_sistem_mi(yol, kokler):
    """Tam yolu `yol` olan surec, korumali bir sistem ADI tasiyip Windows klasoru disindan mi calisiyor?
    Yol ya da kokler bilinmiyorsa False (emin degilsek sahte sayilmaz)."""
    if not yol or not kokler:
        return False
    ad = ntpath.basename(_yol_normal(yol))
    return ad in SISTEM_KONUMLU and not sistem_konumunda_mi(yol, kokler)


def hedef_ad_dogrula(exe):
    """Listeye eklenecek ad: yalniz dosya ADI (yol yok), .exe ile biter, korumali degil.
    Donus: (True, normal_ad) | (False, kullaniciya_mesaj)."""
    ad = ad_normalize(exe)
    if not ad:
        return False, "Bir program adı yaz (ör. oyun.exe)."
    if "/" in ad or "\\" in ad or ":" in ad:
        return False, "Yalnız program adını yaz, klasör yolu olmadan (ör. oyun.exe)."
    if not ad.endswith(".exe"):
        return False, "Program adı .exe ile bitmeli (ör. oyun.exe)."
    if not _EXE_RE.match(ad):
        return False, "Bu ad geçerli bir program adına benzemiyor."
    if korumali_mi(ad):
        return False, f"{ad} bir sistem programı; güvenlik için listeye eklenemez."
    return True, ad


# ----------------------------------------------------------------------------- ctypes (Win32)
class _Win32:
    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_TERMINATE = 0x0001
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    ERROR_ACCESS_DENIED = 5
    ERROR_INVALID_PARAMETER = 87

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                        ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
        self.PROCESSENTRY32W = PROCESSENTRY32W
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32FirstW.restype = wintypes.BOOL
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.Process32NextW.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.ProcessIdToSessionId.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        k.ProcessIdToSessionId.restype = wintypes.BOOL
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateProcess.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k.GetSystemWindowsDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
        k.GetSystemWindowsDirectoryW.restype = wintypes.UINT
        self.k = k
        self.DWORD = wintypes.DWORD
        self.INVALID = wintypes.HANDLE(-1).value
        self.oturum = self.oturum_no(os.getpid())
        self.kokler = guvenilir_kokler(self._windows_klasoru())

    def _windows_klasoru(self):
        """Gercek Windows klasoru (cekirdekten; %SystemRoot% ortam degiskeni degistirilerek kandirilamaz)."""
        tampon = self.ctypes.create_unicode_buffer(520)
        n = self.k.GetSystemWindowsDirectoryW(tampon, 520)
        return tampon.value if 0 < n < 520 else ""

    def oturum_no(self, pid):
        s = self.DWORD(0)
        if not self.k.ProcessIdToSessionId(pid, self.ctypes.byref(s)):
            return None
        return int(s.value)

    def listele(self, adlar=None):
        """[(pid, exe_kucuk_harf)] - yalniz bu oturumun surecleri. adlar verilirse yalniz o adlar (hizli yol)."""
        k = self.k
        snap = k.CreateToolhelp32Snapshot(self.TH32CS_SNAPPROCESS, 0)
        if not snap or snap == self.INVALID:
            raise OSError(self.ctypes.get_last_error(), "CreateToolhelp32Snapshot başarısız")
        sonuc = []
        try:
            e = self.PROCESSENTRY32W()
            e.dwSize = self.ctypes.sizeof(self.PROCESSENTRY32W)
            ok = k.Process32FirstW(snap, self.ctypes.byref(e))
            while ok:
                ad = e.szExeFile.lower()
                pid = int(e.th32ProcessID)
                if pid and (adlar is None or ad in adlar) and self.oturum_no(pid) == self.oturum:
                    sonuc.append((pid, ad))
                ok = k.Process32NextW(snap, self.ctypes.byref(e))
        finally:
            k.CloseHandle(snap)
        return sonuc

    def _tam_yol(self, h):
        tampon = self.ctypes.create_unicode_buffer(1024)
        n = self.DWORD(1024)
        if not self.k.QueryFullProcessImageNameW(h, 0, tampon, self.ctypes.byref(n)):
            return None
        return tampon.value

    def _goruntu_adi(self, h):
        yol = self._tam_yol(h)
        return ntpath.basename(yol).lower() if yol else None

    def sahte_sistem_listele(self):
        """[(pid, exe)]: bu oturumda korumali sistem adi tasiyip Windows klasoru DISINDAN calisan surecler.
        Yalniz okuma izniyle acilir; acilamayan / yolu okunamayan surec sahte sayilmaz."""
        if not self.kokler:
            return []
        sonuc = []
        for pid, ad in self.listele(SISTEM_KONUMLU):
            h = self.k.OpenProcess(self.PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                continue
            try:
                yol = self._tam_yol(h)
            finally:
                self.k.CloseHandle(h)
            if yol and ntpath.basename(yol).lower() == ad and sahte_sistem_mi(yol, self.kokler):
                sonuc.append((pid, ad))
        return sonuc

    def oyun_klasoru_listele(self, kokler):
        """[(pid, exe)]: bu oturumda bilinen oyun kutuphanelerinin altindan calisan surecler (korumali adlar haric).
        Yalniz okuma izniyle acilir; acilamayan / yolu okunamayan surec atlanir."""
        if not kokler:
            return []
        sonuc = []
        for pid, ad in self.listele():
            if korumali_mi(ad):
                continue
            h = self.k.OpenProcess(self.PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
            if not h:
                continue
            try:
                yol = self._tam_yol(h)
            finally:
                self.k.CloseHandle(h)
            if yol and ntpath.basename(yol).lower() == ad and oyun_klasorunde_mi(yol, kokler):
                sonuc.append((pid, ad))
        return sonuc

    def kapat(self, pid, exe, sahte=False, oyun_kokleri_=None):
        """sahte=True: yalniz korumali sistem adini tasiyan ve Windows klasoru DISINDAN calisan sureci kapatir (yol
        ayni tutamac uzerinden yeniden okunur). oyun_kokleri_ verilirse yalniz o oyun kutuphanelerinin altindan calisan
        sureci kapatir (yol ayni tutamacta yeniden dogrulanir). Aksi halde korumali ad asla kapatilmaz."""
        k = self.k
        h = k.OpenProcess(self.PROCESS_TERMINATE | self.PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            hata = self.ctypes.get_last_error()
            if hata == self.ERROR_ACCESS_DENIED:
                return ERISIM_REDDI
            if hata == self.ERROR_INVALID_PARAMETER:
                return YOK
            raise OSError(hata, "OpenProcess başarısız")
        try:
            yol = self._tam_yol(h)
            ad = ntpath.basename(yol).lower() if yol else None
            if ad is None or ad != ad_normalize(exe):
                return YOK                               # ad okunamadi ya da PID baska programa gecmis: dokunma
            if sahte:
                if not sahte_sistem_mi(yol, self.kokler):
                    return YOK                           # gercek sistem programi (ya da emin degiliz): dokunma
            elif korumali_mi(ad):
                return YOK
            elif oyun_kokleri_ is not None and not oyun_klasorunde_mi(yol, oyun_kokleri_):
                return YOK                               # PID artik oyun klasorunden calismiyor: dokunma
            if k.TerminateProcess(h, 1):
                return KAPATILDI
            hata = self.ctypes.get_last_error()
            return ERISIM_REDDI if hata == self.ERROR_ACCESS_DENIED else HATA
        finally:
            k.CloseHandle(h)


# ----------------------------------------------------------------------------- yedek: tasklist / taskkill
_PENCERESIZ = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def tasklist_listele(adlar=None, calistir=subprocess.run):
    kullanici = os.environ.get("USERNAME", "").strip()
    if not kullanici:
        # Kullanici suzgeci olmadan baska kullanicilarin surecleri de listelenir: yedek KULLANILMAZ.
        _log.warning("USERNAME boş: tasklist yedeği kullanılmadı")
        return []
    arg = [sistem_araci("tasklist"), "/FO", "CSV", "/NH", "/FI", f"USERNAME eq {kullanici}"]
    r = calistir(arg, capture_output=True, text=True, encoding="oem", errors="replace", timeout=5, shell=False,
                 creationflags=_PENCERESIZ)
    if r.returncode != 0:
        raise OSError(f"tasklist çıkış kodu {r.returncode}")
    sonuc = []
    for satir in csv.reader(io.StringIO(r.stdout)):
        if len(satir) < 2:
            continue
        ad = satir[0].strip().lower()
        try:
            pid = int(satir[1])
        except ValueError:
            continue
        if pid and (adlar is None or ad in adlar):
            sonuc.append((pid, ad))
    return sonuc


DOGRULAMA_DENEME, DOGRULAMA_ARA_SN = 4, 0.25


def _hala_calisiyor(pid, ad, calistir):
    """tasklist ile PID + ad hala calisiyor mu? True/False; okunamazsa None."""
    try:
        r = calistir([sistem_araci("tasklist"), "/FO", "CSV", "/NH", "/FI", f"PID eq {int(pid)}"], capture_output=True,
                     text=True, encoding="oem", errors="replace", timeout=5, shell=False, creationflags=_PENCERESIZ)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        _log.warning("kapatma doğrulanamadı (%s): %s", ad, e)
        return None
    if r.returncode != 0:
        return None
    for satir in csv.reader(io.StringIO(r.stdout or "")):
        if len(satir) >= 2 and satir[0].strip().lower() == ad and satir[1].strip() == str(int(pid)):
            return True
    return False


def taskkill_kapat(pid, exe, calistir=subprocess.run, bekle=time.sleep):
    """/PID ile birlikte /FI "IMAGENAME eq <ad>": PID baska programa gectiyse taskkill hicbir seyi kapatmaz.

    Guvenlik 8: taskkill, suzgece uyan surec YOKSA da 0 doner ("INFO: No tasks ..."); eskiden bu "kapatildi"
    sayiliyordu. Artik (1) cikti PID'i anmiyorsa hicbir sey kapatilmamistir -> YOK; (2) basari bildirilse de surecin
    gercekten bittigi tasklist ile dogrulanir; hala calisiyorsa ya da dogrulanamazsa -> HATA ("kapatılamadı")."""
    ad = ad_normalize(exe)
    if not _EXE_RE.match(ad) or korumali_mi(ad):
        return HATA
    pid = int(pid)
    r = calistir([sistem_araci("taskkill"), "/PID", str(pid), "/FI", f"IMAGENAME eq {ad}", "/F"], capture_output=True,
                 text=True, encoding="oem", errors="replace", timeout=5, shell=False, creationflags=_PENCERESIZ)
    if r.returncode == 128:
        return YOK
    if r.returncode != 0:
        return ERISIM_REDDI if r.returncode == 1 else HATA
    if not re.search(rf"(?<!\d){pid}(?!\d)", (getattr(r, "stdout", "") or "") + (getattr(r, "stderr", "") or "")):
        return YOK                                       # suzgece uyan surec yoktu: hicbir sey kapatilmadi
    for i in range(DOGRULAMA_DENEME):
        durum = _hala_calisiyor(pid, ad, calistir)
        if durum is False:
            return KAPATILDI
        if durum is None:
            return HATA                                  # dogrulanamadi: "kapatildi" demiyoruz
        if i + 1 < DOGRULAMA_DENEME:
            bekle(DOGRULAMA_ARA_SN)
    _log.warning("taskkill başarı bildirdi ama süreç hâlâ çalışıyor: %s pid=%s", ad, pid)
    return HATA


class WindowsSurecleri:
    """Gercek listeleyici + kapatici: ctypes birincil, hata olursa tasklist/taskkill yedegi."""

    def __init__(self):
        self._w = None
        self._w_hata = None
        if sys.platform == "win32":
            try:
                self._w = _Win32()
            except Exception as e:                       # noqa: BLE001
                self._w_hata = e
                _log.warning("ctypes Win32 kurulamadı, tasklist yedeği kullanılacak: %s", e)

    def listele(self, adlar=None):
        if self._w is not None:
            try:
                return self._w.listele(adlar)
            except Exception as e:                       # noqa: BLE001
                _log.warning("ctypes listeleme hatası, tasklist yedeği: %s", e)
        return tasklist_listele(adlar)

    def kapat(self, pid, exe):
        if self._w is not None:
            try:
                return self._w.kapat(pid, exe)
            except Exception as e:                       # noqa: BLE001
                _log.warning("ctypes kapatma hatası, taskkill yedeği: %s", e)
        return taskkill_kapat(pid, exe)

    def sahte_sistem_surecleri(self):
        """Korumali sistem adi tasiyip Windows klasoru disindan calisan surecler. Yalniz ctypes yolunda (tam yol
        gerekir); tasklist yedeginde yol bilinmediginden bos liste (gercek sistem surecine dokunma riski yok)."""
        if self._w is None:
            return []
        try:
            return self._w.sahte_sistem_listele()
        except Exception as e:                       # noqa: BLE001
            _log.warning("sahte sistem adı taraması yapılamadı: %s", e)
            return []

    OYUN_KOK_TAZELEME_SN = 300

    def _oyun_kokleri(self):
        simdi = time.monotonic()
        onbellek = getattr(self, "_oyun_kok_onbellek", None)
        if onbellek is None or simdi - onbellek[0] > self.OYUN_KOK_TAZELEME_SN:
            self._oyun_kok_onbellek = onbellek = (simdi, oyun_kokleri())
        return onbellek[1]

    def oyun_klasoru_surecleri(self):
        """Bilinen oyun kutuphanelerinin altindan calisan surecler (yalniz ctypes yolu: tam yol gerekir; tasklist
        yedeginde bos liste)."""
        if self._w is None:
            return []
        try:
            return self._w.oyun_klasoru_listele(self._oyun_kokleri())
        except Exception as e:                       # noqa: BLE001
            _log.warning("oyun klasörü taraması yapılamadı: %s", e)
            return []

    def kapat_klasor(self, pid, exe):
        """Yalniz ctypes yolu: surecin hala oyun kutuphanesinden calistigi ayni tutamacta dogrulanir."""
        if self._w is None:
            return HATA
        try:
            return self._w.kapat(pid, exe, oyun_kokleri_=self._oyun_kokleri())
        except Exception as e:                       # noqa: BLE001
            _log.warning("oyun klasörü süreci kapatılamadı (%s): %s", exe, e)
            return HATA

    def kapat_sahte(self, pid, exe):
        """Yalniz ctypes yolu: yol ayni tutamacta yeniden dogrulanir. Yedek (taskkill) KULLANILMAZ: korumali adi
        taskkill'e vermek, PID yeniden kullanilirsa gercek sistem surecini vurabilirdi."""
        if self._w is None:
            return HATA
        try:
            return self._w.kapat(pid, exe, sahte=True)
        except Exception as e:                       # noqa: BLE001
            _log.warning("sahte süreç kapatılamadı (%s): %s", exe, e)
            return HATA
