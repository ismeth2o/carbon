"""Saldiri benzetiminin ortak parcalari (saldirilar'dan ayrildi): sonuc turleri, Sonuc kaydi ve esli telefon taklidi."""
import os
from dataclasses import dataclass, field

from eklentiler.telefon_esitleme import kimlik as km

ENGELLENDI, BASARILI, KISMEN, BILGI = "ENGELLENDI", "BASARILI", "KISMEN", "BILGI"


@dataclass
class Sonuc:
    alan: str
    ad: str
    sonuc: str
    ayrinti: str = ""
    veri: dict = field(default_factory=dict)


def _saglikli(o):
    """Esli telefonun gecerli istegi hala 200 mu (sunucu ayakta, kilitlenmedi)."""
    return o.muhurlu("GET", "/v2/durum")[0] == 200


def _sahte_eslestirme(o, kod_anahtar=None, zaman=None, nonce=None, govde=None):
    """Rastgele (yanlis) kodla imzali eslestirme istegi basliklari + govde."""
    ka = kod_anahtar or km.kod_anahtari(km.kod_uret())
    g = govde if govde is not None else b'{"surum":2}'
    z = str(int(o.saat() if zaman is None else zaman))
    n = nonce or os.urandom(16).hex()
    return {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: n,
            km.BASLIK_IMZA: km.eslestirme_imzasi(ka, km.istek_aad("POST", "/v2/eslestir", z, n), g)}, g
