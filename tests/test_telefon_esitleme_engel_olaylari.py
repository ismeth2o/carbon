"""Bulgu 5 (PC tarafi): POST /v2/engel-olaylari. Telefonun bildirdigi engel kirilmalari dogrulanir, kimlikle idempotent
ek tabloya yazilir ve yeni olanlar telefon kartinin olay seridinde notr bir dille gosterilir.

Servis duzeyi: gecici veritabani + gercek EklentiBaglami ek tablosu (test_telefon_esitleme_servis.ortam).
Ag duzeyi: gercek sunucu + gercek Denetleyici (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1), muhurlu ve dolgulu
istek telefonun gonderdigi gibi. Gercek derslik.db'ye ve uygulama ayarlarina dokunulmaz."""
import json
import time
from datetime import datetime

import pytest

from core.gun import TR
from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km
from eklentiler.telefon_esitleme import olaylar as ol
from eklentiler.telefon_esitleme.engel_olaylari import EN_FAZLA, SEMA as ENGEL_SEMA, TABLO, YOL
from tests.test_telefon_esitleme_servis import Ayar, ortam  # noqa: F401  (fixture)

U1 = "11111111-1111-4111-8111-111111111111"
U2 = "22222222-2222-4222-8222-222222222222"


def _u(i):
    return f"00000000-0000-4000-8000-{i:012d}"


def _olay(kimlik=U1, tur="vpn_kesildi", an="2026-12-06T08:30:00+03:00", neden="ders"):
    return {"kimlik": kimlik, "tur": tur, "an": an, "neden": neden}


def _post(s, nesne, metot="POST", yol=YOL):
    govde = nesne if isinstance(nesne, bytes) else json.dumps(nesne).encode("utf-8")
    return s.servis.isle(metot, yol, govde)


def _satirlar(s):
    return [tuple(r) for r in s.db.conn.execute(f"SELECT kimlik, tur, an, neden FROM {TABLO} ORDER BY kimlik")]


@pytest.fixture
def es(ortam):  # noqa: F811
    ortam.baglam.ek_sema_kaydet(ENGEL_SEMA)          # eklenti.kur ile ayni
    ortam.gosterilen = []
    ortam.servis.engel_olay_dinleyici = ortam.gosterilen.extend
    return ortam


# ---------------------------------------------------------------- servis: kabul ve idempotentlik
def test_gecerli_olaylar_yazilir_ve_alinan_doner(es):
    olaylar = [_olay(U1), _olay(U2, "ozel_dns", "2026-12-06T08:40:05Z", None)]
    assert _post(es, {"olaylar": olaylar}) == (200, {"tamam": True, "alinan": [U1, U2]})
    assert _satirlar(es) == [(U1, "vpn_kesildi", "2026-12-06T08:30:00+03:00", "ders"),
                             (U2, "ozel_dns", "2026-12-06T08:40:05Z", None)]
    an1 = int(datetime(2026, 12, 6, 8, 30, tzinfo=TR).timestamp())
    assert es.gosterilen == [{"tur": "vpn_kesildi", "an": an1, "neden": "ders"},
                             {"tur": "ozel_dns", "an": an1 + 600 + 5 + 3 * 3600, "neden": None}]


def test_ayni_kimlik_ikinci_kez_yazilmaz_gosterilmez_ama_alinmis_sayilir(es):
    assert _post(es, {"olaylar": [_olay(U1)]})[0] == 200
    # telefon cevabi alamadi, ayni olayi yeniden gonderiyor (degismis alanlarla bile ilk kayit kalir)
    assert _post(es, {"olaylar": [_olay(U1, "zorla_durdurma"), _olay(U2)]}) == \
        (200, {"tamam": True, "alinan": [U1, U2]})
    assert [r[:2] for r in _satirlar(es)] == [(U1, "vpn_kesildi"), (U2, "vpn_kesildi")]
    assert [g["tur"] for g in es.gosterilen] == ["vpn_kesildi", "vpn_kesildi"]   # U1 bir kez, U2 bir kez
    # ayni istekte iki kez gelen kimlik tek yazilir
    assert _post(es, {"olaylar": [_olay(_u(1)), _olay(_u(1))]}) == (200, {"tamam": True, "alinan": [_u(1)]})
    assert len(_satirlar(es)) == 3


