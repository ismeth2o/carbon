"""Program pencereleri testleri (modal pencereler yerine exec/soru fonksiyonlari degistirilir)."""
import os
from datetime import date, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QDialog

import ui.pages.program_dialoglari as D
from tests.test_program_sayfasi import BUGUN, FIZ, KIM, MAT, MOCKUP_PLAN, _hucreler, _ortam, _sayfa, app

PZT = BUGUN                                   # Pazartesi = bugun


def _satirlar(s):
    return {t: [tuple(r) for r in s.db.conn.execute(f"SELECT * FROM {t}")] for t in ("program_sablon", "program_istisna", "program_iptal")}


class Kayit:
    """Soru/bilgi fonksiyonlarini degistirir ve cagrilari kaydeder."""
    def __init__(self, mp, kapsam=None, onay=True, sebep=None):
        self.bilgi, self.onaylar, self.kapsam_cagri = [], [], []
        mp.setattr(D, "bilgi_goster", lambda ust, metin, baslik="Program": self.bilgi.append(metin))
        mp.setattr(D, "onay_sor", lambda ust, b, m, evet="Devam et", hayir="Vazge\u00e7": (self.onaylar.append(m), onay)[1])
        mp.setattr(D, "kapsam_sor", lambda ust, ad: (self.kapsam_cagri.append(ad), kapsam)[1])
        mp.setattr(D, "iptal_sebebi_sor", lambda ust: sebep)


def duzenleyici(mp, degisiklik, kabul=True):
    """PlanDuzenleDialog.exec: degisiklik={(gun,ders):dk} uygular, kabul/vazgec doner. Son pencereyi saklar."""
    kayit = {}

    def sahte_exec(self):
        kayit["dlg"] = self
        for k, v in degisiklik.items():
            self._spinler[k].setValue(v)
        return QDialog.Accepted if kabul else QDialog.Rejected
    mp.setattr(D.PlanDuzenleDialog, "exec", sahte_exec)
    return kayit


@pytest.fixture
def ortam():
    s = _ortam(plan=MOCKUP_PLAN)
    return s, _sayfa(s)


# ----------------------------------------------------------------------------- duzenleme penceresi
def test_pencere_degerleri_toplamlar_ve_adimlar(ortam):
    s, p = ortam
    dlg = D.PlanDuzenleDialog(p, p._dersler(), p._renk, p.program.hafta_hedefleri(PZT), "Program\u0131 d\u00fczenle")
    assert dlg._spinler[(0, MAT)].value() == 90 and dlg._spinler[(5, MAT)].value() == 120 and dlg._spinler[(6, MAT)].value() == 0
    assert dlg._gun_toplam_lbl[0].text() == "4 sa 30 dk" and dlg._hafta_toplam_lbl.text() == "20 sa 30 dk"
    sp = dlg._spinler[(0, MAT)]
    assert (sp.minimum(), sp.maximum(), sp.singleStep()) == (0, 1440, 5)
    assert "Matematik" in sp.accessibleName() and "Pazartesi" in sp.accessibleName()
    assert dlg.btn_kaydet.isEnabled() and dlg.lbl_hata.text() == ""
    assert dlg.hedefler()[(0, MAT)] == 90 and len(dlg.hedefler()) == 6 * 7


def test_pencere_24_saat_asimi_kaydi_engeller(ortam):
    s, p = ortam
    dlg = D.PlanDuzenleDialog(p, p._dersler(), p._renk, {}, "Program\u0131 d\u00fczenle")
    dlg._spinler[(2, MAT)].setValue(1000)
    dlg._spinler[(2, FIZ)].setValue(441)
    assert dlg.btn_kaydet.isEnabled() is False and "\u00c7ar\u015famba" in dlg.lbl_hata.text() and dlg.gecerli_mi() is False
    dlg._spinler[(2, FIZ)].setValue(440)                                    # tam 24 saat serbest
    assert dlg.btn_kaydet.isEnabled() is True and dlg.lbl_hata.text() == ""


