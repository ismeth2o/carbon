"""Asama 3 fikir 4 (B1, haftalik ayna PC tarafi): POST /v2/durtuler dogrulamasi (gercek EsitlemeServisi.isle
yonlendirmesiyle), ustune yazma, budama, ozet ve telefondaki DurtuAyna.cumle ile metin esitligi. Qt'siz; kart testi
PySide6 yoksa atlanir. Gercek derslik.db'ye ve uygulama ayarlarina dokunulmaz (sahte ayar sozlugu)."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from eklentiler.telefon_esitleme.servis import DURTU_YOLU, EsitlemeServisi
from services import durtu_ayna_servisi as da

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 12)                     # Cumartesi


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class Saat:
    def __init__(self, dt):
        self.t = dt.timestamp()

    def __call__(self):
        return self.t


def _saat(gun=BUGUN, hh=20):
    return Saat(datetime(gun.year, gun.month, gun.day, hh, 0, tzinfo=TZ))


def _servis(ayar=None, saat=None):
    ayar = Ayar() if ayar is None else ayar
    ayna = da.DurtuAynaServisi.eklentiden(ayar, iki_saat=gs.TekSaat(saat or _saat()))
    es = EsitlemeServisi(api=None, engel_f=None, ek_ekle=None, ek_bul=None, durtu_ayna=ayna)
    return es, ayna, ayar


def _gun(t, saatler=None, donen=0):
    return {"tarih": t if isinstance(t, str) else t.isoformat(), "saatler": saatler or [0] * 24, "derse_donen": donen}


def _gonder(es, nesne, metot="POST", yol=DURTU_YOLU):
    govde = nesne if isinstance(nesne, bytes) else json.dumps(nesne).encode("utf-8")
    return es.isle(metot, yol, govde)


def _saatli(**k):
    s = [0] * 24
    for h, n in k.items():
        s[int(h[1:])] = n
    return s


# ---------------------------------------------------------------- dogrulama (gercek yonlendirme yolu)
def test_gecerli_govde_kaydedilir():
    es, ayna, ayar = _servis()
    gunler = [_gun(BUGUN - timedelta(days=i), _saatli(h22=2, h9=1), 1) for i in range(7)]
    assert _gonder(es, {"gunler": gunler}) == (200, {"tamam": True, "gun": 7})
    kayit = ayar[da.AYAR]                      # sahte ayar: eklenti ad alani oneki yok
    assert len(kayit["gunler"]) == 7 and kayit["son"] == BUGUN.isoformat()
    assert ayna.veri_var()


def test_bos_liste_kabul_ve_veri_var():
    es, ayna, _ = _servis()
    assert _gonder(es, {"gunler": []}) == (200, {"tamam": True, "gun": 0})
    assert ayna.veri_var()


GECERSIZLER = [
    [],                                                          # nesne degil
    "x",
    {"gunler": [], "fazla": 1},                                  # yalniz gunler
    {},
    {"gunler": {}},
    {"gunler": [_gun(BUGUN - timedelta(days=i)) for i in range(9)]},          # 8'den fazla
    {"gunler": [_gun(BUGUN, None) | {"ek": 1}]},                 # gunde fazla anahtar
    {"gunler": [{"tarih": BUGUN.isoformat(), "saatler": [0] * 24}]},         # eksik anahtar
    {"gunler": [_gun((BUGUN + timedelta(days=1)))]},             # gelecek
    {"gunler": [_gun(BUGUN - timedelta(days=8))]},               # 8 gunluk pencerenin disi
    {"gunler": [_gun("2026-13-01")]},                            # gecersiz tarih
    {"gunler": [_gun("2026-12-1")]},
    {"gunler": [_gun("12.12.2026")]},
    {"gunler": [_gun(" 2026-12-12")]},
    {"gunler": [{"tarih": 20261212, "saatler": [0] * 24, "derse_donen": 0}]},
    {"gunler": [_gun(BUGUN, [0] * 23)]},                         # 23 saat
    {"gunler": [_gun(BUGUN, [0] * 25)]},
    {"gunler": [_gun(BUGUN, [True] + [0] * 23)]},                # bool
    {"gunler": [_gun(BUGUN, [1.0] + [0] * 23)]},                 # ondalik
    {"gunler": [_gun(BUGUN, ["1"] + [0] * 23)]},
    {"gunler": [_gun(BUGUN, [-1] + [0] * 23)]},
    {"gunler": [_gun(BUGUN, [501] + [0] * 23)]},
    {"gunler": [_gun(BUGUN, [None] + [0] * 23)]},
    {"gunler": [_gun(BUGUN, _saatli(h1=2), 3)]},                 # derse_donen > toplam
    {"gunler": [_gun(BUGUN, _saatli(h1=2), -1)]},
    {"gunler": [_gun(BUGUN, _saatli(h1=2), True)]},
    {"gunler": [_gun(BUGUN, _saatli(h1=2), 1.0)]},
    {"gunler": [_gun(BUGUN), _gun(BUGUN)]},                      # ayni tarih iki kez
    {"gunler": [_gun(BUGUN), "x"]},
]


@pytest.mark.parametrize("nesne", GECERSIZLER)
def test_gecersiz_govde_400_ve_hic_yazilmaz(nesne):
    es, ayna, ayar = _servis()
    assert _gonder(es, nesne) == (400, {"hata": "gecersiz"})
    assert ayar == {} and not ayna.veri_var()


@pytest.mark.parametrize("ham", [b"", b"{", b"\xff\xfe", b'{"gunler": [], "gunler": []}', b"[" * 5000 + b"]" * 5000,
                                 b'{"gunler": [{"tarih": "2026-12-12", "saatler": [NaN' + b',0' * 23 +
                                 b'], "derse_donen": 0}]}',
                                 b'{"gunler": [{"tarih": "2026-12-12", "saatler": [' + b"9" * 5000 + b',0' * 23 +
                                 b'], "derse_donen": 0}]}'])
def test_bozuk_ham_govde_400(ham):
    es, _, ayar = _servis()
    assert _gonder(es, ham) == (400, {"hata": "gecersiz"})
    assert ayar == {}


def test_bir_gun_bozuksa_hicbiri_yazilmaz():
    es, _, ayar = _servis()
    assert _gonder(es, {"gunler": [_gun(BUGUN, _saatli(h3=1)), _gun(BUGUN - timedelta(days=1), [600] + [0] * 23)]})[0] \
        == 400
    assert ayar == {}


def test_sinirlar_kabul():
    es, _, _ = _servis()
    tam = [500] * 24
    gunler = [_gun(BUGUN - timedelta(days=i), tam, 500 * 24) for i in range(8)]   # 8 gun, en eski bugun-7
    assert _gonder(es, {"gunler": gunler}) == (200, {"tamam": True, "gun": 8})


def test_metot_sorgu_ve_eski_pc():
    es, _, _ = _servis()
    assert es.isle("GET", DURTU_YOLU, b"") == (405, {"hata": "metot"})
    assert _gonder(es, {"gunler": []}, yol=DURTU_YOLU + "?x=1") == (400, {"hata": "gecersiz"})
    eski = EsitlemeServisi(api=None, engel_f=None, ek_ekle=None, ek_bul=None)      # durtu_ayna yok: eski PC gibi
    assert _gonder(eski, {"gunler": []}) == (404, {"hata": "bulunamadi"})


def test_iki_saat_gelecek_ve_gecmis_sinirlari():
    """Duvar saati geri alinmis (tahmin ileride): ust sinir gec saatin gunu, alt sinir erken saatin gunu - 7."""
    class Iki:
        def oku(self):
            return gs.Okuma(datetime(2026, 12, 10, 12, tzinfo=TZ).timestamp(),
                            datetime(2026, 12, 12, 12, tzinfo=TZ).timestamp())
    ayna = da.DurtuAynaServisi(Ayar(), iki_saat=Iki())
    assert ayna.kabul_araligi() == (date(2026, 12, 3), date(2026, 12, 12))
    assert ayna.al(json.dumps({"gunler": [_gun(date(2026, 12, 13))]}).encode())[0] == 400


def test_gun_donumu_yerel_saat_dilimiyle():
    """PC bugunu +03:00'a gore: 23:30 UTC = ertesi gun 02:30 yerel."""
    saat = Saat(datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc))
    es, _, _ = _servis(saat=saat)
    assert _gonder(es, {"gunler": [_gun(date(2026, 12, 12))]})[0] == 200


