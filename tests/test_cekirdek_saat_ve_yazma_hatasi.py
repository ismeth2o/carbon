"""Saat degisimi + uyku ve veritabani yazma hatasi birlesimleri (22 Aralik bagimsiz cekirdek incelemesi).

Sahte duvar + monotonik saat, gecici SQLite; gercek derslik.db'ye dokunulmaz.
"""
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core import ayar_gevsetme as ag
from core import guvenli_saat as gs
from core import oturum_makinesi as om
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.mola_asim_servisi import MolaAsimServisi

TZ = timezone(timedelta(hours=3))


class Saat:
    _fake = None                                # gercek saat gibi davranir

    def __init__(self, bas):
        self.t, self.m = bas.timestamp(), 1000.0

    def now(self):
        return datetime.fromtimestamp(self.t, TZ)

    def now_iso(self):
        return self.now().isoformat()


class Dunya:
    def __init__(self, yol, bas=datetime(2026, 12, 14, 10, 0, tzinfo=TZ)):
        self.saat = Saat(bas)
        self.db = Database(str(yol))
        migrate(self.db)
        self.s = ServiceContainer(self.db, self.saat)
        self.s.work._monoton = lambda: self.saat.m
        self.m = om.OturumMakinesi(saat=self.saat.now, monoton=lambda: self.saat.m)
        self.mas = MolaAsimServisi(self.s, self.m)
        self.ders = self.s.courses.create("Mat", "#112233")["id"]
        self.u(self.m.yenile())

    def u(self, etkiler):
        self.mas.uygula(etkiler)
        self.mas.kalici_senkron()

    def baslat(self):
        self.m.durum.ders_id = self.ders
        self.u(self.m.baslat(self.s.work.start(self.ders)))

    def gec(self, sn, adim=10):
        while sn > 0:
            x = min(sn, adim)
            self.saat.t += x
            self.saat.m += x
            self.u(self.m.yenile())
            sn -= x

    def uyu(self, sn):
        self.gec(sn, adim=sn)

    def net(self):
        return self.db.conn.execute("SELECT SUM(net_seconds) FROM work_sessions").fetchone()[0]

    def bakiye(self):
        return self.s.breaks.balance(0)


@pytest.fixture
def d(tmp_path):
    x = Dunya(tmp_path / "s.db")
    yield x
    x.db.close()


def _bir_kez_kilitli(nesne, ad, kez=1):
    asil, n = getattr(nesne, ad), []

    def f(*a, **k):
        if len(n) < kez:
            n.append(1)
            raise sqlite3.OperationalError("database is locked")
        return asil(*a, **k)
    setattr(nesne, ad, f)


@pytest.mark.parametrize("oynama", [0, -600, -3600, -28800, 3600])
def test_saat_oynayinca_uyku_calisma_sayilmaz(d, oynama):
    d.gec(30)
    d.saat.t += oynama
    d.gec(10)
    d.baslat()
    d.gec(600)
    d.uyu(2 * 3600)
    d.u(d.m.durdur())
    assert (d.net(), d.bakiye()) == (600, 100)


def test_saat_geri_alininca_azami_parca_siniri_dogru_anda(d):
    d.gec(30)
    d.saat.t -= 3600
    d.gec(10)
    d.baslat()
    d.gec(4 * 3600 + 1800, adim=50)
    d.u(d.m.durdur())
    assert d.net() == 4 * 3600


@pytest.mark.parametrize("kez", [1, 4])
def test_uykuda_duraklatma_yazilamazsa_uyku_calisma_olmaz(d, kez):
    d.baslat()
    d.gec(600)
    _bir_kez_kilitli(d.s.work.timeline, "close_event", kez)
    d.uyu(3 * 3600)
    for _ in range(5):                          # zamanlayici yeniden dener; kullanici hala masada degil
        d.gec(10)
    d.u(d.m.devam())
    d.gec(60)
    d.u(d.m.durdur())
    assert (d.net(), d.bakiye()) == (660, 110)


