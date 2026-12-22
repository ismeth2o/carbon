"""Mola kilidi kancasi testleri: kilit/acilma, fail-open, ihtiyac molasi, zamanlayici, salt-okunur."""
import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QPushButton, QWidget

import ui.pages.program_mola_kilidi as K
from tests.test_program_sayfasi import BUGUN, FIZ, KIM, MAT, MOCKUP_PLAN, _Gecici, _ortam, app
from tests.test_p3_hedef import hedef_plan_modu  # noqa: F401  (P3: kilit beklentileri plan modunda)

pytestmark = pytest.mark.usefixtures("hedef_plan_modu")


class _Saat:
    def __init__(self, d):
        self.d = d

    def now_iso(self):
        return f"{self.d.isoformat()}T10:00:00+03:00"


class SahteAnaSayfa(QWidget):
    """MainPage'in kanca icin kullanilan yuzeyi: services + btn_mola + btn_ihtiyac."""
    def __init__(self, services):
        super().__init__()
        self.services = services
        self.btn_mola = QPushButton("Mola Kullan")
        self.btn_ihtiyac = QPushButton("\u0130htiya\u00e7 Molas\u0131")


def _ana(plan=MOCKUP_PLAN, calisma=None, bugun=BUGUN):
    s = _ortam(plan=plan, calisma=calisma, bugun=bugun)
    s.clock = _Saat(bugun)
    return s, SahteAnaSayfa(s)


@pytest.fixture
def mesajlar(monkeypatch):
    liste = []
    monkeypatch.setattr(K.mesaj_kutusu.QMessageBox, "information", staticmethod(lambda ust, baslik, metin: liste.append((baslik, metin))))
    return liste


def test_kilitliyken_mola_baslamaz_ve_sebep_soylenir(mesajlar):
    s, a = _ana(calisma=[(KIM, BUGUN.isoformat(), 2400)])
    assert K.mola_kilitli_kontrol(a, _Gecici()) is True
    assert mesajlar and mesajlar[0][0] == "Mola kilitli"
    assert "Program bitince a\u00e7\u0131l\u0131r. Kalan 3 sa 50 dk." in mesajlar[0][1] and "ihtiya\u00e7 molas\u0131" in mesajlar[0][1]


def test_program_bitince_acilir(mesajlar):
    s, a = _ana(plan={(0, MAT): 30}, calisma=[(MAT, BUGUN.isoformat(), 1800)])
    assert K.mola_kilitli_kontrol(a, _Gecici()) is False and mesajlar == []


def test_plan_yok_veya_iptal_kilit_yok(mesajlar):
    s, a = _ana(plan=None)
    assert K.mola_kilitli_kontrol(a, _Gecici()) is False
    s2, a2 = _ana()
    s2.prg.gunu_iptal_et(BUGUN, "Hastal\u0131k")
    assert K.mola_kilitli_kontrol(a2, _Gecici()) is False and mesajlar == []


@pytest.mark.parametrize("seviye", ["orta", "siki", "bilinmeyen"])
def test_orta_yuksek_ve_bilinmeyen_eksik_programda_kilitler(mesajlar, seviye):
    s, a = _ana()
    ay = _Gecici(); ay.setValue("program/zorlama_seviyesi", seviye)
    assert K.mola_kilitli_kontrol(a, ay) is True


def test_dusuk_seviye_kilitlemez_yalniz_uyarir(mesajlar):
    s, a = _ana()
    ay = _Gecici(); ay.setValue("program/zorlama_seviyesi", "hafif")
    assert K.mola_kilitli_kontrol(a, ay) is False
    assert mesajlar and mesajlar[0][0] == "Program bitmedi" and "Kalan" in mesajlar[0][1]
    K.mola_dugmesini_guncelle(a, ay)
    assert a.btn_mola.isEnabled() is True


