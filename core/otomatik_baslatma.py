"""Windows acilisinda otomatik baslatma: HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\DersTakipOpus.

Yalniz mevcut kullanici (yonetici yetkisi yok). Registry erisimi enjekte edilebilir: `Kayit` arayuzu (oku/yaz/sil);
testler SahteKayit verir, gercek registry'ye yazmaz. Run degeri calisma dizini veremedigi icin proje kokundeki
baslat_sessiz.pyw kullanilir (konsol penceresi acmaz, cwd'yi proje kokune ayarlar).
"""
import logging
import sys
from pathlib import Path

ANAHTAR_YOLU = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEGER_ADI = "DersTakipOpus"
ARKA_PLAN_ARGUMANI = "--arka-plan"
PROJE_KOKU = Path(__file__).resolve().parent.parent
BASLATICI = "baslat_sessiz.pyw"
YEDEK_KLASORU = "opus_surumler"          # yedek/anlik kopyalarin ust klasoru: buradan Run degeri yazilmaz

log = logging.getLogger("derstakip.otomatik_baslatma")


class WinregKayit:
    """Gercek registry (HKCU\\...\\Run). Windows disinda (CI/Linux) kayit yoktur: oku None, yaz/sil bir sey yapmaz."""

    def oku(self):
        if sys.platform != "win32":
            return None
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ANAHTAR_YOLU, 0, winreg.KEY_READ) as k:
                deger, _tur = winreg.QueryValueEx(k, DEGER_ADI)
                return deger
        except FileNotFoundError:
            return None

    def yaz(self, deger):
        if sys.platform != "win32":
            log.info("Windows disi platform: otomatik baslatma kaydi yazilmadi")
            return
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, ANAHTAR_YOLU, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, DEGER_ADI, 0, winreg.REG_SZ, deger)

    def sil(self):
        if sys.platform != "win32":
            return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ANAHTAR_YOLU, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, DEGER_ADI)
        except FileNotFoundError:
            pass


def _pythonw(yorumlayici=None):
    exe = Path(yorumlayici or sys.executable)
    pw = exe.with_name("pythonw.exe")
    if pw.exists():
        return pw
    log.warning("pythonw.exe bulunamadi (%s); python.exe kullanilacak, Windows acilisinda konsol penceresi acilabilir.", exe)
    return exe


def komut(proje_koku=None, yorumlayici=None):
    """Run degeri: "<pythonw.exe>" "<proje>\\baslat_sessiz.pyw" --arka-plan"""
    kok = Path(proje_koku) if proje_koku else PROJE_KOKU
    return f'"{_pythonw(yorumlayici)}" "{kok / BASLATICI}" {ARKA_PLAN_ARGUMANI}'


def etkin_mi(kayit=None):
    return bool(_oku(kayit))


def _oku(kayit):
    try:
        return (kayit or WinregKayit()).oku()
    except OSError as e:
        log.warning("Run degeri okunamadi: %s", e)
        return None


def kanonik_mi(proje_koku=None):
    """Proje yolunda YEDEK_KLASORU geciyorsa (yedek/anlik kopya) False: bu kopya Run degerine yazmamali."""
    kok = Path(proje_koku) if proje_koku else PROJE_KOKU
    return YEDEK_KLASORU not in {p.lower() for p in kok.parts}


def etkinlestir(kayit=None, proje_koku=None, yorumlayici=None):
    if not kanonik_mi(proje_koku):
        log.warning("Yedek/anlik kopyadan Run degeri yazilmaz: %s", proje_koku or PROJE_KOKU)
        raise RuntimeError("Bu bir yedek kopya; Windows açılışı yalnızca asıl klasörden ayarlanır.")
    (kayit or WinregKayit()).yaz(komut(proje_koku, yorumlayici))


def devre_disi_birak(kayit=None, proje_koku=None):
    if not kanonik_mi(proje_koku):
        log.warning("Yedek/anlik kopyadan Run degeri silinmez: %s", proje_koku or PROJE_KOKU)
        raise RuntimeError("Bu bir yedek kopya; Windows açılışı yalnızca asıl klasörden ayarlanır.")
    (kayit or WinregKayit()).sil()


def senkronla(istenen, kayit=None, proje_koku=None, yorumlayici=None):
    """Ayar (istenen) ile registry'yi esitler. Eksik ya da baska bir klasoru (eski surum) gosteren deger bu surumle
    degistirilir ve loglanir; istenen False ise deger kaldirilir. Hata uygulamayi durdurmaz. Donus: yapilan islem."""
    if not kanonik_mi(proje_koku):
        log.warning("Proje yolu yedek/anlik kopya (%s); Run degerine dokunulmadi.", proje_koku or PROJE_KOKU)
        return "atlandi"
    try:
        kayit = kayit or WinregKayit()
        mevcut = _oku(kayit)
        if not istenen:
            if mevcut:
                kayit.sil()
                log.info("Otomatik baslatma kapali: Run degeri kaldirildi.")
                return "kaldirildi"
            return "degisiklik yok"
        beklenen = komut(proje_koku, yorumlayici)
        if mevcut == beklenen:
            return "degisiklik yok"
        kayit.yaz(beklenen)
        if mevcut:
            log.warning("Run degeri baska bir yolu gosteriyordu, bu surumle degistirildi: %s -> %s", mevcut, beklenen)
            return "guncellendi"
        log.info("Run degeri eklendi: %s", beklenen)
        return "eklendi"
    except Exception as e:
        log.warning("Otomatik baslatma esitlenemedi: %s", e)
        return "hata"
