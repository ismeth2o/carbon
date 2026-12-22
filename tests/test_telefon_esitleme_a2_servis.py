"""Duzeltme asamasi 2 (esitleme): POST /v2/oturumlar oge basina hata yalitimi (bulgu 3) ve molanin her yolda
(yeni, daha once alinan, "tekrar") uuid basina BIR kez dusmesi (bulgu 4). Gercek ServiceContainer + DurumAPI + ek tablo
(test_telefon_esitleme_servis.py ortami)."""
import sqlite3

import pytest

from eklentiler.telefon_esitleme.servis import EN_FAZLA_EK_SATIR, IC_HATA, TABLO
from tests.test_telefon_esitleme_servis import (_gonder, _iso, _mola_hareketleri, _molali, _oturum, _t, _u,  # noqa: F401
                                                ortam)


def _patlat(s, hedef_uuidler, hata=sqlite3.OperationalError("database is locked")):
    """dis_oturum_ekle, verilen uuid'lerin basladi degerinde beklenmeyen hata firlatsin (digerleri gercek)."""
    gercek = s.api.dis_oturum_ekle
    patlayacak = set(hedef_uuidler)
    cagrilar = []

    def sahte(ders_id, basladi, *a, **k):
        cagrilar.append(basladi)
        if basladi in patlayacak:
            raise hata
        return gercek(ders_id, basladi, *a, **k)
    s.servis.api = type("A", (), {"__getattr__": lambda _s, ad: getattr(s.api, ad),
                                  "dis_oturum_ekle": staticmethod(sahte)})()
    return cagrilar


def _gun_toplami(s):
    return s.db.conn.execute("SELECT COALESCE(SUM(net_seconds), 0) FROM work_sessions").fetchone()[0]


def test_beklenmeyen_hata_yalniz_o_oturumu_gecici_reddeder_kalanlar_islenir(ortam):
    s = ortam
    s.clock.set_fake(_t(23))
    oturumlar = [_oturum(_u(i), s.kimya, _t(8 + 2 * i), _t(9 + 2 * i), 1800) for i in range(1, 6)]
    cagrilar = _patlat(s, {oturumlar[1]["basladi"]})
    c = _gonder(s, oturumlar)
    assert len(cagrilar) == 5                                                 # 3-5 de denendi (eskiden durulurdu)
    assert c["alinan"] == [_u(1), _u(3), _u(4), _u(5)]
    assert c["reddedilen"] == [{"uuid": _u(2), "neden": IC_HATA}]
    assert _gun_toplami(s) == 4 * 1800
    assert sorted(r["uuid"] for r in s.baglam.ek_satirlar(TABLO, None, 100)) == [_u(1), _u(3), _u(4), _u(5)]
    assert len(s.olaylar) == 4                                                # oturum_bitti yine yayinlandi
    # hata gecti: ayni parti yeniden gelince yalniz eksik olan yazilir (digerleri uuid ile atlanir)
    s.servis.api = s.api
    c = _gonder(s, oturumlar)
    assert c == {"alinan": [_u(i) for i in range(1, 6)], "reddedilen": []}
    assert _gun_toplami(s) == 5 * 1800


def test_gecmis_gun_borc_devri_hata_olsa_da_calisir(ortam, monkeypatch):
    s = ortam
    s.clock.set_fake(_t(12, gun=8))
    hesaplanan = []
    monkeypatch.setattr(type(s.api), "borc_yeniden_hesapla", lambda _self, gun: hesaplanan.append(gun), raising=False)
    dun = _oturum(_u(1), s.kimya, _t(10, gun=7), _t(11, gun=7), 1800)
    bozuk = _oturum(_u(2), s.kimya, _t(13, gun=7), _t(14, gun=7), 1800)
    _patlat(s, {bozuk["basladi"]}, hata=RuntimeError("yan etki"))
    c = _gonder(s, [dun, bozuk])
    assert c["alinan"] == [_u(1)] and c["reddedilen"] == [{"uuid": _u(2), "neden": IC_HATA}]
    assert hesaplanan == ["2026-12-07"]


