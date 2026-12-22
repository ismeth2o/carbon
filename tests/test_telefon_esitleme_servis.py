"""Telefon esitleme SERVIS duzeyi (gecici veritabani, gercek ServiceContainer + DurumAPI + EklentiBaglami ek tablosu):
durum_api.dis_oturum_ekle dogrulamalari ve izin kapisi, cakisan surenin BIR kez sayilmasi (PC oturumu, duraklama,
calisan oturum, onceki telefon oturumu), uuid tekrari, uc noktalar (/v2/durum, /v2/engel, /v2/elle-engel).
Gercek derslik.db'ye ve uygulama ayarlarina dokunulmaz."""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import DurumAPI, bosluklara_yerlestir
from database.db import Database
from database.migrations import migrate
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli.sunucu import ListeSunucusu
from eklentiler.telefon_esitleme.servis import SEMA, TABLO, EsitlemeServisi
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent
U = "0f8fad5b-d9cb-469f-a165-70867728950e"


def _u(i):
    return f"00000000-0000-4000-8000-{i:012d}"


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


def _t(hh, mm=0, gun=6):
    return datetime(2026, 12, gun, hh, mm, tzinfo=TZ)


def _iso(dt):
    return dt.isoformat()


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(_t(9))
    s = ServiceContainer(db, clock)
    kimya = s.courses.create("Kimya", "#38bdf8")
    fizik = s.courses.create("Fizik", "#f97316")
    s.kimya = kimya["id"] if isinstance(kimya, dict) else kimya
    s.fizik = fizik["id"] if isinstance(fizik, dict) else fizik
    s.clock = clock
    bilgi = ey.EklentiBilgisi(kimlik="telefon_esitleme", yol=KOK / "eklentiler" / "telefon_esitleme")
    izinler = {"yerel_ag_sunucusu", "oturum_yazma"}
    api = DurumAPI(s).izinli(izinler)
    baglam = ey.EklentiBaglami(bilgi, oy.OlayYolu(), api, ey.ServisKaydi(), Ayar(), db=db, verilen_izinler=izinler)
    baglam.ek_sema_kaydet(SEMA)
    s.api = api
    s.motor = None
    s.yol = oy.OlayYolu()
    s.olaylar = []
    s.yol.abone_ol(oy.OTURUM_BITTI, s.olaylar.append)
    s.servis = EsitlemeServisi(api, lambda: s.motor, baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi="EV-PC",
                               saat=lambda: clock.now().timestamp(), yayinla=s.yol.yayinla)
    s.baglam = baglam
    yield s
    baglam.geri_al()
    db.close()


def _pc_oturumu(s, ders, adimlar):
    """adimlar: [("basla"|"duraklat"|"devam"|"durdur", datetime)]. Gercek WorkService ile."""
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


def _gun_toplami(s):
    r = s.db.conn.execute("SELECT COALESCE(SUM(net_seconds),0) FROM work_sessions WHERE net_seconds IS NOT NULL "
                          "AND started_at >= ? AND started_at < ?",
                          ("2026-12-06T04:00:00+03:00", "2026-12-07T04:00:00+03:00")).fetchone()
    return int(r[0])


def _calisma_olaylari(s):
    return [(datetime.fromisoformat(a), datetime.fromisoformat(b)) for a, b in s.db.conn.execute(
        "SELECT start_ts, end_ts FROM timeline_events WHERE event_type='work' AND end_ts IS NOT NULL").fetchall()]


def _gonder(s, oturumlar):
    durum, cevap = s.servis.isle("POST", "/v2/oturumlar", json.dumps({"oturumlar": oturumlar}).encode())
    assert durum == 200
    return cevap


def _oturum(uuid, ders, bas, bit, net, araliklar=None):
    """araliklar verilmezse tek calisma araligi [bas, bas + net]."""
    if araliklar is None:
        araliklar = [(bas, bas + timedelta(seconds=net))]
    return {"uuid": uuid, "ders_id": ders, "basladi": _iso(bas), "bitti": _iso(bit), "net_sn": net,
            "araliklar": [[_iso(a), _iso(b)] for a, b in araliklar]}


# ---------------------------------------------------------------- saf yerlestirme
def test_bosluklara_yerlestir():
    a, b = _t(10), _t(11)
    dolu = [(_t(9), _t(10, 15)), (_t(10, 30), _t(10, 40)), (_t(10, 35), _t(10, 45)), (_t(12), _t(13))]
    cakisan, parcalar = bosluklara_yerlestir(a, b, dolu, 25 * 60)
    assert cakisan == 30 * 60
    assert parcalar == [(_t(10, 15), _t(10, 30)), (_t(10, 45), _t(10, 55))]
    assert bosluklara_yerlestir(a, b, [], 0) == (0, [])
    assert bosluklara_yerlestir(a, b, [(_t(8), _t(12))], 600) == (3600, [])