def test_bos_liste_kabul(es):
    assert _post(es, {"olaylar": []}) == (200, {"tamam": True, "alinan": []})
    assert _satirlar(es) == [] and es.gosterilen == []


def test_en_fazla_50_olay(es):
    assert _post(es, {"olaylar": [_olay(_u(i)) for i in range(EN_FAZLA)]})[1]["alinan"] == \
        [_u(i) for i in range(EN_FAZLA)]
    assert _post(es, {"olaylar": [_olay(_u(100 + i)) for i in range(EN_FAZLA + 1)]}) == (400, {"hata": "gecersiz_govde"})
    assert len(_satirlar(es)) == EN_FAZLA


def test_yazilamayan_olay_alinmadi_sayilir_telefon_yeniden_gonderir(es):
    asil = es.servis._ek_ekle

    def patlat(tablo, satir):
        if satir.get("kimlik") == U2:
            raise RuntimeError("disk dolu")
        return asil(tablo, satir)
    es.servis._ek_ekle = patlat
    assert _post(es, {"olaylar": [_olay(U1), _olay(U2)]}) == (200, {"tamam": True, "alinan": [U1]})
    es.servis._ek_ekle = asil
    assert _post(es, {"olaylar": [_olay(U1), _olay(U2)]}) == (200, {"tamam": True, "alinan": [U1, U2]})
    assert len(_satirlar(es)) == 2


def test_gosterim_hatasi_alimi_bozmaz(es):
    def bozuk(_olaylar):
        raise ValueError("kart yok")
    es.servis.engel_olay_dinleyici = bozuk
    assert _post(es, {"olaylar": [_olay(U1)]}) == (200, {"tamam": True, "alinan": [U1]})


# ---------------------------------------------------------------- servis: siki dogrulama
GECERSIZLER = [
    b"{bozuk", b"\xff\xfe", b"[]", b"null",
    {},
    {"olaylar": {}},
    {"olaylar": [], "fazla": 1},
    {"olaylar": [1]},
    {"olaylar": [{**_olay(), "fazla": 1}]},
    {"olaylar": [{k: v for k, v in _olay().items() if k != "neden"}]},            # dort anahtar da sart
    {"olaylar": [_olay(kimlik="zz")]},
    {"olaylar": [_olay(kimlik=U1.upper().replace("1", "A"))]},                     # buyuk harf
    {"olaylar": [_olay(kimlik=" " + U1)]},
    {"olaylar": [_olay(kimlik=5)]},
    {"olaylar": [_olay(tur="baska")]},
    {"olaylar": [_olay(tur=None)]},
    {"olaylar": [_olay(neden="saatli")]},
    {"olaylar": [_olay(neden=1)]},
    {"olaylar": [_olay(an="2026-12-06T08:30:00")]},                               # dilimsiz
    {"olaylar": [_olay(an="2026-12-06 08:30:00+03:00")]},
    {"olaylar": [_olay(an="2026-02-30T08:30:00+03:00")]},
    {"olaylar": [_olay(an="2026-12-06T08:30:00.123+03:00")]},
    {"olaylar": [_olay(an="1999-12-06T08:30:00+03:00")]},
    {"olaylar": [_olay(an=1765000000)]},
    {"olaylar": [_olay(an="2026-12-06T08:30:00+03:00" + "0" * 50)]},
]


