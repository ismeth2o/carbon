"""Ayar degisikligi gecmis gunun borcunu DEGISTIRMEZ: her gun, o gun gecerli olan kuralla hesaplanir (iki yonde de).

Gevsetme yonu: tests/test_bes_acik.py. Burada: sikilastirma, gun baslangici ile birlikte degisen tavan, zorlama seviyesi."""
from datetime import timedelta

import pytest

from core import ayar_gevsetme as ag
from tests.test_bes_acik import GUN, _calis
from tests.test_cekirdek_saat_ve_yazma_hatasi import d, iki_saat   # noqa: F401


def _ilerle(w, sn):
    w.saat.t += sn
    w.saat.m += sn
    ag.uygula_vadesi_gelenler(w.s.settings)


def _isle(w):
    w.s.debts._son_islenen = None
    w.s.debts.carry_over_missing()


def _borc_dk(w, kaynak):
    return sum(w.s.debts.borc_gunu(kaynak + timedelta(days=1)).values()) // 60


def _basla(w, mod="plan"):
    w.s.settings.set("hedef.mod", mod)
    _isle(w)
    w.s.daily_log.hedef.etkin_hedef()
    return w.s.debts.bugun()


@pytest.mark.parametrize("saat_kaymasi", [0, 16 * 3600])      # 10:00'da ve gece 02:00'de (mantiksal gun ayni) acma
def test_devri_yeniden_acmak_kapali_gecen_gunlere_borc_yazmaz(iki_saat, saat_kaymasi):   # noqa: F811
    w, st = iki_saat, iki_saat.s.settings
    ilk = _basla(w)
    ag.degistir(st, "work.carry_over_enabled", False)
    _ilerle(w, 5 * GUN + saat_kaymasi)
    _isle(w)
    acilan = w.s.debts.bugun()
    assert (acilan - ilk).days == 5
    assert ag.degistir(st, "work.carry_over_enabled", True).durum == ag.HEMEN
    _isle(w)
    assert [_borc_dk(w, ilk + timedelta(days=i)) for i in range(1, 5)] == [0, 0, 0, 0]
    _ilerle(w, GUN)
    _isle(w)
    assert _borc_dk(w, acilan) == 60                          # acildigi gunden itibaren devreder


def test_tavani_yukseltmek_dunun_borcunu_buyutmez(iki_saat):   # noqa: F811
    w, st = iki_saat, iki_saat.s.settings
    ilk = _basla(w)
    st.set("work.debt_max_minutes", 30)
    _ilerle(w, GUN)
    assert ag.degistir(st, "work.debt_max_minutes", 120).durum == ag.HEMEN
    _isle(w)
    assert _borc_dk(w, ilk) == 30
    _ilerle(w, GUN)
    _isle(w)
    assert _borc_dk(w, ilk + timedelta(days=1)) == 120


def test_hedefi_yukseltmek_dunun_gec_gelen_calismasinda_borc_dogurmaz(iki_saat):   # noqa: F811
    w, st = iki_saat, iki_saat.s.settings
    ilk = _basla(w)
    st.set("work.daily_goal_minutes", 60)
    _calis(w, ilk, 60)
    _ilerle(w, GUN)
    assert ag.degistir(st, "work.daily_goal_minutes", 240).durum == ag.HEMEN
    _isle(w)
    assert _borc_dk(w, ilk) == 0


@pytest.mark.parametrize("saat", [0, 3, 4, 5, 8])
def test_tavan_gevsetmesi_gun_baslangici_degisse_de_tam_bir_gun_bekler(iki_saat, saat):   # noqa: F811
    w, st = iki_saat, iki_saat.s.settings
    ilk = _basla(w)
    ag.degistir(st, "work.debt_max_minutes", 0)
    st.set("general.day_start_hour", saat)
    _ilerle(w, 3 * GUN)
    _isle(w)
    assert [_borc_dk(w, ilk + timedelta(days=i)) for i in range(2)] == [60, 0]