# ---------------------------------------------------------------- dis_oturum_ekle: izin ve dogrulama
def test_izin_yoksa_yazamaz(ortam):
    for api in (DurumAPI(ortam), DurumAPI(ortam).izinli({"yerel_ag_sunucusu"}),
                DurumAPI(ortam).izinli({"yerel_ag_sunucusu"}).izinli({"oturum_yazma"})):
        with pytest.raises(PermissionError):
            api.dis_oturum_ekle(ortam.kimya, _iso(_t(8)), _iso(_t(8, 30)), 600)
    assert ortam.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0


@pytest.mark.parametrize("degisim, kod", [
    ({"ders_id": True}, "ders"), ({"ders_id": "1"}, "ders"), ({"ders_id": 0}, "ders"), ({"ders_id": 2 ** 40}, "ders"),
    ({"ders_id": 999}, "ders_yok"),
    ({"basladi": "2026-12-06T08:00:00"}, "zaman"), ({"basladi": "dun"}, "zaman"), ({"bitti": None}, "zaman"),
    ({"basladi": 1765000000}, "zaman"), ({"basladi": "2026-12-06T08:00:00+03:00" + " " * 40}, "zaman"),
    ({"bitti": "2026-12-06T07:59:00+03:00"}, "sure"), ({"bitti": "2026-12-06T08:00:00+03:00"}, "sure"),
    ({"net_sn": 1801}, "sure"), ({"net_sn": -1}, "sure"), ({"net_sn": 1.5}, "sure"), ({"net_sn": True}, "sure"),
    ({"basladi": "2026-12-04T07:59:59+03:00", "bitti": "2026-12-06T08:00:00+03:00", "net_sn": 60}, "sure"),  # 48 sa +1 sn
    ({"basladi": "2026-12-06T09:00:00+03:00", "bitti": "2026-12-06T09:03:00+03:00", "net_sn": 60}, "gelecek"),
    ({"basladi": "2026-11-01T08:00:00+03:00", "bitti": "2026-11-01T08:30:00+03:00"}, "eski"),
])
def test_dogrulama(ortam, degisim, kod):
    o = {"ders_id": ortam.kimya, "basladi": "2026-12-06T08:00:00+03:00", "bitti": "2026-12-06T08:30:00+03:00",
         "net_sn": 1800}
    o.update(degisim)
    with pytest.raises(ValueError) as h:
        ortam.api.dis_oturum_ekle(o["ders_id"], o["basladi"], o["bitti"], o["net_sn"])
    assert str(h.value) == kod
    assert ortam.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0


def test_gecerli_oturum_ve_saat_dilimi_cevrilir(ortam):
    r = ortam.api.dis_oturum_ekle(ortam.kimya, "2026-12-06T05:00:00+00:00", "2026-12-06T05:30:00+00:00", 1500)
    assert r["yazilan_sn"] == 1500 and r["cakisan_sn"] == 0 and r["session_id"]
    w = dict(ortam.db.conn.execute("SELECT * FROM work_sessions WHERE id=?", (r["session_id"],)).fetchone())
    assert w["started_at"] == "2026-12-06T08:00:00+03:00" and w["ended_at"] == "2026-12-06T08:30:00+03:00"
    assert w["net_seconds"] == 1500 and w["course_id"] == ortam.kimya
    assert _calisma_olaylari(ortam) == [(_t(8), _t(8, 25))]
    with pytest.raises(ValueError, match="tekrar"):                            # uuid'den bagimsiz ikinci kalkan
        ortam.api.dis_oturum_ekle(ortam.kimya, "2026-12-06T08:00:00+03:00", "2026-12-06T08:30:00+03:00", 1500)
    # 2 dk saat farki payi
    ortam.clock.set_fake(_t(9))
    assert ortam.api.dis_oturum_ekle(ortam.fizik, _iso(_t(8, 40)), _iso(_t(9, 2)), 60)["yazilan_sn"] == 60