@pytest.mark.parametrize("govde", GECERSIZLER)
def test_gecersiz_govde_400_ve_hicbir_olay_yazilmaz(es, govde):
    nesne = govde if isinstance(govde, bytes) else {"olaylar": [_olay(U2)] + govde["olaylar"]} \
        if isinstance(govde, dict) and isinstance(govde.get("olaylar"), list) and set(govde) == {"olaylar"} else govde
    assert _post(es, nesne) == (400, {"hata": "gecersiz_govde"})
    assert _satirlar(es) == [] and es.gosterilen == []                             # gecerli U2 de yazilmadi


def test_metot_ve_sorgu(es):
    assert _post(es, b"", metot="GET") == (405, {"hata": "metot"})
    assert _post(es, {"olaylar": []}, yol=YOL + "?x=1") == (400, {"hata": "gecersiz_sorgu"})


def test_dolgu_bosluklari_kabul(es):
    """Telefon govdeyi 512'nin katina bosluklarla doldurur (Protokol.dolgu)."""
    govde = json.dumps({"olaylar": [_olay(U1)]}).encode()
    govde += b" " * (-len(govde) % 512)
    assert _post(es, govde) == (200, {"tamam": True, "alinan": [U1]})


# ---------------------------------------------------------------- kart metni (olaylar.py)
def _an(*a):
    return int(datetime(*a, tzinfo=TR).timestamp())


def test_kart_metni_notr_ve_turkce_ek():
    simdi = _an(2026, 12, 20, 18, 0)
    k = ol.OlayKaydi(Ayar(), saat=lambda: simdi)
    assert k.engel_kirildi([{"tur": "vpn_kesildi", "an": _an(2026, 12, 20, 14, 5), "neden": "ders"},
                            {"tur": "zorla_durdurma", "an": _an(2026, 12, 19, 22, 10), "neden": None},
                            {"tur": "ozel_dns", "an": _an(2026, 12, 20, 9, 40), "neden": "takvim"}]) == 3
    assert ol.kart_satirlari(k, simdi=simdi) == [
        "bugün · Telefonda engel 14:05'te kapandı (VPN kesildi).",
        "bugün · Telefonda engel 09:40'ta kapandı (Özel DNS açıldı).",
        "dün · Telefonda engel 22:10'da kapandı (uygulama durduruldu).",
    ]
    k.engel_kirildi([{"tur": "vpn_izni_yok", "an": _an(2026, 12, 20, 16, 40), "neden": None}])
    assert ol.kart_satirlari(k, n=1, simdi=simdi) == ["bugün · Telefonda engel 16:40'ta kapandı (VPN izni kalktı)."]


def test_kart_eski_ve_gelecek_anlari_gostermez_sinir_korunur():
    simdi = _an(2026, 12, 20, 18, 0)
    k = ol.OlayKaydi(Ayar(), saat=lambda: simdi)
    assert k.engel_kirildi([{"tur": "vpn_kesildi", "an": simdi - 70 * 86400, "neden": None},
                            {"tur": "vpn_kesildi", "an": simdi + 3600, "neden": None},
                            {"tur": "bilinmeyen", "an": simdi, "neden": None}]) == 0
    assert k.olaylar() == []
    for i in range(30):
        k.engel_kirildi([{"tur": "vpn_kesildi", "an": simdi - (30 - i) * 60, "neden": None}])
    assert len(k.olaylar()) == ol.EN_FAZLA and k.olaylar()[-1]["an"] == simdi - 60
    # gec gelen eski olay yerine siralanir, en yeni olay ustte kalir
    k.engel_kirildi([{"tur": "ozel_dns", "an": simdi - 15 * 60 - 30, "neden": None}])
    assert k.son(1)[0]["an"] == simdi - 60
    assert [o["an"] for o in k.olaylar()] == sorted(o["an"] for o in k.olaylar())


