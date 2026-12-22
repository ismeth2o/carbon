"""Tur 3 bagimsiz inceleme (PC cekirdek, B1-B12) regresyon testleri.

Her test gercek ServiceContainer + OturumMakinesi + MolaAsimServisi ile (gecici DB, sahte saat) kullanicinin yasadigi
akisi surer; mola bakiyesi elle eklenmez, gercek calisma -> odul akisindan gelir (60 dk calisma = 10 dk mola).
Yeniden uretme betikleri: tur 3 raporu s1..s9.
"""
from datetime import datetime, timedelta, timezone

import pytest

from core import oturum_makinesi as om
from core.clock import Clock
from core.gun import mantiksal_gun_araligi
from database.db import Database, IslemBozuldu, IslemIcindeBetik
from database.migrations import GOCLER, G3_INDEKSLER, migrate, sema_surumu
from services.container import ServiceContainer
from services.mola_asim_servisi import MolaAsimServisi
from services.program_servisi import ProgramServisi

TZ = timezone(timedelta(hours=3))


def _t(gun, saat, dk=0):
    return datetime(2026, 12, gun, saat, dk, tzinfo=TZ)


class _Ortam:
    """Ana sayfanin cekirdegi: makine + yan etki servisi; ui() main_page._uygula ile ayni sira (uygula + kalici)."""

    def __init__(self, yol, an=None):
        self.db = Database(str(yol))
        migrate(self.db)
        self.clock = Clock()
        self.clock.set_fake(an or _t(19, 10))
        self.s = ServiceContainer(self.db, self.clock)
        self.cid = self.s.courses.create("Mat", "#fff")["id"]
        self.yeni_makine()

    def yeni_makine(self):
        self.m = om.OturumMakinesi(saat=self.clock.now)
        self.srv = MolaAsimServisi(self.s, self.m)
        self.m.durum.ders_id = self.cid

    def ui(self, etkiler):
        self.srv.uygula(etkiler)
        self.srv.kalici_senkron()

    def bekle(self, sn):
        for _ in range(int(sn)):
            self.clock.advance(1)
            self.ui(self.m.yenile())

    def baslat(self):
        o = self.s.work.start(self.cid)
        self.ui(self.m.baslat(o))
        return o

    def net_dk(self, sid):
        return self.s.work.compute_net_seconds(sid) / 60

    def yeniden_ac(self):
        """Surec olur, uygulama yeniden acilir (ayni DB)."""
        self.s = ServiceContainer(self.db, self.clock)
        self.yeni_makine()
        self.ui(self.m.geri_yukle(self.srv.aktif_durum_oku(), self.s.work.get_active(),
                                  self.srv.kapali_asim_ust_sinir_sn()))


@pytest.fixture
def o(tmp_path):
    ortam = _Ortam(tmp_path / "t3.db")
    yield ortam
    ortam.db.close()


# ============================================================ B1: Durdur molada/asimda/ihtiyacta oturumu bitirir
def _calis_ve_molaya_cik(o, dk=60):
    ot = o.baslat()
    o.bekle(dk * 60)
    o.ui(o.m.mola_kullan())
    assert o.m.durum.mod == om.MOLA
    return ot


def test_b1_asimda_durdur_oturumu_bitirir_calisma_surmez(o):
    ot = _calis_ve_molaya_cik(o)
    o.bekle(15 * 60)                                          # 10 dk mola + 5 dk asim
    assert o.m.durum.mod == om.ASIM
    o.ui(o.m.durdur())
    assert o.m.durum.mod == om.BOS and o.m.durum.aktif_oturum is None
    w = o.s.work.sessions.get(ot["id"])
    assert w["ended_at"] is not None and w["net_seconds"] == 3600
    assert w["ended_at"] == _t(19, 11).isoformat()           # son calisma aninda (mola basinda) biter
    o.bekle(3600)                                             # kullanici masadan kalkti: hicbir sey sayilmaz
    assert o.net_dk(ot["id"]) == 60 and o.s.work.get_active() is None
    cezalar = o.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0]
    assert cezalar == 1                                       # asim icin tek ceza