def test_devam_bekleyen_duraklatmayi_once_yazar(d):
    d.baslat()
    d.gec(600)
    _bir_kez_kilitli(d.s.work.timeline, "close_event", 2)      # duraklatma + ilk zamanlayici denemesi
    d.uyu(3 * 3600)
    d.u(d.m.devam())
    d.gec(60)
    d.u(d.m.durdur())
    assert d.net() == 660


def test_devam_da_yazilamazsa_calisma_surer(d):
    d.baslat()
    d.gec(600)
    d.u(d.m.kamera("person_lost"))
    d.gec(100)
    _bir_kez_kilitli(d.s.work.timeline, "close_event", 1)
    d.u(d.m.kamera("person_seen"))              # makine surer; kayit yazilamadi
    d.u(d.m.kamera("person_lost"))
    d.gec(3600)
    d.u(d.m.durdur())
    assert d.net() <= 600 + 100                 # yokluk calisma sayilmaz


def test_kamera_duraklatmasi_yazilamazsa_yokluk_calisma_olmaz(d):
    d.baslat()
    d.gec(600)
    _bir_kez_kilitli(d.s.work.timeline, "close_event")
    d.u(d.m.kamera("person_lost"))
    d.gec(3600)
    d.u(d.m.kamera("person_seen"))
    d.gec(60)
    d.u(d.m.durdur())
    assert d.net() == 660


def test_mola_kullanda_duraklatma_yazilamazsa_yokluk_calisma_olmaz(d):
    d.baslat()
    d.gec(600)
    _bir_kez_kilitli(d.s.work.timeline, "close_event")
    d.u(d.m.mola_kullan())
    d.gec(3600)
    d.u(d.m.devam())
    d.gec(60)
    d.u(d.m.durdur())
    assert (d.net(), d.bakiye()) == (660, 110)


@pytest.mark.parametrize("ilk_hata", ["surdurme", "ikisi"])
def test_surdurme_yazilamazsa_gercek_calisma_kaybolmaz(d, ilk_hata):
    d.baslat()
    d.gec(600)
    if ilk_hata == "ikisi":
        _bir_kez_kilitli(d.s.work.timeline, "close_event", 3)      # duraklatma, zamanlayici, surdurme
        d.u(d.m.kamera("person_lost"))
    else:
        d.u(d.m.kamera("person_lost"))
        d.gec(100)
        _bir_kez_kilitli(d.s.work.timeline, "close_event")
    d.u(d.m.kamera("person_seen"))
    d.gec(3600)
    d.u(d.m.durdur())
    assert 4180 <= d.net() <= 4200


def test_geri_alinan_duraklatma_oturumun_izini_silmez(d):
    d.baslat()
    d.gec(600)
    sid = d.m.durum.aktif_oturum["id"]
    _bir_kez_kilitli(d.s.work.timeline, "open_event")
    d.u(d.m.duraklat())
    assert not d.m.durum.duraklatildi and sid in d.s.work._canli
    d.saat.t += 5 * 3600                        # saat hilesi siniri hala calisiyor
    assert d.s.work.compute_net_seconds(sid) == 600


class _CommitHatali:
    """Baglanti vekili: ilk `n` commit 'disk full' atar."""
    def __init__(self, c, n):
        self.__dict__.update(c=c, n=n)

    def commit(self):
        if self.n > 0:
            self.__dict__["n"] -= 1
            raise sqlite3.OperationalError("database or disk is full")
        self.c.commit()

    def __getattr__(self, a):
        return getattr(self.c, a)

    def __setattr__(self, a, v):
        setattr(self.c, a, v)