# ---------------------------------------------------------------- cakisan sure BIR kez sayilir (servis duzeyi)
def test_cakisan_sure_bir_kez_sayilir(ortam):
    s = ortam
    # PC: 10:00-10:30 calisma, 10:30-10:40 duraklama, 10:40-11:00 calisma (net 50 dk)
    _pc_oturumu(s, s.kimya, [("basla", _t(10)), ("duraklat", _t(10, 30)), ("devam", _t(10, 40)),
                             ("durdur", _t(11))])
    assert _gun_toplami(s) == 50 * 60
    s.clock.set_fake(_t(12))
    # Telefon: 10:20-10:50, net 30 dk. Cakisan: 10:20-10:30 + 10:40-10:50 = 20 dk -> yalniz 10 dk (duraklama) eklenir
    c = _gonder(s, [_oturum(_u(1), s.kimya, _t(10, 20), _t(10, 50), 30 * 60)])
    assert c == {"alinan": [_u(1)], "reddedilen": []}
    assert _gun_toplami(s) == 60 * 60                                          # 10:00-11:00 gercekte 60 dk
    # Ayni araligin ikinci telefon kaydi (baska uuid, baska ders): tamami cakisiyor -> yazilmaz, ama alinir
    c = _gonder(s, [_oturum(_u(2), s.fizik, _t(10, 20), _t(10, 50), 30 * 60)])
    assert c["alinan"] == [_u(2)] and _gun_toplami(s) == 60 * 60
    assert s.baglam.ek_satirlar(TABLO, {"uuid": _u(2)})[0]["session_id"] is None
    # Cakismayan: 11:00-11:30 net 25 dk -> aynen
    _gonder(s, [_oturum(_u(3), s.fizik, _t(11), _t(11, 30), 25 * 60)])
    assert _gun_toplami(s) == 85 * 60
    # Kismen onceki telefon oturumuyla: 11:20-11:40 net 20 dk; 11:20-11:25 dolu (onceki telefon 11:00-11:25) -> 15 dk
    _gonder(s, [_oturum(_u(4), s.fizik, _t(11, 20), _t(11, 40), 20 * 60)])
    assert _gun_toplami(s) == 100 * 60
    # Zaman cizelgesindeki calisma araliklari birbirine hic binmez ve toplami gun toplamina esit
    olaylar = sorted(_calisma_olaylari(s))
    for (a1, b1), (a2, b2) in zip(olaylar, olaylar[1:]):
        assert b1 <= a2
    assert sum((b - a).total_seconds() for a, b in olaylar) == _gun_toplami(s)
    # bugun_detay ayni toplami verir
    assert s.api.bugun_detay()["toplam_sn"] == 100 * 60


def test_calisan_pc_oturumuyla_cakisma(ortam):
    s = ortam
    _pc_oturumu(s, s.kimya, [("basla", _t(12))])
    s.clock.set_fake(_t(12, 30))                                               # PC'de hala calisiyor
    c = _gonder(s, [_oturum(_u(1), s.fizik, _t(12, 10), _t(12, 20), 600),
                    _oturum(_u(2), s.fizik, _t(11, 50), _t(12, 10), 1200)])
    assert c["alinan"] == [_u(1), _u(2)]
    assert _gun_toplami(s) == 600                                              # yalniz 11:50-12:00
    assert s.api.bugun_detay()["toplam_sn"] == 600 + 30 * 60                   # + canli PC suresi


def test_yoksayilan_pc_oturumu_cakisma_sayilmaz(ortam):
    s = ortam
    sid = _pc_oturumu(s, s.kimya, [("basla", _t(10)), ("durdur", _t(10, 30))])
    s.oturum_meta.oturum_sonu_kaydet(sid, yoksay=1)
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.fizik, _t(10), _t(10, 30), 1800)])
    r = s.baglam.ek_satirlar(TABLO, {"uuid": _u(1)})[0]
    assert s.db.conn.execute("SELECT net_seconds FROM work_sessions WHERE id=?", (r["session_id"],)).fetchone()[0] == 1800