def test_dusuk_seviye_program_bitince_uyari_yok(mesajlar):
    s, a = _ana(plan={(0, MAT): 30}, calisma=[(MAT, BUGUN.isoformat(), 1800)])
    ay = _Gecici(); ay.setValue("program/zorlama_seviyesi", "hafif")
    assert K.mola_kilitli_kontrol(a, ay) is False and mesajlar == []


def test_yuksek_seviye_hedef_tamam_olsa_da_ek_oran_bitene_kadar_kilitli(mesajlar):
    from services.program_servisi import YUKSEK_EK_ORAN
    s, a = _ana(plan={(0, MAT): 30}, calisma=[(MAT, BUGUN.isoformat(), 1800)])      # hedef tam
    ort = _Gecici(); ort.setValue("program/zorlama_seviyesi", "orta")
    yuk = _Gecici(); yuk.setValue("program/zorlama_seviyesi", "siki")
    assert K.mola_kilitli_kontrol(a, ort) is False and mesajlar == []
    assert K.mola_kilitli_kontrol(a, yuk) is True
    assert f"Kalan {round(30 * YUKSEK_EK_ORAN)} dk" in mesajlar[0][1]
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (MAT, f"{BUGUN.isoformat()}T11:00:00+03:00", int(30 * 60 * YUKSEK_EK_ORAN)))
    s.db.conn.commit()
    assert K.mola_kilitli_kontrol(a, yuk) is False


def test_dugme_kilitliyken_pasif_ipucu_ve_aciliinca_geri_acilir():
    s, a = _ana(plan={(0, MAT): 30})
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is False and a.btn_mola.toolTip() == "Mola kilitli \u00b7 Program bitince a\u00e7\u0131l\u0131r. Kalan 30 dk."
    assert a.btn_ihtiyac.isEnabled() is True                               # ihtiyac molasi ASLA kilitlenmez
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)", (MAT, f"{BUGUN.isoformat()}T11:00:00+03:00", 1800))
    s.db.conn.commit()
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is True and a.btn_mola.toolTip() == ""
    assert a.btn_ihtiyac.isEnabled() is True


@pytest.mark.parametrize("molada,kilitli,etkin", [(False, False, True), (True, False, False),
                                                  (False, True, False), (True, True, False)])
def test_mola_dugmesi_tek_kural(molada, kilitli, etkin):
    assert K.mola_dugmesi_etkin_mi(molada, kilitli) is etkin


def test_dugme_durumu_onceki_durumdan_ve_cagri_sirasindan_bagimsiz():
    """Tek kaynak: dugme yalniz (molada, kilitli) girdilerinden hesaplanir; once kim ne yazmis olursa olsun."""
    s, a = _ana(plan=None)
    a.btn_mola.setEnabled(False)                                           # eski / bayat durum
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is True                                  # kilit yok, mola yok -> acik

    class _Durum:
        def __init__(self): self.molada = False
        def dugmeler(self): return {"molada": self.molada}

    class _Makine:
        durum = _Durum()
    a._makine = _Makine()
    a._makine.durum.molada = True                                          # mola basladi
    K.mola_dugmesini_uygula(a)
    assert a.btn_mola.isEnabled() is False
    a._mola_kilitli = True                                                 # mola surerken kilit geldi...
    a._makine.durum.molada = False                                         # ...sonra mola bitti
    K.mola_dugmesini_uygula(a)
    assert a.btn_mola.isEnabled() is False                                 # kilit suruyor: kapali kalir
    a._mola_kilitli = False                                                # kilit kalkti
    K.mola_dugmesini_uygula(a)
    assert a.btn_mola.isEnabled() is True


def test_gece_yarisi_sonrasi_yeniden_kilitlenir():
    s, a = _ana(plan={(0, MAT): 30, (1, MAT): 30}, calisma=[(MAT, BUGUN.isoformat(), 1800)])
    ay = _Gecici()
    K.mola_dugmesini_guncelle(a, ay)
    assert a.btn_mola.isEnabled() is True
    s.clock.d = date(2026, 11, 10)                                         # gece yarisi gecti
    K.mola_dugmesini_guncelle(a, ay)
    assert a.btn_mola.isEnabled() is False


