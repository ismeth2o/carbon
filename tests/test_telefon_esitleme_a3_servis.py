"""2. tur esitleme incelemesi B9: ek tablolar sinirsiz buyumez, toplu okuma istek yolunun (5 sn'lik ana is parcacigi
koprusu) disinda yapilir. Gercek ServiceContainer + DurumAPI + ek tablo (test_telefon_esitleme_servis.py ortami)."""
import json

from araclar.saldiri.ortam import Ortam
from eklentiler.telefon_esitleme import engel_olaylari as eo
from eklentiler.telefon_esitleme.engel_olaylari import SEMA as ENGEL_SEMA
from eklentiler.telefon_esitleme.servis import EN_FAZLA_EK_SATIR
from tests.test_telefon_esitleme_servis import _gonder, _oturum, _t, _u, ortam  # noqa: F401


def _olaylar(bas, adet):
    return [{"kimlik": f"00000000-0000-4000-8000-{i:012d}", "tur": "vpn_kesildi",
             "an": "2026-12-06T08:30:00+03:00", "neden": None} for i in range(bas, bas + adet)]


def _kimlikler(s):
    return sorted(r[0] for r in s.db.conn.execute(f"SELECT kimlik FROM {eo.TABLO}"))


def test_engel_olayi_tablosu_en_yeni_saklanan_kadar_kalir(ortam, monkeypatch):  # noqa: F811
    s = ortam
    s.baglam.ek_sema_kaydet(ENGEL_SEMA)
    s.servis._ek_sil = s.baglam.ek_satir_sil
    monkeypatch.setattr(eo, "SAKLANAN", 5)
    monkeypatch.setattr(eo, "BUDAMA_PARTISI", 3)
    for bas in (1, 4, 7):                                    # 3'er olay, her alimdan sonra budanir
        assert s.servis.isle("POST", eo.YOL, json.dumps({"olaylar": _olaylar(bas, 3)}).encode())[0] == 200
    assert _kimlikler(s) == [o["kimlik"] for o in _olaylar(5, 5)]
    # saklanan son olayin tekrari yine "alinmis" sayilir (yeniden yazilmaz)
    d, c = s.servis.isle("POST", eo.YOL, json.dumps({"olaylar": _olaylar(9, 1)}).encode())
    assert (d, c["alinan"]) == (200, [_olaylar(9, 1)[0]["kimlik"]]) and len(_kimlikler(s)) == 5


def test_silme_verilmezse_budama_dokunmaz(ortam):  # noqa: F811
    s = ortam
    s.baglam.ek_sema_kaydet(ENGEL_SEMA)
    assert s.servis.isle("POST", eo.YOL, json.dumps({"olaylar": _olaylar(1, 3)}).encode())[0] == 200
    assert eo.budama(s.servis) == 0 and len(_kimlikler(s)) == 3


def test_sunucu_acilirken_isitilir_gecmis_istegi_tabloyu_okumaz():
    with Ortam() as o:
        o.eslestir()
        okuma = []
        gercek = o.s.servis._ek_bul
        o.s.servis._ek_bul = lambda tablo, kosul, limit: (okuma.append((tablo, kosul, limit)),
                                                          gercek(tablo, kosul, limit))[1]
        o.s.servis._tel_oturumlari = None                    # yeni acilis gibi
        o.d.durdur()
        assert o.d.baslat()                                  # sunucu acilisi: toplu okuma burada
        assert (o.s.servis._ek_bul is not gercek) and ("ek_telefon_esitleme_oturum", None, EN_FAZLA_EK_SATIR) in okuma
        okuma.clear()
        durum, _n, _ = o.muhurlu("GET", "/v2/gecmis?adet=3")
        assert durum == 200
        assert not [k for k in okuma if k[1] is None]        # istek tablonun tamamini okumadi