# ---------------------------------------------------------------- depo
def test_ayni_tarih_ustune_yazilir():
    es, ayna, _ = _servis()
    _gonder(es, {"gunler": [_gun(BUGUN, _saatli(h22=5), 2), _gun(BUGUN - timedelta(days=1), _saatli(h8=1))]})
    _gonder(es, {"gunler": [_gun(BUGUN, _saatli(h21=1), 0)]})
    o = ayna.ozet(BUGUN)
    assert o["matris"][6] == _saatli(h21=1) and o["matris"][5] == _saatli(h8=1)
    assert o["toplam"] == 2 and o["derse_donen"] == 0


def test_eski_gunler_budanir():
    ayar = Ayar()
    es1, _, _ = _servis(ayar, saat=_saat(date(2026, 11, 1)))
    _gonder(es1, {"gunler": [_gun(date(2026, 11, 1), _saatli(h1=1)), _gun(date(2026, 10, 30), _saatli(h1=1))]})
    es2, ayna, _ = _servis(ayar, saat=_saat(BUGUN))
    _gonder(es2, {"gunler": [_gun(BUGUN, _saatli(h1=1))]})
    kayit = ayar[da.AYAR]
    sinir = (BUGUN - timedelta(days=da.GUN_SAKLA)).isoformat()
    assert all(t >= sinir for t in kayit["gunler"])
    assert "2026-10-30" not in kayit["gunler"] and "2026-11-01" not in kayit["gunler"]
    assert BUGUN.isoformat() in kayit["gunler"]


