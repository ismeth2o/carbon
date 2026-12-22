"""Elle hedef: kucultme, plan toplamindan buyuk hedef + kilit, gecersiz giris, mod degisimi (kalite eki)."""
import pytest

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from tests.test_p3_hedef import BUGUN, FIZ, MAT, _Ayar, _cal, _kur

_Ayar.set = lambda self, k, v: self.d.__setitem__(k, v)


def test_elle_modda_kucult_sonrasi_hedef_kucultulmus_kalir_ve_elle_dk_degismez():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 200})
    assert s.hs.hedefi_kucult(BUGUN, 60) == 60
    o = s.hs.hedef_ozeti(BUGUN)
    assert o["hedef_dk"] == 60 and o["kucultuldu_dk"] == 60 and o["elle_dk"] == 200
    # farkli bir elle deger kucultmeyi sifirlar
    assert s.hs.elle_hedef_ayarla(250) == 250
    assert s.hs.hedef_ozeti(BUGUN)["kucultuldu_dk"] is None


def test_elle_modda_kucult_sonrasi_ayni_degeri_yeniden_girmek_hedefi_geri_getirmeli():
    """Kullanici 'Duzenle'de ayni sayiyi (200) girerse hedefin 200 olmasini bekler; kucultme silinmeli."""
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 200})
    s.hs.hedefi_kucult(BUGUN, 60)
    assert s.hs.elle_hedef_ayarla(200) == 200


def test_elle_hedef_plan_toplamindan_buyukken_kilit_ve_serit_tutarli():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 600})          # plan 505
    _cal(s, MAT, BUGUN, 300)
    _cal(s, FIZ, BUGUN, 205)                                         # plan tamam, elle hedef 600 degil
    o = s.hs.hedef_ozeti(BUGUN)
    assert o["hedef_dk"] == 600 and o["tamam"] is False
    orta = s.prg.kilit_ozeti(BUGUN, "orta")
    assert orta["etkin_dk"] == 600 and orta["kilitli"] is True        # serit "bitmedi" diyorsa kilit de acilmamali


def test_yuksek_kilit_elle_hedef_plandan_buyukken_elle_hedefe_gore():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 600})
    _cal(s, MAT, BUGUN, 360)
    _cal(s, FIZ, BUGUN, 246)                                         # plan x1.2 = 606 -> yeterli; elle hedef x1.2 = 720
    siki = s.prg.kilit_ozeti(BUGUN, "siki")
    assert siki["kilitli"] is True and siki["kalan_sn"] > 0


def test_elle_hedef_ayarla_bool_bosluk_float_reddeder():
    s = _kur()
    for kotu in (True, "  ", 10.5, float("nan"), -50, 0, None):
        with pytest.raises((ValueError, TypeError)):
            s.hs.elle_hedef_ayarla(kotu)
    assert "hedef.mod" not in s.ayar.d


def test_elle_modundan_uyarlanira_donunce_bugun_plan_ustunu_asmaz():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 800})
    assert s.hs.etkin_hedef(BUGUN) == 800
    s.ayar.d["hedef.mod"] = "uyarlanir"
    assert s.hs.etkin_hedef(BUGUN) <= 505



def test_elle_fazla_plan_oraninda_dagitilir_toplam_korunur():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 603})
    paylar = s.hs.ders_hedefleri(BUGUN)
    assert sum(paylar.values()) == 603 and paylar[MAT] > paylar[FIZ] > 205


def test_elle_gunler_uyarlanir_referansina_girmez():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 400})
    s.hs.etkin_hedef(BUGUN)
    from datetime import timedelta
    yarin = BUGUN + timedelta(days=1)
    assert s.hs._onceki_etkin(yarin) is None or s.hs._onceki_etkin(yarin) != 400
