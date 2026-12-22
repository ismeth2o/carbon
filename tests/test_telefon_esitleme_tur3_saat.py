"""Tur 3 esitleme incelemesi B3: telefon oturum zamanlari PC saatine cevrilmeden yaziliyordu (engel olaylari ve yerel
program gonderimi ceviriyordu). PC ayni anda calisan oturumla cakismayi kendi zaman cizelgesinde dustugu icin saati kayik
telefonun oturumu cift sayiliyordu. Artik PC, istegin DOGRULANMIS zaman damgasindan saat farkini (+-60 sn) hesaplar ve
/v2/oturumlar zamanlarini tek yerde (servis.oturum_kaydir) PC saatine kaydirir; 2 sn'ye kadarki fark duzeltilmez.
Ayni oturumun farkli farkla yeniden gonderimi "tekrar" kalkanina (+-DIS_TEKRAR_PAYI_SN) takilir."""
import json
from datetime import timedelta

import pytest

from araclar.saldiri.ortam import Ortam, dn
from core.durum_api import DIS_TEKRAR_PAYI_SN
from eklentiler.telefon_esitleme.servis import SAAT_DUZELTME_ESIGI_SN, TABLO, oturum_kaydir
from tests.test_telefon_esitleme_servis import _gun_toplami, _oturum, _pc_oturumu, _t, _u, ortam  # noqa: F401


def _gonder(s, oturumlar, fark):
    durum, cevap = s.servis.isle("POST", "/v2/oturumlar", json.dumps({"oturumlar": oturumlar}).encode(), fark)
    assert durum == 200
    return cevap


def test_oturum_kaydir_tum_zamanlari_kaydirir_bozugu_birakir():
    o = _oturum(_u(1), 3, _t(10), _t(10, 30), 600, [(_t(10), _t(10, 5)), (_t(10, 20), _t(10, 25))])
    k = oturum_kaydir(o, -45)
    s = timedelta(seconds=-45)
    assert k["basladi"] == (_t(10) + s).isoformat() and k["bitti"] == (_t(10, 30) + s).isoformat()
    assert k["araliklar"] == [[(_t(10) + s).isoformat(), (_t(10, 5) + s).isoformat()],
                              [(_t(10, 20) + s).isoformat(), (_t(10, 25) + s).isoformat()]]
    assert o["basladi"] == _t(10).isoformat()                              # asil degismez
    bozuk = {"uuid": _u(2), "basladi": "dun", "bitti": 5, "araliklar": [["x", None], 7]}
    assert oturum_kaydir(bozuk, 30) == {**bozuk}                           # cozulemeyen aynen (servis reddeder)


@pytest.mark.parametrize("fark", [45, -45])
def test_saati_kayik_telefonun_oturumu_pc_oturumuyla_cift_sayilmaz(ortam, fark):
    """PC'de 10:00-10:30 Kimya; telefonda gercekte 10:15-10:45 suren oturum, telefon saati PC'den fark sn kayik.
    Gercek cakisma 15 dk: toplam 30 + 15 dk olmali (eskiden kayik saatle 45 sn eksik/fazla dusuluyordu)."""
    s = ortam
    _pc_oturumu(s, s.kimya, [("basla", _t(10)), ("durdur", _t(10, 30))])
    s.clock.set_fake(_t(11))
    kay = timedelta(seconds=-fark)                                          # telefon saati = PC - fark
    o = _oturum(_u(1), s.kimya, _t(10, 15) + kay, _t(10, 45) + kay, 1800)
    c = _gonder(s, [o], fark)
    assert c["alinan"] == [_u(1)]
    assert _gun_toplami(s) == 1800 + 900
    son = s.db.conn.execute("SELECT MAX(ended_at) FROM work_sessions").fetchone()[0]
    assert son == _t(10, 45).isoformat()                                    # PC saatiyle yazildi


def test_esik_altindaki_fark_duzeltilmez(ortam):
    s = ortam
    s.clock.set_fake(_t(11))
    o = _oturum(_u(1), s.kimya, _t(10), _t(10, 30), 1800)
    _gonder(s, [o], SAAT_DUZELTME_ESIGI_SN)
    bas = s.db.conn.execute("SELECT started_at FROM work_sessions").fetchone()[0]
    assert bas == _t(10).isoformat()


def test_farkli_farkla_yeniden_gonderim_tekrar_sayilir(ortam):
    """uuid kaydi yazilamamis olsa bile (ikinci kalkan) ayni oturum +-1 sn oynayan duzeltmeyle cift yazilmaz."""
    s = ortam
    s.clock.set_fake(_t(11))
    o = _oturum(_u(1), s.kimya, _t(10), _t(10, 30), 1800)
    assert _gonder(s, [o], 30)["alinan"] == [_u(1)]
    for r in s.baglam.ek_satirlar(TABLO, None, 10):                         # uuid kaydi kayboldu
        s.baglam.ek_satir_sil(TABLO, {"uuid": r["uuid"]})
    c = _gonder(s, [o], 31)
    assert c["reddedilen"] == [{"uuid": _u(1), "neden": "tekrar"}] and _gun_toplami(s) == 1800


def test_tekrar_payi_disindaki_oturum_ayri_sayilir(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    a = _oturum(_u(1), s.kimya, _t(10), _t(10, 30), 1800)
    b = _oturum(_u(2), s.kimya, _t(10, 31), _t(11), 1740)
    c = _gonder(s, [a, b], 0)
    assert c["alinan"] == [_u(1), _u(2)]
    assert DIS_TEKRAR_PAYI_SN < 60


def test_gercek_sunucu_istek_zamanindan_farki_hesaplar():
    """Uctan uca: telefon saati PC'den 40 sn ileri; istek bu saatle muhurlenir, oturum telefon saatiyle yazilir. PC
    kaydi PC saatine cevrilmis olmali."""
    with Ortam() as o:
        o.eslestir()
        s = o.s
        bugun = s.clock.now().replace(microsecond=0)
        bas, bit = bugun - timedelta(hours=1), bugun - timedelta(minutes=30)
        ileri = timedelta(seconds=40)
        ot = {"uuid": _u(7), "ders_id": s.mat, "basladi": (bas + ileri).isoformat(), "bitti": (bit + ileri).isoformat(),
              "net_sn": 1800, "araliklar": [[(bas + ileri).isoformat(), (bit + ileri).isoformat()]]}
        durum, cevap, _ = o.muhurlu("POST", "/v2/oturumlar", {"oturumlar": [ot]}, zaman=o.saat() + 40)
        assert durum == 200 and cevap["alinan"] == [_u(7)]
        bas_db = s.db_.conn.execute("SELECT started_at FROM work_sessions WHERE course_id = ?", (s.mat,)).fetchone()[0]
        from datetime import datetime
        fark = (datetime.fromisoformat(bas_db) - bas).total_seconds()
        assert abs(fark) <= 1                                               # ESKIDEN 40
        assert dn.KESINLESME_SN                                             # (modul ice aktarimi kullanildi)
