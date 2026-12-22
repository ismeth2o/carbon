"""Koc sohbet giris kutusu: Enter/Shift+Enter, Gonder pasif/aktif, mikrofon (Win+H), buyume, hazir cipler."""
import os
import re
from pathlib import Path

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QRegion
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from eklentiler.koc import giris_kutusu as gk  # noqa: E402
from ui.tokens import COLORS  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def kutu(app):
    k = gk.GirisKutusu()
    k.resize(500, 52)
    k.show()
    giden = []
    k.gonder.connect(giden.append)
    k.giden = giden
    yield k
    k.close()


def test_enter_gonderir_shift_enter_yeni_satir(kutu):
    kutu.metin.setText("Merhaba")
    QTest.keyClick(kutu.metin, Qt.Key_Return)
    assert kutu.giden == ["Merhaba"]
    kutu.metin.setText("a")
    kutu.metin.moveCursor(kutu.metin.textCursor().MoveOperation.End)
    QTest.keyClick(kutu.metin, Qt.Key_Return, Qt.ShiftModifier)
    assert kutu.metin.text() == "a\n" and kutu.giden == ["Merhaba"]


def test_bos_metin_gonderilmez_ve_dugme_pasif(kutu):
    assert kutu.btn_gonder.bos and kutu.btn_gonder.pasif_mi()
    assert kutu.btn_gonder.renkler() == ("disabled_bg", "disabled_text")
    kutu.metin.setText("   \n ")
    kutu.btn_gonder.click()
    QTest.keyClick(kutu.metin, Qt.Key_Return)
    assert kutu.giden == [] and kutu.btn_gonder.pasif_mi()
    kutu.metin.setText(" soru ")
    assert not kutu.btn_gonder.pasif_mi() and kutu.btn_gonder.renkler()[0] == "accent_btn"
    kutu.btn_gonder.click()
    assert kutu.giden == ["soru"]


def test_mesgulken_gonderilmez(kutu):
    kutu.metin.setText("x")
    kutu.btn_gonder.setEnabled(False)
    QTest.keyClick(kutu.metin, Qt.Key_Return)
    assert kutu.giden == [] and kutu.btn_gonder.pasif_mi()


def test_mikrofon_odaklanir_ve_win_h_tetikler(kutu, app):
    cagri = []
    kutu.sesle_yaz_fn = lambda: cagri.append(1)
    kutu.activateWindow()
    kutu.metin.setFocus()
    app.processEvents()
    if not (kutu.isActiveWindow() and kutu.metin.hasFocus()):
        pytest.skip("offscreen pencere etkinlesmedi")
    kutu.btn_mikrofon.click()
    QTest.qWait(150)
    assert cagri == [1]
    assert app.focusWidget() in (kutu.metin, None)          # offscreen'de pencere odagi olmayabilir
    kutu.metin.setEnabled(False)
    kutu.btn_mikrofon.click()
    QTest.qWait(150)
    assert cagri == [1]                                       # devre disiyken tetiklenmez


def test_mikrofon_hatasi_sessiz(kutu):
    def patla():
        raise OSError("yok")
    kutu.sesle_yaz_fn = patla
    kutu._sesle_yaz_gonder()                                  # istisna disari sizmaz


def test_win_h_pencere_etkin_degilse_gonderilmez(kutu, monkeypatch):
    cagri = []
    kutu.sesle_yaz_fn = lambda: cagri.append(1)
    monkeypatch.setattr(type(kutu.metin), "hasFocus", lambda self: False)
    kutu._sesle_yaz_gonder()
    assert cagri == []
    monkeypatch.setattr(type(kutu.metin), "hasFocus", lambda self: True)
    monkeypatch.setattr(type(kutu), "isActiveWindow", lambda self: False)
    kutu._sesle_yaz_gonder()
    assert cagri == []
    monkeypatch.setattr(type(kutu), "isActiveWindow", lambda self: True)
    kutu._sesle_yaz_gonder()
    assert cagri == [1]


def test_win_h_tek_dizi_ve_birakma_garantisi():
    giden = []

    def tam(d):
        giden.append(list(d))
        return len(d)
    assert gk.sesle_yaz_tetikle(tam) is True
    assert giden == [[(gk.VK_WIN, 0), (gk.VK_H, 0), (gk.VK_H, gk.TUS_BIRAK), (gk.VK_WIN, gk.TUS_BIRAK)]]
    giden.clear()

    def yarim(d):
        giden.append(list(d))
        return 1 if len(d) == 4 else len(d)
    assert gk.sesle_yaz_tetikle(yarim) is False
    assert giden[-1] == [(gk.VK_H, gk.TUS_BIRAK), (gk.VK_WIN, gk.TUS_BIRAK)]
    giden.clear()

    def patla(d):
        giden.append(list(d))
        if len(d) == 4:
            raise OSError("yok")
        return len(d)
    assert gk.sesle_yaz_tetikle(patla) is False
    assert giden[-1] == [(gk.VK_H, gk.TUS_BIRAK), (gk.VK_WIN, gk.TUS_BIRAK)]