def test_dunun_borcu_dunun_zorlama_seviyesiyle_hesaplanir(iki_saat):   # noqa: F811
    """Yuksek: her ders ayri. Dun iki derslik planin yalniz biri (fazlasiyla) calisildi; seviye bugun gevserse dunun
    eksigi toplamla kapanmis sayilmaz."""
    class QAyar:                                               # program/zorlama_seviyesi arayuz (QSettings) deposundadir
        def __init__(self):
            self.v = {}

        def value(self, k, x=None):
            return self.v.get(k, x)

        def setValue(self, k, x):
            self.v[k] = x

    w, borc = iki_saat, iki_saat.s.debts
    ayar, prg = QAyar(), borc.program
    ayar.setValue(ag.SEVIYE_ANAHTARI, "siki")
    prg.seviye_saglayici = prg.gecmis_seviye_saglayici = lambda an=None: (ag.etkin_deger if an is None else
                                            lambda h, k, v: ag.andaki_deger(h, k, an, v))(ayar, ag.SEVIYE_ANAHTARI, "orta")
    ilk = _basla(w, "uyarlanir")
    assert ag.degistir(ayar, ag.SEVIYE_ANAHTARI, "hafif").durum == ag.ERTELENDI
    _ilerle(w, GUN)
    assert prg.seviye() == "hafif"
    with borc._gunun_kurallari(ilk):
        assert borc._seviye() == "siki"
    with borc._gunun_kurallari(ilk + timedelta(days=1)):
        assert borc._seviye() == "hafif"


def test_arayuz_seviyesi_gecmis_ani_okur(monkeypatch):
    import ui.arayuz_ayarlari as aa
    from services.program_servisi import _arayuz_seviyesi
    depo = {ag.SEVIYE_ANAHTARI: "hafif", ag.ONCEKI_ANAHTARI: '{"%s": [{"deger": "siki", "gecerli": 100}]}' % ag.SEVIYE_ANAHTARI}

    class Q:
        def value(self, k, x=None):
            return depo.get(k, x)

        def setValue(self, k, x):
            depo[k] = x
    monkeypatch.setattr(aa, "arayuz_ayarlari", Q)
    assert (_arayuz_seviyesi(), _arayuz_seviyesi(99), _arayuz_seviyesi(100)) == ("hafif", "siki", "hafif")


class _Bellek(dict):
    def set(self, k, v):
        self[k] = v


def _an(gun, saat, dk=0):
    from datetime import datetime, timezone
    return int(datetime(2026, 12, gun, saat, dk, tzinfo=timezone(timedelta(hours=3))).timestamp())


def _gunler(st, k, gunler):
    from datetime import date
    return [ag.andaki_deger(st, k, ag.gunun_ani(k, date(2026, 12, g))) for g in gunler]


@pytest.mark.parametrize("saat", [4, 5, 7, 8, 12, 23])
def test_gevsetme_sabahi_yapilan_sikilastirma_gecmis_gunleri_bozmaz(saat):
    """10 Aralik'ta 240 -> 60 istendi (11 Aralik 04:00); 11 Aralik'ta 120'ye cikarildi: 10 Aralik ve oncesi 240 kalir."""
    k = "work.daily_goal_minutes"
    st = _Bellek({k: 240})
    assert ag.degistir(st, k, 60, simdi=_an(10, 12)).durum == ag.ERTELENDI
    assert ag.degistir(st, k, 120, simdi=_an(11, saat, 1)).durum == ag.HEMEN
    assert _gunler(st, k, (8, 9, 10, 11, 12)) == [240, 240, 240, 120, 120]


def test_bir_gunde_cok_degisiklik_eski_gunlerin_degerini_dusurmez():
    k = "work.debt_max_minutes"
    st = _Bellek({k: 30})
    for i in range(12):
        assert ag.degistir(st, k, 40 + i, simdi=_an(10, 9, i)).durum == ag.HEMEN
    ag.degistir(st, k, 90, simdi=_an(12, 9))
    assert _gunler(st, k, (5, 9, 10, 11, 12)) == [30, 30, 51, 51, 90]


def test_otuz_bes_gun_boyunca_her_gun_degisen_ayar_hatirlanir():
    from datetime import date
    k = "work.debt_max_minutes"
    st, ilk = _Bellek({k: 30}), _an(1, 9)
    for i in range(35):
        ag.degistir(st, k, 31 + i, simdi=ilk + i * GUN)
    okunan = [ag.andaki_deger(st, k, ag.gunun_ani(k, date(2026, 12, 1) + timedelta(days=i))) for i in range(-1, 35)]
    assert okunan == [30, *(31 + i for i in range(35))]


