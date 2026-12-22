"""8. guvenlik turu (2026-12-16): oyun engelleyici (korumali dosya; kullanici onayli).

(a) Korunan bir sistem ADIYLA (explorer.exe ...) yeniden adlandirilan oyun engellenemiyordu: ad + tam yol ile ayirt
    edilir; Windows sistem klasorleri DISINDAN calisan "explorer.exe" sahte sayilir ve uyaridan sonra kapatilir. Gercek
    sistem sureci (yol Windows klasorunde ya da yol bilinmiyor) asla hedef olmaz. "pythonoyun.exe" gibi adlar artik
    "python" oneki yuzunden korunmaz (gercek yorumlayici adlari korunmaya devam eder).
(b) taskkill yedegi, hicbir surec kapatmadigi halde (0 donusu + "INFO: No tasks ...") ya da surec hala calisirken
    "kapatildi" diyordu: sonuc tasklist ile dogrulanir.
Qt'siz; gercek surece dokunulmaz (sahte calistirici / sahte surec saglayicisi).
"""
from types import SimpleNamespace

import pytest

from eklentiler.oyun_engelleyici import motor as mt
from eklentiler.oyun_engelleyici import surecler as sr

T0 = 1_800_000_000.0
KOK = sr.guvenilir_kokler(r"C:\Windows")


class Ayar(dict):
    def get(self, k, v=None):
        return dict.get(self, k, v)

    def set(self, k, v):
        self[k] = v


# ============================================================== (a) saf yol denetimi
@pytest.mark.parametrize("yol", [
    r"C:\Windows\explorer.exe", r"C:\WINDOWS\System32\svchost.exe", r"c:\windows\syswow64\cmd.exe",
    r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    r"C:\Windows\SystemApps\MicrosoftWindows.Client.CBS_cw5n1h2txyewy\SearchHost.exe",
    r"C:\Program Files\WindowsApps\MicrosoftWindows.Client.CBS_1000.0_x64__cw5n1h2txyewy\TextInputHost.exe",
    "\\\\?\\C:\\Windows\\explorer.exe", r"C:/Windows/System32/conhost.exe",
])
def test_gercek_sistem_yolu_sahte_sayilmaz(yol):
    assert sr.sahte_sistem_mi(yol, KOK) is False


@pytest.mark.parametrize("yol", [
    r"D:\Oyunlar\GTA\explorer.exe", r"C:\Users\ogrenci\Downloads\svchost.exe", r"C:\Windows\Temp\explorer.exe",
    r"C:\Windows\System32\spool\drivers\color\dwm.exe", r"C:\Windows2\explorer.exe",
    r"C:\Windows\System32\..\..\Users\a\cmd.exe", r"\\sunucu\paylasim\explorer.exe",
])
def test_windows_disindaki_sistem_adi_sahte(yol):
    assert sr.sahte_sistem_mi(yol, KOK) is True


def test_emin_degilsek_sahte_degil():
    assert sr.sahte_sistem_mi(None, KOK) is False                       # yol okunamadi
    assert sr.sahte_sistem_mi(r"D:\x\explorer.exe", ()) is False        # Windows klasoru bilinmiyor
    assert sr.guvenilir_kokler("") == () and sr.guvenilir_kokler("goreli") == ()
    # mesru kopyasi kullanici klasorunde de olabilen adlar bu denetime girmez
    for ad in ("python.exe", "claude.exe", "pwsh.exe", "windowsterminal.exe", "msedgewebview2.exe", "steam.exe"):
        assert sr.sahte_sistem_mi("D:\\x\\" + ad, KOK) is False
    assert sr.SISTEM_KONUMLU <= sr.KORUMALI


def test_python_oneki_artik_oyun_adini_korumaz():
    for ad in ("python.exe", "pythonw.exe", "python3.exe", "python3.11.exe", "Python3.11.exe", "pythonw3.exe",
               "python3.13t.exe", "python_d.exe"):
        assert sr.korumali_mi(ad), ad
    for ad in ("pythonoyun.exe", "python-oyun.exe", "pythongame.exe"):
        assert not sr.korumali_mi(ad), ad
        assert sr.hedef_ad_dogrula(ad) == (True, ad)


