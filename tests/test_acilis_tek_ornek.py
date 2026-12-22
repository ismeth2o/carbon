"""app/main: tek ornek soketi yalniz bilinen istege yanit verir; acilis hatasi metni hataya gore yonlendirir."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtNetwork import QLocalSocket
from PySide6.QtWidgets import QApplication, QWidget

from app import main as M


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class _Pencere(QWidget):
    def __init__(self):
        super().__init__()
        self.gosterim = 0

    def pencereyi_goster(self):
        self.gosterim += 1


def _gonder(app, ad, veri):
    s = QLocalSocket()
    s.connectToServer(ad)
    bitis = time.monotonic() + 3
    while s.state() != QLocalSocket.ConnectedState and time.monotonic() < bitis:
        app.processEvents()
    for parca in veri:
        s.write(parca)
        s.flush()
        for _ in range(20):
            app.processEvents()
            time.sleep(0.005)
    for _ in range(40):
        app.processEvents()
        time.sleep(0.005)
    s.abort()


def test_yalniz_goster_istegi_pencereyi_one_getirir(app, tmp_path):
    p = _Pencere()
    ad = M.sunucu_adi(tmp_path / "t.db")
    assert ad.startswith("Carbon-")
    sunucu = M.goster_sunucusu(ad, p)
    try:
        _gonder(app, ad, [b"rastgele"])
        assert p.gosterim == 0
        _gonder(app, ad, [b"gos", b"ter"])          # parcali gelen bilinen istek
        assert p.gosterim == 1
    finally:
        sunucu.close()
        p.close()


@pytest.mark.parametrize("hata, beklenen", [
    (ModuleNotFoundError("No module named 'PySide6'"), "Kurulum satırını yeniden çalıştırmak"),
    (PermissionError("kilitli"), "yazılamadı"),
    (RuntimeError("x"), "yeniden başlatıp"),
])
def test_acilis_hatasi_metni_hataya_gore(hata, beklenen):
    metin = M.acilis_hatasi_metni(hata, "C:/x/carbon_hata.log")
    assert beklenen in metin and metin.endswith("C:/x/carbon_hata.log")
    assert "No module" not in metin and "kilitli" not in metin