def test_uuid_tekrari_ve_red_nedenleri(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    o = _oturum(U.upper(), s.kimya, _t(10), _t(10, 30), 1800)
    c = _gonder(s, [o, dict(o, uuid=U)])                                       # ayni istekte iki kez
    assert c == {"alinan": [U], "reddedilen": []}
    c = _gonder(s, [o])                                                        # yeniden gonderim: tekrar yazilmaz
    assert c == {"alinan": [U], "reddedilen": []}
    assert _gun_toplami(s) == 1800
    c = _gonder(s, [_oturum(_u(5), s.kimya, _t(10), _t(10, 30), 1800),         # ayni oturum baska uuid
                    _oturum("kisa", s.kimya, _t(13), _t(13, 30), 60),
                    {"uuid": _u(6)}, 5, None,
                    _oturum(_u(7), 999, _t(8), _t(8, 30), 60),
                    _oturum(_u(8), s.kimya, _t(8), _t(8, 30), 3600)])
    assert c["alinan"] == []
    assert c["reddedilen"] == [{"uuid": _u(5), "neden": "tekrar"}, {"uuid": "kisa", "neden": "gecersiz"},
                               {"uuid": _u(6), "neden": "zaman"}, {"uuid": None, "neden": "gecersiz"},
                               {"uuid": None, "neden": "gecersiz"}, {"uuid": _u(7), "neden": "ders_yok"},
                               {"uuid": _u(8), "neden": "sure"}]
    assert _gun_toplami(s) == 1800


def test_oturumlar_govde_denetimi(ortam):
    s = ortam.servis
    assert s.isle("POST", "/v2/oturumlar", b"{bozuk")[0] == 400
    assert s.isle("POST", "/v2/oturumlar", b"[1]")[0] == 400
    assert s.isle("POST", "/v2/oturumlar", "\xff".encode("latin-1"))[0] == 400
    assert s.isle("POST", "/v2/oturumlar", b'{"oturumlar": {}}')[0] == 400
    assert s.isle("POST", "/v2/oturumlar", b"[" * 5000 + b"]" * 5000)[0] == 400
    fazla = {"oturumlar": [{"uuid": _u(i)} for i in range(51)]}
    assert s.isle("POST", "/v2/oturumlar", json.dumps(fazla).encode())[0] == 400
    assert s.isle("GET", "/v2/oturumlar", b"")[0] == 405
    assert s.isle("GET", "/v2/durum", b"x")[0] == 400
    assert s.isle("GET", "/v2/yok", b"")[0] == 404
    assert s.isle("GET", "/v2/durum?a=1", b"")[0] == 404


# ---------------------------------------------------------------- GET /v2/durum
def test_durum(ortam):
    s = ortam
    _pc_oturumu(s, s.kimya, [("basla", _t(10)), ("durdur", _t(10, 30))])
    s.clock.set_fake(_t(12))
    durum, d = s.servis.isle("GET", "/v2/durum", b"")
    assert durum == 200
    assert set(d) == {"pc_adi", "simdi", "ders_aktif", "bugun", "dersler", "mola_bakiye_sn",
                      "seri", "mola", "koc", "mola_kurali"}                    # gunluk kullanim ek alanlari
    assert d["mola"] is None and set(d["seri"]) == {"gun", "bugun_tuttu"} and set(d["koc"]) == {"durum", "eksik_dk"}
    assert d["pc_adi"] == "EV-PC" and d["simdi"] == "2026-12-06T12:00:00+03:00"
    assert d["ders_aktif"] is None                                             # ana sayfa yok
    assert d["dersler"] == [{"id": s.kimya, "ad": "Kimya", "renk": "#38bdf8"},
                            {"id": s.fizik, "ad": "Fizik", "renk": "#f97316"}]
    assert d["bugun"]["toplam_sn"] == 1800 and set(d["bugun"]) == {"toplam_sn", "hedef_sn", "dersler"}
    assert d["bugun"]["dersler"][0] == {"id": s.kimya, "ad": "Kimya", "renk": "#38bdf8", "sn": 1800, "plan_sn": 0}
    assert isinstance(d["mola_bakiye_sn"], int) and d["mola_bakiye_sn"] > 0      # 30 dk calisma mola kazandirir
    json.dumps(d)


def test_aktif_oturum_durumlari(ortam):
    from types import SimpleNamespace
    s = ortam
    oturum = {"id": 7, "course_id": s.kimya, "started_at": "2026-12-06T10:00:00+03:00"}
    for mod, beklenen in (("CALISMA", "calisiyor"), ("DURAKLAMA", "duraklatildi"), ("MOLA", "mola"),
                          ("IHTIYAC", "mola"), ("ASIM", "mola")):
        sayfa = SimpleNamespace(_makine=SimpleNamespace(durum=SimpleNamespace(
            mod=mod, aktif_oturum=oturum, ders_id=s.kimya)))
        api = DurumAPI(s, ana_sayfa=lambda sayfa=sayfa: sayfa).izinli({"oturum_yazma"})
        assert api.aktif_oturum() == {"ders_id": s.kimya, "ders_adi": "Kimya",
                                      "basladi": "2026-12-06T10:00:00+03:00", "durum": beklenen}


# ---------------------------------------------------------------- /v2/engel ve /v2/elle-engel
class SahteIstemci:
    son_hata = None

    def engelle(self, alanlar, sure_sn):
        return True

    def temizle(self):
        return True

    def kurulu_mu(self):
        return True

    def yardimci_durumu(self):
        from eklentiler.site_engeli import istemci as ist
        return {"kod": ist.TAMAM, "aktif": True, "bitis": None, "alan_sayisi": 0, "hata": None}


def _site_engeli(s, mod="bos"):
    durum = {"mod": mod}
    motor = mt.SiteEngelMotoru(Ayar(), istemci=SahteIstemci(), saat=lambda: s.clock.now().timestamp(),
                               mod_f=lambda: durum["mod"])
    motor.sunucu = ListeSunucusu(motor)
    motor.uygula(zorla=True)
    s.motor = motor
    return motor, durum


def test_engel_site_engeli_yoksa_503(ortam):
    assert ortam.servis.isle("GET", "/v2/engel", b"") == (503, {"hata": "site_engeli_kapali"})
    assert ortam.servis.isle("POST", "/v2/elle-engel", b'{"islem": "durdur"}')[0] == 503


def test_engel_paylasim_ozeti_aynen(ortam):
    motor, _ = _site_engeli(ortam)
    durum, e = ortam.servis.isle("GET", "/v2/engel", b"")
    oz = motor.paylasim_ozeti()
    assert durum == 200
    for k, v in oz.items():
        assert e[k] == v
    assert e["etkin"] is False and e["neden"] is None and e["bitis"] is None
    assert e["liste"] and all("alanlar" in x and "grup" in x for x in e["liste"]) and "gruplar" in e


def test_elle_engel_baslat_durdur(ortam):
    s = ortam
    _site_engeli(s)
    for govde in (b'{"islem": "baslat", "sure_dk": 30}', b'{"islem": "baslat", "sure_dk": true}',
                  b'{"islem": "uzat"}', b'{"islem": "baslat", "sure_dk": "25"}'):
        assert s.servis.isle("POST", "/v2/elle-engel", govde)[0] == 400
    durum, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "baslat", "sure_dk": 25}')
    assert durum == 200 and c["tamam"] is True and c["mesaj"] is None
    e = c["engel"]
    assert e["etkin"] is True and e["neden"] == "elle"
    assert datetime.fromisoformat(e["bitis"]) > s.clock.now()                  # kira bitisi
    durum, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "baslat", "sure_dk": null}')
    assert c["tamam"] is True                                                  # suresize uzatma
    durum, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "baslat", "sure_dk": 50}')
    assert c["tamam"] is False and c["mesaj"]                                  # kisaltma: PC kurali aynen
    durum, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "durdur"}')
    assert c["tamam"] is True and c["engel"]["etkin"] is False


