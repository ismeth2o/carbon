"""07-B2 / 09-B3: engel surerken kapanma (Cikis, Gorev Yoneticisi, cokme) sonraki acilista iz birakir. Qt'siz."""
import ast
from datetime import datetime
from pathlib import Path

import pytest

from core import kapanis_izi as ki
from database.db import Database
from database.migrations import migrate


class Saat:
    def __init__(self, t):
        self.t = int(t)

    def __call__(self):
        return self.t

    def ileri(self, sn):
        self.t += int(sn)


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "t.db")
    migrate(d)
    yield d
    d.conn.close()


def _an(*a):
    """Duvar saati +03 (uygulamanin sabit dilimi; OS saat dilimi ne olursa olsun)."""
    from core.gun import TR
    return int(datetime(*a, tzinfo=TR).timestamp())


def test_sema_ek_olarak_kayitli(db):
    tablolar = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"kapanis_izi_durum", "kapanis_kaydi"} <= tablolar
    from araclar.veri_birlestir import KURALLAR
    assert "kapanis_kaydi" in KURALLAR and "kapanis_izi_durum" in KURALLAR


def test_ilk_acilis_kayit_yok_ve_temiz_degil(db):
    s = Saat(_an(2026, 12, 11, 21, 0))
    iz = ki.KapanisIzi(db, saat=s)
    assert iz.acilis(["saatli"]) is None
    assert db.conn.execute("SELECT temiz FROM kapanis_izi_durum").fetchone()[0] == 0


def test_engel_surerken_zorla_kapanma_kaydedilir(db):
    s = Saat(_an(2026, 12, 11, 21, 0))
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis([])
    s.ileri(60 * 40)                     # 21:40 son canli, saatli engel suruyor
    iz.canli(["saatli", "oyun"])
    s.ileri(35 * 60)                     # Gorev Yoneticisi'nden kapatildi; 35 dk sonra yeniden acildi
    iz2 = ki.KapanisIzi(db, saat=s)
    k = iz2.acilis([])
    assert k["kapali_sn"] == 35 * 60 and k["engeller"] == ["oyun", "saatli"]
    assert k["nasil"] == ki.NASIL_BEKLENMEDIK
    assert k["kapanis_an"] == _an(2026, 12, 11, 21, 40)
    assert iz2.kayitlar()[0]["kapali_sn"] == 35 * 60
    metin = ki.kapanis_metni(k, simdi=_an(2026, 12, 12, 9, 0))
    assert metin == "Uygulama engel sürerken kapandı (dün 21:40) ve 35 dk kapalı kaldı."


def test_engel_yokken_kapanma_kayit_birakmaz(db):
    s = Saat(_an(2026, 12, 11, 21, 0))
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis([])
    iz.canli([])
    s.ileri(3600)
    assert ki.KapanisIzi(db, saat=s).acilis([]) is None
    iz.canli([])
    iz.cikis([])                          # normal cikis, engel yok
    s.ileri(3600)
    assert ki.KapanisIzi(db, saat=s).acilis([]) is None
    assert db.conn.execute("SELECT COUNT(*) FROM kapanis_kaydi").fetchone()[0] == 0


def test_engel_surerken_cikis_da_iz_birakir(db):
    s = Saat(_an(2026, 12, 12, 14, 0))
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis(["ders"])
    s.ileri(120)
    iz.cikis(["ders"])
    assert db.conn.execute("SELECT temiz FROM kapanis_izi_durum").fetchone()[0] == 1
    s.ileri(2 * 3600 + 5 * 60)
    k = ki.KapanisIzi(db, saat=s).acilis([])
    assert k["nasil"] == ki.NASIL_CIKIS and k["kapali_sn"] == 2 * 3600 + 5 * 60
    assert ki.kapanis_metni(k, simdi=s.t) == "Uygulama engel sürerken kapandı (bugün 14:02) ve 2 sa 5 dk kapalı kaldı."


def test_saat_geri_alinirsa_sure_eksiye_dusmez(db):
    s = Saat(_an(2026, 12, 12, 14, 0))
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis(["saatli"])
    s.ileri(-3 * 3600)
    k = ki.KapanisIzi(db, saat=s).acilis([])
    assert k["kapali_sn"] == 0


def test_en_fazla_50_kayit(db):
    s = Saat(_an(2026, 12, 1, 10, 0))
    for _ in range(ki.EN_FAZLA_KAYIT + 7):
        ki.KapanisIzi(db, saat=s).acilis(["oyun"])
        s.ileri(600)
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis([])
    assert db.conn.execute("SELECT COUNT(*) FROM kapanis_kaydi").fetchone()[0] == ki.EN_FAZLA_KAYIT
    assert len(iz.kayitlar()) == ki.EN_FAZLA_KAYIT


def test_bozuk_engel_metni_yok_sayilir(db):
    s = Saat(_an(2026, 12, 12, 10, 0))
    iz = ki.KapanisIzi(db, saat=s)
    iz.acilis([])
    db.conn.execute("UPDATE kapanis_izi_durum SET engeller = 'bozuk{'")
    db.conn.commit()
    assert ki.KapanisIzi(db, saat=s).acilis([]) is None


@pytest.mark.parametrize("sn,beklenen", [(30, "1 dk'dan az"), (35 * 60, "35 dk"), (3600, "1 sa"),
                                         (26 * 3600, "1 gün 2 sa"), (48 * 3600, "2 gün")])
def test_sure_metni(sn, beklenen):
    assert ki.sure_metni(sn) == beklenen


def test_gun_metni_tarih():
    assert ki.gun_metni(_an(2026, 12, 5, 9, 0), _an(2026, 12, 12, 9, 0)) == "5 Aralık"


class _Oyun:
    def __init__(self, aktif):
        self.motor = type("M", (), {"engel_aktif": lambda _s: aktif})()


class _Site:
    def __init__(self, aktif, nedenler):
        self._a, self._n = aktif, nedenler

    def engel_aktif(self):
        return self._a

    def nedenler(self):
        return self._n


def test_engelleri_topla():
    servis = {"oyun_engelleyici": _Oyun(True),
              "site_engeli": _Site(True, [{"kaynak": "ders"}, {"kaynak": "takvim"}, {"kaynak": "elle"}])}
    assert ki.engelleri_topla(servis.get) == ["ders", "oyun", "saatli", "site"]
    assert ki.engelleri_topla({"oyun_engelleyici": _Oyun(False), "site_engeli": _Site(False, [{"kaynak": "ders"}])}
                              .get) == []
    assert ki.engelleri_topla({}.get) == []

    class Bozuk:
        def engel_aktif(self):
            raise RuntimeError("x")
    assert ki.engelleri_topla({"site_engeli": Bozuk(), "oyun_engelleyici": _Oyun(True)}.get) == ["oyun"]

