"""Telefon esitleme - kalite (tutarlilik) testleri: /v2/durum ve dis_oturum_ekle sonrasi uygulamanin kendi ekran
servisleri (Hedef seridi, Istatistik, Gunluk, Takvim, Haftam, seri) ayni sayilari veriyor mu; cakisma uc durumlari
(tam kapsama, birden fazla PC oturumu, gun siniri, telefon duraklamasi); mola bakiyesi ve olay yolu yan etkileri.
Gecici veritabani; gercek derslik.db'ye ve uygulama ayarlarina dokunulmaz."""
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import DurumAPI
from database.db import Database
from database.migrations import migrate
from eklentiler.telefon_esitleme.servis import SEMA, TABLO, EsitlemeServisi
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent
BUGUN = "2026-12-06"


def _u(i):
    return f"00000000-0000-4000-8000-{i:012d}"


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


def _t(hh, mm=0, gun=6):
    return datetime(2026, 12, gun, hh, mm, tzinfo=TZ)


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(_t(9))
    s = ServiceContainer(db, clock)
    k = s.courses.create("Kimya", "#38bdf8")
    f = s.courses.create("Fizik", "#f97316")
    s.kimya = k["id"] if isinstance(k, dict) else k
    s.fizik = f["id"] if isinstance(f, dict) else f
    s.clock = clock
    bilgi = ey.EklentiBilgisi(kimlik="telefon_esitleme", yol=KOK / "eklentiler" / "telefon_esitleme")
    izinler = {"yerel_ag_sunucusu", "oturum_yazma"}
    s.yol = oy.OlayYolu()
    api = DurumAPI(s).izinli(izinler)
    baglam = ey.EklentiBaglami(bilgi, s.yol, api, ey.ServisKaydi(), Ayar(), db=db, verilen_izinler=izinler)
    baglam.ek_sema_kaydet(SEMA)
    s.api = api
    s.servis = EsitlemeServisi(api, lambda: None, baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi="EV-PC",
                               saat=lambda: clock.now().timestamp())
    s.baglam = baglam
    yield s
    baglam.geri_al()
    db.close()


def _pc(s, ders, adimlar):
    sid = None
    for ad, zaman in adimlar:
        s.clock.set_fake(zaman)
        if ad == "basla":
            sid = s.work.start(ders)["id"]
        elif ad == "duraklat":
            s.work.pause(sid)
        elif ad == "devam":
            s.work.resume(sid)
        elif ad == "durdur":
            s.work.stop(sid)
    return sid


def _gonder(s, oturumlar):
    durum, cevap = s.servis.isle("POST", "/v2/oturumlar", json.dumps({"oturumlar": oturumlar}).encode())
    assert durum == 200
    return cevap


def _o(uuid, ders, bas, bit, net, araliklar=None):
    araliklar = araliklar or [(bas, bas + timedelta(seconds=net))]
    return {"uuid": uuid, "ders_id": ders, "basladi": bas.isoformat(), "bitti": bit.isoformat(), "net_sn": net,
            "araliklar": [[a.isoformat(), b.isoformat()] for a, b in araliklar]}


def _durum(s):
    durum, d = s.servis.isle("GET", "/v2/durum", b"")
    assert durum == 200
    return d


def _ekranlar(s, gun=BUGUN):
    """Uygulamanin kendi ekranlarinin kullandigi servislerden gunun toplam ve ders bazli net saniyesi."""
    from services.haftalik_servis import HaftalikServis
    from services.program_servisi import ProgramServisi
    from services.stats_service import StatsService
    prg = ProgramServisi.servislerden(s)
    hs = prg.hedef
    g = date.fromisoformat(gun)
    stats = StatsService(s.db, s.courses, s.settings, s.clock)
    dl = s.daily_log
    return {
        "hedef_biten_sn": hs.gunluk_toplamlar(g, g).get(g, 0),
        "hedef_yapilan_dk": hs.hedef_ozeti(g)["yapilan_dk"],
        "istatistik": {b["course_id"]: b["total_seconds"] for b in stats.get_subject_breakdown(gun, gun)},
        "gunluk_sn": sum(x["work_seconds"] for x in dl.get_daily_work_sessions(gun)),
        "gunluk_toplam_sn": dl.get_daily_summary(gun)["total_work_seconds"],
        "haftam_dk": next(x["net_dk"] for x in HaftalikServis.servislerden(s, prg).gunler(g) if x["tarih"] == gun),
    }