def test_hata_olursa_kilit_yok_sayilir_fail_open(mesajlar, monkeypatch):
    s, a = _ana()
    monkeypatch.setattr("services.program_servisi.ProgramServisi.kilit_ozeti", lambda self, *x, **k: (_ for _ in ()).throw(RuntimeError("db")))
    assert K.mola_kilitli_kontrol(a, _Gecici()) is False and mesajlar == []
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is True


def test_servis_eksikse_cokmez(mesajlar):
    class Bos:
        pass
    a = SahteAnaSayfa(Bos())                                               # stats/courses/db yok
    assert K.mola_kilitli_kontrol(a, _Gecici()) is False
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is True
    a2 = SahteAnaSayfa(None)
    assert K.mola_kilitli_kontrol(a2, _Gecici()) is False


def test_zamanlayici_bir_kez_kurulur():
    s, a = _ana()
    for _ in range(4):
        K.mola_dugmesini_guncelle(a, _Gecici())
    from PySide6.QtCore import QTimer
    assert len(a.findChildren(QTimer)) == 1 and a._program_kilit_zamanlayici.interval() == 10000 and a._program_kilit_zamanlayici.isActive()


def test_kanca_salt_okunur_oturum_ve_program_verisini_degistirmez(mesajlar):
    s, a = _ana(calisma=[(KIM, BUGUN.isoformat(), 2400)])
    tablolar = ("work_sessions", "program_sablon", "program_istisna", "program_iptal", "courses")
    once = [tuple(r) for t in tablolar for r in s.db.conn.execute(f"SELECT * FROM {t}")]
    for _ in range(3):
        K.mola_kilitli_kontrol(a, _Gecici()); K.mola_dugmesini_guncelle(a, _Gecici())
    assert [tuple(r) for t in tablolar for r in s.db.conn.execute(f"SELECT * FROM {t}")] == once


def test_tabloyu_ilk_cagrida_olusturur_ama_mevcutlara_dokunmaz():
    import sqlite3
    s, a = _ana(plan=None)
    mevcut = {r[0]: r[1] for r in s.db.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'program_%'")}
    K.mola_dugmesini_guncelle(a, _Gecici())
    sonra = {r[0]: r[1] for r in s.db.conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'program_%'")}
    assert mevcut == sonra


def test_ayni_hata_tekrar_tekrar_yazilmaz(caplog):
    class Bos:
        pass
    K._son_hata[0] = None
    a = SahteAnaSayfa(Bos())
    caplog.set_level("INFO", logger="derstakip.ui.pages.program_mola_kilidi")
    for _ in range(5):
        K.mola_kilitli_kontrol(a, _Gecici())
        K.mola_dugmesini_guncelle(a, _Gecici())
    cikti = caplog.text
    assert cikti.count("[ProgramKilidi]") == 1 and "kilit yok sayildi" in cikti          # kilit yok sayildi, tek uyari


def test_kalan_sure_yukari_yuvarlanir():
    assert K._kalan_yaz(59) == "1 dk" and K._kalan_yaz(61) == "2 dk" and K._kalan_yaz(0) == "\u2014"
    assert K._kalan_yaz(3600) == "1 sa" and K._kalan_yaz(3660) == "1 sa 1 dk" and K._kalan_yaz(13800) == "3 sa 50 dk"


def test_kalan_59_saniyede_kilit_suruyor_ve_1_dk_yazar(mesajlar):
    s, a = _ana(plan={(0, MAT): 30}, calisma=[(MAT, BUGUN.isoformat(), 1741)])        # 29 dk 1 sn yapildi -> 59 sn kaldi
    assert K.mola_kilitli_kontrol(a, _Gecici()) is True
    assert "Kalan 1 dk." in mesajlar[0][1]
    K.mola_dugmesini_guncelle(a, _Gecici())
    assert a.btn_mola.isEnabled() is False and a.btn_mola.toolTip().endswith("Kalan 1 dk.")