def test_pencere_tek_gun_modu(ortam):
    s, p = ortam
    dlg = D.PlanDuzenleDialog(p, p._dersler(), p._renk, {(0, MAT): 90}, "Bug\u00fcn\u00fc d\u00fczenle", gun_sec=0)
    assert list(dlg._gun_toplam_lbl) == [0] and all(g == 0 for g, _ in dlg._spinler)
    assert dlg._spinler[(0, MAT)].value() == 90


def test_pencere_klavye_ve_stil(ortam):
    s, p = ortam
    dlg = D.PlanDuzenleDialog(p, p._dersler(), p._renk, {}, "Program\u0131 d\u00fczenle")
    assert dlg.btn_kaydet.focusPolicy() == dlg.btn_vazgec.focusPolicy()
    from PySide6.QtCore import Qt
    assert dlg.btn_kaydet.focusPolicy() == Qt.TabFocus
    assert "QSpinBox:focus" in dlg.styleSheet() and "QPushButton#dBirincil:disabled" in dlg.styleSheet()


# ----------------------------------------------------------------------------- Programi duzenle: kapsamlar
def test_bu_haftadan_itibaren_gecmisi_degistirmez(ortam, monkeypatch):
    s, p = ortam
    gecmis_once = s.prg.hafta_plani(PZT - timedelta(weeks=1))["planlar"]
    Kayit(monkeypatch, kapsam="itibaren")
    duzenleyici(monkeypatch, {(1, MAT): 30, (6, KIM): 50})                    # sali azalt, pazar ekle
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(days=1))[MAT] == 30 and s.prg.etkin_plan(PZT + timedelta(days=6)) == {KIM: 50}
    assert s.prg.etkin_plan(PZT + timedelta(weeks=7, days=1))[MAT] == 30      # her hafta tekrar
    assert s.prg.hafta_plani(PZT - timedelta(weeks=1))["planlar"] == gecmis_once
    assert p.lbl_hafta.text() == "9 \u2013 15 Kas\u0131m" and "30 dk" in _hucreler(p).values()      # sayfa yenilendi


def test_bugunu_dusuren_itibaren_kaydi_bugunu_sabitler(ortam, monkeypatch):
    s, p = ortam
    k = Kayit(monkeypatch, kapsam="itibaren")
    duzenleyici(monkeypatch, {(0, MAT): 30})                                  # BUGUN (Pzt) Matematik 90 -> 30
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT)[MAT] == 90                                   # bugun dusurulmedi
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1))[MAT] == 30              # gelecek hafta yeni plan
    assert any("yar\u0131ndan itibaren" in m for m in k.bilgi)                      # kullaniciya soylendi
    assert p.durum["kilitli"] is True                                          # kilit sessizce acilmadi
    assert s.db.conn.execute("SELECT COUNT(*) FROM program_istisna WHERE tarih = ?", (PZT.isoformat(),)).fetchone()[0] > 0   # loglu istisna


def test_sadece_bu_hafta_diger_haftalara_dokunmaz(ortam, monkeypatch):
    s, p = ortam
    Kayit(monkeypatch, kapsam="sadece", onay=True)
    duzenleyici(monkeypatch, {(2, KIM): 5, (6, MAT): 15})
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(days=2))[KIM] == 5 and s.prg.etkin_plan(PZT + timedelta(days=6)) == {MAT: 15}
    for w in (1, 2, 9):
        assert s.prg.etkin_plan(PZT + timedelta(weeks=w, days=2))[KIM] == 60       # diger haftalar sablonda ayni
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1, days=6)) == {}


def test_sadece_bu_hafta_bugunu_dusurmek_onay_ister(ortam, monkeypatch):
    s, p = ortam
    once = _satirlar(s)
    k = Kayit(monkeypatch, kapsam="sadece", onay=False)
    duzenleyici(monkeypatch, {(0, MAT): 10})
    D.programi_duzenle_ac(p)
    assert k.onaylar and "d\u00fc\u015f\u00fcr\u00fcyorsun" in k.onaylar[0]
    assert _satirlar(s) == once and p.durum["kilitli"] is True                 # reddedildi: hicbir sey yazilmadi
    k2 = Kayit(monkeypatch, kapsam="sadece", onay=True)
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT)[MAT] == 10 and k2.onaylar                      # onaylandi: kaydedildi (loglu)
    assert s.db.conn.execute("SELECT zaman FROM program_istisna LIMIT 1").fetchone()[0]


