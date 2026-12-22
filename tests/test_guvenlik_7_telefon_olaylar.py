"""06-B1 koku (PC tarafi): telefon yeniden eslesince ve ders/saatli engel surerken 20 dk'dan uzun esitleme gelmeyince
PC bir olay yazar; telefon kartinda son 3 olay notr dille gorunur. Qt'siz (olaylar.py)."""
import json
from datetime import datetime, timedelta, timezone

from eklentiler.telefon_esitleme import olaylar as ol

TZ = timezone(timedelta(hours=3))


class Ayarlar:
    """SettingsManager gibi JSON gidip gelir."""

    def __init__(self):
        self.d = {}

    def get(self, k, v=None):
        return json.loads(self.d[k]) if k in self.d else v

    def set(self, k, v):
        self.d[k] = json.dumps(v)


class Saat:
    def __init__(self, t):
        self.t = int(t)

    def __call__(self):
        return self.t

    def ileri(self, dk):
        self.t += int(dk * 60)


def _an(*a):
    return int(datetime(*a, tzinfo=TZ).timestamp())


def _iso(t):
    return datetime.fromtimestamp(t, TZ).isoformat()


def test_ilk_eslesme_olay_degil_ikincisi_olay():
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 14, 5))
    k = ol.OlayKaydi(a, s)
    assert k.eslesti() is None
    s.ileri(60)
    o = k.eslesti()
    assert o == {"tur": ol.YENIDEN_ESLESTI, "an": s.t}
    assert ol.kart_satirlari(k, simdi=s.t) == [
        "bugün 15:05 · Telefon yeniden eşleşti — uygulama verisi silinmiş ya da yeniden kurulmuş olabilir."]


def test_mevcut_eslesme_acilista_goruldu_sayilir():
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 9, 0))
    ol.OlayKaydi(a, s).esli_goruldu()               # uygulama acilisi, telefon zaten esli
    assert ol.OlayKaydi(a, s).eslesti()["tur"] == ol.YENIDEN_ESLESTI   # veri silindi, yeniden eslestirildi


def test_engel_surerken_sessizlik_araligi_acilir_ve_esitlemeyle_kapanir():
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 14, 0))
    k = ol.OlayKaydi(a, s)
    son = s.t
    assert k.denetle(True, _iso(son), ["saatli"]) is False     # saatli pencere 14:00'te basladi
    for _ in range(20):                             # 20 dk: esik asilmadi
        s.ileri(1)
        assert k.denetle(True, _iso(son), ["saatli"]) is False
    s.ileri(1)                                      # 21. dk
    assert k.denetle(True, _iso(son), ["saatli"]) is True
    o = k.son(1)[0]
    assert o["tur"] == ol.SESSIZ and o["an"] == son and o["bit"] is None and o["nedenler"] == ["saatli"]
    assert ol.olay_metni(o, s.t) == "bugün · Telefon 14:00'ten beri bağlantısız; engel telefonda sürüyor."
    s.ileri(10)
    assert k.denetle(True, _iso(son), ["saatli", "ders"]) is True     # ders de basladi: neden eklenir
    s.ileri(40)
    gelen = s.t                                     # 15:11 esitleme geldi
    assert k.denetle(True, _iso(gelen), ["saatli", "ders"]) is True
    o = k.son(1)[0]
    assert o["bit"] == gelen
    assert ol.olay_metni(o, s.t) == "bugün · Telefon 14:00–15:11 bağlantısızdı; engel telefonda sürdü."
    assert len(k.olaylar()) == 1
    s.ileri(5)
    assert k.denetle(True, _iso(gelen), ["saatli"]) is False          # yeni esik dolmadi


def test_engel_yokken_ya_da_esli_degilken_olay_yok():
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 10, 0))
    k = ol.OlayKaydi(a, s)
    s.ileri(120)
    assert k.denetle(True, _iso(s.t - 7200), []) is False
    assert k.denetle(False, None, ["ders"]) is False
    assert k.olaylar() == []


def test_sessizlik_engel_basindan_sayilir_eski_esitlemeden_degil():
    """Telefon sabahtan beri yoksa (evde degil) ders baslar baslamaz olay acilmaz; 20 dk beklenir."""
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 19, 0))
    k = ol.OlayKaydi(a, s)
    sabah = _iso(_an(2026, 12, 12, 8, 0))
    assert k.denetle(True, sabah, ["ders"]) is False
    s.ileri(20)
    assert k.denetle(True, sabah, ["ders"]) is False
    s.ileri(1)
    assert k.denetle(True, sabah, ["ders"]) is True
    assert k.son(1)[0]["an"] == _an(2026, 12, 12, 19, 0)


def test_engel_bitince_aralik_kapanir():
    a, s = Ayarlar(), Saat(_an(2026, 12, 11, 21, 0))
    k = ol.OlayKaydi(a, s)
    k.denetle(True, None, ["ders"])
    s.ileri(30)
    k.denetle(True, None, ["ders"])
    s.ileri(15)
    assert k.denetle(True, None, []) is True
    o = k.son(1)[0]
    assert o["bit"] == s.t
    assert ol.olay_metni(o, _an(2026, 12, 12, 9, 0)) == "dün · Telefon 21:00–21:45 bağlantısızdı; engel telefonda sürdü."


def test_en_fazla_ve_son_uc():
    a, s = Ayarlar(), Saat(_an(2026, 12, 12, 9, 0))
    k = ol.OlayKaydi(a, s)
    k.eslesti()
    for _ in range(ol.EN_FAZLA + 5):
        s.ileri(1)
        k.eslesti()
    assert len(k.olaylar()) == ol.EN_FAZLA
    son3 = k.son(3)
    assert [o["an"] for o in son3] == sorted((o["an"] for o in son3), reverse=True)
    assert len(ol.kart_satirlari(k)) == 3


def test_bozuk_ayar_yok_sayilir():
    a = Ayarlar()
    a.d[ol.AYAR_OLAYLAR] = json.dumps("bozuk{")
    k = ol.OlayKaydi(a, Saat(0))
    assert k.olaylar() == [] and ol.kart_satirlari(k) == []
    a.d[ol.AYAR_OLAYLAR] = json.dumps([{"tur": "x", "an": 1}, 5, {"tur": ol.SESSIZ, "an": "x"}])
    assert k.olaylar() == []


def test_engel_nedenleri():
    class Api:
        def __init__(self, ders, saatli):
            self.d, self.s = ders, saatli

        def aktif_oturum(self):
            return {"ders_id": 1} if self.d else None

        def takvim_engel_simdi(self):
            return {"bit_an": 1} if self.s else None
    assert ol.engel_nedenleri(Api(True, True)) == ["ders", "saatli"]
    assert ol.engel_nedenleri(Api(False, False)) == []
    assert ol.engel_nedenleri(None) == []

    class Bozuk:
        def aktif_oturum(self):
            raise RuntimeError("x")

        def takvim_engel_simdi(self):
            return {"bit_an": 1}
    assert ol.engel_nedenleri(Bozuk()) == ["saatli"]


