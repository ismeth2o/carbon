"""Program sayfasi yenileme (2. dalga) testleri: gun durumlari, haftalik ozet, halka, segmentler, bos haller, kapsam koprusu.

Bellek ici SQLite (tests/test_program_sayfasi.py ortami); derslik.db'ye yazilmaz.
"""
import os
from datetime import timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QDialog, QLabel

import ui.pages.program_dialoglari as D
from core import olay_yolu as oy
from tests.test_program_sayfasi import BUGUN, FIZ, KIM, MAT, MOCKUP_PLAN, _Gecici, _ortam, _sayfa, app  # noqa: F401
from ui.pages.program_gorsel import YiginCubuk
from ui.pages.program_page import ProgramPage
from ui.tokens import COLORS

PAZ = BUGUN + timedelta(days=6)          # ayni haftanin Pazari: gecmis gun durumlari gorunur


def _sayfa_paz(s):
    s.saat.d = PAZ
    return _sayfa(s)


def test_gun_durumlari_tik_yuzde_iptal():
    plan = {(0, MAT): 60, (1, MAT): 60, (2, MAT): 60, (6, MAT): 30}
    s = _ortam(plan=plan, calisma=[(MAT, BUGUN.isoformat(), 3600),                       # Pzt tamam
                                   (MAT, (BUGUN + timedelta(days=1)).isoformat(), 1800)])  # Sal %50
    s.prg.gunu_iptal_et(BUGUN + timedelta(days=2), "Sınav")                              # Car iptal
    p = _sayfa_paz(s)
    d = p._gun_durumu
    assert d[0] == "tamam" and d[1] == "%50" and d[2] == "iptal" and d[3] == "" and d[6] == ""
    basliklar = {i: p.tablo_izgara.itemAtPosition(0, i + 1).widget() for i in range(7)}
    assert "tamamlandı" in basliklar[0].accessibleName()
    assert any(l.text() == "%50" for l in basliklar[1].findChildren(QLabel))
    # haftalik ozet: yapilan (Pzt 60 + Sal 30) / plan (210) ; iptal gunu sayilmaz
    assert p.lbl_haftalik_toplam.text() == "1 sa 30 dk / 3 sa 30 dk"
    assert p.lbl_haftalik_yuzde.text() == "%43" and not p.ozet_cubuk.isHidden()


def test_gelecek_hafta_yalniz_toplam_ve_durum_yok(monkeypatch):
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    cagri = []
    gercek = s.prg.ilerleme
    monkeypatch.setattr(s.prg, "ilerleme", lambda t=None: (cagri.append(t), gercek(t))[1])
    p.hafta_kaydir(1)
    assert cagri and all(t in (None, BUGUN) for t in cagri)    # yalniz Bugun karti; gelecek gunler hesaplanmaz
    assert p.lbl_haftalik_toplam.text() == "Toplam 20 sa 30 dk" and p.ozet_cubuk.isHidden()
    assert p._gun_durumu == [""] * 7


def test_bu_hafta_dugmesi_yalniz_baska_haftada_gorunur():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    assert p.btn_bu_hafta.isHidden()
    p.hafta_kaydir(-1)
    assert not p.btn_bu_hafta.isHidden()
    p.btn_bu_hafta.click()
    assert p.btn_bu_hafta.isHidden()


def test_halka_ve_ders_cubuklari():
    s = _ortam(plan=MOCKUP_PLAN, calisma=[(KIM, BUGUN.isoformat(), 2400)])
    p = _sayfa(s)
    assert p.halka.yuzde() == 15 and p.halka.isAncestorOf(p.lbl_kalan_buyuk)
    assert p.lbl_kalan_buyuk.text() == "3 sa 50 dk"


def test_gunluk_toplam_yigin_cubugu_plan_renkleriyle():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    cubuklar = p.tablo_ic.findChildren(YiginCubuk)
    assert len(cubuklar) == 7
    dilim_sayilari = sorted(len(c.dilimler()) for c in cubuklar)
    assert dilim_sayilari == [0, 2, 3, 3, 3, 4, 5]             # Paz bos, Pzt 5 ders
    pzt = [c for c in cubuklar if len(c.dilimler()) == 5][0]
    assert sum(v for _, v in pzt.dilimler()) == 270


def test_seviye_segmenti_kaydeder_ve_yayinlar():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    gelen = []
    oy.abone_ol(oy.SEVIYE_DEGISTI, gelen.append)
    p.seg_seviye.dugme("siki").click()
    assert p._ayarlar.value("program/zorlama_seviyesi") == "siki" and p.lbl_seviye.text() == "Yüksek"
    assert (gelen[-1]["onceki"], gelen[-1]["yeni"]) == ("orta", "siki")
    assert not p.lbl_seviye_ozet.text().startswith("Yüksek:")      # kisa hali gorunur
    from core import ayar_gevsetme as ag
    p.seg_seviye.dugme("hafif").click()                          # dusurme: ertesi gune ertelenir, kilit surer
    assert p.zorlama_seviyesi() == "siki" and p.durum["kilitli"] is True
    assert ag.bekleyen(p._ayarlar, ag.SEVIYE_ANAHTARI)["deger"] == "hafif"
    p._ayarlar.setValue("program/zorlama_seviyesi", "hafif")      # vadesi gelmis gibi
    p.yenile()
    assert p.durum["kilitli"] is False and "serbest" in p.lbl_kilit_baslik.text()
    assert COLORS["accent"] not in p.lbl_kilit_baslik.styleSheet() and p.lbl_kilit_baslik.styleSheet()  # amber uyari


