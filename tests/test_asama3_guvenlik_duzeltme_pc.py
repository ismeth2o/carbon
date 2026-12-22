"""Asama 3 guvenlik duzeltmesi (PC): G11-1 ve G11-3 birim testleri.

G11-1: gunu kalici yuksek suyun gununden ONCE kalan acil kaydi pencereleri durdurmaz ve telefona `acil.gun` olarak
gitmez; yuksek su site engeli yenilemesinde (aktif) de yazilir. G11-3: veri_birlestir saat_yuksek_su'da iki taraftan
buyugu alir. Sahte duvar + monotonik saat, gecici DB; gercek derslik.db'ye dokunulmaz.
"""
import sqlite3
from datetime import datetime, timedelta, timezone

from araclar import veri_birlestir as vb
from core import guvenli_saat as gs
from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
HER_GUN = [[g, 1020, 1140] for g in range(7)]           # her gun 17:00-19:00


def an(g, sa, dk=0):
    return int(datetime(2026, 12, g, sa, dk, tzinfo=TZ).timestamp())


class Saat:
    def __init__(self, t):
        self.t, self.m = float(t), 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn


class DB:
    def __init__(self, yol):
        self.conn = sqlite3.connect(str(yol))


def servis(yol, s):
    """Yeni servis = uygulama (yeniden) acildi (monotonik taban o anki duvar)."""
    return tk.TakvimEngelServisi(DB(yol), saat=lambda: s.t, iki_saat=gs.IkiSaat(duvar=lambda: s.t, monoton=lambda: s.m))


def test_g11_1_acil_gunune_geri_alinan_saat_engeli_kaldirmaz(tmp_path):
    yol = tmp_path / "d.db"
    s = Saat(an(8, 9))
    srv = servis(yol, s)
    srv.duzenle(HER_GUN)
    s.ilerle(an(9, 17, 30) - s.t)
    assert srv.acil_kullan("pc")["tamam"] and srv.aktif() is None
    assert tk.telefon_nesnesi(srv.ozet(), True)["acil"]["gun"] == "2026-12-09"    # acil gunu: telefona gider
    s.ilerle(an(10, 17, 30) - s.t)
    assert srv.aktif() is not None                    # yalniz site engeli yenilemesi: yuksek su da ilerler
    assert tk.gun_indeksi(srv.yuksek_su()) == tk.gun_indeksi(an(10, 12))
    s.t = an(9, 17, 30)                               # saat acil gunune geri + yeniden acilis
    srv = servis(yol, s)
    assert srv.aktif() is not None and srv.acil_gunleri() == frozenset()
    o = srv.ozet()
    assert not o["acil_bugun"] and o["aktif"]
    assert tk.telefon_nesnesi(o, True)["acil"]["gun"] is None          # telefona gecmis acil gunu gitmez
    assert srv.acil_kullan("pc")["kod"] == tk.HAK_YOK                  # ikinci hak da yok
    s.t = an(10, 19, 1)                               # saat duzeldi: pencere normal biter (kalici kilit yok)
    assert servis(yol, s).aktif() is None


def test_g11_1_acil_gunu_kendi_gununde_yeniden_acilista_surer(tmp_path):
    yol = tmp_path / "d.db"
    s = Saat(an(9, 17))
    srv = servis(yol, s)
    srv.duzenle(HER_GUN)
    s.ilerle(1800)
    assert srv.acil_kullan("pc")["tamam"]
    s.ilerle(600)
    assert servis(yol, s).aktif() is None and servis(yol, s).acil_gunleri() == {tk.gun_indeksi(an(9, 12))}


def _yuksek_su_db(yol, deger):
    c = sqlite3.connect(str(yol))
    from database.ekler.guvenli_saat import SEMA
    c.executescript(SEMA)
    if deger is not None:
        c.execute("INSERT INTO saat_yuksek_su(anahtar, deger, guncelleme) VALUES ('takvim_engel', ?, 'x')", (deger,))
    c.commit()
    c.close()


def _deger(yol):
    c = sqlite3.connect(str(yol))
    try:
        return c.execute("SELECT deger FROM saat_yuksek_su WHERE anahtar = 'takvim_engel'").fetchone()[0]
    finally:
        c.close()


def test_g11_3_birlestirme_yuksek_suyu_buyukten_alir(tmp_path):
    for i, (a, k, beklenen) in enumerate([(200, 100, 200), (100, 200, 200), (300, None, 300), ("bozuk", 50, 50)]):
        ana, kopya, cikti = tmp_path / f"a{i}.db", tmp_path / f"k{i}.db", tmp_path / f"c{i}.db"
        _yuksek_su_db(ana, a)
        _yuksek_su_db(kopya, k)
        vb.birlestir(ana, kopya, cikti)
        assert _deger(cikti) == beklenen
    assert vb.KURALLAR["saat_yuksek_su"]["tur"] == vb.EN_BUYUK


def test_kontrol_son_mesru_acil_ertesi_gun_ve_kapali_gece_sonrasi_calisir(tmp_path):
    """Kontrol son: G11-1 esigi mesru kullanimi bozmaz. Carsamba acil; PC gece kapali, Persembe yeniden acilis: yeni
    hak var, Persembe pencereleri durur ve telefona Persembe gider; Cuma kendiliginden doner (kalici kilit yok)."""
    yol = tmp_path / "d.db"
    s = Saat(an(9, 17))
    srv = servis(yol, s)
    srv.duzenle(HER_GUN)
    s.ilerle(1800)
    assert srv.acil_kullan("pc")["tamam"] and srv.aktif() is None
    s.ilerle(an(10, 17, 30) - s.t)                    # PC gece kapali kaldi, Persembe acildi
    srv = servis(yol, s)
    assert srv.aktif() is not None and srv.acil_durumu()["kalan"] == 1
    assert srv.acil_kullan("pc")["tamam"] and srv.aktif() is None
    o = srv.ozet()
    assert o["acil_bugun"] and tk.telefon_nesnesi(o, True)["acil"]["gun"] == "2026-12-10"
    assert servis(yol, s).aktif() is None             # ayni gun yeniden acilista da surer
    s.ilerle(an(11, 17, 30) - s.t)                    # Cuma: pencere normal, hak yenilendi
    srv = servis(yol, s)
    assert srv.aktif() is not None and srv.acil_durumu()["kalan"] == 1


def test_kontrol_son_gece_yarisi_kucuk_geri_duzeltme_bugunun_acilini_bozmaz(tmp_path):
    """Yuksek su duvardan bir dakika ileride (NTP geri duzeltmesi) gece yarisindan hemen sonra: o gunun acili durdurur."""
    yol = tmp_path / "d.db"
    s = Saat(an(9, 23, 59))
    srv = servis(yol, s)
    srv.duzenle([[g, 0, 60] for g in range(7)])       # her gun 00:00-01:00
    s.ilerle(an(10, 0, 3) - s.t)
    assert srv.aktif() is not None and srv.acil_kullan("pc")["tamam"]
    s.t -= 60                                         # duvar 00:02, yuksek su 00:03 civari
    srv = servis(yol, s)
    assert srv.aktif() is None and tk.gun_indeksi(an(10, 0, 3)) in srv.acil_gunleri()
