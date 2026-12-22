"""Guvenlik 8: seri (ardisik cekirdek gunu) 180 gunluk pencerede takiliyordu.

seri_ozeti yalniz son SERI_GERIYE_GUN (180) gune bakiyordu: 200 gunluk kesintisiz seri 180 (bugunle 181) gorunuyordu.
Artik seri pencerenin basina kadar kesintisiz uzaniyorsa pencere geriye genisletilir (ust sinir SERI_EN_FAZLA_GUN).
"""
import sqlite3
from datetime import date, timedelta

import pytest

import services.hedef_servisi as h

BUGUN = date(2026, 12, 16)


class _DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")


class _Ayar:
    def get(self, k, v=None):
        return {"hedef.mod": "plan", "general.day_start_hour": 4, "work.daily_goal_minutes": 240}.get(k, v)


def _servis(calisilan_gunler):
    gunler = {d.isoformat() for d in calisilan_gunler}
    return h.HedefServisi(_DB(), _Ayar(), bugun_fonksiyonu=lambda: BUGUN,
                          calisma_okuyucu=lambda iso: {1: 3600} if iso in gunler else {})


@pytest.mark.parametrize("uzunluk", [10, 179, 180, 181, 200, 400])
def test_uzun_seri_pencerede_takilmaz(uzunluk):
    s = _servis([BUGUN - timedelta(days=i) for i in range(1, uzunluk + 1)])
    assert s.seri(BUGUN) == uzunluk


def test_bugun_tuttuysa_bir_eklenir_ve_kesinti_sinirlar():
    gunler = [BUGUN - timedelta(days=i) for i in range(0, 250)]
    gunler = [g for g in gunler if g != BUGUN - timedelta(days=230) and g != BUGUN - timedelta(days=231)]  # iki bos gun
    s = _servis(gunler)
    assert s.seri(BUGUN) == 230                         # bugun + 229 gun; 230/231 kesti


def test_ust_sinir_asilmaz(monkeypatch):
    monkeypatch.setattr(h, "SERI_EN_FAZLA_GUN", 300)
    s = _servis([BUGUN - timedelta(days=i) for i in range(1, 500)])
    assert s.seri(BUGUN) == 300
