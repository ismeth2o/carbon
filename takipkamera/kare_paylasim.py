"""Kamera karelerini alt surecten (denetci.py) uygulamaya paylasilan bellekle aktarir.

Yalnizca standart kutuphane + numpy kullanir; Qt ve cv2'ye bagli degildir (iki taraf da ice aktarabilir).

Duzen (hepsi little-endian):
    baslik  : sihir u32 | surum u32 | durdur u32 | durum u32 | son_seq u64 | bos ...  (64 bayt)
    yuva 0/1: seq u64 | w u32 | h u32 | bos ... (32 bayt) + w*h*3 BGR piksel

Yazan (alt surec) kareyi sirayla iki yuvaya yazar: once yuva seq'ini 0 yapar (yaziliyor), pikselleri yazar,
sonra yuva seq'ini ve genel son_seq'i gunceller. Okuyan, yuva seq'ini kopyadan once ve sonra kontrol eder;
degistiyse (yazan o sirada yuvaya donduyse) kareyi atar, yirtik kare gostermez.
Uygulama paylasilan bellegi OLUSTURUR ve sahibidir; alt surec yalnizca baglanir.
"""
import struct
import uuid
from multiprocessing import shared_memory

import numpy as np

SIHIR = 0x4B415245          # "KARE"
SURUM = 1
EN_FAZLA_G = 1920
EN_FAZLA_Y = 1080
BASLIK = 64
YUVA_BASLIK = 32
YUVA_VERI = EN_FAZLA_G * EN_FAZLA_Y * 3
YUVA = YUVA_BASLIK + YUVA_VERI
TOPLAM = BASLIK + 2 * YUVA

# durum alanı (alt sürecin bildirdiği evre)
BASLIYOR, CALISIYOR, BITTI = 0, 1, 2

_DURDUR_OFS = 8
_DURUM_OFS = 12
_SON_SEQ_OFS = 16


def _yuva_ofs(seq):
    return BASLIK + (seq % 2) * YUVA


def yeni_ad():
    """Cakismayan, ASCII paylasim adi (Windows'ta isim nesnesi; dosya yolu degildir)."""
    return "derslik_kamera_" + uuid.uuid4().hex[:12]


class _Ortak:
    def __init__(self, shm):
        self.shm = shm

    @property
    def ad(self):
        return self.shm.name

    def _u32(self, ofs):
        return struct.unpack_from("<I", self.shm.buf, ofs)[0]

    def _u64(self, ofs):
        return struct.unpack_from("<Q", self.shm.buf, ofs)[0]

    def durdur_istendi(self):
        return self._u32(_DURDUR_OFS) == 1

    def durum(self):
        return self._u32(_DURUM_OFS)

    def kapat(self):
        try:
            self.shm.close()
        except Exception:
            pass


class KareOkuyucu(_Ortak):
    """Uygulama tarafi: paylasilan bellegi olusturur, en yeni kareyi kopyalayarak okur."""

    def __init__(self, ad=None):
        super().__init__(shared_memory.SharedMemory(name=ad or yeni_ad(), create=True, size=TOPLAM))
        self.shm.buf[:BASLIK] = bytes(BASLIK)
        struct.pack_into("<II", self.shm.buf, 0, SIHIR, SURUM)
        self.son_okunan = 0

    def durdur_iste(self):
        struct.pack_into("<I", self.shm.buf, _DURDUR_OFS, 1)

    def son_sira(self):
        """Yazilan son karenin sira numarasi (0: henuz kare yok). Kopyalamaz; goruntu bekcisi icin."""
        return self._u64(_SON_SEQ_OFS)

    def yeni_kare(self):
        """Yeni ve tutarli bir kare varsa (h, w, 3) uint8 BGR kopyasi, yoksa None."""
        seq = self._u64(_SON_SEQ_OFS)
        if seq == 0 or seq == self.son_okunan:
            return None
        ofs = _yuva_ofs(seq)
        yseq, w, h = struct.unpack_from("<QII", self.shm.buf, ofs)
        if yseq != seq or not (0 < w <= EN_FAZLA_G and 0 < h <= EN_FAZLA_Y):
            return None
        kare = np.frombuffer(self.shm.buf, dtype=np.uint8, count=w * h * 3,
                             offset=ofs + YUVA_BASLIK).reshape(h, w, 3).copy()
        if self._u64(ofs) != seq:        # kopya sirasinda yazan bu yuvaya dondu: yirtik olabilir, at
            return None
        self.son_okunan = seq
        return kare

    def kapat(self):
        super().kapat()
        try:
            self.shm.unlink()           # Windows'ta etkisiz (son tutamac kapaninca silinir), digerlerinde gerekli
        except Exception:
            pass


class KareYazici(_Ortak):
    """Alt surec tarafi: var olan paylasilan bellege baglanir ve kare yazar."""

    def __init__(self, ad):
        super().__init__(shared_memory.SharedMemory(name=ad, create=False))
        if self.shm.size < TOPLAM or self._u32(0) != SIHIR or self._u32(4) != SURUM:
            self.kapat()
            raise ValueError("paylasilan bellek duzeni uyusmuyor")
        self.seq = self._u64(_SON_SEQ_OFS)

    def durum_yaz(self, durum):
        struct.pack_into("<I", self.shm.buf, _DURUM_OFS, durum)

    def yaz(self, kare):
        """kare: (h, w, 3) uint8 BGR. En fazla 1920x1080; buyukse cagiran kucultmelidir."""
        h, w = kare.shape[:2]
        if w > EN_FAZLA_G or h > EN_FAZLA_Y or kare.ndim != 3 or kare.shape[2] != 3:
            raise ValueError(f"kare boyutu desteklenmiyor: {kare.shape}")
        seq = self.seq + 1
        ofs = _yuva_ofs(seq)
        struct.pack_into("<Q", self.shm.buf, ofs, 0)                    # yaziliyor
        hedef = np.frombuffer(self.shm.buf, dtype=np.uint8, count=w * h * 3, offset=ofs + YUVA_BASLIK)
        hedef[:] = np.ascontiguousarray(kare, dtype=np.uint8).reshape(-1)
        del hedef                                                         # kapatmadan once gorunum birakilmali
        struct.pack_into("<QII", self.shm.buf, ofs, seq, w, h)
        struct.pack_into("<Q", self.shm.buf, _SON_SEQ_OFS, seq)
        self.seq = seq