def test_ders_engeli_telefondan_kapatilamaz(ortam):
    s = ortam
    motor, durum = _site_engeli(s, mod="calisma")
    motor.oturum_basladi()
    _, e = s.servis.isle("GET", "/v2/engel", b"")
    assert e["etkin"] is True and e["neden"] == "ders"
    d, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "baslat", "sure_dk": 25}')
    assert c["tamam"] is False and c["mesaj"]                                  # ders surerken elle baslatilmaz
    d, c = s.servis.isle("POST", "/v2/elle-engel", b'{"islem": "durdur"}')
    assert c["engel"]["etkin"] is True and c["engel"]["neden"] == "ders"       # ders engeli aynen surer


# ---------------------------------------------------------------- calisma araliklari (kalite bulgusu 1)
def test_telefon_duraklamasi_pc_ile_ortusunce_sure_kaybolmaz(ortam):
    """Telefonda 10:00-10:30 calis, duraklat; 10:30-12:00 PC'de calis; telefonu 12:00'de durdur. Gercek 120 dk."""
    s = ortam
    _pc_oturumu(s, s.kimya, [("basla", _t(10, 30)), ("durdur", _t(12))])
    s.clock.set_fake(_t(12, 5))
    c = _gonder(s, [_oturum(_u(1), s.fizik, _t(10), _t(12), 30 * 60, [(_t(10), _t(10, 30))])])
    assert c["alinan"] == [_u(1)]
    assert _gun_toplami(s) == 120 * 60
    assert sorted(_calisma_olaylari(s))[0] == (_t(10), _t(10, 30))            # gercek saatleriyle


def test_araliklar_bazinda_cakisma(ortam):
    s = ortam
    _pc_oturumu(s, s.kimya, [("basla", _t(10, 15)), ("durdur", _t(10, 45))])
    s.clock.set_fake(_t(12))
    r = s.api.dis_oturum_ekle(s.fizik, _iso(_t(10)), _iso(_t(11)), 40 * 60,
                              [[_iso(_t(10)), _iso(_t(10, 20))], [_iso(_t(10, 40)), _iso(_t(11))]])
    assert (r["yazilan_sn"], r["cakisan_sn"]) == (30 * 60, 10 * 60)
    assert _gun_toplami(s) == 30 * 60 + 30 * 60


@pytest.mark.parametrize("araliklar, kod", [
    ([], "zaman"), ("x", "zaman"), ([["a", "b"]], "zaman"), ([[1, 2]], "zaman"), ([["2026-12-06T08:00:00+03:00"]], "zaman"),
    ([["2026-12-06T08:10:00+03:00", "2026-12-06T08:00:00+03:00"]], "sure"),                       # ters
    ([["2026-12-06T07:50:00+03:00", "2026-12-06T08:20:00+03:00"]], "sure"),                       # disarida
    ([["2026-12-06T08:00:00+03:00", "2026-12-06T08:20:00+03:00"],
      ["2026-12-06T08:10:00+03:00", "2026-12-06T08:25:00+03:00"]], "sure"),                       # ust uste
    ([["2026-12-06T08:00:00+03:00", "2026-12-06T08:10:00+03:00"]], "sure"),                       # toplam != net
    ([["2026-12-06T08:00:00+03:00", "2026-12-06T08:00:01+03:00"]] * 501, "zaman"),               # cok fazla
])
def test_aralik_dogrulama(ortam, araliklar, kod):
    with pytest.raises(ValueError) as h:
        ortam.api.dis_oturum_ekle(ortam.kimya, "2026-12-06T08:00:00+03:00", "2026-12-06T08:30:00+03:00", 1200,
                                  araliklar)
    assert str(h.value) == kod
    assert ortam.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0


def test_aralik_yuvarlama_payi(ortam):
    r = ortam.api.dis_oturum_ekle(ortam.kimya, "2026-12-06T08:00:00+03:00", "2026-12-06T08:30:00+03:00", 1201,
                                  [["2026-12-06T08:00:00+03:00", "2026-12-06T08:10:00+03:00"],
                                   ["2026-12-06T08:20:00+03:00", "2026-12-06T08:30:00+03:00"]])
    assert r["yazilan_sn"] == 1200                                              # yazilan = gercek araliklar