# ---------------------------------------------------------------- /v2/durum == uygulama ekranlari
def test_durum_uygulama_ekranlariyla_tutarli(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(8)), ("duraklat", _t(8, 20)), ("devam", _t(8, 30)), ("durdur", _t(9))])
    yok = _pc(s, s.fizik, [("basla", _t(9, 10)), ("durdur", _t(9, 40))])
    s.oturum_meta.oturum_sonu_kaydet(yok, yoksay=1)                   # yoksayilan: hicbir ekranda sayilmaz
    s.clock.set_fake(_t(11))
    _gonder(s, [_o(_u(1), s.fizik, _t(10), _t(10, 45), 40 * 60)])
    d = _durum(s)
    e = _ekranlar(s)
    toplam = 50 * 60 + 40 * 60
    assert d["bugun"]["toplam_sn"] == toplam == e["hedef_biten_sn"]
    assert d["bugun"]["toplam_sn"] // 60 == e["hedef_yapilan_dk"] == e["haftam_dk"]
    ders = {x["id"]: x["sn"] for x in d["bugun"]["dersler"]}
    assert ders == {s.kimya: 50 * 60, s.fizik: 40 * 60}
    # Istatistik de yoksayilan oturumu saymaz (tur 2 bulgu 5: tum ekranlar ayni tek sorgu); telefon oturumu her
    # ekranda aynen gorunur
    assert e["istatistik"][s.kimya] == 50 * 60
    assert e["istatistik"][s.fizik] == 40 * 60
    # Gunluk sayfasi: yoksayilan oturum listede gorunur (silinebilsin) ama gun toplami hedefle ayni
    assert e["gunluk_sn"] == 50 * 60 + 30 * 60 + 40 * 60
    assert e["gunluk_toplam_sn"] == toplam


def test_durum_calisan_oturum_ve_hedef_seridi_ayni(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(10)), ("duraklat", _t(10, 20)), ("devam", _t(10, 25))])
    s.clock.set_fake(_t(10, 40))
    d = _durum(s)
    from services.program_servisi import ProgramServisi
    oz = ProgramServisi.servislerden(s).hedef.hedef_ozeti()
    assert d["bugun"]["toplam_sn"] == 35 * 60
    assert d["bugun"]["toplam_sn"] // 60 == oz["yapilan_dk"]              # serit canli sureyi de gosterir
    assert d["mola_bakiye_sn"] == s.breaks.balance(0)


def test_durum_plan_ve_hedef(ortam):
    s = ortam
    from services.program_servisi import ProgramServisi
    prg = ProgramServisi.servislerden(s)
    beklenen_plan = dict(prg.gun_hedef_plani(date(2026, 12, 6)) or {})
    d = _durum(s)
    assert {x["id"]: x["plan_sn"] for x in d["bugun"]["dersler"]} == {c: dk * 60 for c, dk in beklenen_plan.items()}
    assert d["bugun"]["hedef_sn"] == prg.hedef.hedef_ozeti()["hedef_dk"] * 60


# ---------------------------------------------------------------- cakisma uc durumlari
def test_tam_kapsama_telefon_pc_oturumunu_icine_aliyor(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(10)), ("durdur", _t(11))])
    s.clock.set_fake(_t(13))
    r = s.api.dis_oturum_ekle(s.fizik, _t(9).isoformat(), _t(12).isoformat(), 3 * 3600)
    assert (r["cakisan_sn"], r["yazilan_sn"]) == (3600, 2 * 3600)
    assert _durum(s)["bugun"]["toplam_sn"] == 3 * 3600                     # gercek: 09-12 arasi 3 saat


def test_pc_telefonu_tamamen_kapsiyor(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(9)), ("durdur", _t(12))])
    s.clock.set_fake(_t(13))
    c = _gonder(s, [_o(_u(1), s.fizik, _t(10), _t(11), 3600)])
    assert c["alinan"] == [_u(1)]
    assert _durum(s)["bugun"]["toplam_sn"] == 3 * 3600


def test_birden_fazla_pc_oturumu(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(10)), ("durdur", _t(10, 20))])
    _pc(s, s.fizik, [("basla", _t(10, 40)), ("durdur", _t(11))])
    _pc(s, s.kimya, [("basla", _t(11, 30)), ("durdur", _t(12, 30))])
    s.clock.set_fake(_t(13))
    r = s.api.dis_oturum_ekle(s.fizik, _t(10).isoformat(), _t(12).isoformat(), 2 * 3600)
    assert r["cakisan_sn"] == 20 * 60 + 20 * 60 + 30 * 60
    assert _durum(s)["bugun"]["toplam_sn"] == 2 * 3600 + 30 * 60            # 10:00-12:30


def test_gun_sinirini_asan_telefon_oturumu(ortam):
    """Mantiksal gun 04:00'te baslar. 03:30-04:30 telefon oturumu (PC'deki oturumlar gibi) basladigi gune yazilir;
    Gunluk (zaman cizelgesi) ise sinirdan boler. Iki gunun toplami ayni kalir."""
    s = ortam
    s.clock.set_fake(_t(9))
    s.api.dis_oturum_ekle(s.kimya, _t(3, 30).isoformat(), _t(4, 30).isoformat(), 3600)
    e5, e6 = _ekranlar(s, "2026-12-05"), _ekranlar(s, "2026-12-06")
    assert e5["hedef_biten_sn"] == 3600 and e6["hedef_biten_sn"] == 0
    assert e5["gunluk_sn"] + e6["gunluk_sn"] == 3600
    assert _durum(s)["bugun"]["toplam_sn"] == 0


