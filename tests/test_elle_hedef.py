"""Elle gunluk hedef (hedef.mod='elle', hedef.elle_dk): servis, dogrulama, hedef seridi (gecici DB; derslik.db'ye dokunmaz)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from core.ayar_dogrulama import elle_hedef_dogrula
from services.hedef_servisi import ELLE_VARSAYILAN_DK
from tests.test_p3_hedef import BUGUN, FIZ, MAT, _Ayar, _cal, _kur


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


_Ayar.set = lambda self, k, v: self.d.__setitem__(k, v)       # test sahte ayarina yazma (yalniz bu modul icin gerekli)


def test_elle_hedef_dogrulama_10_900():
    assert elle_hedef_dogrula(10) == 10 and elle_hedef_dogrula("900") == 900
    for kotu in (9, 901, "abc", 12.5, None, True):
        with pytest.raises(ValueError):
            elle_hedef_dogrula(kotu)


def test_elle_modda_etkin_hedef_sabit_ve_sinirsiz():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 90})
    assert s.hs.mod() == "elle" and s.hs.uyarlanir_mi() is True
    assert s.hs.etkin_hedef(BUGUN) == 90                          # medyan x 1.1 (190) ve plan (505) uygulanmaz
    s.ayar.d["hedef.elle_dk"] = 600                               # plan toplaminin (505) uzerinde de olabilir
    assert s.hs.etkin_hedef(BUGUN) == 600
    o = s.hs.hedef_ozeti(BUGUN)
    assert o["mod"] == "elle" and o["hedef_dk"] == 600 and o["elle_dk"] == 600 and o["plan_dk"] == 505


def test_elle_artis_dusus_siniri_yok():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 400})
    assert s.hs.etkin_hedef(BUGUN) == 400                        # onceki gunler ~190: +%10 tavani yok
    s.ayar.d["hedef.elle_dk"] = 400
    assert s.hs.hesapla(BUGUN)["etkin_dk"] == 400


def _saatli(s, an):
    """Hedef servisine sahte duvar saati (ertelenmis ayarlarin gecerlilik ani icin)."""
    from core.clock import Clock
    c = Clock()
    c.set_fake(an)
    s.hs.clock = c
    return c


def test_yukseltme_hemen_bugunun_kaydina_yazilir_dusurme_ertesi_gune_ertelenir():
    from datetime import datetime, timedelta, timezone
    from core import ayar_gevsetme as ag
    s = _kur()                                                    # uyarlanir
    saat = _saatli(s, datetime(BUGUN.year, BUGUN.month, BUGUN.day, 15, 0, tzinfo=timezone(timedelta(hours=3))))
    assert s.hs.etkin_hedef(BUGUN) == 190
    yeni = s.hs.elle_hedef_ayarla(240)                            # yukseltme: hemen
    assert yeni == 240 and s.ayar.d["hedef.mod"] == "elle" and s.ayar.d["hedef.elle_dk"] == 240
    assert s.hs._kayit(BUGUN)["etkin_dk"] == 240 and s.hs.elle_hedef_bekleyen() is None
    assert s.hs.elle_hedef_ayarla(120) == 240                     # dusurme: bugun degismez
    assert s.hs._kayit(BUGUN)["etkin_dk"] == 240 and s.ayar.d["hedef.elle_dk"] == 240
    bekleyen = s.hs.elle_hedef_bekleyen()
    yarin_bas = datetime(BUGUN.year, BUGUN.month, BUGUN.day, 4, 0, tzinfo=saat.now().tzinfo) + timedelta(days=1)
    assert bekleyen == {"dk": 120, "gecerli": int(yarin_bas.timestamp())}
    saat.set_fake(yarin_bas - timedelta(seconds=1))
    assert s.hs.elle_dk() == 240                                  # vadesi gelmeden okunmaz
    saat.set_fake(yarin_bas)
    assert s.hs.elle_dk() == 120 and s.hs.elle_hedef_bekleyen() is None
    assert ag.bekleyen(s.ayar) == {}


def test_uyarlanirdan_elle_dusus_bugunun_hedefini_ve_modunu_degistirmez():
    from datetime import datetime, timedelta, timezone
    s = _kur()
    saat = _saatli(s, datetime(BUGUN.year, BUGUN.month, BUGUN.day, 15, 0, tzinfo=timezone(timedelta(hours=3))))
    assert s.hs.elle_hedef_ayarla(10) == 190                      # cekirdegin (30) altina tek tikla inmez
    assert s.hs.mod() == "uyarlanir" and s.hs.etkin_hedef(BUGUN) == 190
    assert s.hs.hedefi_kucult(BUGUN, 10) == 30                    # bugun icin kacis yolu: en az cekirdek
    assert s.hs.elle_hedef_ayarla(200) == 200                     # sonraki yukseltme hemen; bekleyen silinir
    assert s.hs.elle_hedef_bekleyen() is None and s.hs.mod() == "elle"
    saat.set_fake(saat.now() + timedelta(days=2))
    assert s.hs.elle_dk() == 200


def test_ertelenen_dusus_tarihi_one_cekilmez():
    from datetime import datetime, timedelta, timezone
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 300})
    saat = _saatli(s, datetime(BUGUN.year, BUGUN.month, BUGUN.day, 3, 30, tzinfo=timezone(timedelta(hours=3))))
    s.hs.elle_hedef_ayarla(100)                                   # 03:30: en az 1 saat bekleme -> yarinki 04:00
    ilk = s.hs.elle_hedef_bekleyen()["gecerli"]
    saat.set_fake(saat.now() + timedelta(hours=2))
    s.hs.elle_hedef_ayarla(90)
    assert s.hs.elle_hedef_bekleyen() == {"dk": 90, "gecerli": ilk}


def test_elle_hedef_ayarla_gecersizse_hicbir_sey_yazmaz():
    s = _kur()
    for kotu in (5, 901, "x"):
        with pytest.raises(ValueError):
            s.hs.elle_hedef_ayarla(kotu)
    assert "hedef.mod" not in s.ayar.d and "hedef.elle_dk" not in s.ayar.d


def test_cekirdek_hedeften_buyuk_olamaz_ve_seri_calisir():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 20, "hedef.cekirdek_dk": 30})
    assert s.hs._etkin_cekirdek(BUGUN) == 20                       # min(cekirdek, hedef)
    assert s.hs.cekirdek_tuttu(BUGUN) is False
    _cal(s, MAT, BUGUN, 20)
    assert s.hs.cekirdek_tuttu(BUGUN) is True
    assert s.hs.seri(BUGUN) >= 1


def test_ders_hedefleri_elle_toplami_paylasir_ve_hedef_gecmisi_yazilir():
    s = _kur(**{"hedef.mod": "elle", "hedef.elle_dk": 200})
    paylar = s.hs.ders_hedefleri(BUGUN)
    assert sum(paylar.values()) == 200 and set(paylar) == {MAT, FIZ}
    n = s.db.conn.execute("SELECT COUNT(*) FROM hedef_gecmisi WHERE tarih=? AND etkin_dk=200", (BUGUN.isoformat(),)).fetchone()[0]
    assert n == 1


def test_elle_dk_varsayilani():
    s = _kur(**{"hedef.mod": "elle"})
    assert s.hs.elle_dk() == 240                                   # work.daily_goal_minutes
    s.ayar.d["work.daily_goal_minutes"] = 5000                     # aralik disi -> 180
    assert s.hs.elle_dk() == ELLE_VARSAYILAN_DK == 180
    s.ayar.d["hedef.elle_dk"] = "garip"
    assert s.hs.elle_dk() == 180


def test_varsayilan_mod_degismedi():
    from settings.manager import DEFAULTS
    assert DEFAULTS["hedef.mod"] == "uyarlanir" and "hedef.elle_dk" not in DEFAULTS


def test_serit_hedefi_belirle_modu_elle_yapar_ve_yenilenir(app):
    from ui.pages.ana.hedef_seridi import HedefSeridi
    s = _kur()
    serit = HedefSeridi(s.hs)
    gelen = []
    serit.hedef_degisti.connect(gelen.append)
    assert "190" in serit.lbl_baslik.text()
    assert serit.hedefi_belirle(250) == 250
    assert s.ayar.d["hedef.mod"] == "elle" and s.ayar.d["hedef.elle_dk"] == 250
    assert "250" in serit.lbl_baslik.text() and serit.ozet["mod"] == "elle" and gelen == [250]
    assert serit.hedefi_belirle(150) == 250                       # dusurme ertelenir (bilgi kutusu gosterilir)
    assert "250" in serit.lbl_baslik.text() and s.hs.elle_hedef_bekleyen()["dk"] == 150
    with pytest.raises(ValueError):
        serit.hedefi_belirle(5)


def test_serit_duzenle_dugmesi_ozel_akis_sinyali(app):
    from ui.pages.ana.hedef_seridi import HedefSeridi
    s = _kur()
    serit = HedefSeridi(s.hs, kendi_kucult=False)
    gelen = []
    serit.degistir_istendi.connect(gelen.append)
    serit.btn_degistir.click()
    assert gelen == [190]


def test_ayar_bolumu_elle_secenegi_ve_dk_kutusu(app):
    from ui.p9_ayarlari import hedef_bolumu

    class _Sv:
        class settings:
            d = {}

            @classmethod
            def get(cls, k, v=None):
                from settings.manager import DEFAULTS
                return cls.d.get(k, DEFAULTS.get(k, v))

            @classmethod
            def set(cls, k, v):
                cls.d[k] = v
    b = hedef_bolumu(_Sv)
    mod = b.alanlar["hedef.mod"]
    assert [mod.itemData(i) for i in range(mod.count())] == ["uyarlanir", "plan", "elle"]
    assert "Elle (ben belirlerim)" in [mod.itemText(i) for i in range(mod.count())]
    kutu = b.alanlar["hedef.elle_dk"]
    assert (kutu.minimum(), kutu.maximum()) == (10, 900) and kutu.value() == 240     # work.daily_goal_minutes
    mod.setCurrentIndex(mod.findData("elle"))
    kutu.setValue(300)
    assert b.kaydet() and _Sv.settings.d["hedef.mod"] == "elle" and _Sv.settings.d["hedef.elle_dk"] == 300