# ---------------------------------------------------------------- PC'de calisilmis gibi (kullanici karari)
def test_mola_odulu_pc_ile_ayni(ortam, tmp_path):
    s = ortam
    s.breaks.repo.add(0, s.clock.now_iso(), -600, "penalty", None)                 # 10 dk eksi bakiye
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(10), _t(10, 50), 40 * 60,
                        [(_t(10), _t(10, 20)), (_t(10, 30), _t(10, 50))])])
    telefon = s.breaks.balance(0)
    # ayni calismayi (20 + 20 dk, arada duraklama) PC'de yapan ikinci ortam
    db = Database(str(tmp_path / "pc.db"))
    migrate(db)
    c = Clock()
    c.set_fake(_t(9))
    pc = ServiceContainer(db, c)
    k = pc.courses.create("Kimya", "#38bdf8")
    kid = k["id"] if isinstance(k, dict) else k
    pc.breaks.repo.add(0, c.now_iso(), -600, "penalty", None)
    pc.clock = c
    _pc_oturumu(pc, kid, [("basla", _t(10)), ("duraklat", _t(10, 20)), ("devam", _t(10, 30)), ("durdur", _t(10, 50))])
    assert telefon == pc.breaks.balance(0) and telefon > -600
    assert any(r["reason"] == "penalty_clear" for r in s.breaks.movements(0))   # once eksi bakiye kapanir
    db.close()


def test_oturum_bitti_yayinlanir_sorular_acilmaz(ortam, monkeypatch):
    s = ortam
    tazele = []
    monkeypatch.setattr(DurumAPI, "ekrani_tazele", lambda self, d=None: tazele.append(d) or True)
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(10), _t(10, 30), 1800), _oturum(_u(2), s.fizik, _t(11), _t(11, 20), 1200)])
    assert [(o["ders_id"], o["net_sn"], o["kaynak"]) for o in s.olaylar] == [(s.kimya, 1800, "telefon"),
                                                                             (s.fizik, 1200, "telefon")]
    assert all(o["oturum_id"] for o in s.olaylar) and tazele == [s.fizik]      # tek tazeleme
    # tamami cakisan oturum: yazilmadi -> olay yok
    s.olaylar.clear()
    _gonder(s, [_oturum(_u(3), s.fizik, _t(10), _t(10, 30), 1800)])
    assert s.olaylar == []


def test_pc_oturumu_surerken_oturum_bitti_yayinlanmaz(ortam, monkeypatch):
    s = ortam
    monkeypatch.setattr(DurumAPI, "aktif_oturum", lambda self: {"ders_id": s.kimya})
    monkeypatch.setattr(DurumAPI, "ekrani_tazele", lambda self, d=None: True)
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.fizik, _t(10), _t(10, 30), 1800)])
    assert s.olaylar == [] and _gun_toplami(s) == 1800                       # site engeli dersin engelini kaldirmasin


def test_ekrani_tazele_ana_sayfa(ortam):
    from types import SimpleNamespace
    cagri = []
    sayfa = SimpleNamespace(hedef_yenile=lambda: cagri.append("hedef"), ders_listesi_yenile=lambda: cagri.append("liste"),
                            _update_break_display=lambda cid: cagri.append(("bakiye", cid)))
    api = DurumAPI(ortam, ana_sayfa=lambda: sayfa)
    with pytest.raises(PermissionError):
        api.izinli({"yerel_ag_sunucusu"}).ekrani_tazele()
    assert api.izinli({"oturum_yazma"}).ekrani_tazele(7) is True
    assert cagri[:3] == ["hedef", "liste", ("bakiye", 7)]
    assert DurumAPI(ortam).izinli({"oturum_yazma"}).ekrani_tazele() is False   # ana sayfa yok


def test_gecmis_gun_borc_devri_yeniden_hesaplanir(ortam, monkeypatch):
    s = ortam
    cagri = []
    monkeypatch.setattr(s.debts, "gun_yeniden_hesapla", lambda g: cagri.append(g))
    s.clock.set_fake(_t(12))
    s.api.dis_oturum_ekle(s.kimya, _iso(_t(10, gun=5)), _iso(_t(10, 30, gun=5)), 1800)
    s.api.dis_oturum_ekle(s.kimya, _iso(_t(10)), _iso(_t(10, 30)), 1800)          # bugun: yeniden hesap yok
    s.api.dis_oturum_ekle(s.fizik, _iso(_t(2, gun=6)), _iso(_t(2, 30, gun=6)), 1800)   # 02:00 -> mantiksal dun
    from datetime import date
    assert cagri == [date(2026, 12, 5), date(2026, 12, 5)]


def test_borc_gun_yeniden_hesapla_zinciri():
    from tests.ortam_borc import CAR, MAT, PZT, SAL, _cal, _kur
    s = _kur(calisma=[_cal(MAT, PZT, 20)], bugun=CAR)
    s.borc.carry_over(PZT)
    s.borc.carry_over(SAL)
    assert s.borc.borc_gunu(SAL) == {MAT: 2400} and s.borc.borc_gunu(CAR) == {MAT: 3600 + 2400}
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (MAT, f"{PZT.isoformat()}T12:00:00+03:00", 2400))          # pazartesiye sonradan 40 dk
    assert s.borc.gun_yeniden_hesapla(PZT) == 2
    assert s.borc.borc_gunu(SAL) == {} and s.borc.borc_gunu(CAR) == {MAT: 3600}
    assert s.borc.gun_yeniden_hesapla(CAR) == 0                                 # bugun/islenmemis: dokunulmaz