# ============================================================== (a) motor akisi
class SahteSurecler:
    """listele: hedef adlarina gore; sahte_sistem_surecleri: Windows disindan calisan sistem adlari."""

    def __init__(self):
        self.calisan = {}                   # pid -> (exe, yol)
        self.kapatilan, self.normal_kapat = [], []
        self.kok = KOK

    def listele(self, adlar=None):
        return [(p, e) for p, (e, _) in self.calisan.items() if adlar is None or e in adlar]

    def sahte_sistem_surecleri(self):
        return [(p, e) for p, (e, y) in self.calisan.items() if sr.sahte_sistem_mi(y, self.kok)]

    def kapat(self, pid, exe):
        self.normal_kapat.append(pid)
        if pid not in self.calisan or self.calisan[pid][0] != exe or sr.korumali_mi(exe):
            return sr.YOK
        del self.calisan[pid]
        self.kapatilan.append(pid)
        return sr.KAPATILDI

    def kapat_sahte(self, pid, exe):
        e, y = self.calisan.get(pid, (None, None))
        if e != exe or not sr.sahte_sistem_mi(y, self.kok):    # kapatma aninda yeniden dogrulama
            return sr.YOK
        del self.calisan[pid]
        self.kapatilan.append(pid)
        return sr.KAPATILDI


def _motor(s, **ayar):
    m = mt.EngelMotoru(Ayar(**ayar), durum_f=lambda: {"seviye": "siki", "hedef": {"hedef_dk": 240, "yapilan_dk": 0}},
                       surecler=s, bugun_f=lambda: "2027-01-15", saat=lambda: T0, kendi_pid=1)
    m.degerlendir()
    return m


def test_poc_explorer_adiyla_yeniden_adlandirilan_oyun_kapatilir():
    s = SahteSurecler()
    s.calisan = {100: ("explorer.exe", r"C:\Windows\explorer.exe"),
                 200: ("explorer.exe", r"D:\Oyunlar\explorer.exe"),
                 300: ("steam.exe", r"C:\Program Files (x86)\Steam\steam.exe")}
    m = _motor(s)
    yeni = m.tara()
    assert sorted(yeni) == [(200, "explorer.exe"), (300, "steam.exe")]
    assert any("explorer.exe (Windows klasörü dışından çalışan)" == a for a in m.bekleyen_adlar())
    sonuc = m.bekleyenleri_kapat()
    assert sorted(sonuc) == [(200, "explorer.exe", sr.KAPATILDI), (300, "steam.exe", sr.KAPATILDI)]
    assert 100 in s.calisan                                                 # gercek explorer'a dokunulmadi
    assert 200 not in s.normal_kapat                                        # sahte yalniz kapat_sahte ile


def test_engel_yokken_sahte_de_taranmaz():
    s = SahteSurecler()
    s.calisan = {200: ("explorer.exe", r"D:\Oyunlar\explorer.exe")}
    m = mt.EngelMotoru(Ayar(), durum_f=lambda: {"seviye": "orta", "hedef": {"hedef_dk": 240, "yapilan_dk": 0}},
                       surecler=s, bugun_f=lambda: "2027-01-15", saat=lambda: T0, kendi_pid=1)
    m.degerlendir()
    assert m.tara() == [] and m.bekleyenleri_kapat() == [] and 200 in s.calisan


def test_liste_bossa_da_sahte_sistem_adi_yakalanir():
    s = SahteSurecler()
    s.calisan = {200: ("svchost.exe", r"C:\Users\o\AppData\Local\Temp\svchost.exe")}
    m = _motor(s, hedefler=[])
    assert m.tara() == [(200, "svchost.exe")]
    assert m.bekleyenleri_kapat() == [(200, "svchost.exe", sr.KAPATILDI)]


def test_pid_gercek_sisteme_gecerse_kapatilmaz():
    s = SahteSurecler()
    s.calisan = {200: ("explorer.exe", r"D:\Oyunlar\explorer.exe")}
    m = _motor(s)
    assert m.tara() == [(200, "explorer.exe")]
    s.calisan[200] = ("explorer.exe", r"C:\Windows\explorer.exe")         # uyari suresinde PID yeniden kullanildi
    assert m.bekleyenleri_kapat() == [(200, "explorer.exe", sr.YOK)]
    assert 200 in s.calisan