def test_arttirma_onay_istemez(ortam, monkeypatch):
    s, p = ortam
    k = Kayit(monkeypatch, kapsam="sadece")
    duzenleyici(monkeypatch, {(0, MAT): 200})
    D.programi_duzenle_ac(p)
    assert k.onaylar == [] and s.prg.etkin_plan(PZT)[MAT] == 200


def test_gelecek_hafta_itibaren_bu_haftayi_etkilemez(ortam, monkeypatch):
    s, p = ortam
    Kayit(monkeypatch, kapsam="itibaren")
    p.hafta_kaydir(1)                                                          # 16 - 22 Kasim
    duzenleyici(monkeypatch, {(1, MAT): 5})
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(days=1))[MAT] == 90                # bu hafta ayni
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1, days=1))[MAT] == 5 and s.prg.etkin_plan(PZT + timedelta(weeks=4, days=1))[MAT] == 5
    assert s.db.conn.execute("SELECT COUNT(*) FROM program_istisna").fetchone()[0] == 0       # bugun sabitleme yok


def test_gelecek_hafta_sadece_yalniz_o_hafta(ortam, monkeypatch):
    s, p = ortam
    Kayit(monkeypatch, kapsam="sadece")
    p.hafta_kaydir(1)
    duzenleyici(monkeypatch, {(0, MAT): 7})
    D.programi_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT + timedelta(weeks=1))[MAT] == 7 and s.prg.etkin_plan(PZT + timedelta(weeks=2))[MAT] == 90
    assert s.prg.etkin_plan(PZT)[MAT] == 90
    assert s.db.conn.execute("SELECT COUNT(DISTINCT tarih) FROM program_istisna").fetchone()[0] == 7     # 7 gunun hepsi


def test_gecmis_hafta_acilmaz(ortam, monkeypatch):
    s, p = ortam
    once = _satirlar(s)
    k = Kayit(monkeypatch, kapsam="itibaren")
    acildi = []
    monkeypatch.setattr(D.PlanDuzenleDialog, "exec", lambda self: acildi.append(1) or QDialog.Accepted)
    p.hafta_kaydir(-1)
    D.programi_duzenle_ac(p)
    assert acildi == [] and any("Ge\u00e7mi\u015f haftalar" in m for m in k.bilgi) and _satirlar(s) == once


def test_vazgec_hicbir_sey_yazmaz(ortam, monkeypatch):
    s, p = ortam
    once = _satirlar(s)
    Kayit(monkeypatch, kapsam="itibaren")
    duzenleyici(monkeypatch, {(0, MAT): 1}, kabul=False)                       # pencere Vazgec
    D.programi_duzenle_ac(p)
    assert _satirlar(s) == once
    Kayit(monkeypatch, kapsam=None)                                            # kapsam sorusu Vazgec
    duzenleyici(monkeypatch, {(0, MAT): 1}, kabul=True)
    D.programi_duzenle_ac(p)
    assert _satirlar(s) == once


def test_kapsam_kutusu_dugmeleri():
    kutu, b1, b2 = D._kapsam_kutusu(None, "9 \u2013 15 Kas\u0131m")
    assert b1.text() == "Bu haftadan itibaren" and b2.text() == "Sadece bu hafta"
    assert [b.text() for b in kutu.buttons()] == ["Bu haftadan itibaren", "Sadece bu hafta", "Vazge\u00e7"]
    assert kutu.defaultButton() is b1                                          # varsayilan: kalici degisiklik
    assert "ge\u00e7mi\u015f haftalar de\u011fi\u015fmez" in kutu.informativeText() and "di\u011fer haftalar ayn\u0131 kal\u0131r" in kutu.informativeText()