# ---------------------------------------------------------------- guvenlik 2. tur
@pytest.mark.parametrize("aktif, mod", [("hata", "bos"), (None, "hata"), (None, "calisma")])
def test_pc_durumu_belirsizse_oturum_bitti_yayinlanmaz(ortam, monkeypatch, aktif, mod):
    s = ortam

    def oku(deger):
        def f(self):
            if deger == "hata":
                raise RuntimeError("okunamadi")
            return deger
        return f
    monkeypatch.setattr(DurumAPI, "aktif_oturum", oku(aktif))
    monkeypatch.setattr(DurumAPI, "mod", oku(mod))
    monkeypatch.setattr(DurumAPI, "ekrani_tazele", lambda self, d=None: True)
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(10), _t(10, 30), 1800)])
    assert s.olaylar == [] and _gun_toplami(s) == 1800


def test_istek_basina_toplam_aralik_siniri(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    bas = _t(8)
    tek = [(bas + timedelta(seconds=2 * i), bas + timedelta(seconds=2 * i + 1)) for i in range(250)]
    o1 = _oturum(_u(1), s.kimya, bas, _t(9), 250, tek)
    o2 = _oturum(_u(2), s.fizik, bas, _t(9), 250, tek + [(_t(8, 30), _t(8, 30) + timedelta(seconds=1))])
    o2["net_sn"] = 251
    durum, c = s.servis.isle("POST", "/v2/oturumlar", json.dumps({"oturumlar": [o1, o2]}).encode())
    assert durum == 400 and s.db.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 0
    c = _gonder(s, [o1])
    assert c["alinan"] == [_u(1)]


def test_borc_istek_sonunda_en_eski_gunden_bir_kez(ortam, monkeypatch):
    s = ortam
    cagri = []
    monkeypatch.setattr(s.debts, "gun_yeniden_hesapla", lambda g: cagri.append(g))
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(10, gun=5), _t(10, 30, gun=5), 1800),
                _oturum(_u(2), s.kimya, _t(10, gun=3), _t(10, 30, gun=3), 1800),
                _oturum(_u(3), s.kimya, _t(10), _t(10, 30), 1800)])
    from datetime import date
    assert cagri == [date(2026, 12, 3)]
    with pytest.raises(PermissionError):
        DurumAPI(s).izinli({"yerel_ag_sunucusu"}).borc_yeniden_hesapla("2026-12-03")
    with pytest.raises(ValueError):
        s.api.borc_yeniden_hesapla("2026-12-06")                              # bugun/gelecek degil


def test_borc_yeniden_hesap_tek_islem(monkeypatch):
    from tests.ortam_borc import CAR, MAT, PZT, SAL, _cal, _kur, _satirlar
    s = _kur(calisma=[_cal(MAT, PZT, 20)], bugun=CAR)
    s.borc.carry_over(PZT)
    s.borc.carry_over(SAL)
    once = [tuple(r) for r in _satirlar(s)]
    s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES (?,?,?)",
                      (MAT, f"{PZT.isoformat()}T12:00:00+03:00", 2400))
    s.db.conn.commit()
    gercek = s.borc.eksik_hesapla

    def bozuk(d):
        if d == SAL:
            raise RuntimeError("yarida")
        return gercek(d)
    monkeypatch.setattr(s.borc, "eksik_hesapla", bozuk)
    assert s.borc.gun_yeniden_hesapla(PZT) == 0
    assert [tuple(r) for r in _satirlar(s)] == once                           # hicbir gun degismedi


def test_uzun_telefon_dersi_basi_sonu_12_saati_asinca_da_alinir(ortam):
    """20 Aralik: 05:00'te baslayip molalarla 21:30'a dek suren telefon dersi (bas-son 16,5 sa, net 9 sa) eskiden
    "sure" diye reddediliyor, telefon onu gonderildi sayinca bugunku toplamdan dusuyordu."""
    s = ortam
    s.clock.set_fake(_t(22))
    araliklar = [(_t(5), _t(8)), (_t(9), _t(12)), (_t(18, 30), _t(21, 30))]
    c = _gonder(s, [_oturum(_u(1), s.kimya, _t(5), _t(21, 30), 9 * 3600, araliklar)])
    assert c == {"alinan": [_u(1)], "reddedilen": []}
    assert _gun_toplami(s) == 9 * 3600