def test_ilk_kullanim_hali():
    s = _ortam(plan=None)
    p = _sayfa(s)
    assert p.lbl_alt_yazi.text() == "Henüz program yok" and p.btn_duzenle.text() == "Program oluştur"
    assert not p.bos_kap.isHidden() and not p.btn_olustur.isHidden() and p._hayalet.isEnabled()
    adlar = [l.text() for l in p.tablo_ic.findChildren(QLabel) if l.text() in ("KİMYA", "Matematik", "Fizik", "Biyoloji")]
    assert adlar == ["KİMYA", "Matematik", "Fizik"]                  # ilk 3 ders hayalet izgara
    assert p.lbl_kalan_alt.text() == "plan yok" and not p.lbl_bugun_bos_alt.isHidden()


def test_ders_yoksa_once_ders_ekle():
    s = _ortam(ders_sayisi=0, plan=None)
    p = _sayfa(s)
    assert p.lbl_bos_baslik.text() == "Önce ders ekle" and p.btn_olustur.isHidden()
    assert p.tablo_kaydirma.isHidden() and p.btn_duzenle.isEnabled() is False


def test_kapsam_segmenti_kaydi_yonlendirir(monkeypatch):
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    p.hafta_kaydir(1)
    pzt2 = BUGUN + timedelta(weeks=1)

    def sahte_exec(self):
        assert self.seg_kapsam is not None and self.kapsam() == "itibaren"
        self.seg_kapsam.dugme("sadece").click()
        self._spinler[(0, MAT)].setValue(7)
        return QDialog.Accepted
    monkeypatch.setattr(D.PlanDuzenleDialog, "exec", sahte_exec)
    D.programi_duzenle_ac(p)                                  # gercek kapsam_sor: soru kutusu ACILMAZ, segmentten okur
    assert s.prg.etkin_plan(pzt2)[MAT] == 7 and s.prg.etkin_plan(pzt2 + timedelta(weeks=1))[MAT] == 90
    assert getattr(p, "_kapsam_secimi", None) is None


def test_tek_gun_penceresinde_kapsam_yok_ve_sifir_soluk():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    dlg = D.PlanDuzenleDialog(p, p._dersler(), p._renk, {(0, MAT): 90}, "Bugünü düzenle", gun_sec=0, bugun_gun=0)
    assert dlg.seg_kapsam is None and dlg.kapsam() is None
    assert dlg._spinler[(0, KIM)].property("sifir") is True and dlg._spinler[(0, MAT)].property("sifir") is False
    dlg._spinler[(0, FIZ)].setValue(1440)
    assert dlg._gun_toplam_lbl[0].objectName() == "dToplamAsim" and not dlg.btn_kaydet.isEnabled()


def test_secenek_listesi_satir_dugmeleri():
    s = _ortam(plan=MOCKUP_PLAN)
    p = _sayfa(s)
    dlg = D.SecenekDialog(p, "Bugünü iptal et", "x", [(x, x, True) for x in D.IPTAL_SEBEPLERI], zorunlu=True)
    b = dlg.dugme("Hastalık")
    assert b.isCheckable() and b.objectName() == "dSecenek"
    b.click()
    dlg.dugme("Sınav").click()
    assert dlg.secilen() == "Sınav" and not b.isChecked()


def test_ekranda_sabit_vurgu_alti_cizili_yazi_ve_radyo_dugme_yok():
    """Kurulmus Program sayfasi ve secenek penceresi: eski sabit mavi vurgu, alti cizili baglanti yazisi ve
    radyo dugmesi yok (secenekler yuvarlak hap dugmeler)."""
    from PySide6.QtWidgets import QRadioButton, QWidget
    from stil_yardimci import agac_renkleri
    s = _ortam(plan={(0, MAT): 60})
    p = _sayfa(s)
    dlg = D.SecenekDialog(p, "Bugünü iptal et", "x", [(x, x, True) for x in D.IPTAL_SEBEPLERI], zorunlu=True)
    try:
        for kok in (p, dlg):
            assert "#1090ff" not in agac_renkleri(kok)
            for w in [kok] + kok.findChildren(QWidget):
                assert "underline" not in w.styleSheet(), w
                assert not w.font().underline(), w
        assert dlg.findChildren(QRadioButton) == []
    finally:
        dlg.close()
        p.close()


def test_yeni_sayfa_varsayilan_ayarla_acilir():
    s = _ortam(plan=MOCKUP_PLAN)
    p = ProgramPage(s, program=s.prg, ayarlar=_Gecici())
    assert p.seg_seviye.secili() == "orta"