# ----------------------------------------------------------------------------- Bugunu duzenle
def test_bugunu_duzenle_yalniz_bugun(ortam, monkeypatch):
    s, p = ortam
    Kayit(monkeypatch, onay=True)
    duzenleyici(monkeypatch, {(0, KIM): 20, (0, FIZ): 0})
    D.bugunu_duzenle_ac(p)
    assert s.prg.etkin_plan(PZT) == {KIM: 20, MAT: 90, 4: 45, 5: 30}           # kimya 20, fizik kaldirildi
    assert s.prg.etkin_plan(PZT + timedelta(days=1))[MAT] == 90 and s.prg.etkin_plan(PZT + timedelta(weeks=1))[KIM] == 60
    assert s.db.conn.execute("SELECT COUNT(DISTINCT tarih) FROM program_istisna").fetchone()[0] == 1


def test_bugunu_dusurmek_onay_ister_arttirmak_istemez(ortam, monkeypatch):
    s, p = ortam
    once = _satirlar(s)
    k = Kayit(monkeypatch, onay=False)
    duzenleyici(monkeypatch, {(0, KIM): 10})
    D.bugunu_duzenle_ac(p)
    assert k.onaylar and _satirlar(s) == once
    k2 = Kayit(monkeypatch, onay=False)
    duzenleyici(monkeypatch, {(0, KIM): 120})
    D.bugunu_duzenle_ac(p)
    assert k2.onaylar == [] and s.prg.etkin_plan(PZT)[KIM] == 120


def test_bugunu_dusurmek_kilidi_acabilir_ama_kayitli(monkeypatch):
    s = _ortam(plan={(0, MAT): 120}, calisma=[(MAT, PZT.isoformat(), 3600)])
    p = _sayfa(s)
    assert p.durum["kilitli"] is True
    Kayit(monkeypatch, onay=True)
    duzenleyici(monkeypatch, {(0, MAT): 60})
    D.bugunu_duzenle_ac(p)
    assert p.durum["kilitli"] is False
    assert s.db.conn.execute("SELECT zaman FROM program_istisna").fetchone()[0]


# ----------------------------------------------------------------------------- iptal
def test_iptal_sebep_secmeden_onaylanamaz(ortam):
    s, p = ortam
    dlg = D.SecenekDialog(p, "Bug\u00fcn\u00fc iptal et", "x", [(x, x, True) for x in D.IPTAL_SEBEPLERI], zorunlu=True, tamam_metni="Devam")
    assert dlg.btn_tamam.isEnabled() is False and dlg.secilen() is None
    assert list(dlg._dugmeler) == ["Hastal\u0131k", "S\u0131nav", "Plan de\u011fi\u015fti", "Di\u011fer"]
    dlg.dugme("S\u0131nav").setChecked(True)
    assert dlg.btn_tamam.isEnabled() and dlg.secilen() == "S\u0131nav"


def test_iptal_onayla_kaydet_ve_kilit_acilir(ortam, monkeypatch):
    s, p = ortam
    k = Kayit(monkeypatch, sebep="Hastal\u0131k", onay=True)
    assert p.durum["kilitli"] is True
    D.bugunu_iptal_et_ac(p)
    assert s.prg.iptal_kaydi(PZT)["sebep"] == "Hastal\u0131k" and s.prg.iptal_kaydi(PZT)["zaman"]
    assert p.durum["kilitli"] is False and p.lbl_kilit_baslik.text() == "Mola a\u00e7\u0131k"
    assert any("Sebep: Hastal\u0131k" in m and "geri al\u0131namaz" in m for m in k.onaylar)
    assert s.prg.mola_kilitli_mi(PZT + timedelta(weeks=1)) is True            # ertesi hafta etkilenmez


