"""Kamera sayfasi (ui/pages/camera_page): gizliyken seyrek yoklama, durdurma beklemesi, baslatma hatasi, metinler.
Alt surec ve paylasilan bellek sahteleriyle; gercek kamera / opencv gerekmez."""
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from ui.pages import camera_page as cp


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class _Okuyucu:
    ad = "sahte"

    def __init__(self):
        self.kapandi = False
        self.durdur = 0

    def yeni_kare(self):
        return None

    def son_sira(self):
        return 0

    def durum(self):
        return 0

    def durdur_iste(self):
        self.durdur += 1

    def kapat(self):
        self.kapandi = True


class _Surec:
    def __init__(self, cikar=True):
        self.cikar = cikar
        self.olduruldu = False
        self.stdin = None
        self.returncode = None

    def poll(self):
        return 0 if (self.olduruldu or self.cikar) else None

    def kill(self):
        self.olduruldu = True

    def wait(self, *_):
        return 0


@pytest.fixture
def sayfa(app):
    p = cp.CameraPage(services=SimpleNamespace())
    yield p
    p._kare_zamanlayici.stop()
    p._durma_zamanlayici.stop()
    p._okuyucu = None
    p._surec = None
    p.close()


def test_gizliyken_yoklama_seyrek_gorunurken_akici(sayfa):
    sayfa._okuyucu, sayfa._surec = _Okuyucu(), _Surec(cikar=False)
    sayfa._kare_oku()                            # sayfa gosterilmedi
    assert sayfa._kare_zamanlayici.interval() == cp.GIZLI_KARE_ARALIGI_MS
    sayfa.show()
    assert sayfa._kare_zamanlayici.interval() == cp.KARE_ARALIGI_MS
    sayfa.hide()
    sayfa._kare_oku()
    assert sayfa._kare_zamanlayici.interval() == cp.GIZLI_KARE_ARALIGI_MS


def test_durdurulan_surec_suresinde_cikmazsa_oldurulur_ve_sayfa_kapali_duruma_doner(sayfa):
    okuyucu, surec = _Okuyucu(), _Surec(cikar=False)
    sayfa._okuyucu, sayfa._surec = okuyucu, surec
    sayfa._stop()
    assert okuyucu.durdur == 1 and sayfa._durduruluyor
    sayfa._durma_kontrol()                       # sure dolmadi: beklenir
    assert not surec.olduruldu and sayfa._durduruluyor
    sayfa._durma_son = 0.0                       # sure doldu
    sayfa._durma_kontrol()
    assert surec.olduruldu and not sayfa._durduruluyor and okuyucu.kapandi
    assert sayfa.status_badge.text() == "KAPALI" and sayfa.btn_start.isEnabled()
    assert not sayfa._durma_zamanlayici.isActive()


def test_baslatma_hatasi_sakin_metin_ayrinti_kayitta(sayfa, monkeypatch, caplog):
    def patla():
        raise OSError("paylasilan bellek acilamadi: errno 28")
    monkeypatch.setattr(cp, "_kare_paylasim", lambda: SimpleNamespace(KareOkuyucu=patla))
    with caplog.at_level("ERROR", logger="derstakip.ui.pages.camera_page"):
        sayfa._start()
    metin = sayfa.status_lbl.text()
    assert metin.startswith("Kamera başlatılamadı") and "errno" not in metin
    assert "errno 28" in caplog.text and sayfa.btn_start.isEnabled() and sayfa._surec is None


def test_kullanici_metinleri_turkce_karakterli_ve_olu_kod_yok(sayfa):
    assert "kapalı" in cp.KAPALI_METNI and "Başlatmak için" in cp.KAPALI_METNI
    assert sayfa.status_lbl.text() == "Hazır. Kayıt yapılmaz."
    assert sayfa.chk_body.text() == "Vücut" and "Başlat" in sayfa.btn_start.text()
    assert not hasattr(sayfa, "auto_start")