def test_commit_hatasinda_iade_bir_kez_yazilir(d):
    d.baslat()
    d.gec(3600)
    d.u(d.m.mola_kullan())
    d.gec(100)
    d.db._c = _CommitHatali(d.db._c, 2)
    d.u(d.m.devam())
    d.gec(30)
    assert d.m.durum.bekleyen_iade == 500 and d.bakiye() == 0      # beklemede: yarim islem sessizce yazilmadi
    d.u(d.m.iade())
    iadeler = [r[0] for r in d.db.conn.execute(
        "SELECT amount_seconds FROM break_movements WHERE reason = 'break_refund'")]
    assert iadeler == [500] and d.m.durum.bekleyen_iade == 0
    d.db._c = d.db._c.c


def test_commit_hatasi_islemi_geri_alir(d):
    d.db._c = _CommitHatali(d.db._c, 1)
    with pytest.raises(sqlite3.OperationalError):
        with d.db.islem() as c:
            c.execute("INSERT INTO courses(name, color) VALUES ('Yarım', '#000000')")
    with d.db.islem():
        pass
    assert d.db.conn.execute("SELECT COUNT(*) FROM courses WHERE name = 'Yarım'").fetchone()[0] == 0
    d.db._c = d.db._c.c


# ---- ertelenen hedef dususu
@pytest.fixture
def iki_saat(d, monkeypatch):
    monkeypatch.setattr(gs, "_varsayilan", gs.IkiSaat(duvar=lambda: d.saat.t, monoton=lambda: d.saat.m))
    return d


def test_saat_ileri_alip_geri_alarak_hedef_ayni_gun_dusurulemez(iki_saat):
    d = iki_saat
    h = d.s.daily_log.hedef
    h.elle_hedef_ayarla(300)
    h.elle_hedef_ayarla(60)
    d.saat.t += 86400
    h.etkin_hedef()
    d.saat.t -= 86400
    assert h.etkin_hedef() == 300 and h.elle_hedef_bekleyen()["dk"] == 60
    d.saat.t += 86400
    d.saat.m += 86400                           # gercekten bir gun gecti
    assert h.etkin_hedef() == 60


def test_saat_geri_alinip_istenen_dusus_bugun_gecerli_olmaz(iki_saat):
    d = iki_saat
    h = d.s.daily_log.hedef
    h.elle_hedef_ayarla(300)
    d.saat.t -= 2 * 86400
    h.etkin_hedef()
    h.elle_hedef_ayarla(60)
    d.saat.t += 2 * 86400
    assert h.etkin_hedef() == 300


def test_diger_gevsetmeler_de_iki_saate_bakar(iki_saat):
    d = iki_saat
    st = d.s.settings
    st.set("break.need_break_daily_quota", 2)
    assert ag.degistir(st, "break.need_break_daily_quota", 5).durum == ag.ERTELENDI
    d.saat.t += 2 * 86400
    assert int(ag.etkin_deger(st, "break.need_break_daily_quota")) == 2
    d.saat.m += 2 * 86400
    assert int(ag.etkin_deger(st, "break.need_break_daily_quota")) == 5


@pytest.mark.parametrize("ileri,geri", [(20000, 0), (20000, 20000), (0, 7200)])
def test_saat_geri_alinip_yeniden_baslayinca_calisma_kaybolmaz(d, ileri, geri):
    d.saat.t += ileri
    d.gec(30)
    d.baslat()
    d.gec(1200)
    d.saat.t -= geri
    d.gec(60)
    d.saat.t += 60                              # uygulama kapali
    d.saat.m = 5.0                              # yeni surec: monotonik sayac bastan
    d.s = ServiceContainer(d.db, d.saat)
    d.s.work._monoton = lambda: d.saat.m
    d.m = om.OturumMakinesi(saat=d.saat.now, monoton=lambda: d.saat.m)
    d.mas = MolaAsimServisi(d.s, d.m)
    d.u(d.m.geri_yukle(d.mas.aktif_durum_oku(), d.s.work.get_active()))
    d.gec(30)
    d.u(d.m.durdur())
    assert 1200 <= d.net() <= 1260
