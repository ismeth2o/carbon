"""Ortak test temizligi: her testten sonra acik widget'larin QTimer'larini durdur ve widget'lari
duzgun yik (Qt/shiboken yikim sirasi yuzunden kapanista rastgele 0xC0000409 cokmesini onler)."""
import gc
import os

import pytest

# Testler her zaman aydinlik (Kâğıt) temayla calisir: kullanicinin kayitli tema secimi (gorunum/tema) token
# degerlerini degistirmesin. ui.tokens ilk ice aktarilmadan once ayarlanmali (conftest test modullerinden once yuklenir).
os.environ["OPUS_TEMA"] = "acik"
# Takvim sayfasi (MainWindow kurulurken) not/gorev veritabanini proje kokundeki gercek calendar_data.db yerine
# gecici bir dosyada acar: testler kullanicinin takvim notlarina yazmaz.
if not os.environ.get("CARBON_TAKVIM_DB"):
    import tempfile
    os.environ["CARBON_TAKVIM_DB"] = os.path.join(tempfile.mkdtemp(prefix="carbon_takvim_test_"), "calendar_data.db")


@pytest.fixture(autouse=True)
def _modal_diyalog_kilidi_yok(monkeypatch):
    """Baslat/5 dk akisi testlerde modal pencere acip kilitlenmesin: niyet ve 5 dk diyaloglari hemen kapanir
    (sonuc None = Atla). Kendi sahte kancasini isteyen testler monkeypatch ile bunu ezer."""
    try:
        from ui.dialogs.niyet_dialog import NiyetDialog
        from ui.dialogs.bes_dk_sorusu import BesDkSorusu
        from ui.dialogs.oturum_sonu import OturumSonuDialog, YanlislikDialog
        from ui.dialogs.kapanis_dialog import KapanisDialog
    except Exception:
        yield
        return
    # Durdur'dan sonra oturum sonu (P5) ve 23:30 kapanis karti da hemen kapanir (sonuc None = Atla / Hayir)
    for sinif in (NiyetDialog, BesDkSorusu, OturumSonuDialog, YanlislikDialog, KapanisDialog):
        monkeypatch.setattr(sinif, "exec", lambda self: 0)
    yield


@pytest.fixture(autouse=True)
def _mesaj_kutusu_beklemez(monkeypatch):
    """Testte unutulmus bir QMessageBox.exec() offscreen'de sonsuza kadar bekler (tum kosu takilir). Yamalanmamis her
    mesaj kutusu hemen kapanir (Kabul) ve metni `pytest.acilan_mesajlar` listesine yazilir; testler isterse bakar.
    Kendi sahte exec'ini kuran testler bunu monkeypatch ile ezer."""
    try:
        from PySide6.QtWidgets import QMessageBox
    except Exception:
        yield
        return
    kayit = []

    def _hemen(self):
        kayit.append(self.text())
        return int(QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "exec", _hemen)

    # Statik kutular (ui.mesaj_kutusu bunlari kullanir) exec'i C++ tarafinda cagirir: ustteki yama onlara etki etmez.
    def _statik(donus):
        def _f(_parent, _baslik, metin, *a, **k):
            kayit.append(str(metin))
            return donus
        return staticmethod(_f)
    for ad in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, ad, _statik(QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", _statik(QMessageBox.No))     # unutulan soru onay sayilmaz
    pytest.acilan_mesajlar = kayit
    yield


@pytest.fixture(autouse=True)
def _qt_temizle():
    yield
    try:
        from PySide6.QtCore import QCoreApplication, QEvent, QTimer
        from PySide6.QtWidgets import QApplication
    except Exception:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in list(app.topLevelWidgets()):
        try:
            for t in w.findChildren(QTimer):
                t.stop()
            w.close()
            w.deleteLater()
        except RuntimeError:
            pass
    app.processEvents()
    # deleteLater yalniz DeferredDelete olaylari islenince gercekten siler; islenmezse her MainWindow ~940 widget
    # sizdirir ve apply_theme hepsini yeniden boyar (test suresi katlanir)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
