"""Tur 2 bagimsiz inceleme (PC cekirdek) regresyon testleri: gun siniri, saat geri alma, iki saat, tek islem.

Bulgu 1: duraklatilip gun basi (04:00) gectikten sonra Devam ile surdurulen oturum eski gune yazilmaz: eski oturum son
         calisma aninda kapanir, ayni derste yeni oturum baslar; her parca basladigi gune sayilir. Kesintisiz gece
         calismasi kurali (onceki gun) korunur.
Bulgu 3: calisirken saat geri alinirsa parca 0 sayilmaz (monotonik gecen sure), mola odulu de verilir.
Bulgu 4: IkiSaat okumalar arasinda azar azar ileri alinan saati izlemez.
Bulgu 9: cok adimli yazmalar tek islemde (islem ortasinda hata -> hicbiri yazilmaz).
Qt'siz, gecici DB.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from core import oturum_makinesi as om
from core.clock import Clock
from database.db import Database, IslemBozuldu
from database.migrations import migrate
from services.break_service import BreakService
from services.container import ServiceContainer
from services.course_service import CourseService
from services.mola_asim_servisi import MolaAsimServisi
from services.program_servisi import ProgramServisi
from services.work_service import WorkService
from settings.manager import SettingsManager

TZ = timezone(timedelta(hours=3))


def _t(gun, saat, dk=0):
    return datetime(2026, 12, gun, saat, dk, tzinfo=TZ)


@pytest.fixture
def s(tmp_path):
    db = Database(str(tmp_path / "c.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(_t(18, 20))
    sv = ServiceContainer(db, clock)
    c = sv.courses.create("Mat", "#38bdf8")
    sv.cid = c["id"] if isinstance(c, dict) else c
    yield sv
    db.close()


def _gun(s, g):
    return ProgramServisi.servislerden(s)._okuyucu(g)


# ============================================================ bulgu 1: gun siniri
def test_duraklatilip_ertesi_gun_surdurulen_oturum_bolunur(s):
    o = s.work.start(s.cid)
    s.clock.advance(1800)
    s.work.pause(o["id"])                                  # 18 Aralik 20:30
    s.clock.set_fake(_t(19, 10))
    yeni = s.work.resume(o["id"])
    assert yeni["id"] != o["id"] and yeni["course_id"] == s.cid
    eski = s.work.sessions.get(o["id"])
    assert eski["net_seconds"] == 1800 and eski["ended_at"] == _t(18, 20, 30).isoformat()
    assert yeni["started_at"] == _t(19, 10).isoformat()
    s.clock.advance(2 * 3600)
    prg = ProgramServisi.servislerden(s)
    assert prg.canli_sn("2026-12-19") == {s.cid: 7200}    # hedef seridi bugunu sayar (eskiden 0)
    assert prg.canli_sn("2026-12-18") == {}
    s.clock.advance(3600)
    s.work.stop(yeni["id"])
    assert _gun(s, "2026-12-18") == {s.cid: 1800}          # eskiden {cid: 12600}
    assert _gun(s, "2026-12-19") == {s.cid: 3 * 3600}      # eskiden {}
    assert s.stats.get_summary("2026-12-19", "2026-12-19")["total_seconds"] == 3 * 3600


def test_kesintisiz_gece_calismasi_onceki_gune_sayilir(s):
    s.clock.set_fake(_t(19, 3))
    o = s.work.start(s.cid)
    s.clock.set_fake(_t(19, 5))
    s.work.stop(o["id"])
    assert _gun(s, "2026-12-18") == {s.cid: 7200} and _gun(s, "2026-12-19") == {}


def test_gun_basindan_once_duraklatip_once_surdurmek_bolmez(s):
    s.clock.set_fake(_t(19, 3))
    o = s.work.start(s.cid)
    s.clock.set_fake(_t(19, 3, 30))
    s.work.pause(o["id"])
    s.clock.set_fake(_t(19, 3, 50))
    assert s.work.resume(o["id"])["id"] == o["id"]
    s.clock.set_fake(_t(19, 3, 55))
    assert s.work.stop(o["id"])["net_seconds"] == 35 * 60


def test_gece_kesintisiz_suren_oturum_gun_basindan_sonra_duraklatilinca_kapanir(s):
    s.clock.set_fake(_t(19, 3))
    o = s.work.start(s.cid)
    s.clock.set_fake(_t(19, 5))                            # kesintisiz: onceki gune
    s.work.pause(o["id"])                                  # kesinti: oturum burada biter
    kayit = s.work.sessions.get(o["id"])
    assert kayit["ended_at"] == _t(19, 5).isoformat() and kayit["net_seconds"] == 7200
    s.clock.set_fake(_t(19, 5, 10))
    yeni = s.work.resume(o["id"])
    assert yeni["id"] != o["id"]
    s.clock.set_fake(_t(19, 6, 10))
    s.work.stop(yeni["id"])
    assert _gun(s, "2026-12-18") == {s.cid: 7200} and _gun(s, "2026-12-19") == {s.cid: 3600}


def test_bolunen_oturumun_niyeti_yeni_parcaya_tasinir(s):
    o = s.work.start(s.cid)
    s.oturum_meta.niyet_kaydet(o["id"], konu="Limit", hedef_dk=50, eger_ise="telefon -> cekmece")
    s.clock.advance(600)
    s.work.pause(o["id"])
    s.clock.set_fake(_t(19, 9))
    yeni = s.work.resume(o["id"])
    m = s.oturum_meta.get(yeni["id"])
    assert (m["konu"], m["hedef_dk"], m["eger_ise"]) == ("Limit", 50, "telefon -> cekmece")


def test_makine_devam_yeni_oturumu_alir_sayac_sifirlanir(s):
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(s, m)
    o = s.work.start(s.cid)
    m.durum.ders_id = s.cid
    servis.uygula(m.baslat(o))
    s.clock.advance(1800)
    servis.uygula(m.duraklat())
    assert m.durum.gecen_sn == pytest.approx(1800)
    s.clock.set_fake(_t(19, 9))
    servis.uygula(m.devam())
    assert m.durum.aktif_oturum["id"] != o["id"] and m.durum.gecen_sn == 0
    s.clock.advance(600)
    servis.uygula(m.durdur())
    assert _gun(s, "2026-12-19") == {s.cid: 600} and _gun(s, "2026-12-18") == {s.cid: 1800}


def test_acilista_dunden_kalan_calisan_oturum_son_canli_anda_kapanir(s):
    """Uygulama calisirken kapandi (acik 'work'), ertesi gun acildi: geri_yukle duraklatinca oturum biter, Devam yeni
    oturum acar; kapali gecen sure calisma sayilmaz."""
    o = s.work.start(s.cid)
    s.work._acilis_m.clear(); s.work._canli.clear()        # surec bitti
    s.clock.set_fake(_t(19, 9))
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(s, m)
    kayit = {"mod": om.CALISMA, "ders_id": s.cid, "oturum_id": o["id"], "bitis_ts": None, "planlanan_sn": 0,
             "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": _t(18, 21).timestamp()}
    servis.uygula(m.geri_yukle(kayit, s.work.get_active()))
    eski = s.work.sessions.get(o["id"])
    assert eski["net_seconds"] == 3600 and eski["ended_at"] == _t(18, 21).isoformat()
    assert m.durum.duraklatildi
    servis.uygula(m.devam())
    assert m.durum.aktif_oturum["id"] != o["id"]


def test_durdur_ve_duraklat_bitmis_oturumda_bir_sey_yazmaz(s):
    o = s.work.start(s.cid)
    s.clock.advance(600)
    s.work.pause(o["id"])
    s.clock.set_fake(_t(19, 9))
    assert s.work.gun_siniri_bakimi() == [o["id"]]
    once = s.db.conn.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0]
    s.work.pause(o["id"])
    assert s.work.stop(o["id"])["net_seconds"] == 600
    assert s.db.conn.execute("SELECT COUNT(*) FROM timeline_events").fetchone()[0] == once
    assert s.work.get_active() is None


# ============================================================ bulgu 3: saat geri alma
class _Saat:
    _fake = None

    def __init__(self):
        self.t = _t(16, 10).timestamp()
        self.m = 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    def now(self):
        return datetime.fromtimestamp(self.t, TZ)

    def now_iso(self):
        return self.now().isoformat()

    def mono(self):
        return self.m


@pytest.fixture
def gercek(tmp_path):
    db = Database(str(tmp_path / "g.db"))
    migrate(db)
    saat = _Saat()
    ayar = SettingsManager(db)
    dersler = CourseService(db, ayar, saat)
    dersler.create("Mat", "#3366ff")
    molalar = BreakService(db, saat, ayar, iki_saat=gs.IkiSaat(duvar=lambda: saat.t, monoton=saat.mono))
    work = WorkService(db, dersler, molalar, saat, monoton=saat.mono, ayar=ayar)
    cid = db.conn.execute("SELECT id FROM courses").fetchone()[0]
    yield db, saat, work, molalar, cid
    db.close()


def test_calisirken_saat_geri_alininca_parca_sifir_sayilmaz(gercek):
    db, saat, work, molalar, cid = gercek
    o = work.start(cid)
    saat.ilerle(2400)                                      # 40 dk gercek calisma
    saat.t -= 3000                                         # saat 50 dk geri (ornegin pil/CMOS duzeltmesi)
    assert work.compute_net_seconds(o["id"]) == 2400       # ekranda ve okumada ayni
    bitti = work.stop(o["id"])
    assert bitti["net_seconds"] == 2400                    # eskiden 0
    assert molalar.balance(0) == 400                       # 40 dk -> 400 sn mola (eskiden 0)


def test_saat_geri_alininca_yeni_olay_oncekiyle_ust_uste_binmez(gercek):
    db, saat, work, molalar, cid = gercek
    o = work.start(cid)
    saat.ilerle(1800)
    saat.t -= 600                                          # geri alindi
    work.pause(o["id"])
    saat.ilerle(300)
    work.resume(o["id"])
    saat.ilerle(1200)
    assert work.stop(o["id"])["net_seconds"] == 3000       # 30 + 20 dk, cakisma yok


# ============================================================ bulgu 4: iki saat
def test_iki_saat_azar_azar_ileri_alinan_saati_izlemez():
    class S:
        t = 1_765_290_600.0
        m = 0.0
    k = gs.IkiSaat(duvar=lambda: S.t, monoton=lambda: S.m)
    for _ in range(864):
        S.t += 1; S.m += 1
        S.t += 100                                         # her okuma arasi 100 sn ileri (UYUSMA_SN altinda)
        o = k.oku()
    assert o.erken == pytest.approx(1_765_290_600.0 + 864)
    assert o.duvar - o.erken > 86_000


def test_iki_saat_dogal_kayma_ve_kucuk_ntp_duzeltmesi_tabana_islenir():
    class S:
        t = 1_765_290_600.0
        m = 0.0
    k = gs.IkiSaat(duvar=lambda: S.t, monoton=lambda: S.m)
    for _ in range(24 * 60):                               # bir gun, dakikada bir okuma, 50 ppm kayma
        S.m += 60
        S.t += 60 * (1 + 5e-5)
        o = k.oku()
    assert o.erken == o.duvar and not k.geri_alindi
    S.t += 1.5                                             # kucuk NTP duzeltmesi
    assert k.oku().tahmin == S.t


# ============================================================ bulgu 9: tek islem
def test_durdur_ortasinda_hata_yarim_kayit_birakmaz(s, monkeypatch):
    o = s.work.start(s.cid)
    s.clock.advance(3600)

    def bozuk(*a, **k):
        raise OSError("disk dolu")
    monkeypatch.setattr(s.work.sessions, "finish", bozuk)
    with pytest.raises(OSError):
        s.work.stop(o["id"])
    acik = s.work.timeline.get_open_for_session(o["id"])
    assert acik is not None and acik["event_type"] == "work"      # olay kapanmadi (geri alindi)
    assert s.breaks.balance(0) == 0                                # odul yazilmadi
    monkeypatch.undo()
    assert s.work.stop(o["id"])["net_seconds"] == 3600             # yeniden denenince tam
    assert s.breaks.balance(0) == 600


def test_odul_borc_kapatma_ve_kalan_tek_islemde(s, monkeypatch):
    s.breaks.use(0, 100, reason="penalty")
    o = s.work.start(s.cid)
    s.clock.advance(3600)
    gercek = s.breaks.add_earned
    cagri = []

    def ikinci_bozuk(cid, sn, reason="work", ref_id=None, **kw):
        cagri.append(reason)
        if len(cagri) == 2:
            raise OSError("kilit")
        return gercek(cid, sn, reason=reason, ref_id=ref_id, **kw)
    monkeypatch.setattr(s.breaks, "add_earned", ikinci_bozuk)
    with pytest.raises(OSError):
        s.work.pause(o["id"])
    assert s.breaks.balance(0) == -100                             # borc kapatma da geri alindi
    assert cagri == ["penalty_clear", "work"]


def test_islem_icinde_yutulan_geri_alma_dis_islemi_bozar(s):
    with pytest.raises(IslemBozuldu):
        with s.db.islem():
            s.breaks.add_earned(0, 50)
            s.db.conn.rollback()                                   # ic bilesen kendi hatasini yuttu
    assert s.breaks.balance(0) == 0


def test_mola_dusumu_ve_mola_durumu_tek_islemde(s, monkeypatch):
    s.breaks.add_earned(0, 600)
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(s, m)
    m.durum.ders_id = s.cid
    from database.ekler import aktif_durum

    def bozuk(self, kayit):
        raise OSError("disk dolu")
    monkeypatch.setattr(aktif_durum.AktifDurumDeposu, "yaz", bozuk)
    arayuz = []
    servis.arayuz = arayuz.append
    servis.uygula(m.mola_kullan())
    assert s.breaks.balance(0) == 600                              # bakiye dusulmedi
    assert not m.durum.mola_modu                                   # mola baslamadi
    assert any(isinstance(e, om.Mesaj) and "Mola başlatılamadı" in e.metin for e in arayuz)
    monkeypatch.undo()
    servis.uygula(m.mola_kullan())
    assert m.durum.mola_modu and s.breaks.balance(0) == 0
    assert servis.aktif_durum_oku()["mod"] == om.MOLA


# ============================================================ bulgu 5-6: yoksay, silme, sifirla
def _bitmis(s, bas, dk):
    s.clock.set_fake(bas)
    o = s.work.start(s.cid)
    s.clock.advance(dk * 60)
    return s.work.stop(o["id"])["id"]


def test_yoksay_oturum_istatistikte_de_sayilmaz_ve_odulu_geri_alinir(s):
    a = _bitmis(s, _t(18, 9), 60)
    b = _bitmis(s, _t(18, 11), 60)
    assert s.breaks.balance(0) == 1200
    s.oturum_meta.oturum_sonu_kaydet(b, yoksay=1)
    assert s.breaks.balance(0) == 600                                  # eskiden 1200 kaliyordu
    oz = s.stats.get_summary("2026-12-18", "2026-12-18")
    assert oz["total_seconds"] == 3600 == _gun(s, "2026-12-18")[s.cid]
    assert [d["seconds"] for d in s.stats.get_subject_distribution("2026-12-18", "2026-12-18")] == [3600]
    assert s.stats.get_daily_work_series("2026-12-18", "2026-12-18")["seconds"] == [3600]
    assert s.daily_log.get_daily_summary("2026-12-18")["total_work_seconds"] == 3600
    from services.calendar_adapter import CalendarAdapter
    assert CalendarAdapter(s).get_daily_work_minutes(date(2026, 12, 18)) == 60
    s.oturum_meta.oturum_sonu_kaydet(b, yoksay=1)                      # tekrar: idempotent
    assert s.breaks.balance(0) == 600
    s.oturum_meta.oturum_sonu_kaydet(b, yoksay=0)                      # geri alindi: odul geri gelir
    assert s.breaks.balance(0) == 1200
    assert a != b


def test_silinen_oturumun_odulu_geri_alinir_ceza_korunur(s):
    sid = _bitmis(s, _t(18, 9), 60)
    s.breaks.use(0, 100, reason="penalty")
    assert s.breaks.balance(0) == 500
    assert s.daily_log.delete_work_session(sid)
    assert s.breaks.balance(0) == -100                                 # ceza duruyor, odul geri alindi
    kazanc, kullanim = s.daily_log._break_stats_for_day("2026-12-18")
    assert kazanc == 0 and kullanim == 0                               # geri alma "kullanim" sayilmaz; ceza da
    assert s.daily_log.get_daily_summary("2026-12-18")["break_used_seconds"] == 0     # ayri gosterilir


def test_eski_kayitli_odul_de_olay_bitisinden_baglanip_geri_alinir(s):
    sid = _bitmis(s, _t(18, 9), 60)
    s.db.conn.execute("UPDATE break_movements SET ref_id = ? WHERE ref_id = ?",      # eski bicim: ref = bitis ani
                      (_t(18, 10).isoformat(), f"oturum:{sid}"))
    s.db.conn.commit()
    assert s.daily_log.delete_work_session(sid)
    assert s.breaks.balance(0) == 0


def test_sifirla_bugunun_odulunu_de_geri_alir(s):
    _bitmis(s, _t(18, 9), 60)
    _bitmis(s, _t(18, 11), 30)
    s.breaks.add_earned(0, 50, reason="break_refund")
    m = om.OturumMakinesi(saat=s.clock.now)
    MolaAsimServisi(s, m).bugunu_sil("2026-12-18")
    assert s.breaks.balance(0) == 50
    assert s.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0


def test_silme_ortasinda_hata_odulu_de_geri_almaz(s, monkeypatch):
    sid = _bitmis(s, _t(18, 9), 60)
    import database.oturum_ekleri as ek

    def bozuk(conn, idler):
        raise OSError("kilit")
    monkeypatch.setattr(ek, "oturum_eklerini_sil", bozuk)
    assert s.daily_log.delete_work_session(sid) is False
    assert s.breaks.balance(0) == 600 and s.work.sessions.get(sid) is not None


def test_telefon_oturumu_odulu_oturuma_bagli_ve_tek_islemde(s, monkeypatch):
    from core.durum_api import DurumAPI, OTURUM_YAZMA
    api = DurumAPI(s).izinli({OTURUM_YAZMA})
    s.clock.set_fake(_t(18, 12))
    r = api.dis_oturum_ekle(s.cid, _t(18, 9).isoformat(), _t(18, 10).isoformat(), 3600)
    assert s.breaks.balance(0) == 600
    assert s.db.conn.execute("SELECT ref_id FROM break_movements").fetchone()[0] == f"oturum:{r['session_id']}"
    monkeypatch.setattr(s.work, "_award", lambda *a, **k: (_ for _ in ()).throw(OSError("disk dolu")))
    with pytest.raises(OSError):
        api.dis_oturum_ekle(s.cid, _t(18, 10, 30).isoformat(), _t(18, 11).isoformat(), 1800)
    assert s.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 1   # yarim oturum yok
    monkeypatch.undo()
    api.dis_oturum_ekle(s.cid, _t(18, 10, 30).isoformat(), _t(18, 11).isoformat(), 1800)   # "tekrar" sayilmaz
    assert s.breaks.balance(0) == 900


# ============================================================ bulgu 8: tek parca ust siniri
def _makine(s):
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(s, m)
    return m, servis


def test_unutulan_oturum_azami_parcada_duraklar_fazlasi_sayilmaz(s):
    m, servis = _makine(s)
    m.durum.ders_id = s.cid
    servis.uygula(m.baslat(s.work.start(s.cid)))
    for _ in range(5 * 60):                                    # 5 saat, dakikada bir yenileme
        s.clock.advance(60)
        servis.uygula(m.yenile())
    sid = m.durum.aktif_oturum["id"]
    assert m.durum.duraklatildi and m.durum.elle_duraklatti
    assert s.work.compute_net_seconds(sid) == 4 * 3600         # 4 saatte durdu
    assert m.durum.gecen_sn == pytest.approx(4 * 3600)
    assert s.breaks.balance(0) == 4 * 600
    servis.uygula(m.devam())                                   # Devam: surer, yeni parca sifirdan
    for _ in range(10):
        s.clock.advance(60)
        servis.uygula(m.yenile())
    assert not m.durum.duraklatildi and s.work.compute_net_seconds(sid) == 4 * 3600 + 600


def test_azami_parca_ayarla_kapatilabilir_ve_duraklatma_sayaci_sifirlar(s):
    s.settings.set("work.azami_parca_dk", 0)
    m, servis = _makine(s)
    m.durum.ders_id = s.cid
    servis.uygula(m.baslat(s.work.start(s.cid)))
    for _ in range(5 * 60):
        s.clock.advance(60)
        servis.uygula(m.yenile())
    assert not m.durum.duraklatildi
    s.settings.set("work.azami_parca_dk", 60)
    servis.uygula(m.duraklat())
    servis.uygula(m.devam())
    for _ in range(50):
        s.clock.advance(60)
        servis.uygula(m.yenile())
    assert not m.durum.duraklatildi                            # parca duraklatmayla sifirlandi (50 dk < 60 dk)
    for _ in range(15):
        s.clock.advance(60)
        servis.uygula(m.yenile())
    assert m.durum.duraklatildi


# ============================================================ bulgu 12: ceza ref_event_id artik tekillestirir
def test_ayni_asim_ikinci_kez_cezalandirilmaz(s):
    s.breaks.add_earned(0, 100)
    r1 = s.penalties.apply_unauthorized_break(s.cid, 60, ref_event_id="asim:1:123")
    r2 = s.penalties.apply_unauthorized_break(s.cid, 60, ref_event_id="asim:1:123")
    assert r1["penalty_seconds"] > 0 and r2.get("tekrar")
    assert s.breaks.balance(0) == 100 - r1["penalty_seconds"]
    assert s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0] == 1
    s.penalties.apply_unauthorized_break(s.cid, 60, ref_event_id="asim:1:456")   # baska asim: yazilir
    assert s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0] == 2


def test_makine_ayni_asim_icin_iki_yoldan_ceza_yazdirsa_da_tek_ceza(s):
    m = om.OturumMakinesi(saat=s.clock.now)
    servis = MolaAsimServisi(s, m)
    m.durum.ders_id = s.cid
    m.durum.asim_aktif = True
    m.durum.bitis_ts = s.clock.now().timestamp() - 120
    etki = m.asim_cezasi()
    servis.uygula(etki)
    servis.uygula(etki)                                        # ayni etki ikinci kez (ornegin yeniden deneme)
    assert s.db.conn.execute("SELECT COUNT(*) FROM penalties").fetchone()[0] == 1


def test_acilista_kapatilmis_dunku_oturum_icin_bilgi_metni(s):
    o = s.work.start(s.cid)
    s.clock.advance(1800)
    s.work.pause(o["id"])
    kayit = {"mod": om.DURAKLAMA, "ders_id": s.cid, "oturum_id": o["id"], "bitis_ts": None, "planlanan_sn": 0,
             "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": s.clock.now().timestamp()}
    s.clock.set_fake(_t(19, 9))
    yeni = ServiceContainer(s.db, s.clock)                    # ertesi sabah acilis: bakim oturumu kapatir
    assert yeni.work.get_active() is None
    m = om.OturumMakinesi(saat=s.clock.now)
    etkiler = m.geri_yukle(kayit, yeni.work.get_active())
    assert om.EtiketGuncelle(om.ONCEKI_OTURUM_KAYDEDILDI_METNI) in etkiler and m.durum.mod == om.BOS
    assert _gun(yeni, "2026-12-18") == {s.cid: 1800}
