"""core/sure_bicimi: kullaniciya gosterilen sure metinlerinin tek kaynagi; eski kopyalar ona baglidir."""
import pytest

from core.sure_bicimi import kalan_sn_dk, sure_dk, sure_sn


@pytest.mark.parametrize("dk,beklenen", [(0, "0 dk"), (-5, "0 dk"), (None, "0 dk"), (45, "45 dk"), (60, "1 sa"),
                                         (95, "1 sa 35 dk"), (600, "10 sa"), (59.6, "59 dk"), ("x", "0 dk")])
def test_sure_dk(dk, beklenen):
    assert sure_dk(dk) == beklenen


def test_sure_dk_bos_ve_yuvarlama():
    assert sure_dk(0, bos="—") == "—"
    assert sure_dk(59.6, yuvarla=True) == "1 sa"


@pytest.mark.parametrize("sn,beklenen", [(0, "0 dk"), (None, "0 dk"), (-3, "0 dk"), (30, "30 sn"), (59, "59 sn"),
                                         (60, "1 dk"), (3600, "1 sa"), (9300, "2 sa 35 dk"), (3659, "1 sa")])
def test_sure_sn(sn, beklenen):
    assert sure_sn(sn) == beklenen


@pytest.mark.parametrize("sn,beklenen", [(0, "—"), (-10, "—"), (10, "1 dk"), (60, "1 dk"), (61, "2 dk"),
                                         (3600, "1 sa"), (3660, "1 sa 1 dk")])
def test_kalan_yukari_yuvarlanir(sn, beklenen):
    assert kalan_sn_dk(sn) == beklenen


def test_eski_bicimleyiciler_ortak_kurali_kullanir():
    """Eski kopyalarin her biri ayni girdiye ortak fonksiyonla ayni cevabi verir (davranis birligi)."""
    from eklentiler.site_engeli import takvim
    from services import daily_log_service, haftalik_servis, planli_saat_servisi, stats_service
    for sn in (0, 30, 60, 3600, 9300):
        assert stats_service._fmt_duration(sn) == daily_log_service._fmt(sn) == sure_sn(sn)
    for dk in (0, 40, 60, 95):
        assert takvim.sure_metni(dk) == haftalik_servis.sure_metni(dk) == planli_saat_servisi.sure_yaz(dk) == sure_dk(dk)


def test_arayuz_bicimleyicileri_ortak_kurali_kullanir():
    pytest.importorskip("PySide6")
    from ui.pages import daily_log_page, dersler_bilesenleri, program_mola_kilidi, program_page, stats_grafik, stats_page
    from ui.pages.calendar_page import CalendarPage
    for sn in (0, 30, 3600, 9300):
        assert stats_page._fmt_duration(sn) == daily_log_page._fmt(sn) == stats_grafik.sure_yaz(sn) == sure_sn(sn)
    for dk in (0, 45, 95):
        assert dersler_bilesenleri.dk_yaz(dk) == CalendarPage._fmt(dk) == sure_dk(dk)
        assert program_page.dk_yaz(dk) == sure_dk(dk, bos="—")
    assert program_mola_kilidi._kalan_yaz(10) == "1 dk"
