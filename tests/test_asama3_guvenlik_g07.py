"""Asama 3 guvenlik taramasi G07: PC telefon esitleme uclari (POST /v2/durtuler, /v2/takvim-engel/acil).

Qt'siz. Gercek EsitlemeServisi.isle yonlendirmesi + sahte ayar sozlugu; gercek ayarlara dokunulmaz."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from eklentiler.telefon_esitleme.servis import DURTU_YOLU, EsitlemeServisi
from services import durtu_ayna_servisi as da

TZ = timezone(timedelta(hours=3))
GERCEK = datetime(2026, 12, 12, 20, tzinfo=TZ).timestamp()
BUGUN = date(2026, 12, 12)


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class IleriDuvar:
    """Duvar saati 400 gun ileri alinmis, monotonik tahmin gercek (ILERI_KABUL_SN dolmadan)."""

    def oku(self):
        return gs.Okuma(GERCEK + 400 * 86400, GERCEK)


def _gun(d, n=1):
    return {"tarih": d.isoformat(), "saatler": [n] + [0] * 23, "derse_donen": 0}


def _servis(ayar, iki_saat):
    ayna = da.DurtuAynaServisi.eklentiden(ayar, iki_saat=iki_saat)
    return EsitlemeServisi(api=None, engel_f=None, ek_ekle=None, ek_bul=None, durtu_ayna=ayna), ayna


def _gonder(es, nesne):
    return es.isle("POST", DURTU_YOLU, json.dumps(nesne).encode("utf-8"))


def test_ileri_saatte_gelen_gelecek_gunler_ayna_saat_duzelince_gercek_veriyi_silmez():
    """Saat ileri alinmisken kabul edilen gelecek tarihli gunler, saat duzelince ilk eşitlemede atilir; gercek son
    7 gun EN_FAZLA_KAYIT kirpmasina kurban gitmez (eskiden ayna aylarca 0 gosterirdi)."""
    ayar = Ayar()
    es, _ = _servis(ayar, IleriDuvar())
    bas = date(2027, 6, 1)
    for k in range(5):                                   # 40 gelecek gun: depo sinirini doldurur
        assert _gonder(es, {"gunler": [_gun(bas + timedelta(days=8 * k + i), 99) for i in range(8)]})[0] == 200
    es2, ayna = _servis(ayar, gs.TekSaat(lambda: GERCEK))
    assert _gonder(es2, {"gunler": [_gun(BUGUN - timedelta(days=i), 3) for i in range(7)]})[0] == 200
    o = ayna.ozet()
    assert o["toplam"] == 21 and o["son_esitleme"] == BUGUN.isoformat()
    assert all(t <= BUGUN.isoformat() for t in ayar[da.AYAR]["gunler"])


@pytest.mark.parametrize("ham", [
    b"[" * 32768 + b"]" * 32768,
    b'{"a":' * 6000 + b"1" + b"}" * 6000,
    b'{"gunler":[' + b",".join([b"{}"] * 20000) + b"]}",
    b'{"gunler":[{"tarih":"2026-12-12","saatler":[' + b"9" * 5000 + b'],"derse_donen":0}]}',
    b'{"gunler":[{"tarih":"2026-12-12","saatler":[NaN' + b",0" * 23 + b'],"derse_donen":0}]}',
    b'{"gunler":[{"tarih":"2026-12-12","saatler":[true' + b",0" * 23 + b'],"derse_donen":0}]}',
    b'{"gunler":[{"tarih":"2026-12-12","saatler":[1.0' + b",0" * 23 + b'],"derse_donen":0}]}',
    '{"gunler":[{"tarih":"２０２６-12-12","saatler":[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0],'
    '"derse_donen":0}]}'.encode("utf-8"),
])
def test_bomba_ve_tur_karisikligi_400_hicbir_sey_yazilmaz(ham):
    ayar = Ayar()
    es, _ = _servis(ayar, gs.TekSaat(lambda: GERCEK))
    assert es.isle("POST", DURTU_YOLU, ham) == (400, {"hata": "gecersiz"})
    assert da.AYAR not in ayar