def test_iptal_vazgec_yollari(ortam, monkeypatch):
    s, p = ortam
    once = _satirlar(s)
    Kayit(monkeypatch, sebep=None)                                             # sebep penceresi Vazgec
    D.bugunu_iptal_et_ac(p)
    Kayit(monkeypatch, sebep="Di\u011fer", onay=False)                              # son onay Vazgec
    D.bugunu_iptal_et_ac(p)
    assert _satirlar(s) == once and p.durum["kilitli"] is True


def test_iptal_plan_yoksa_veya_zaten_iptalse_acilmaz(monkeypatch):
    s = _ortam(plan=None)
    p = _sayfa(s)
    k = Kayit(monkeypatch, sebep="Di\u011fer")
    D.bugunu_iptal_et_ac(p)
    assert any("iptal edilecek bir program yok" in m for m in k.bilgi) and _satirlar(s)["program_iptal"] == []
    s2 = _ortam(plan=MOCKUP_PLAN)
    s2.prg.gunu_iptal_et(PZT, "S\u0131nav")
    p2 = _sayfa(s2)
    k2 = Kayit(monkeypatch, sebep="Di\u011fer", onay=True)
    D.bugunu_iptal_et_ac(p2)
    assert any("iptal edilecek bir program yok" in m for m in k2.bilgi) and s2.prg.iptal_kaydi(PZT)["sebep"] == "S\u0131nav"


# ----------------------------------------------------------------------------- zorlama seviyesi
def test_seviye_penceresi_uc_seviye_secilebilir(ortam, monkeypatch):
    s, p = ortam
    secenekler = [(k, ad + ("" if u else " \u00b7 Yak\u0131nda"), u) for k, ad, u in D.ZORLAMA_SEVIYELERI]
    dlg = D.SecenekDialog(p, "Zorlama seviyesi", "x", secenekler, secili="orta", zorunlu=True)
    assert [k for k, _, _ in D.ZORLAMA_SEVIYELERI] == ["hafif", "orta", "siki"]
    for k in ("hafif", "orta", "siki"):
        assert dlg.dugme(k).isEnabled() is True and "Yak\u0131nda" not in dlg.dugme(k).text()
    assert dlg.secilen() == "orta" and dlg.btn_tamam.isEnabled()


@pytest.mark.parametrize("anahtar,etiket", [("hafif", "D\u00fc\u015f\u00fck"), ("orta", "Orta"), ("siki", "Y\u00fcksek")])
def test_uc_seviye_secilir_kaydedilir_yeniden_acilinca_gorunur(ortam, monkeypatch, anahtar, etiket):
    s, p = ortam
    secim = {}

    def sahte_exec(self):
        self.dugme(anahtar).setChecked(True)
        secim["acilista"] = self.secilen()
        return QDialog.Accepted
    monkeypatch.setattr(D.SecenekDialog, "exec", sahte_exec)
    mesajlar = []
    monkeypatch.setattr(D, "bilgi_goster", lambda ust, metin, baslik="Program": mesajlar.append(metin))
    D.seviye_degistir_ac(p)
    if anahtar == "hafif":                       # Orta'dan dusurme: ertesi gune ertelenir (core/ayar_gevsetme)
        from core import ayar_gevsetme as ag
        assert p.zorlama_seviyesi() == "orta" and p.lbl_seviye.text() == "Orta"
        assert ag.bekleyen(p._ayarlar, ag.SEVIYE_ANAHTARI)["deger"] == "hafif" and len(mesajlar) == 1
        anahtar = "orta"                         # yeniden acilinca yururlukteki seviye secili gelir
    else:
        assert p._ayarlar.value("program/zorlama_seviyesi") == anahtar and p.zorlama_seviyesi() == anahtar
        assert p.lbl_seviye.text() == etiket and mesajlar == []
    assert _satirlar(s)["program_iptal"] == []                                 # DB'ye seviye yazilmaz
    # yeniden acilinca kayitli seviye secili gelir
    gorulen = {}

    def sahte_exec2(self):
        gorulen["secili"] = self.secilen()
        return QDialog.Rejected
    monkeypatch.setattr(D.SecenekDialog, "exec", sahte_exec2)
    D.seviye_degistir_ac(p)
    assert gorulen["secili"] == anahtar


