"""takipkamera/kare_paylasim.py: alt surec -> uygulama kare aktarimi (gercek kamera gerekmez)."""
import struct

import numpy as np
import pytest

from takipkamera import kare_paylasim as kp


@pytest.fixture
def cift():
    okuyucu = kp.KareOkuyucu()
    yazici = kp.KareYazici(okuyucu.ad)
    yield okuyucu, yazici
    yazici.kapat()
    okuyucu.kapat()


def test_kare_aynen_ve_bir_kez_okunur(cift):
    okuyucu, yazici = cift
    assert okuyucu.yeni_kare() is None
    kare = np.random.randint(0, 256, (720, 1280, 3), dtype=np.uint8)
    yazici.yaz(kare)
    alinan = okuyucu.yeni_kare()
    assert alinan.shape == (720, 1280, 3) and np.array_equal(alinan, kare)
    assert okuyucu.yeni_kare() is None                 # ayni kare tekrar verilmez


def test_her_zaman_en_yeni_kare_verilir(cift):
    okuyucu, yazici = cift
    for deger in (10, 20, 30):
        yazici.yaz(np.full((480, 640, 3), deger, dtype=np.uint8))
    assert okuyucu.yeni_kare()[0, 0, 0] == 30


def test_yazilmakta_olan_yuva_okunmaz(cift):
    okuyucu, yazici = cift
    yazici.yaz(np.zeros((10, 10, 3), dtype=np.uint8))
    ofs = kp._yuva_ofs(yazici.seq)
    struct.pack_into("<Q", okuyucu.shm.buf, ofs, 0)     # yazan bu yuvaya yeniden basladi
    assert okuyucu.yeni_kare() is None


def test_durdur_bayragi_ve_durum(cift):
    okuyucu, yazici = cift
    assert not yazici.durdur_istendi() and okuyucu.durum() == kp.BASLIYOR
    yazici.durum_yaz(kp.CALISIYOR)
    okuyucu.durdur_iste()
    assert yazici.durdur_istendi() and okuyucu.durum() == kp.CALISIYOR


def test_buyuk_kare_ve_yanlis_bellek_reddedilir(cift):
    _, yazici = cift
    with pytest.raises(ValueError):
        yazici.yaz(np.zeros((kp.EN_FAZLA_Y + 1, 10, 3), dtype=np.uint8))
    from multiprocessing import shared_memory
    yabanci = shared_memory.SharedMemory(create=True, size=kp.TOPLAM)
    try:
        with pytest.raises(ValueError):
            kp.KareYazici(yabanci.name)
    finally:
        yabanci.close()
        yabanci.unlink()