def test_sahte_destegi_olmayan_saglayici_eskisi_gibi():
    class Eski:
        def listele(self, adlar=None):
            return [(5, "steam.exe")]

        def kapat(self, pid, exe):
            return sr.KAPATILDI

    m = _motor(Eski())
    assert m.tara() == [(5, "steam.exe")]
    assert m.bekleyenleri_kapat() == [(5, "steam.exe", sr.KAPATILDI)]


def test_windows_surecleri_tasklist_yedeginde_sahte_taramaz():
    w = sr.WindowsSurecleri.__new__(sr.WindowsSurecleri)
    w._w, w._w_hata = None, None
    assert w.sahte_sistem_surecleri() == []                               # yol bilinmez: dokunma
    assert w.kapat_sahte(200, "explorer.exe") == sr.HATA                  # taskkill'e korumali ad verilmez


# ============================================================== (b) taskkill sonucu dogrulanir
class Calistirici:
    def __init__(self, taskkill, tasklist_sirasi):
        self.taskkill = taskkill
        self.tasklist = list(tasklist_sirasi)
        self.cagrilar = []

    def __call__(self, arg, **k):
        self.cagrilar.append(arg)
        assert isinstance(arg, list) and k["shell"] is False and k["timeout"] > 0
        if "taskkill" in arg[0]:
            return self.taskkill
        return self.tasklist.pop(0) if len(self.tasklist) > 1 else self.tasklist[0]


def _r(kod, cikti=""):
    return SimpleNamespace(returncode=kod, stdout=cikti, stderr="")


CALISIYOR = _r(0, '"steam.exe","1234","Console","1","50.000 K"\n')
YOK_LISTE = _r(0, 'INFO: No tasks are running which match the specified criteria.\n')


def test_poc_suzgece_uyan_surec_yokken_kapatildi_denmez():
    c = Calistirici(_r(0, "INFO: No tasks running with the specified criteria.\n"), [CALISIYOR])
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=c, bekle=lambda s: None) == sr.YOK


def test_poc_basari_yazsa_da_surec_hala_calisiyorsa_kapatilamadi():
    c = Calistirici(_r(0, 'SUCCESS: The process with PID 1234 has been terminated.\n'), [CALISIYOR])
    bekleme = []
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=c, bekle=bekleme.append) == sr.HATA
    assert len(bekleme) == sr.DOGRULAMA_DENEME - 1
    assert ["/FI", "PID eq 1234"] == c.cagrilar[1][-2:]


def test_basari_ve_surec_bitti_kapatildi_turkce_cikti():
    c = Calistirici(_r(0, 'BAŞARILI: PID 1234 olan işlem sonlandırıldı.\n'), [CALISIYOR, YOK_LISTE])
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=c, bekle=lambda s: None) == sr.KAPATILDI


def test_baska_pidyi_anan_cikti_basari_sayilmaz():
    c = Calistirici(_r(0, 'SUCCESS: The process with PID 12345 has been terminated.\n'), [YOK_LISTE])
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=c, bekle=lambda s: None) == sr.YOK


def test_dogrulanamazsa_kapatildi_denmez():
    c = Calistirici(_r(0, 'SUCCESS: The process with PID 1234 has been terminated.\n'), [_r(1)])
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=c, bekle=lambda s: None) == sr.HATA

    def patlayan(arg, **k):
        if "taskkill" in arg[0]:
            return _r(0, "SUCCESS: PID 1234")
        raise OSError("tasklist yok")
    assert sr.taskkill_kapat(1234, "steam.exe", calistir=patlayan, bekle=lambda s: None) == sr.HATA


def test_taskkill_korumali_ada_hic_calistirilmaz():
    c = Calistirici(_r(0, "SUCCESS: PID 4321"), [YOK_LISTE])
    assert sr.taskkill_kapat(4321, "explorer.exe", calistir=c, bekle=lambda s: None) == sr.HATA
    assert c.cagrilar == []


def test_hatali_donus_kodlari_eskisi_gibi():
    assert sr.taskkill_kapat(1, "steam.exe", calistir=Calistirici(_r(128), [YOK_LISTE])) == sr.YOK
    assert sr.taskkill_kapat(1, "steam.exe", calistir=Calistirici(_r(1), [YOK_LISTE])) == sr.ERISIM_REDDI
    assert sr.taskkill_kapat(1, "steam.exe", calistir=Calistirici(_r(255), [YOK_LISTE])) == sr.HATA