def test_bozuk_kayitli_engel_olayi_atlanir():
    a = Ayar({ol.AYAR_OLAYLAR: [{"tur": ol.ENGEL_KIRILDI, "an": 5, "olay": "yok"},
                                {"tur": ol.ENGEL_KIRILDI, "an": True, "olay": "vpn_kesildi"},
                                {"tur": ol.ENGEL_KIRILDI, "an": 7, "olay": "vpn_kesildi"}]})
    assert [o["an"] for o in ol.OlayKaydi(a).olaylar()] == [7]


# ---------------------------------------------------------------- ag duzeyi: gercek sunucu, muhur, kart
@pytest.fixture
def o():
    from araclar.saldiri.ortam import Ortam
    with Ortam() as ortam_:
        ortam_.eslestir()
        yield ortam_


def _muhurlu_dolgulu(o, nesne, kok=None):
    """Telefon gibi: JSON 512'nin katina bosluklarla doldurulur, sonra muhurlenir (WifiEsitleme.muhurluIstek)."""
    kok = kok or o.kok
    duz = json.dumps(nesne, separators=(",", ":")).encode()
    duz += b" " * (-len(duz) % 512)
    b, _ = km.istek_hazirla(kok, "POST", YOL, None, zaman=o.saat())
    g = km.muhurle(km.yon_anahtarlari(kok)[0], duz, km.istek_aad("POST", YOL, b[km.BASLIK_ZAMAN], b[km.BASLIK_NONCE]))
    durum, cb, veri = o.gonder("POST", YOL, b, g)
    cevap = km.cevap_ac(kok, "POST", YOL, durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat()) if veri else None
    return durum, cevap, veri


def test_ag_esli_telefon_gonderir_kartta_gorunur_cevap_muhurlu_ve_dolgulu(o):
    an = datetime.fromtimestamp(int(time.time()) - 600, TR).replace(microsecond=0)
    durum, cevap, veri = _muhurlu_dolgulu(o, {"olaylar": [_olay(U1, an=an.isoformat())]})
    assert durum == 200 and json.loads(cevap) == {"tamam": True, "alinan": [U1]}
    assert (len(veri) - km.MUHUR_EN_KISA) % ag.DURUM_DOLGU_KOVA == 0
    saat = f"{an:%H:%M}"
    satir = ol.kart_satirlari(o.d.olaylar, n=1)[0]
    assert satir.endswith(f"Telefonda engel {saat}{ol.de_eki(saat)} kapandı (VPN kesildi).")
    # ayni olay yeniden: alinmis sayilir, kart tekrar yazmaz
    durum, cevap, _ = _muhurlu_dolgulu(o, {"olaylar": [_olay(U1, an=an.isoformat())]})
    assert durum == 200 and json.loads(cevap)["alinan"] == [U1]
    assert sum(1 for x in o.d.olaylar.olaylar() if x["tur"] == ol.ENGEL_KIRILDI) == 1


def test_ag_eslesmemis_ya_da_yanlis_anahtar_401_ve_yazilmaz(o):
    yanlis = bytes(48)
    durum, _c, veri = _muhurlu_dolgulu(o, {"olaylar": [_olay(U1)]}, kok=yanlis)
    assert durum == 401 and veri == b""
    # muhursuz duz JSON
    durum2, _b, _v = o.gonder("POST", YOL, {"Content-Type": "application/json"},
                              json.dumps({"olaylar": [_olay(U2)]}).encode())
    assert durum2 == 401
    n = o.s.db_.conn.execute(f"SELECT COUNT(*) FROM {TABLO}").fetchone()[0]
    assert n == 0 and not [x for x in o.d.olaylar.olaylar() if x["tur"] == ol.ENGEL_KIRILDI]


def test_ag_gecersiz_govde_400_muhurlu(o):
    durum, cevap, _ = _muhurlu_dolgulu(o, {"olaylar": [_olay(U1, tur="kapatti")]})
    assert durum == 400 and json.loads(cevap) == {"hata": "gecersiz_govde"}