def test_b1_molada_durdur_iade_yazar_ve_oturumu_bitirir(o):
    ot = _calis_ve_molaya_cik(o)
    o.bekle(4 * 60)
    o.ui(o.m.durdur())
    assert o.m.durum.mod == om.BOS
    assert o.s.breaks.balance(0) == 6 * 60                    # kullanilmayan 6 dk geri verildi
    assert o.s.work.sessions.get(ot["id"])["net_seconds"] == 3600
    assert o.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0] == 0


def test_b1_ihtiyac_molasinda_durdur_oturumu_bitirir(o):
    ot = o.baslat()
    o.bekle(1800)
    o.ui(o.m.ihtiyac_kullan())
    assert o.m.durum.mod == om.IHTIYAC
    o.bekle(60)
    o.ui(o.m.durdur())
    assert o.m.durum.mod == om.BOS and o.s.work.get_active() is None
    assert o.s.work.sessions.get(ot["id"])["net_seconds"] == 1800


def test_b1_durdur_oturum_bitti_sinyali_verir(o):
    """Ana sayfa oturum sonu penceresini Sinyal('oturum_bitti') / aktif_oturum None ile acar."""
    _calis_ve_molaya_cik(o)
    etkiler = o.m.durdur()
    gruplar = [e for e in etkiler if isinstance(e, om.Grup)]
    sinyaller = [x for g in gruplar for x in g.etkiler if isinstance(x, om.Sinyal)]
    assert [x.ad for x in sinyaller] == ["oturum_bitti"]


def test_b1_devam_hala_derse_doner(o):
    """Molayi bitirip derse donmenin yolu Devam (degismedi)."""
    ot = _calis_ve_molaya_cik(o)
    o.bekle(12 * 60)
    o.ui(o.m.devam())
    assert o.m.durum.mod == om.CALISMA
    o.bekle(600)
    assert o.net_dk(ot["id"]) == 70


# ============================================================ B2: 04:00'u gecen oturumda "Gunu sifirla"
def test_b2_gece_oturumunda_gunu_sifirla_yetim_oturum_birakmaz(tmp_path):
    o = _Ortam(tmp_path / "b2.db", an=_t(19, 3))
    ot = o.baslat()
    o.srv.kalici_senkron(zorla=True)
    o.clock.set_fake(_t(19, 5))                               # kesintisiz, gun basi gecti
    o.ui(o.m.yenile())
    silinen = o.srv.bugunu_sil("2026-12-19")
    o.ui(o.m.gun_sifirlandi(silinen))
    assert o.m.durum.aktif_oturum is None
    assert o.s.work.get_active() is None                     # kayitta acik oturum kalmadi
    w = o.s.work.sessions.get(ot["id"])
    assert w["net_seconds"] == 2 * 3600                       # dunun oturumu silinmedi, su anda durduruldu
    assert o.s.work.start(o.cid)["id"] != ot["id"]            # Baslat kilitlenmez
    o.clock.set_fake(_t(19, 10))                              # yeniden acilista hayalet saat yazilmaz
    o.yeniden_ac()
    assert o.s.work.sessions.get(ot["id"])["net_seconds"] == 2 * 3600
    assert ProgramServisi.servislerden(o.s).gun_toplami("2026-12-18") == {o.cid: 7200}


def test_b2_gun_sifirlandi_silinmeyen_aktif_oturumu_unutmaz():
    m = om.OturumMakinesi(saat=lambda: _t(19, 10))
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    m.gun_sifirlandi([7])
    assert m.durum.aktif_oturum == {"id": 5, "course_id": 1}
    m.gun_sifirlandi([5])
    assert m.durum.aktif_oturum is None