@pytest.mark.parametrize("sapma_gun", [30, -30])
def test_pc_saati_yanlisken_yapilan_sikilastirma_gercek_gune_yazilir(iki_saat, sapma_gun):   # noqa: F811
    w, st = iki_saat, iki_saat.s.settings
    k = "work.daily_goal_minutes"
    ilk = w.s.debts.bugun()
    st.set(k, 60)
    w.saat.t += sapma_gun * GUN                               # yalniz duvar saati; monotonik ayni
    assert ag.degistir(st, k, 240).durum == ag.HEMEN
    w.saat.t -= sapma_gun * GUN
    assert [ag.andaki_deger(st, k, ag.gunun_ani(k, ilk + timedelta(days=i))) for i in (-1, 0, 1)] == [60, 240, 240]


@pytest.mark.parametrize("k", ["work.daily_goal_minutes", "work.debt_max_minutes"])
def test_ileri_saatte_yapilan_sikilastirma_yeniden_baslatinca_da_gercek_gunde_okunur(iki_saat, monkeypatch, k):   # noqa: F811
    from core import guvenli_saat as gs
    w, st = iki_saat, iki_saat.s.settings
    ilk = w.s.debts.bugun()
    st.set(k, 60)
    w.saat.t += 30 * GUN
    ag.degistir(st, k, 120)
    w.saat.t -= 30 * GUN
    monkeypatch.setattr(gs, "_varsayilan", gs.IkiSaat(duvar=lambda: w.saat.t, monoton=lambda: w.saat.m))
    assert [ag.andaki_deger(st, k, ag.gunun_ani(k, ilk + timedelta(days=i))) for i in (-1, 0, 1)] == [60, 120, 120]
    _ilerle(w, 2 * GUN)
    ag.degistir(st, k, 240)                                   # sonraki degisiklik de atlanmaz
    assert [ag.andaki_deger(st, k, ag.gunun_ani(k, ilk + timedelta(days=i))) for i in (-1, 1, 2)] == [60, 120, 240]


def test_ayni_surecte_duzelen_ileri_saat_aylar_sonra_da_dogru_okunur(iki_saat, monkeypatch):   # noqa: F811
    from core import guvenli_saat as gs
    w, st = iki_saat, iki_saat.s.settings
    k = "work.daily_goal_minutes"
    ilk = w.s.debts.bugun()
    st.set(k, 60)
    w.saat.t += 5 * GUN
    ag.degistir(st, k, 120)
    w.saat.t -= 5 * GUN
    ag.uygula_vadesi_gelenler(st)                             # her okuma bunu cagirir
    assert ag._ikizler == []
    _ilerle(w, 20 * GUN)                                      # yanlis yazilan tarih de geride kaldi
    monkeypatch.setattr(gs, "_varsayilan", gs.IkiSaat(duvar=lambda: w.saat.t, monoton=lambda: w.saat.m))
    assert [ag.andaki_deger(st, k, ag.gunun_ani(k, ilk + timedelta(days=i))) for i in (-1, 0, 3, 9)] == [60, 120, 120, 120]


@pytest.mark.parametrize("k", ["work.daily_goal_minutes", "work.debt_max_minutes"])
def test_geri_saatle_acilip_duzelen_bilgisayarda_gecmis_kayitlar_korunur(iki_saat, monkeypatch, k):   # noqa: F811
    """BIOS pili bitik: uygulama aylar geride acilir, Windows saati duzeltir, sonra hedef yukseltilir. Eski gunler kendi
    degerini korur (haksiz borc yok); saat bir kez daha geride acilsa da kayit bozulmaz."""
    from core import guvenli_saat as gs
    w, st = iki_saat, iki_saat.s.settings

    def yeniden_ac(sapma):
        w.saat.t += sapma
        monkeypatch.setattr(gs, "_varsayilan", gs.IkiSaat(duvar=lambda: w.saat.t, monoton=lambda: w.saat.m))
    ilk = w.s.debts.bugun()
    st.set(k, 60)
    _ilerle(w, 2 * GUN)
    ag.degistir(st, k, 120)
    _ilerle(w, 2 * GUN)
    yeniden_ac(-300 * GUN)
    w.saat.t += 300 * GUN
    ag.degistir(st, k, 240)
    beklenen = [60, 60, 120, 120, 240]

    def okunan():
        return [ag.andaki_deger(st, k, ag.gunun_ani(k, ilk + timedelta(days=i))) for i in range(5)]
    assert okunan() == beklenen
    yeniden_ac(-300 * GUN)
    okunan()
    yeniden_ac(300 * GUN)
    assert okunan() == beklenen