def test_bozuk_depo_okunurken_yutulur():
    ayar = Ayar({da.TAM_AYAR: {"gunler": {"2026-12-12": {"s": [1] * 23, "d": 0}, "x": 5,
                                          "2026-12-11": {"s": [2] + [0] * 23, "d": 99}}, "son": 7}})
    ayna = da.DurtuAynaServisi(ayar, iki_saat=gs.TekSaat(_saat()))
    o = ayna.ozet(BUGUN)
    assert not o["veri_var"]                   # son bozuk: telefon gondermemis say
    assert o["matris"][6] == [0] * 24 and o["matris"][5][0] == 2 and o["derse_donen"] == 0
    assert da.DurtuAynaServisi(Ayar({da.TAM_AYAR: "bozuk"}), iki_saat=gs.TekSaat(_saat())).ozet()["toplam"] == 0


def test_eklenti_ve_genel_ayar_ayni_anahtar():
    """Eklenti kendi ad alanina yazar (eklenti.telefon_esitleme.durtu_ayna); Haftam genel ayardan ayni degeri okur."""
    from core import eklenti_yukleyici as ey
    genel = Ayar()
    eklenti_ayari = ey.EklentiAyarlari(genel, "telefon_esitleme")
    yazan = da.DurtuAynaServisi.eklentiden(eklenti_ayari, iki_saat=gs.TekSaat(_saat()))
    assert yazan.al(json.dumps({"gunler": [_gun(BUGUN, _saatli(h22=3), 1)]}).encode())[0] == 200
    okuyan = da.DurtuAynaServisi(genel, iki_saat=gs.TekSaat(_saat()))
    o = okuyan.ozet(BUGUN)
    assert o["veri_var"] and o["toplam"] == 3 and da.TAM_AYAR in genel


# ---------------------------------------------------------------- ozet ve cumle
def test_ozet_matris_toplam_engelde_en_zor():
    es, ayna, _ = _servis()
    _gonder(es, {"gunler": [_gun(BUGUN, _saatli(h22=3, h9=1), 1), _gun(BUGUN - timedelta(days=2), _saatli(h22=2, h7=3), 2),
                            _gun(BUGUN - timedelta(days=6), _saatli(h7=2))]})
    o = ayna.ozet(BUGUN)
    assert o["tarihler"][0] == (BUGUN - timedelta(days=6)).isoformat() and o["tarihler"][-1] == BUGUN.isoformat()
    assert o["gun_adlari"] == ["Paz", "Pzt", "Sal", "Çar", "Per", "Cum", "Cmt"]
    assert len(o["matris"]) == 7 and all(len(r) == 24 for r in o["matris"])
    assert o["toplam"] == 11 and o["derse_donen"] == 3 and o["engelde"] == 8
    assert o["en_zor_saat"] == 7                # 7: 5, 22: 5 -> esitlikte erken saat
    assert o["en_cok"] == 3
    assert o["cumle"] == "Son 7 günde 11 dürtü. 8 tanesi engelde kaldı, 3 tanesi derse döndü. En zor saat: 07–08."
    assert o["son_esitleme"] == BUGUN.isoformat()