# ============================================================ B3: yan panel Sifirla duraklatilmis oturumu surdurmez
def test_b3_sayac_sifirla_duraklatilmis_oturumu_surdurmez(o):
    ot = o.baslat()
    o.bekle(600)
    o.ui(o.m.duraklat())
    o.ui(o.m.sifirla())
    assert o.m.durum.mod == om.DURAKLAMA and o.m.durum.elle_duraklatti
    o.bekle(1800)
    assert o.net_dk(ot["id"]) == 10                           # yoklukta calisma sayilmadi
    assert round(o.m.durum.gecen_sn) == 600                   # ekran kayitla ayni


def test_b3_sayac_sifirla_calisirken_ekran_ile_kayit_ayrismaz(o):
    ot = o.baslat()
    o.bekle(600)
    o.ui(o.m.sifirla())
    o.bekle(600)
    assert o.net_dk(ot["id"]) == 20 and round(o.m.durum.gecen_sn) == 1200


def test_b3_sayac_sifirla_asimda_molayi_kapatip_derse_doner(o):
    ot = _calis_ve_molaya_cik(o)
    o.bekle(12 * 60)
    o.ui(o.m.sifirla())
    assert o.m.durum.mod == om.CALISMA
    assert o.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0] == 1
    o.bekle(60)
    assert o.net_dk(ot["id"]) == 61


# ============================================================ B4: Mola kullan suren parcanin odulunu sayar
def test_b4_kesintisiz_calisirken_mola_kullan_kazanilan_molayi_acar(o):
    o.baslat()
    o.bekle(3600)
    assert o.s.breaks.balance(0) == 0                         # odul henuz yazilmadi (parca acik)
    o.ui(o.m.mola_kullan())
    assert o.m.durum.mod == om.MOLA and o.m.kalan_sn() == 600


def test_b4_bakiye_yoksa_calisma_kaldigi_yerden_surer(o):
    ot = o.baslat()
    o.bekle(60)                                               # 60 sn -> 10 sn odul; once harcansin
    o.ui(o.m.mola_kullan())
    o.bekle(10)                                               # mola bitti -> asim
    o.ui(o.m.devam())
    o.bekle(30)                                               # 30 sn -> 5 sn odul
    o.s.breaks.use(0, o.s.breaks.balance(0) + 5)             # bakiye eksiye (borc)
    o.ui(o.m.mola_kullan())
    assert o.m.durum.mod == om.CALISMA
    acik = o.s.work.timeline.get_open_for_session(ot["id"])
    assert acik["event_type"] == "work"                       # kayit da calisiyor
    o.bekle(60)
    assert o.net_dk(ot["id"]) == 2.5


# ============================================================ B5: Gunluk ve Takvim ayni mola sayilari
def test_b5_gunluk_takvim_ve_ana_sayfa_ayni_mola_sayilari(o):
    from services.calendar_adapter import CalendarAdapter
    from ui.pages.ana.yan_panel import bugun_ozeti_oku
    _calis_ve_molaya_cik(o)                                   # 10 dk kazanildi, 10 dk mola
    o.bekle(15 * 60)                                          # 5 dk asim (x2 = 10 dk ceza)
    o.ui(o.m.devam())
    gun = "2026-12-19"
    g = o.s.daily_log.get_daily_summary(gun)
    t = CalendarAdapter(o.s).get_breaks_for_date(gun)
    _, ana = bugun_ozeti_oku(o.db, gun, o.s.settings)
    assert g["break_used_seconds"] == ana == 600              # ceza kullanilan molaya eklenmez
    assert t["used_minutes"] == 10 and t["penalty_minutes"] == 10
    assert g["penalty_seconds"] == 600 and g["break_earned_seconds"] == 600 and t["earned_minutes"] == 10