def test_gece_yarisini_asan_pc_ve_telefon(ortam):
    s = ortam
    _pc(s, s.kimya, [("basla", _t(23, 30, gun=5)), ("durdur", _t(0, 30, gun=6))])
    s.clock.set_fake(_t(9))
    r = s.api.dis_oturum_ekle(s.fizik, _t(23, 0, gun=5).isoformat(), _t(1, 0, gun=6).isoformat(), 2 * 3600)
    assert (r["cakisan_sn"], r["yazilan_sn"]) == (3600, 3600)
    assert _ekranlar(s, "2026-12-05")["hedef_biten_sn"] == 2 * 3600


def test_telefon_duraklamasi_pc_calismasiyla_ortusunce_sure_kaybolmaz(ortam):
    """Telefonda 10:00-10:30 calisilip duraklatilir, 10:30-12:00 PC'de calisilir, telefon 12:00'de durdurulur.
    Telefon calisma araliklarini gonderdigi icin gercek toplam (2 sa) kaydedilir. Araliksiz eski cagri muhafazakar kalir."""
    s = ortam
    _pc(s, s.kimya, [("basla", _t(10, 30)), ("durdur", _t(12))])
    s.clock.set_fake(_t(12, 5))
    c = _gonder(s, [_o(_u(1), s.fizik, _t(10), _t(12), 30 * 60, [(_t(10), _t(10, 30))])])
    assert c["alinan"] == [_u(1)]
    assert _durum(s)["bugun"]["toplam_sn"] == 120 * 60
    r = s.api.dis_oturum_ekle(s.kimya, _t(10).isoformat(), _t(11).isoformat(), 30 * 60)
    assert r["yazilan_sn"] == 0                                           # araliksiz: cakisan dusulur (muhafazakar)


def test_ayni_uuid_farkli_icerik_yeniden_yazmaz(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_o(_u(1), s.kimya, _t(10), _t(10, 30), 1800)])
    c = _gonder(s, [_o(_u(1), s.fizik, _t(11), _t(11, 30), 1800)])       # ayni uuid, baska icerik
    assert c == {"alinan": [_u(1)], "reddedilen": []}
    assert _durum(s)["bugun"]["toplam_sn"] == 1800


# ---------------------------------------------------------------- yan etkiler (karar kullanicinin; etki belgelenir)
def test_telefon_oturumu_mola_kazandirir_ve_borcu_kapatir(ortam):
    """Kullanici karari: telefon suresi PC'de calisilmis gibi sayilir (ayni mola kurali)."""
    s = ortam
    s.breaks.repo.add(0, s.clock.now_iso(), -600, "penalty", None)        # 10 dk borc (negatif bakiye)
    once = s.breaks.balance(0)
    s.clock.set_fake(_t(12))
    s.api.dis_oturum_ekle(s.kimya, _t(10).isoformat(), _t(11).isoformat(), 3600)
    telefon = s.breaks.balance(0)
    assert telefon > once
    _pc(s, s.fizik, [("basla", _t(12)), ("durdur", _t(13))])
    assert s.breaks.balance(0) - telefon == telefon - once                 # ayni 60 dk, ayni odul


def test_telefon_oturumu_oturum_bitti_yayinlar(ortam):
    s = ortam
    gelen = []
    s.yol.abone_ol(oy.OTURUM_BITTI, gelen.append)
    s.servis.yayinla = s.yol.yayinla
    s.clock.set_fake(_t(12))
    _gonder(s, [_o(_u(1), s.kimya, _t(8), _t(11), 3 * 3600)])
    assert [(g["ders_id"], g["net_sn"], g["kaynak"]) for g in gelen] == [(s.kimya, 3 * 3600, "telefon")]


def test_gecmis_gune_gelen_telefon_oturumu_seriyi_duzeltir(ortam):
    s = ortam
    from services.program_servisi import ProgramServisi
    hs = ProgramServisi.servislerden(s).hedef
    cek = hs.cekirdek_dk()
    s.clock.set_fake(_t(12))
    once = hs.seri_ozeti()["seri"]
    s.api.dis_oturum_ekle(s.kimya, _t(10, gun=5).isoformat(), (_t(10, gun=5) + timedelta(minutes=cek + 5)).isoformat(),
                          (cek + 5) * 60)
    assert hs.gunluk_toplamlar(date(2026, 12, 5), date(2026, 12, 5))[date(2026, 12, 5)] == (cek + 5) * 60
    assert hs.seri_ozeti()["seri"] >= once + 1
