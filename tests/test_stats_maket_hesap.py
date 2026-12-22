"""Istatistikler "Maket" kipi saf geometrisi (Qt'siz): yansitma, cizim sirasi, isabet, golge."""
from ui.pages import stats_maket_hesap as mh


def test_golge_koyulastirir_ve_gecersizde_yedek():
    assert mh.golge("#FF8000", 0.5) == "#804000"
    assert mh.golge("#abc", 1.0) == "#AABBCC"
    assert mh.golge("bozuk", 0.5) == "#5A6072"
    assert mh.golge(None, 0.5) == "#5A6072"


def test_yerlesim_katman_kaydirmasi_alana_sigar():
    yer = mh.yerlesim(640, 340, 5)
    assert yer["L"] == 4 and yer["dx"] == mh.DX and yer["dy"] == mh.DY
    # en arka seridin sag kenari + ad payi genislige sigar; en arka tepe ust bosluktan asagida
    assert yer["x0"] + yer["plot_w"] + yer["L"] * yer["dx"] + mh.ETIKET_PAYI <= 640 + 1e-9
    assert yer["y0"] - yer["L"] * yer["dy"] - yer["plot_h"] >= mh.UST - 1e-9
    dar = mh.yerlesim(300, 340, 6)                     # dar alanda kaydirma kuculur, plot en az yarisi
    assert dar["dx"] < mh.DX and dar["plot_w"] >= (300 - mh.SOL - mh.ETIKET_PAYI) * 0.5 - 1e-9


def test_x_konumlari_uclarda():
    assert mh.x_konumlari(0, 10, 100) == []
    assert mh.x_konumlari(1, 10, 100) == [60.0]
    assert mh.x_konumlari(3, 10, 100) == [10.0, 60.0, 110.0]


def test_serit_yansitmasi_geri_ve_yukari():
    yer = {"x0": 10.0, "y0": 200.0, "plot_w": 100.0, "plot_h": 100.0, "dx": 26.0, "dy": 15.0, "L": 2}
    sc = mh.olcek([[0, 50, 100], [100, 0, 0]], yer["plot_h"])
    assert sc == 1.0
    on = mh.serit_noktalari([0, 50, 100], 0, yer, sc)
    arka = mh.serit_noktalari([0, 50, 100], 2, yer, sc)
    assert on == [(10.0, 200.0), (60.0, 150.0), (110.0, 100.0)]
    assert arka == [(62.0, 170.0), (112.0, 120.0), (162.0, 70.0)]   # (k*dx, -k*dy) = (52, -30)
    cok = mh.serit_cokgeni([0, 50, 100], 1, yer, sc)
    assert cok[0] == (36.0, 185.0) and cok[-1] == (136.0, 185.0) and len(cok) == 5
    taban = mh.taban_cokgeni(yer)
    assert taban[0] == (0.0, 208.0) and taban[2] == (172.0, 178.0)


def test_cizim_sirasi_ve_opaklik():
    assert mh.cizim_sirasi(4) == [3, 2, 1, 0]
    assert mh.cizim_sirasi(4, secili=2) == [3, 1, 0, 2]              # secili en ustte
    assert mh.cizim_sirasi(3, secili=9) == [2, 1, 0]
    assert mh.opaklik(1, None) == 1.0 and mh.opaklik(1, 1) == 1.0
    assert mh.opaklik(0, 1) == mh.SECILI_DISI_OPAKLIK


def test_isabet_nokta_dolgu_ve_bosluk():
    yer = {"x0": 10.0, "y0": 200.0, "plot_w": 100.0, "plot_h": 100.0, "dx": 26.0, "dy": 15.0, "L": 1}
    seriler = [[10, 80, 10], [10, 10, 100]]
    sc = mh.olcek(seriler, yer["plot_h"])
    assert mh.isabet((60.0, 120.0), seriler, yer, sc) == (0, 1)         # on seridin tepe noktasi
    assert mh.isabet((136.0, 85.0), seriler, yer, sc) == (1, 2)   # arka seridin tepe noktasi (110+26, 200-100-15)
    assert mh.isabet((58.0, 190.0), seriler, yer, sc) == (0, 1)         # on seridin dolgusu (en yakin x)
    assert mh.isabet((5.0, 20.0), seriler, yer, sc) is None
    # secili arka katman ustte cizilir: cakisan noktada once o bulunur
    ust_uste = [[50, 50, 50], [50, 50, 50]]
    yer0 = dict(yer, dx=0.0, dy=0.0)
    assert mh.isabet((60.0, 150.0), ust_uste, yer0, 1.0)[0] == 0
    assert mh.isabet((60.0, 150.0), ust_uste, yer0, 1.0, secili=1)[0] == 1


def test_icinde():
    kare = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert mh.icinde((5, 5), kare) and not mh.icinde((15, 5), kare)