def test_seviye_kaydedilir_ve_etiket_orta(ortam, monkeypatch):
    s, p = ortam
    monkeypatch.setattr(D.SecenekDialog, "exec", lambda self: QDialog.Accepted)
    D.seviye_degistir_ac(p)
    assert p._ayarlar.value("program/zorlama_seviyesi") == "orta" and p.lbl_seviye.text() == "Orta"
    assert _satirlar(s)["program_iptal"] == []                                 # DB'ye seviye yazilmaz


def _seviye_sec(p, monkeypatch, anahtar):
    def sahte_exec(self):
        self.dugme(anahtar).setChecked(True)
        return QDialog.Accepted
    monkeypatch.setattr(D.SecenekDialog, "exec", sahte_exec)
    D.seviye_degistir_ac(p)


def test_seviye_degisince_sayfa_hemen_yenilenir_kart_metni_degisir(ortam, monkeypatch):
    from services.program_servisi import SEVIYE_ACIKLAMALARI
    s, p = ortam                                     # MOCKUP_PLAN, hic calisma yok => program bitmedi
    gorunen = {}
    p._ayarlar.setValue("program/zorlama_seviyesi", "hafif")   # dusurme ertelenir; artan sirayla hepsi hemen gecerli
    for sv in ("hafif", "orta", "siki"):
        _seviye_sec(p, monkeypatch, sv)              # sayfa yeniden acilmadan / sekme degismeden guncellenir
        assert p.lbl_seviye_aciklama.text() == SEVIYE_ACIKLAMALARI[sv]
        gorunen[sv] = (p.lbl_kilit_baslik.text(), p.lbl_kilit_metin.text())
        assert p.durum["kilitli"] is (sv != "hafif")
        assert ("serbest" in p.kilit_karti.accessibleName()) is (sv == "hafif")
    assert gorunen["hafif"][0] == "Mola serbest · program bitmedi" and "kilitlenmez" in gorunen["hafif"][1]
    assert gorunen["hafif"][1].startswith("Kalan ")
    assert gorunen["orta"][0] == "Mola kilitli" and gorunen["orta"][1].startswith("Program bitince açılır. Kalan ")
    assert gorunen["siki"][0] == "Mola kilitli" and "%20 ek hedef" in gorunen["siki"][1]
    assert len({v for v in gorunen.values()}) == 3


def test_seviye_aciklamalari_pencerede_gorunur(ortam, monkeypatch):
    from services.program_servisi import SEVIYE_ACIKLAMALARI
    s, p = ortam
    metinler = []
    def sahte_exec(self):
        self.show()
        from PySide6.QtWidgets import QLabel
        metinler.extend(l.text() for l in self.findChildren(QLabel))
        yuk = [l for l in self.findChildren(QLabel) if "Yüksek:" in l.text()][0]
        assert yuk.height() >= yuk.sizeHint().height() > 0 and yuk.isVisible()      # kesik/gizli degil
        return QDialog.Rejected
    monkeypatch.setattr(D.SecenekDialog, "exec", sahte_exec)
    D.seviye_degistir_ac(p)
    toplam = "\n".join(metinler)
    for a in SEVIYE_ACIKLAMALARI.values():
        assert a in toplam


# ----------------------------------------------------------------------------- sayfa dugmelerine baglanti
def test_sayfa_dugmeleri_pencereleri_cagirir(ortam, monkeypatch):
    s, p = ortam
    cagri = []
    for ad in ("programi_duzenle_ac", "bugunu_duzenle_ac", "bugunu_iptal_et_ac", "seviye_degistir_ac"):
        monkeypatch.setattr(D, ad, lambda sayfa, ad=ad: cagri.append(ad))
    p.btn_duzenle.click(); p.btn_bugunu_duzenle.click(); p.btn_iptal.click(); p.btn_seviye.click()
    assert cagri == ["programi_duzenle_ac", "bugunu_duzenle_ac", "bugunu_iptal_et_ac", "seviye_degistir_ac"]