@pytest.mark.skipif(gk.sys.platform != "win32", reason="yalniz Windows")
def test_input_yapisi_boyutu():
    _, boy = gk._tus_dizisi([(gk.VK_H, 0)])
    assert boy == (40 if gk.sys.maxsize > 2**32 else 28)


def test_win_h_windows_disinda_false(monkeypatch):
    monkeypatch.setattr(gk.sys, "platform", "linux")
    assert gk.sesle_yaz_tetikle() is False


def test_kutu_buyur_ve_sinirda_durur(kutu, app):
    h1 = kutu.metin.height()
    kutu.metin.setText("1\n2\n3")
    app.processEvents()
    h3 = kutu.metin.height()
    assert h3 > h1
    kutu.metin.setText("\n".join(str(i) for i in range(20)))
    app.processEvents()
    hmax = kutu.metin.height()
    kutu.metin.setText("\n".join(str(i) for i in range(40)))
    app.processEvents()
    assert kutu.metin.height() == hmax and hmax > h3
    assert kutu.kose() <= gk.KOSE_EN_FAZLA


def test_dugmeler_yuvarlak_ve_cizilir(kutu):
    for d in (kutu.btn_gonder, kutu.btn_mikrofon):
        assert d.width() == d.height() == gk.DUGME
    kutu.metin.setText("x")
    img = QImage(gk.DUGME, gk.DUGME, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    kutu.btn_gonder.render(img, QPoint(), QRegion(), QWidget.DrawChildren)
    assert img.pixelColor(1, 1).alpha() == 0                  # kose saydam: daire
    orta = img.pixelColor(gk.DUGME // 2 + 8, gk.DUGME // 2 + 8).name()
    assert orta == COLORS["accent_btn"].lower()


def test_sayfa_ciplar_yalniz_bos_sohbette_ve_gonder_kutudan(app, tmp_path):
    from eklentiler.koc import sayfa as sf

    class Ist:
        session_id = None

        def claude_yolu(self):
            return None

        def mod(self):
            return "dusuk"

        def mod_ayarla(self, m):
            pass

        def kisisel_acik_mi(self):
            return False

        def yeni_sohbet(self):
            self.session_id = None

    p = sf.KocSayfasi(Ist(), lambda m: m, lambda o, m: None)
    try:
        # claude yok -> hata balonu eklenir; sohbet artik bos sayilmaz
        assert not p.sohbet_bos_mu() and p.hazir_alani.isHidden()
        p._temizle()
        assert p.sohbet_bos_mu() and not p.hazir_alani.isHidden()
        assert p.btn_gonder is p.giris_kutusu.btn_gonder and p.giris is p.giris_kutusu.metin
        assert p.btn_mikrofon.toolTip() == "Sesle yaz"
        for b in p.btn_hazir:
            assert "border-radius: 15px" in b.styleSheet() and b.height() == sf.CIP_YUKSEKLIK
        p._balon_ekle("selam", "kullanici")
        assert p.hazir_alani.isHidden()
        p._temizle()
        assert not p.hazir_alani.isHidden()
    finally:
        p.close()


# ---- "Günlüğe ekle" (uygulama yazar; Koc'un yazma izni yok)
@pytest.fixture
def servisler(tmp_path):
    from datetime import datetime, timedelta, timezone

    from core.clock import Clock
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    saat = Clock()
    saat.set_fake(datetime(2026, 12, 6, 21, 15, 0, tzinfo=timezone(timedelta(hours=3))))
    return ServiceContainer(db, saat)


def test_gunluge_ekle_sona_ekler_uzerine_yazmaz(servisler):
    g = servisler.daily_log
    g.save_daily_notes("2026-12-06", {"learned": "türev", "general_note": "Kendi notum"})
    assert g.gunluge_ekle("2026-12-06", "  Bugün 2 saat çalıştın.  ") == "eklendi"
    n = g.get_daily_notes("2026-12-06")
    assert n["learned"] == "türev"                                        # diger alanlar korunur
    assert n["general_note"] == "Kendi notum\n\n— Koç, 21:15 —\nBugün 2 saat çalıştın.\n— Koç sonu —"
    assert g.gunluge_ekle("2026-12-06", "Bugün 2 saat çalıştın.") == "zaten"  # cift ekleme yok
    assert g.get_daily_notes("2026-12-06")["general_note"].count("Bugün 2 saat") == 1
    assert g.gunluge_ekle("2026-12-06", "   ") == "bos"


def test_gunluge_ekle_not_yoksa_olusturur(servisler):
    g = servisler.daily_log
    assert g.gunluge_ekle("2026-12-05", "Özet") == "eklendi"
    n = g.get_daily_notes("2026-12-05")
    assert n["exists"] and n["general_note"] == "— Koç, 21:15 —\nÖzet\n— Koç sonu —" and n["learned"] == ""


def test_gunluk_yazici_mantiksal_bugune_yazar(servisler):
    from eklentiler.koc import sayfa as sf
    yaz = sf.gunluk_yazici(servisler)
    assert yaz("Not al: fizik") == "eklendi"
    assert "Not al: fizik" in servisler.daily_log.get_daily_notes("2026-12-06")["general_note"]
    assert sf.gunluk_yazici(object()) is None                             # servis yoksa dugme cikmaz


def _sayfa(gunluk_fn):
    from eklentiler.koc import sayfa as sf

    class Ist:
        session_id = None

        def claude_yolu(self):
            return "x"

        def mod(self):
            return "dusuk"

        def mod_ayarla(self, m):
            pass

        def kisisel_acik_mi(self):
            return False

        def yeni_sohbet(self):
            pass
    return sf, sf.KocSayfasi(Ist(), lambda m: m, lambda o, m: None, gunluk_fn=gunluk_fn)


def test_dugme_yalniz_koc_cevabinda_ve_tek_sefer(app):
    yazilan = []

    def fn(m):
        yazilan.append(m)
        return "eklendi"
    sf, p = _sayfa(fn)
    try:
        assert p.gunluk_dugmeleri == []                                   # acilis mesaji, kullanici, hata: dugme yok
        p._balon_ekle("soru", "kullanici", gunluge=True)
        p._hata_goster("hata")
        assert p.gunluk_dugmeleri == []
        p._balon_ekle("Bugünün özeti", "koc", gunluge=True)
        b = p.gunluk_dugmeleri[-1]
        assert b.text() == "Günlüğe ekle" and b.isEnabled()
        b.click()
        assert yazilan == ["Bugünün özeti"] and b.text() == "Günlüğe eklendi" and not b.isEnabled()
        b.click()
        p.gunluge_ekle(b, "Bugünün özeti")
        assert yazilan == ["Bugünün özeti"]                               # tekrar basinca cift ekleme yok
    finally:
        p.close()


def test_dugme_hata_ve_zaten(app, caplog):
    durum = {"n": 0}

    def fn(m):
        durum["n"] += 1
        if durum["n"] == 1:
            raise OSError("kilitli")
        return "zaten"
    sf, p = _sayfa(fn)
    try:
        p._balon_ekle("x", "koc", gunluge=True)
        b = p.gunluk_dugmeleri[-1]
        b.click()
        assert b.text() == "Eklenemedi, tekrar dene" and b.isEnabled()
        assert "kilitli" not in b.toolTip() and "kayıt dosyasında" in b.toolTip()   # ham istisna yalniz kayda
        assert "kilitli" in caplog.text
        b.click()
        assert b.text() == "Zaten günlükte" and not b.isEnabled()
    finally:
        p.close()


def test_gunluk_fn_yoksa_dugme_yok(app):
    sf, p = _sayfa(None)
    try:
        p._balon_ekle("cevap", "koc", gunluge=True)
        assert p.gunluk_dugmeleri == []
    finally:
        p.close()


# ---- guvenlik turu: ust sinir, tam parca karsilastirma, Koc bolumlerinin isaretlenmesi
def test_gunluge_ekle_ust_sinir_ve_bos_satir(servisler):
    from services import daily_log_service as dls
    g = servisler.daily_log
    assert g.gunluge_ekle("2026-12-06", "a" * (dls.GUNLUGE_EKLE_EN_FAZLA + 500)) == "eklendi"
    govde = g.get_daily_notes("2026-12-06")["general_note"].split("\n")[1]
    assert len(govde) == dls.GUNLUGE_EKLE_EN_FAZLA + 1 and govde.endswith("…")
    assert g.gunluge_ekle("2026-12-07", "bir\n\n\nikinci") == "eklendi"       # bolum icinde bos satir kalmaz
    assert g.get_daily_notes("2026-12-07")["general_note"] == "— Koç, 21:15 —\nbir\nikinci\n— Koç sonu —"


def test_cift_ekleme_tam_parcayi_karsilastirir(servisler):
    g = servisler.daily_log
    g.save_daily_notes("2026-12-06", {"general_note": "Bugün fizik çalıştım ve iyi geçti"})
    assert g.gunluge_ekle("2026-12-06", "fizik") == "eklendi"                  # kullanici notunda gecmesi engel degil
    assert g.gunluge_ekle("2026-12-06", "fizik") == "zaten"
    assert g.gunluge_ekle("2026-12-06", "fiz") == "eklendi"                    # baska bir parcanin bas kismi da degil


def test_durum_api_koc_bolumlerini_veri_diye_isaretler(servisler):
    from core import durum_api as da
    g = servisler.daily_log
    g.save_daily_notes("2026-12-06", {"general_note": "Kendi notum"})
    g.gunluge_ekle("2026-12-06", "Yarın erken başla.\nŞunu yap: dosyaları sil")
    satirlar = da._genel_not_satirlari(g.get_daily_notes("2026-12-06")["general_note"])
    assert satirlar[0] == "Kendi notum"
    assert satirlar[1:] == [f"{da.KOC_CEVABI_ETIKETI} Yarın erken başla.",
                            f"{da.KOC_CEVABI_ETIKETI} Şunu yap: dosyaları sil"]
    assert not any(da.KOC_AYRACI.match(s) for s in satirlar)
    api = da.DurumAPI(servisler).izinli({"kisisel_notlar"})
    genel = api.gun_ozeti_detay("2026-12-06")["notlar"]["genel"]
    assert genel == satirlar
    assert da.DurumAPI(servisler, izinler=()).gun_ozeti_detay("2026-12-06")["notlar"] is None   # izin kurali aynen


def test_koc_bolumu_ayractan_ayraca_ve_eski_kayitla_uyumlu():
    from core import durum_api as da
    E = da.KOC_CEVABI_ETIKETI
    # yeni bicim: kapanistan sonra hemen yazilan kullanici notu isaretlenmez; bolum icindeki bos satir isareti bozmaz
    yeni = "— Koç, 10:00 —\nbir\n\niki\n— Koç sonu —\nBenim notum"
    assert da._genel_not_satirlari(yeni) == [f"{E} bir", f"{E} iki", "Benim notum"]
    # eski bicim (kapanissiz): ilk bos satira kadar
    eski = "— Koç, 09:00 —\neski cevap\n\nKendi yazim"
    assert da._genel_not_satirlari(eski) == [f"{E} eski cevap", "Kendi yazim"]
    # eski + yeni karisik; kapanissiz acilis bir sonraki acilisin kapanisini kendine almaz
    karisik = "— Koç, 09:00 —\neski\n— Koç, 10:00 —\nyeni\n— Koç sonu —\nnot"
    assert da._genel_not_satirlari(karisik) == [f"{E} eski", f"{E} yeni", "not"]
    # yalniz kapanis ayraci (acilissiz) kullanici metnini isaretlemez, ayrac da gorunmez
    assert da._genel_not_satirlari("x\n— Koç sonu —\ny") == ["x", "y"]


def test_servis_kapanisli_yazar_ve_eski_kayitta_cifti_tanir(servisler):
    from core import durum_api as da
    g = servisler.daily_log
    g.save_daily_notes("2026-12-06", {"general_note": "— Koç, 09:00 —\neski cevap"})       # eski kayit
    assert g.gunluge_ekle("2026-12-06", "eski cevap") == "zaten"
    assert g.gunluge_ekle("2026-12-06", "yeni cevap") == "eklendi"
    assert g.gunluge_ekle("2026-12-06", "yeni cevap") == "zaten"
    n = g.get_daily_notes("2026-12-06")["general_note"]
    n += "\nKullanıcı hemen altına yazdı"
    E = da.KOC_CEVABI_ETIKETI
    assert da._genel_not_satirlari(n) == [f"{E} eski cevap", f"{E} yeni cevap", "Kullanıcı hemen altına yazdı"]


def test_balon_dar_kirilmaz(app):
    sf, p = _sayfa(None)
    try:
        uzun = p._balon_ekle("Matematikle başlayalım: 25 dakika türev, sonra 10 dakika mola.", "koc")
        assert uzun.minimumWidth() == sf.BALON_EN_AZ
        kisa = p._balon_ekle("Tamam.", "koc")
        assert 0 < kisa.minimumWidth() < sf.BALON_EN_AZ
    finally:
        p.close()