def test_tek_telefon_oturumunda_sinirlar_korunur(ortam):
    s = ortam
    s.clock.set_fake(datetime(2026, 12, 8, 23, 0, tzinfo=TZ))
    bas = datetime(2026, 12, 6, 20, 0, tzinfo=TZ)
    # bas-son 49 sa: reddedilir
    c = _gonder(s, [_oturum(_u(2), s.kimya, bas, bas + timedelta(hours=49), 3600)])
    assert c["reddedilen"] == [{"uuid": _u(2), "neden": "sure"}]
    # net 17 sa (tek aralik): reddedilir
    c = _gonder(s, [_oturum(_u(3), s.kimya, bas, bas + timedelta(hours=17), 17 * 3600)])
    assert c["reddedilen"] == [{"uuid": _u(3), "neden": "sure"}]


# ---------------------------------------------------------------- mola_sn: telefonda mola hakkindan kullanilan (20 Aralik)
def _mola_hareketleri(s):
    return [dict(r) for r in s.db.conn.execute(
        "SELECT amount_seconds, reason, ref_id FROM break_movements WHERE ref_id LIKE 'telefon:%'").fetchall()]


def _molali(uuid, ders, mola_sn):
    """10:00-11:00: 10:00-10:20 calisma, 10:20-10:50 mola (telefon), 10:50-11:00 calisma."""
    o = _oturum(uuid, ders, _t(10), _t(11), 30 * 60, [(_t(10), _t(10, 20)), (_t(10, 50), _t(11))])
    o["mola_sn"] = mola_sn
    return o


def test_telefon_molasi_bakiyeden_bir_kez_duser(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(1), s.kimya, _t(8), _t(9), 60 * 60)])               # once mola kazanilir
    once = s.breaks.balance(0)
    assert once > 0
    _gonder(s, [_molali(_u(2), s.kimya, 30 * 60)])
    sonra = s.breaks.balance(0)
    hareket = _mola_hareketleri(s)
    assert hareket == [{"amount_seconds": -1800, "reason": "planned_break", "ref_id": f"telefon:{_u(2)}"}]
    # ikinci gonderim (ayni uuid) ve dogrudan ikinci cagri dusmez
    _gonder(s, [_molali(_u(2), s.kimya, 30 * 60)])
    assert s.api.dis_mola_dus(_u(2), 1800, _iso(_t(10)), _iso(_t(11)), 1800) == 0
    assert len(_mola_hareketleri(s)) == 1
    assert s.breaks.balance(0) == sonra                                       # tekrar gonderim bakiyeyi degistirmez
    assert sonra < once + 30 * 60                                             # 30 dk calisma odulu - 30 dk mola


@pytest.mark.parametrize("mola", [-60, 0, True, 1.5, "1800", None, 6 * 3600 + 1, 31 * 60 + 61])
def test_gecersiz_mola_sn_yok_sayilir_oturum_yine_yazilir(ortam, mola):
    s = ortam
    s.clock.set_fake(_t(12))
    c = _gonder(s, [_molali(_u(3), s.kimya, mola)])
    assert c["alinan"] == [_u(3)] and c["reddedilen"] == []                     # oturum bozulmaz
    assert _mola_hareketleri(s) == []                                         # eksi/gecersiz deger bakiye SISIRMEZ


def test_mola_sn_yoksa_eski_bicim_aynen(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    _gonder(s, [_oturum(_u(4), s.kimya, _t(10), _t(11), 30 * 60)])
    assert _mola_hareketleri(s) == []


def test_mola_reddedilen_oturumda_da_bir_kez_duser_tekrarda_dusmez(ortam):
    s = ortam
    s.clock.set_fake(_t(12))
    o = _molali(_u(5), 999, 600)                                              # ders PC'de silinmis: ders_yok
    c = _gonder(s, [o])
    assert c["reddedilen"] == [{"uuid": _u(5), "neden": "ders_yok"}]
    assert [r["amount_seconds"] for r in _mola_hareketleri(s)] == [-600]
    _gonder(s, [o])                                                           # yeniden deneme: ikinci kez dusmez
    assert len(_mola_hareketleri(s)) == 1


def test_mola_izin_yoksa_dusmez(ortam):
    with pytest.raises(PermissionError):
        DurumAPI(ortam).izinli({"yerel_ag_sunucusu"}).dis_mola_dus(_u(6), 600, _iso(_t(10)), _iso(_t(11)), 1800)
    with pytest.raises(ValueError):
        ortam.api.dis_mola_dus("BOZUK", 600, _iso(_t(10)), _iso(_t(11)), 1800)
    assert _mola_hareketleri(ortam) == []


def test_durum_mola_kurali_ders_basina(ortam):
    s = ortam
    s.clock.set_fake(_t(10))                                                  # ayar dersin olusturulmasindan sonra
    s.courses.update_settings(s.fizik, work_minutes=50, break_minutes=10, reward_multiplier=1.5)
    s.clock.set_fake(_t(11))
    _, d = s.servis.isle("GET", "/v2/durum", b"")
    k = d["mola_kurali"]
    assert k[str(s.kimya)] == [60.0, 10.0, 1.0]                               # varsayilan ders ayari
    assert k[str(s.fizik)] == [50.0, 10.0, 1.5]
    json.dumps(d)