def test_uuid_kaydi_yazilamasa_da_oturum_alinir_yeniden_gonderim_cift_yazmaz(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    gercek = s.servis._ek_ekle
    s.servis._ek_ekle = lambda *_a: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O"))
    o = _oturum(_u(1), s.kimya, _t(10), _t(11), 1800)
    assert _gonder(s, [o]) == {"alinan": [_u(1)], "reddedilen": []}
    s.servis._ek_ekle = gercek
    c = _gonder(s, [o])                                                       # uuid kaydi yok: "tekrar" kalkani
    assert c == {"alinan": [], "reddedilen": [{"uuid": _u(1), "neden": "tekrar"}]}
    assert _gun_toplami(s) == 1800


def test_mola_daha_once_alinan_oturumda_da_duser_bir_kez(ortam, monkeypatch):
    """Oturum + uuid yazildi, mola dusulmeden surec kesildi: yeniden gonderim (alinan yolu) molayi duser."""
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(8), _t(9), 60 * 60)])               # once mola kazanilir
    gercek = s.servis._mola_dus
    s.servis._mola_dus = lambda *_a: False                                    # "kesinti": mola hic dusmedi
    _gonder(s, [_molali(_u(2), s.kimya, 30 * 60)])
    assert _mola_hareketleri(s) == []
    s.servis._mola_dus = gercek
    c = _gonder(s, [_molali(_u(2), s.kimya, 30 * 60)])
    assert c == {"alinan": [_u(2)], "reddedilen": []}
    assert [r["amount_seconds"] for r in _mola_hareketleri(s)] == [-1800]
    _gonder(s, [_molali(_u(2), s.kimya, 30 * 60)])                             # ucuncu gonderim: ikinci kez dusmez
    assert len(_mola_hareketleri(s)) == 1


def test_mola_tekrar_nedeninde_de_duser(ortam):
    """Oturum yazildi, uuid kaydi da mola da yazilamadan kesildi: yeniden gonderim "tekrar" olur ve mola duser."""
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(8), _t(9), 60 * 60)])
    o = _molali(_u(2), s.kimya, 30 * 60)
    s.api.dis_oturum_ekle(o["ders_id"], o["basladi"], o["bitti"], o["net_sn"], o["araliklar"])
    c = _gonder(s, [o])
    assert c["reddedilen"] == [{"uuid": _u(2), "neden": "tekrar"}]
    assert [r["amount_seconds"] for r in _mola_hareketleri(s)] == [-1800]
    _gonder(s, [o])
    assert len(_mola_hareketleri(s)) == 1


def test_ic_hata_red_nedenleri_listesinde(ortam):
    from eklentiler.telefon_esitleme.servis import RED_NEDENLERI
    assert IC_HATA in RED_NEDENLERI


@pytest.mark.parametrize("hata", [KeyError("x"), TypeError("y"), sqlite3.IntegrityError("z")])
def test_her_tur_beklenmeyen_hata_yalitilir(ortam, hata):
    s = ortam
    s.clock.set_fake(_t(12))
    a = _oturum(_u(1), s.kimya, _t(8), _t(9), 1800)
    b = _oturum(_u(2), s.kimya, _t(10), _t(11), 1800)
    _patlat(s, {a["basladi"]}, hata=hata)
    c = _gonder(s, [a, b])
    assert c == {"alinan": [_u(2)], "reddedilen": [{"uuid": _u(1), "neden": IC_HATA}]}


# ---------------------------------------------------------------- bulgu 13: /v2/gecmis ek tabloyu her istekte okumaz
def _gecmis_t(s):
    import json as _j
    import zlib as _z
    durum, g = s.servis.isle("GET", "/v2/gecmis?adet=3", b"")
    assert durum == 200
    return {x["g"]: x["t"] for x in _j.loads(_z.decompress(g.govde_uret()))["gunler"] if x["t"]}


def test_gecmis_telefon_oturumlari_bir_kez_okunur_yeni_oturumla_guncellenir(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(8), _t(9), 1800)])
    okuma = []
    gercek = s.servis._ek_bul
    s.servis._ek_bul = lambda tablo, kosul, limit: (okuma.append((kosul, limit)), gercek(tablo, kosul, limit))[1]
    assert _gecmis_t(s) == {"2026-12-06": 1800}
    assert _gecmis_t(s) == {"2026-12-06": 1800}
    assert [k for k in okuma if k[0] is None] == [(None, EN_FAZLA_EK_SATIR)]          # yalniz ilk istekte
    _gonder(s, [_oturum(_u(2), s.kimya, _t(10), _t(11), 600)])               # yeni telefon oturumu bellege eklenir
    assert _gecmis_t(s) == {"2026-12-06": 2400}
    assert len([k for k in okuma if k[0] is None]) == 1                       # tum tablo yine bir kez okundu