def test_b5_siniflama_kurallari():
    from services.mola_siniflama import sinifla
    oz = sinifla([(600, "work"), (-600, "planned_break"), (120, "break_refund"), (-300, "penalty"),
                  (-100, "odul_iptal"), (50, "odul_geri"), (None, "work"), (30, "penalty_clear")])
    assert (oz.kazanilan, oz.kullanilan, oz.ceza) == (580, 480, 300)


# ============================================================ B6: saatlik grafik duraklama saatlerini doldurmaz
def test_b6_saatlik_dagilim_calisma_araliklarindan(o):
    from services.stats_grafik_veri import saatlik_dakika
    o.clock.set_fake(_t(19, 10))
    ot = o.s.work.start(o.cid)
    o.clock.advance(3600); o.s.work.pause(ot["id"])          # 10-11 calisma
    o.clock.advance(3 * 3600); o.s.work.resume(ot["id"])     # 11-14 duraklama
    o.clock.advance(3600); o.s.work.stop(ot["id"])           # 14-15 calisma
    r = saatlik_dakika(o.db, *mantiksal_gun_araligi("2026-12-19"))
    assert {h: round(v / 60) for h, v in enumerate(r["toplam"]) if v} == {10: 60, 14: 60}
    assert round(sum(r["toplam"])) == 7200


def test_b6_olaysiz_eski_kayitta_eski_yaklasim(o):
    from services.stats_grafik_veri import saatleri_dagit
    d = saatleri_dagit("2026-12-19T10:00:00+03:00", "2026-12-19T12:00:00+03:00", 3600)
    assert [round(x) for x in d[10:12]] == [1800, 1800]
    d = saatleri_dagit("2026-12-19T10:00:00+03:00", "2026-12-19T12:00:00+03:00", 3600,
                       araliklar=[("2026-12-19T11:00:00+03:00", "2026-12-19T11:30:00+03:00")])
    assert round(d[11]) == 3600 and round(sum(d)) == 3600


def test_b6_telefona_giden_saatlik_veri_ayni_sekil(o):
    from core.durum_api import DurumAPI
    ot = o.s.work.start(o.cid)
    o.clock.advance(1800); o.s.work.pause(ot["id"])
    o.clock.advance(7200); o.s.work.resume(ot["id"])
    o.clock.advance(1800); o.s.work.stop(ot["id"])
    api = DurumAPI(o.s)
    [g] = [x for x in api.gecmis_gunleri(bas="2026-12-19", adet=1)["gunler"] if x["g"] == "2026-12-19"]
    assert len(g["saatlik_sn"]) == 24 and round(sum(g["saatlik_sn"])) == 3600
    assert round(g["saatlik_sn"][11]) == 0                    # 10:30-12:30 duraklama


# ============================================================ B7: iade/ceza ve durum kaydi tek islemde
def test_b7_iade_sonrasi_cokme_ayni_molayi_geri_getirmez(o):
    _calis_ve_molaya_cik(o)
    o.bekle(120)
    o.srv.uygula(o.m.devam())                                 # iade yazildi; kalici_senkron'dan ONCE surec olur
    assert o.s.breaks.balance(0) == 480
    o.yeniden_ac()
    assert o.m.durum.mod != om.MOLA
    o.ui(o.m.devam())
    assert o.s.breaks.balance(0) == 480                       # iade ikinci kez yazilmadi