def test_ozet_yalniz_son_7_gun():
    es, ayna, _ = _servis()
    _gonder(es, {"gunler": [_gun(BUGUN - timedelta(days=7), _saatli(h1=4))]})   # 8. gun: kabul ama aynada yok
    o = ayna.ozet(BUGUN)
    assert o["toplam"] == 0 and o["veri_var"] and o["cumle"] == "Son 7 günde yakalanan dürtü yok."


def test_cumle_telefonla_birebir():
    """telefon DurtuAyna.cumle: toplam 0 -> sabit cumle; zor saat 23 -> '23–00'; en dash U+2013."""
    assert da.cumle(0, 0, 0, None) == "Son 7 günde yakalanan dürtü yok."
    assert da.cumle(14, 9, 5, 22) == ("Son 7 günde 14 dürtü. 9 tanesi engelde kaldı, 5 tanesi derse döndü. "
                                      "En zor saat: 22–23.")
    assert da.cumle(1, 1, 0, 23).endswith("En zor saat: 23–00.")
    assert da.cumle(2, 2, 0, 0).endswith("En zor saat: 00–01.")
    assert da.cumle(3, 3, 0, None) == "Son 7 günde 3 dürtü. 3 tanesi engelde kaldı, 0 tanesi derse döndü."


def test_en_zor_saat_ve_seviye():
    assert da.en_zor_saat([[0] * 24] * 7) is None
    m = [[0] * 24 for _ in range(7)]
    m[0][23], m[3][5] = 4, 4
    assert da.en_zor_saat(m) == 5
    assert da.seviye(0, 10) == 0 and da.seviye(1, 100) == 1 and da.seviye(100, 100) == 4 and da.seviye(5, 0) == 0
    assert da.seviye(51, 100) == 3


def test_ipucu_ve_rampa():
    assert da.hucre_ipucu("Sal", 22, 3) == "Sal 22:00–23:00 · 3 dürtü"
    assert da.hucre_ipucu("Paz", 23, 0) == "Paz 23:00–00:00 · 0 dürtü"
    r = da.rampa("#000000", "#ffffff")
    assert r[0] == "#000000" and r[-1] == "#ffffff" and len(r) == 5 and r[2] == "#808080"


def test_ozet_veri_yokken():
    ayna = da.DurtuAynaServisi(Ayar(), iki_saat=gs.TekSaat(_saat()))
    o = ayna.ozet()
    assert not o["veri_var"] and o["toplam"] == 0 and o["son_esitleme"] is None and len(o["matris"]) == 7


# ---------------------------------------------------------------- Qt karti (PySide6 yoksa atlanir)
def test_kart_bos_ve_dolu():
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from core.gevsetme_gunlugu import ACIL, GevsetmeGunlugu
    from ui.pages.haftalik_ayna import HaftalikAynaKarti
    app = QApplication.instance() or QApplication([])           # noqa: F841
    ayar = Ayar()
    saat = gs.TekSaat(_saat())
    ayna = da.DurtuAynaServisi(ayar, iki_saat=saat)
    gev = GevsetmeGunlugu(ayar, saat=_saat())
    k = HaftalikAynaKarti(servis=ayna, gevsetme=gev)
    assert k.lbl_cumle.text() == da.BOS_METIN and k.serit.isHidden() and k.lbl_gevsetme.isHidden()
    ayna.al(json.dumps({"gunler": [_gun(BUGUN, _saatli(h22=3), 1)]}).encode())
    gev.ekle(ACIL, "telefon")
    k.yenile()
    assert k.lbl_cumle.text().startswith("Son 7 günde 3 dürtü.")
    assert not k.serit.isHidden() and k.lbl_gevsetme.text().startswith("Gevşetmeler:")
    assert k.lbl_eski.isHidden()                                # bugun esitlendi: eskime notu yok
    assert k.serit.ipucu(6, 22) == "Cmt 22:00–23:00 · 3 dürtü"
    k.resize(600, 200)
    k.serit.resize(500, k.serit.height())
    assert k.serit.hucre(1, 1) is None
    k.serit.grab()                                              # paintEvent hata vermemeli


