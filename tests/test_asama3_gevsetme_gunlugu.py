from datetime import datetime, timedelta, timezone

from core.gevsetme_gunlugu import ACIL, YARIN, GevsetmeGunlugu

TZ = timezone(timedelta(hours=3))


class Ayar(dict):
    def set(self, k, v):
        self[k] = v


def _an(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ).timestamp()


def test_ozet_satiri_ve_budama():
    a = Ayar()
    t = [_an("2026-12-08T21:10:00")]                       # Salı
    g = GevsetmeGunlugu(a, saat=lambda: t[0])
    g.ekle(ACIL, "telefon")
    t[0] = _an("2026-12-11T23:40:00")                      # Cuma
    g.ekle(YARIN)
    assert g.ozet_satiri() == "Gevşetmeler: Sal 21:10 acil hak · Cum yarından itibaren 1 değişiklik"
    t[0] = _an("2026-12-20T10:00:00")
    assert g.ozet_satiri() == ""


def test_bozuk_kayitlar_atlanir():
    a = Ayar({"asama3.gevsetmeler": [1, {"an": "x", "tur": ACIL}, {"an": 5, "tur": "baska"}, {"an": 6, "tur": ACIL, "kaynak": "?"}]})
    g = GevsetmeGunlugu(a, saat=lambda: 10)
    assert [k["kaynak"] for k in g.son_gunler()] == ["pc"]