def test_b7_ceza_sonrasi_cokme_asimi_yeniden_cezalandirmaz(o):
    _calis_ve_molaya_cik(o)
    o.bekle(15 * 60)
    o.srv.uygula(o.m.devam())                                 # ceza yazildi, kalici_senkron yok
    o.yeniden_ac()
    assert o.m.durum.mod != om.ASIM
    o.ui(o.m.devam())
    assert o.db.conn.execute("SELECT COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()[0] == 1


def test_b7_ceza_anahtari_sinirlanan_bitisten_bagimsiz(o):
    """Yeniden acilista asim_bitisini_sinirla bitis_ts'i degistirse de anahtar asil mola bitisine bagli kalir."""
    _calis_ve_molaya_cik(o)
    o.bekle(11 * 60)                                          # 1 dk asim
    asil = o.m.durum.asim_anahtar_ts
    assert asil is not None
    o.clock.advance(3600)                                     # uygulama kapali 1 sa (asim 15 dk ile sinirlanir)
    o.yeniden_ac()
    assert o.m.durum.mod == om.ASIM and o.m.durum.asim_anahtar_ts == asil
    assert o.m.durum.bitis_ts != asil
    cezalar = [e for e in o.m.asim_cezasi() if isinstance(e, om.CezaYaz)]
    assert cezalar[0].anahtar == f"asim:{o.cid}:{int(round(asil * 1000))}"


def test_b7_durum_yazilamazsa_iade_yine_yazilir(o, monkeypatch):
    _calis_ve_molaya_cik(o)
    o.bekle(120)

    def bozuk(*a, **k):
        raise RuntimeError("disk dolu")
    monkeypatch.setattr(o.srv._depo(), "yaz", bozuk)
    o.srv.uygula(o.m.devam())
    assert o.s.breaks.balance(0) == 480 and o.m.durum.bekleyen_iade == 0


# ============================================================ B8: ileri saatle acilista gelecek tarihli oturumlar
def test_b8_ileri_saatle_yazilan_oturum_hedefe_sayilmaz(tmp_path):
    o = _Ortam(tmp_path / "b8.db", an=_t(19, 9))
    prg = ProgramServisi.servislerden(o.s)
    prg.sablon_kaydet({(g, o.cid): 120 for g in range(7)}, "2026-12-14")
    o.clock.set_fake(_t(20, 9))                               # saat 1 gun ileri, uygulama acilir
    s1 = ServiceContainer(o.db, o.clock)
    ot = s1.work.start(o.cid)
    o.clock.advance(7200)
    s1.work.stop(ot["id"])
    assert s1.breaks.balance(0) == 1200
    o.clock.set_fake(_t(19, 11))                              # saat duzeltildi, yeniden acilis
    s2 = ServiceContainer(o.db, o.clock)
    assert ProgramServisi.servislerden(s2).gun_toplami("2026-12-20") == {}
    assert s2.oturum_meta.get(ot["id"])["yoksay"] == 1
    assert s2.breaks.balance(0) == 0                          # odul geri alindi
    bildirimler = s2.notifications.list_all()
    assert any(b["notif_type"] == "gelecek_oturum" for b in bildirimler)
    o.clock.set_fake(_t(20, 9))                               # 20 Aralik gercekten geldi: ilerleme bos
    s3 = ServiceContainer(o.db, o.clock)
    assert ProgramServisi.servislerden(s3).ilerleme("2026-12-20").get("yuzde") == 0


def test_b8_kucuk_saat_duzeltmesi_oturumu_isaretlemez(o):
    ot = o.s.work.start(o.cid)
    o.clock.advance(600)
    o.s.work.stop(ot["id"])
    o.clock.set_fake(_t(19, 10, 9))                           # NTP 1 dk geri aldi
    s2 = ServiceContainer(o.db, o.clock)
    assert (s2.oturum_meta.get(ot["id"]) or {}).get("yoksay") in (None, 0)


# ============================================================ B9: islem icinde executescript reddedilir
def test_b9_islem_icinde_executescript_reddedilir_ve_geri_alinir(tmp_path):
    db = Database(str(tmp_path / "b9.db"))
    migrate(db)
    with pytest.raises(IslemIcindeBetik):
        with db.islem():
            db.conn.execute("INSERT INTO app_settings(key, value) VALUES ('a', '1')")
            db.conn.executescript("CREATE TABLE IF NOT EXISTS x(i INTEGER);")
    assert db.fetch_one("SELECT * FROM app_settings WHERE key='a'") is None
    with pytest.raises(IslemBozuldu):
        with db.islem():
            db.conn.execute("INSERT INTO app_settings(key, value) VALUES ('b', '1')")
            db.conn.cursor().executescript("SELECT 1;")
    assert db.fetch_one("SELECT * FROM app_settings WHERE key='b'") is None


def test_b9_sema_uygula_islemi_bolmez(tmp_path):
    from database.sema_kur import ifadeler, sema_uygula
    db = Database(str(tmp_path / "b9b.db"))
    migrate(db)
    with pytest.raises(RuntimeError):
        with db.islem():
            db.conn.execute("INSERT INTO app_settings(key, value) VALUES ('c', '1')")
            sema_uygula(db.conn, "CREATE TABLE IF NOT EXISTS y(i INTEGER);\nCREATE INDEX IF NOT EXISTS iy ON y(i);")
            raise RuntimeError("islem ortasinda hata")
    assert db.fetch_one("SELECT * FROM app_settings WHERE key='c'") is None
    assert len(ifadeler("CREATE TRIGGER t AFTER INSERT ON y BEGIN SELECT 1; SELECT 2; END;\nSELECT 3;")) == 2


def test_b9_servis_tablo_kurulumu_islem_icinde_calisir(tmp_path):
    """Ilk kullanimda tablo hazirlayan servis (hedef) bir islemin icinde cagrilsa da islemi commit etmez."""
    from services.hedef_servisi import HedefServisi
    db = Database(str(tmp_path / "b9c.db"))
    migrate(db)
    h = HedefServisi(db)
    with pytest.raises(RuntimeError):
        with db.islem():
            db.conn.execute("INSERT INTO app_settings(key, value) VALUES ('d', '1')")
            h._hazirla()
            raise RuntimeError("hata")
    assert db.fetch_one("SELECT * FROM app_settings WHERE key='d'") is None


# ============================================================ B10: indeksler surumlu gocle
def test_b10_indeksler_goc_ile_eklenir(tmp_path):
    db = Database(str(tmp_path / "b10.db"))
    db.conn.executescript("CREATE TABLE timeline_events(id INTEGER PRIMARY KEY, session_id INTEGER);"
                          "CREATE TABLE aktif_durum(id INTEGER PRIMARY KEY, mod TEXT);")
    db.conn.execute("PRAGMA user_version = 2")
    db.conn.commit()
    migrate(db)
    from database.schema import SCHEMA_VERSION
    assert sema_surumu(db) == GOCLER[-1][0] == SCHEMA_VERSION
    adlar = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert {ad for ad, _ in G3_INDEKSLER} <= adlar
    assert "asim_anahtar_ts" in {r[1] for r in db.conn.execute("PRAGMA table_info(aktif_durum)")}
    plan = " ".join(str(tuple(r)) for r in db.conn.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM timeline_events WHERE session_id = 1"))
    assert "idx_timeline_session" in plan


# ============================================================ B12: eski dilimsiz acik olay
def test_b12_dilimsiz_eski_acik_olay_typeerror_atmaz(o):
    sid = o.s.work.sessions.create(o.cid, started_at="2026-12-19T09:00:00")
    o.s.work.timeline.open_event(sid, "2026-12-19T09:00:00", "work", o.cid)
    assert o.s.work.compute_net_seconds(sid) == 3600          # 10:00 (+03) - 09:00 (dilimsiz = +03)
    o.s.work.stop(sid)
    assert o.s.work.sessions.get(sid)["net_seconds"] == 3600


# ============================================================ bakim: genel API (servisler arasi ozel cagri yok)
def test_genel_api(o):
    ot = o.s.work.start(o.cid)
    assert o.s.work.gecmis_gune_ait_mi(o.s.work.sessions.get(ot["id"])) is False
    o.clock.advance(600)
    kapanan = o.s.work.son_calisma_aninda_kapat(ot["id"])
    assert kapanan["net_seconds"] == 600
    prg = ProgramServisi.servislerden(o.s)
    assert prg.gun_toplami("2026-12-19") == {o.cid: 600}