# ---------------------------------------------------------------- uctan uca: gercek HTTP sunucusu + muhur (Qt'siz)
def test_http_uzerinden_muhurlu_istek():
    """127.0.0.1'de gercek EsitlemeSunucusu; isleyici EsitlemeServisi.isle (denetleyici yerine dogrudan, Qt yok).
    Muhurlu gecerli istek 200, bozuk govde 400 {hata: gecersiz}, imzasiz istek 401 ve hic yazilmaz."""
    import hashlib
    import http.client
    import ipaddress
    import time
    from eklentiler.telefon_esitleme import ag
    from eklentiler.telefon_esitleme import kimlik as km

    from eklentiler.telefon_esitleme import kripto
    anahtar = hashlib.sha384(b"ayna-test").digest()
    try:
        km.muhurle(km.yon_anahtarlari(anahtar)[0], b"x", b"aad")
    except kripto.KriptoHatasi:
        pytest.skip("AES-GCM (Windows CNG) bu ortamda yok")
    bugun = datetime.now(TZ).date()
    es, ayna, ayar = _servis(saat=time.time)
    dog = km.Dogrulayici(saat=time.time)
    dog.anahtar_ayarla(anahtar)
    s = ag.EsitlemeSunucusu("127.0.0.1", dog, lambda m, y, g, t, a, ip=None, sf=0: es.isle(m, y, g),
                            [ipaddress.ip_network("127.0.0.0/8")], portlar=(0,), kesif_portu=None, saat=time.time)
    try:
        s.baslat()

        def istek(nesne, imzali=True):
            b, g = km.istek_hazirla(anahtar, "POST", DURTU_YOLU, nesne, zaman=time.time())
            c = http.client.HTTPConnection("127.0.0.1", s.port, timeout=5)
            c.request("POST", DURTU_YOLU, body=g, headers=b if imzali else {"Content-Length": str(len(g))})
            r = c.getresponse()
            veri = r.read()
            c.close()
            if r.status == 401:
                return 401, veri
            duz = km.cevap_ac(anahtar, "POST", DURTU_YOLU, r.status, b[km.BASLIK_NONCE], r.headers, veri,
                              simdi=time.time())
            return r.status, json.loads(duz)

        assert istek({"gunler": [_gun(bugun - timedelta(days=1), [0] * 24)]}, imzali=False) == (401, b"")
        assert ayar == {}
        assert istek({"gunler": [_gun(bugun, [600] + [0] * 23)]}) == (400, {"hata": "gecersiz"})
        assert istek({"gunler": [_gun(bugun, _saatli(h22=2), 1)]}) == (200, {"tamam": True, "gun": 1})
        assert ayna.ozet()["toplam"] == 2
    finally:
        s.durdur()


# ---------------------------------------------------------------- kontrol: eskimis esitleme notu
def test_eskime_notu_eski_esitlemede_gorunur():
    """Telefon bir suredir esitlenmediyse 'dürtü yok' cumlesi yaniltmasin diye gri not; dun/bugun esitlendiyse yok."""
    assert da.eskime_notu(None, BUGUN) == ""
    assert da.eskime_notu("bozuk", BUGUN) == ""
    assert da.eskime_notu("2026-13-40", BUGUN) == ""
    assert da.eskime_notu(BUGUN.isoformat(), BUGUN) == ""
    assert da.eskime_notu((BUGUN - timedelta(days=1)).isoformat(), BUGUN) == ""
    assert da.eskime_notu("2026-12-03", BUGUN) == "Son eşitleme 3 Aralık; sonraki günler telefon eşitlenince görünür."


def test_ozet_eskime_notu_saklanan_son_gunden():
    es, ayna, ayar = _servis(saat=_saat(BUGUN - timedelta(days=9)))
    assert _gonder(es, {"gunler": [_gun(BUGUN - timedelta(days=9), _saatli(h22=2))]})[0] == 200
    yeni = da.DurtuAynaServisi.eklentiden(ayar, iki_saat=gs.TekSaat(_saat()))
    o = yeni.ozet()
    assert o["veri_var"] and o["toplam"] == 0 and o["cumle"] == da.YOK_CUMLESI
    assert o["eskime_notu"].startswith("Son eşitleme 3 Aralık")
    assert ayna.ozet(bugun=BUGUN - timedelta(days=9))["eskime_notu"] == ""
