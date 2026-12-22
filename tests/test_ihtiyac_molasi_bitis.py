"""Ihtiyac molasi bitince calisma kendiliginden SURMEZ.

Uc yol ayni kurala uyar: uygulama acikken sure dolarsa, molada bilgisayar uyursa, uygulama kapaliyken dolarsa
oturum duraklatilmis kalir; ceza yok. Calismayi yalniz varlik kaniti surdurur: Devam'a basmak ya da (kamera
duraklattiysa) kameranin kisiyi yeniden gormesi. Gercek DB'li test yoklugun net sureye ve mola odulune
sayilmadigini dogrular. Qt'siz.
"""
from datetime import datetime, timedelta, timezone

import pytest

from core import oturum_makinesi as om
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.mola_asim_servisi import MolaAsimServisi

TZ = timezone(timedelta(hours=3))


class Saat:
    def __init__(self):
        self.t = datetime(2026, 12, 16, 10, tzinfo=TZ).timestamp()
        self.m = 100.0

    def ilerle(self, sn, uyku=False):
        """uyku=True: duvar saati ilerler, uygulama yenilenmez (askiya alma boslugu)."""
        self.t += sn
        self.m += sn

    def dt(self):
        return datetime.fromtimestamp(self.t, TZ)


def _duz(etkiler):
    out = []
    for e in etkiler or ():
        out += _duz(e.etkiler) if isinstance(e, om.Grup) else [e]
    return out


def _resume(etkiler):
    return any(isinstance(e, om.WorkResume) for e in _duz(etkiler))


def _makine():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    m.durum.ders_id = 1
    m.baslat({"id": 7, "course_id": 1})
    m.yenile()
    m._ihtiyac_basladi(77, 1)
    m.yenile()
    return m, s


def _uygula_durum(etkiler, durum):
    for e in _duz(etkiler):
        if isinstance(e, om.DurumAyarla):
            for k, v in e.alanlar.items():
                setattr(durum, k, v)


def _ilerle_canli(m, s, sn):
    """Uygulama acik: her saniye yenilenir."""
    etkiler = []
    for _ in range(int(sn)):
        s.ilerle(1)
        etkiler += m.yenile()
    return etkiler


def test_acikken_dolunca_duraklatilmis_kalir_ve_sure_saymaz():
    m, s = _makine()
    e = _ilerle_canli(m, s, om.IHTIYAC_SURE_SN + 2)
    assert not _resume(e)
    assert m.durum.mod == om.DURAKLAMA and m.durum.elle_duraklatti
    assert om.EtiketGuncelle(om.IHTIYAC_BITTI_METNI) in _duz(e)
    assert not any(isinstance(x, om.CezaYaz) for x in _duz(e))
    g = m.durum.gecen_sn
    _ilerle_canli(m, s, 600)                       # kullanici 10 dk daha donmedi
    assert m.durum.gecen_sn == g
    assert m.durum.dugmeler()["devam"]
    e = m.devam()
    _uygula_durum(e, m.durum)
    assert _resume(e) and m.durum.mod == om.CALISMA


def test_molada_uyursa_uyanisda_yalniz_devam_surdurur():
    m, s = _makine()
    s.ilerle(3 * 3600, uyku=True)                  # yenileme yok: 3 saat uyku
    e = m.yenile()
    assert not _resume(e)
    assert m.durum.mod == om.DURAKLAMA and m.durum.elle_duraklatti
    assert om.EtiketGuncelle(om.UYKU_METNI) in _duz(e)
    assert not _resume(m.kamera("person_seen"))
    assert _resume(m.devam())


def test_molada_uyursa_kamera_bayragi_olsa_da_yalniz_devam():
    m, s = _makine()
    m.kamera("person_lost")
    s.ilerle(2 * 3600, uyku=True)
    m.yenile()
    assert m.durum.elle_duraklatti
    assert not _resume(m.kamera("person_seen"))


def test_kamera_kisiyi_kaybettiyse_donunce_kamera_surdurur():
    """Kamera yoklugu gordu: kisi geri gelince (varlik kaniti) calisma surer (eski davranis korunur)."""
    m, s = _makine()
    m.kamera("person_lost")
    e = _ilerle_canli(m, s, om.IHTIYAC_SURE_SN + 2)
    assert not _resume(e) and not m.durum.elle_duraklatti
    assert om.EtiketGuncelle(om.KAMERA_KISI_METNI) in _duz(e)
    assert _resume(m.kamera("person_seen"))


def test_kapaliyken_dolarsa_acilista_yalniz_devam_surdurur():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    kayit = {"mod": om.IHTIYAC, "ders_id": 1, "oturum_id": 7, "bitis_ts": s.t - 600, "planlanan_sn": 300,
             "ihtiyac_kaydi": 77, "bekleyen_iade": 0, "guncelleme_ts": s.t - 800}
    m.geri_yukle(kayit, {"id": 7, "course_id": 1})
    assert m.durum.mod == om.DURAKLAMA and m.durum.elle_duraklatti
    m.kamera("phone_seen")
    assert not _resume(m.kamera("phone_gone"))
    assert _resume(m.devam())


def test_erken_durdurma_oturumu_bitirir():
    """Ihtiyac molasinda Durdur oturumu bitirir (son calisma aninda); calisma kendiliginden surmez."""
    m, s = _makine()
    _ilerle_canli(m, s, 60)
    e = m.durdur()
    assert not _resume(e)
    duz = [x for g in e for x in (g.etkiler if isinstance(g, om.Grup) else [g])]
    assert any(isinstance(x, om.WorkStop) and x.son_calisma_aninda for x in duz)
    assert m.durum.mod == om.BOS or m.durum.ihtiyac_modu is False


# ----------------------------------------------------------------------------- gercek DB ile
@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 16, 10, tzinfo=TZ))
    sv = ServiceContainer(db, clock)
    cid = sv.courses.create("Mat", "#38bdf8")
    cid = cid["id"] if isinstance(cid, dict) else cid
    m = om.OturumMakinesi(saat=clock.now)
    servis = MolaAsimServisi(sv, m)
    m.durum.ders_id = cid
    yield sv, clock, m, servis
    db.close() if hasattr(db, "close") else None


def test_gercek_db_yokluk_net_sureye_ve_odule_sayilmaz(ortam):
    sv, clock, m, servis = ortam
    oturum = sv.work.start(m.durum.ders_id)
    servis.uygula(m.baslat(oturum))
    clock.advance(1800)                                    # 30 dk calisma
    servis.uygula(m.yenile())
    servis.uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.IHTIYAC
    bakiye = sv.breaks.balance(0)
    for _ in range(40):                                    # 5 dk mola + 35 dk yokluk, 1 dk'da bir yenileme
        clock.advance(60)
        servis.uygula(m.yenile())
    assert m.durum.mod == om.DURAKLAMA
    assert sv.work.compute_net_seconds(oturum["id"]) == 1800
    assert sv.breaks.balance(0) == bakiye
    servis.uygula(m.devam())
    for _ in range(10):
        clock.advance(60)
        servis.uygula(m.yenile())
    servis.uygula(m.durdur())
    assert sv.work.sessions.get(oturum["id"])["net_seconds"] == 2400
    assert sv.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0] == 0
