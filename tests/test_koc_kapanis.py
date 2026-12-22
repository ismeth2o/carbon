"""Koç kapanisi arayuzu bekletmez: stdin'i okumayan alt surecte iptal hemen isler; iptali dinlemeyen is parcacigi
kapanista en cok KAPANIS_BEKLEME_MS beklenir, sonra sahipsiz birakilir (calisan QThread yok edilmez)."""
import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from eklentiler.koc import claude_istemci as ci


def test_stdin_okumayan_surec_iptali_geciktirmez(tmp_path):
    # Alt surec stdin'i hic okumaz; girdi boru tamponundan (64 KB) cok buyuk: eskiden Windows'ta yazma bloklanirdi.
    uyku = [sys.executable, "-c", "import time; time.sleep(30)"]
    iptal = threading.Event()
    threading.Timer(0.3, iptal.set).start()
    t0 = time.monotonic()
    with pytest.raises(ci.IptalHatasi):
        ci.varsayilan_calistirici(uyku, "x" * 4_000_000, tmp_path, os.environ.copy(), 30, iptal)
    assert time.monotonic() - t0 < 6


def test_buyuk_girdi_ve_cikti_eksiksiz(tmp_path):
    kod = "import sys; d = sys.stdin.read(); sys.stdout.write(str(len(d))); sys.stderr.write('e' * 200000)"
    rc, out, err = ci.varsayilan_calistirici([sys.executable, "-c", kod], "ğ" * 300_000, tmp_path,
                                             dict(os.environ, PYTHONUTF8="1"), 30)
    assert rc == 0 and out == "300000" and err == "e" * 200000


def test_zaman_asimi_stdin_okunmasa_da_isler(tmp_path):
    uyku = [sys.executable, "-c", "import time; time.sleep(30)"]
    t0 = time.monotonic()
    with pytest.raises(ci.ZamanAsimiHatasi):
        ci.varsayilan_calistirici(uyku, "x" * 4_000_000, tmp_path, os.environ.copy(), 0.5)
    assert time.monotonic() - t0 < 6


def test_sayfa_kapanisi_iptali_dinlemeyen_iste_donmaz(tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from eklentiler.koc import sayfa as sf
    app = QApplication.instance() or QApplication([])
    giris, birak = threading.Event(), threading.Event()

    class _Inatci:
        """iptal bayragina hic bakmayan istemci (en kotu durum)."""
        def __init__(self): self.claude_yolu = lambda: "/x/claude.exe"
        def __getattr__(self, ad): return lambda *a, **k: None
        def sor(self, istem, iptal=None, mesaj=None):
            giris.set()
            birak.wait(10)
            return ci.Yanit(durum="hata", hata_kodu=ci.IPTAL, hata_mesaji="iptal")

    p = sf.KocSayfasi.__new__(sf.KocSayfasi)
    from PySide6.QtWidgets import QWidget
    QWidget.__init__(p)
    p.bekleyenler, p._is = [], sf._Is(_Inatci(), "x", p)
    p._is.start()
    assert giris.wait(5)
    is_ = p._is
    t0 = time.monotonic()
    p.kapat()
    assert time.monotonic() - t0 < sf.KAPANIS_BEKLEME_MS / 1000 + 1.0       # eskiden 8 sn donardi
    assert is_.isRunning() and is_ in sf._SAHIPSIZ_ISLER and is_.parent() is None
    p.deleteLater()
    app.processEvents()                                                     # sayfa yikilir, is parcacigi yasar
    birak.set()
    son = time.monotonic() + 5
    while is_ in sf._SAHIPSIZ_ISLER and time.monotonic() < son:
        app.processEvents()
        time.sleep(0.02)
    assert is_ not in sf._SAHIPSIZ_ISLER                                   # bitince kendiliginden temizlendi
