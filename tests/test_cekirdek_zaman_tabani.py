"""Cekirdek zaman tabani: oturum makinesinden WorkService'e giden zaman damgalari dogrulanir.

- Saat calisirken her saniye esik altinda ileri kaydirilip uygulama zorla kapatilirsa (kalp atisi gelecek ani yazar),
  yeniden acilista calisma ve mola odulu sismez (kapanis ani = min(guncelleme_ts, calisma_siniri_ts), servis ayrica
  simdiyle ve azami parcayla kirpar).
- Yazilamayan asim cezasi kaybolmaz (bekleyen_ceza, yeniden deneme, yeniden acilista da).
- Uykudan donup zamanlayicidan once Duraklat'a basilirsa uyku calisma sayilmaz.
- Degismezler (rastgele olay dizisi + saat oynatma): kayitli net <= gercek gecen sure; odul = f(net).

Sahte duvar + monotonik saat, gecici SQLite (tmp_path). Qt yok; gercek derslik.db'ye dokunulmaz.
"""
import random
from datetime import datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from core import oturum_makinesi as om
from core.engine import earned_break_exact
from database.db import Database
from database.ekler.aktif_durum import AktifDurumDeposu
from database.migrations import migrate
from services.container import ServiceContainer
from services.mola_asim_servisi import MolaAsimServisi

TZ = timezone(timedelta(hours=3))
BAS = datetime(2026, 12, 21, 10, 0, tzinfo=TZ).timestamp()


class Saat:
    """Gercek saat gibi (_fake None). gercek: gecen gercek sure; kayma: duvar saatinin gercekten farki;
    surec_tabani: bu surecin monotonik baslangici (yeniden acilista degisir)."""
    _fake = None

    def __init__(self):
        self.gercek = 0.0
        self.kayma = 0.0
        self.taban = 1000.0
        self.en_buyuk_kayma = 0.0

    @property
    def t(self):
        return BAS + self.gercek + self.kayma

    def now(self):
        return datetime.fromtimestamp(self.t, TZ)

    def now_iso(self):
        return self.now().isoformat()

    def mono(self):
        return self.taban + self.gercek

    def ilerle(self, sn, kayma=0.0):
        self.gercek += sn
        self.kayma += kayma
        self.en_buyuk_kayma = max(self.en_buyuk_kayma, self.kayma)


class Surec:
    """Bir uygulama sureci: servisler + makine + yan etki uygulayici (ayni veritabani dosyasi)."""

    def __init__(self, yol, saat):
        self.saat = saat
        self.db = Database(str(yol))
        migrate(self.db)
        self.s = ServiceContainer(self.db, saat)
        self.s.work._monoton = saat.mono
        self.s.breaks._iki_saat = gs.IkiSaat(duvar=lambda: saat.t, monoton=saat.mono)
        self.m = om.OturumMakinesi(saat=saat.now, monoton=saat.mono)
        self.mas = MolaAsimServisi(self.s, self.m)

    def uygula(self, etkiler):
        self.mas.uygula(etkiler)
        self.mas.kalici_senkron()

    def kapat(self):
        self.db.close()


@pytest.fixture
def yol(tmp_path):
    return tmp_path / "zaman.db"


def _ders(p):
    return p.s.courses.create("Mat", "#112233")["id"]


def _baslat(p, cid):
    p.m.durum.ders_id = cid
    o = p.s.work.start(cid)
    p.uygula(p.m.baslat(o))
    return o


def _yeniden_ac(yol, saat, eski):
    eski.kapat()
    saat.taban += 50_000.0              # yeni surec: monotonik taban farkli (yeniden baslatma ya da reboot)
    p = Surec(yol, saat)
    p.uygula(p.m.geri_yukle(p.mas.aktif_durum_oku(), p.s.work.get_active()))
    return p


def _olaylar(p, sid):
    return [tuple(r) for r in p.db.conn.execute(
        "SELECT start_ts, end_ts, event_type FROM timeline_events WHERE session_id=? ORDER BY id", (sid,))]


def _odul_toplami(p):
    r = p.db.conn.execute("SELECT COALESCE(SUM(amount_seconds),0) FROM break_movements "
                          "WHERE reason IN ('work','penalty_clear')").fetchone()
    return int(r[0])


# ------------------------------------------------------------------ ileri kaydirma + zorla kapatma
def test_ileri_kaydirip_zorla_kapatinca_calisma_ve_odul_sismez(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    for _ in range(600):                # 10 gercek dakika, her saniye +50 sn kayma (askiya alma esiginin altinda)
        saat.ilerle(1, kayma=50)
        p.uygula(p.m.yenile())
    assert p.s.work.compute_net_seconds(o["id"]) == 600
    assert p.mas.aktif_durum_oku()["guncelleme_ts"] > BAS + 3 * 3600      # kalp atisi gelecek ani yazdi
    saat.kayma = 0.0                    # saat duzeltildi (zorla kapatilmis uygulama kapaliyken)
    saat.ilerle(300)
    p = _yeniden_ac(yol, saat, p)
    olaylar = _olaylar(p, o["id"])
    assert olaylar[0] == (datetime.fromtimestamp(BAS, TZ).isoformat(),
                          datetime.fromtimestamp(BAS + 600, TZ).isoformat(), "work")
    assert p.s.work.compute_net_seconds(o["id"]) == 600
    assert p.s.breaks.balance(0) == 100                                    # 10 dk calisma -> 100 sn mola
    assert all(datetime.fromisoformat(b).timestamp() <= saat.t for b, _, _ in olaylar)   # gelecek damga yok
    assert p.m.durum.duraklatildi and p.m.durum.gecen_sn == 600
    p.kapat()


def test_calisma_siniri_olmayan_eski_kayitta_simdiyle_ve_azami_parcayla_sinirli(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    saat.ilerle(600)
    p.uygula(p.m.yenile())
    p.mas.kalici_senkron(zorla=True)
    depo = AktifDurumDeposu(p.db)
    kayit = depo.oku()
    depo.yaz(dict(kayit, guncelleme_ts=BAS + 3 * 86400, calisma_siniri_ts=None))   # eski surumun gelecek damgasi
    saat.ilerle(1200)                                                            # 20 dk kapali kaldi
    p = _yeniden_ac(yol, saat, p)
    assert p.s.work.compute_net_seconds(o["id"]) <= saat.gercek                 # gercek gecen sureyi asmaz
    p.kapat()

    saat2 = Saat()
    p = Surec(yol.parent / "azami.db", saat2)
    o = _baslat(p, _ders(p))
    p.mas.kalici_senkron(zorla=True)
    depo = AktifDurumDeposu(p.db)
    depo.yaz(dict(depo.oku(), guncelleme_ts=BAS + 3 * 86400, calisma_siniri_ts=None))
    saat2.ilerle(6 * 3600)                                                       # 6 saat sonra acildi
    p = _yeniden_ac(yol.parent / "azami.db", saat2, p)
    assert p.s.work.compute_net_seconds(o["id"]) == om.AZAMI_PARCA_DK * 60       # tek olay azami parcayi asmaz
    p.kapat()


def test_duraklat_at_gelecek_damgayi_olayin_simdisiyle_sinirlar(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    saat.ilerle(600)
    an = p.s.work.duraklat_at(o["id"], saat.t + 10_000)
    assert an.timestamp() == pytest.approx(BAS + 600)
    assert p.s.work.compute_net_seconds(o["id"]) == 600
    assert p.s.breaks.balance(0) == 100
    p.kapat()


def test_duraklat_at_gecmis_damgayi_aynen_kullanir_ve_baslangictan_once_kapatmaz(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    saat.ilerle(600)
    assert p.s.work.duraklat_at(o["id"], BAS + 240).timestamp() == pytest.approx(BAS + 240)
    p.s.work.resume(o["id"])
    bas2 = saat.t
    saat.ilerle(60)
    assert p.s.work.duraklat_at(o["id"], BAS - 999).timestamp() == pytest.approx(bas2)
    assert p.s.work.compute_net_seconds(o["id"]) == 240
    p.kapat()


# ------------------------------------------------------------------ uyku + zamanlayicidan once gelen olay
def test_uykudan_donunce_zamanlayicidan_once_duraklat_uykuyu_calisma_saymaz(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    for _ in range(300):
        saat.ilerle(1)
        p.uygula(p.m.yenile())
    saat.ilerle(2 * 3600)               # uyku (Windows: monotonik de uykuyu sayar)
    p.uygula(p.m.duraklat())            # zamanlayici henuz tiklamadi
    assert p.s.work.compute_net_seconds(o["id"]) == 300
    assert p.m.durum.duraklatildi
    p.kapat()


def test_uykudan_donunce_once_gelen_kamera_olayi_da_uykuyu_calisma_saymaz(yol):
    saat = Saat()
    p = Surec(yol, saat)
    o = _baslat(p, _ders(p))
    for _ in range(120):
        saat.ilerle(1)
        p.uygula(p.m.yenile())
    saat.ilerle(3600)
    p.uygula(p.m.kamera("phone_seen"))
    assert p.s.work.compute_net_seconds(o["id"]) == 120
    p.uygula(p.m.kamera("phone_gone"))  # uyku duraklatmasi elle sayilir: kamera kendiliginden surdurmez
    assert p.m.durum.duraklatildi
    p.kapat()


# ------------------------------------------------------------------ yazilamayan asim cezasi
def _asima_gotur(p, saat, cid):
    p.s.breaks.add_earned(0, 120, reason="work")
    p.uygula(p.m.mola_kullan())
    assert p.m.durum.mola_modu
    for _ in range(122 + 300):          # 2 dk mola + 5 dk asim
        saat.ilerle(1)
        p.uygula(p.m.yenile())
    assert p.m.durum.asim_aktif
    return p.m.asim_sn()


def _ceza_sayisi(p):
    return p.db.conn.execute("SELECT COUNT(*), COALESCE(SUM(unauthorized_seconds),0) FROM penalties").fetchone()


def test_yazilamayan_asim_cezasi_bekler_ve_sonraki_olayda_bir_kez_yazilir(yol, monkeypatch):
    saat = Saat()
    p = Surec(yol, saat)
    cid = _ders(p)
    p.m.durum.ders_id = cid
    asim = _asima_gotur(p, saat, cid)
    asil = p.s.penalties.apply_unauthorized_break

    def kilitli(*a, **k):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(p.s.penalties, "apply_unauthorized_break", kilitli)
    p.uygula(p.m.devam())               # asim kapandi ama ceza yazilamadi
    assert not p.m.durum.asim_aktif
    assert len(p.m.durum.bekleyen_ceza) == 1 and p.m.durum.bekleyen_ceza[0]["sn"] == asim
    assert tuple(_ceza_sayisi(p)) == (0, 0)
    monkeypatch.setattr(p.s.penalties, "apply_unauthorized_break", asil)
    p.uygula(p.m.mola_kullan())         # sonraki olay yeniden dener
    assert tuple(_ceza_sayisi(p)) == (1, asim)
    assert p.m.durum.bekleyen_ceza == []
    p.uygula(p.m.mola_kullan())
    p.uygula(p.m.devam())
    assert tuple(_ceza_sayisi(p)) == (1, asim)                           # ikinci kez yazilmaz
    p.kapat()


def test_bekleyen_ceza_kapanip_acilinca_da_yazilir(yol, monkeypatch):
    saat = Saat()
    p = Surec(yol, saat)
    cid = _ders(p)
    p.m.durum.ders_id = cid
    asim = _asima_gotur(p, saat, cid)
    monkeypatch.setattr(p.s.penalties, "apply_unauthorized_break",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk dolu")))
    p.uygula(p.m.durdur())
    assert p.mas.aktif_durum_oku()["bekleyen_ceza"]                      # kayitta saklandi (mod BOS olsa da)
    monkeypatch.undo()
    saat.ilerle(60)
    p = _yeniden_ac(yol, saat, p)
    assert tuple(_ceza_sayisi(p)) == (1, asim)
    assert p.m.durum.bekleyen_ceza == []
    p.uygula(p.m.geri_yukle(p.mas.aktif_durum_oku(), p.s.work.get_active()))
    assert tuple(_ceza_sayisi(p)) == (1, asim)
    p.kapat()


def test_yeniden_denenen_ceza_asim_anindaki_katsayiyla_yazilir(yol, monkeypatch):
    saat = Saat()
    p = Surec(yol, saat)
    cid = _ders(p)
    p.m.durum.ders_id = cid
    asim = _asima_gotur(p, saat, cid)
    katsayi = float(p.s.courses.get_settings_at(cid)["unauthorized_penalty_multiplier"])
    monkeypatch.setattr(p.s.penalties, "apply_unauthorized_break",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk dolu")))
    p.uygula(p.m.durdur())
    monkeypatch.undo()
    saat.ilerle(600)
    p.s.courses.update_settings(cid, unauthorized_penalty_multiplier=katsayi + 3)   # arada katsayi yukseldi
    saat.ilerle(60)
    p = _yeniden_ac(yol, saat, p)
    satir = p.db.conn.execute("SELECT unauthorized_seconds, multiplier, penalty_seconds FROM penalties").fetchall()
    assert [tuple(r) for r in satir] == [(asim, katsayi, int(round(asim * katsayi)))]
    p.kapat()


def test_bozuk_bekleyen_ceza_kaydi_yok_sayilir():
    m = om.OturumMakinesi(saat=lambda: datetime.fromtimestamp(BAS, TZ))
    m.geri_yukle({"mod": om.BOS, "bekleyen_ceza": "{bozuk", "guncelleme_ts": BAS}, None)
    assert m.durum.bekleyen_ceza == []
    m.geri_yukle({"mod": om.BOS, "bekleyen_ceza": '[{"ders_id": 1, "sn": -5}, {"ders_id": 2, "sn": 30}]',
                  "guncelleme_ts": BAS}, None)
    assert m.durum.bekleyen_ceza == [{"ders_id": 2, "sn": 30, "anahtar": None}]


# ------------------------------------------------------------------ degismezler (rastgele olay dizisi)
def _rastgele_senaryo(yol, tohum):
    r = random.Random(tohum)
    saat = Saat()
    p = Surec(yol, saat)
    cid = _ders(p)
    p.m.durum.ders_id = cid
    for _ in range(70):
        secim = r.random()
        d = p.m.durum
        if secim < 0.45:                                     # zaman gecer; duvar saati kayabilir
            sn = r.randint(1, 40)
            kayma = r.choice([0, 0, 0, r.randint(1, 45), -r.randint(1, sn)])
            saat.ilerle(sn, kayma=kayma)
            p.uygula(p.m.yenile())
        elif secim < 0.55:
            if d.aktif_oturum is None and not (d.mola_modu or d.ihtiyac_modu or d.asim_aktif):
                _baslat(p, cid)
        elif secim < 0.62:
            p.uygula(p.m.duraklat())
        elif secim < 0.72:
            p.uygula(p.m.devam())
        elif secim < 0.77:
            p.uygula(p.m.mola_kullan())
        elif secim < 0.81:
            p.uygula(p.m.durdur())
        elif secim < 0.86:                                   # uyku (monotonik de sayar)
            saat.ilerle(r.randint(61, 4000))
        elif secim < 0.90:
            p.uygula(p.m.kamera(r.choice(["phone_seen", "phone_gone", "person_lost", "person_seen"])))
        else:                                                # zorla kapatma; kapaliyken saat duzeltilebilir
            if r.random() < 0.6:
                saat.kayma = r.choice([0.0, saat.kayma, saat.kayma - r.randint(0, 600)])
            saat.ilerle(r.randint(0, 3000))
            p = _yeniden_ac(yol, saat, p)
    acik = p.s.work.get_active()
    if acik:
        p.s.work.stop(acik["id"])
    return p, saat


@pytest.mark.parametrize("tohum", range(30))
def test_degismez_kayitli_net_gercek_sureyi_asmaz_ve_odul_nete_esit(tmp_path, tohum):
    p, saat = _rastgele_senaryo(tmp_path / f"r{tohum}.db", tohum)
    oturumlar = p.db.conn.execute("SELECT id, net_seconds FROM work_sessions").fetchall()
    olay_sayisi = p.db.conn.execute("SELECT COUNT(*) FROM timeline_events WHERE event_type='work'").fetchone()[0]
    toplam_net = 0
    for sid, net in oturumlar:
        assert net is not None and net >= 0
        assert net == p.s.work.compute_net_seconds(sid)
        toplam_net += net
    # Kayitli net, bastan bu yana gecen gercek sureyi asmaz (olay basina en fazla 2 sn yuvarlama/tolerans payi).
    assert toplam_net <= saat.gercek + 2 * olay_sayisi
    # Hicbir olay "gercek simdi + duvar saatinin gercekten en fazla ileride oldugu miktar"dan sonra damgalanmaz:
    # gelecek uydurulmaz (geri alinan saatte olay gercek gecen sureyle kapanabilir, bu yuzden son duvar okunmaz).
    for bas, bit in p.db.conn.execute("SELECT start_ts, end_ts FROM timeline_events").fetchall():
        for an in (bas, bit):
            if an:
                assert datetime.fromisoformat(an).timestamp() <= BAS + saat.gercek + saat.en_buyuk_kayma + 1e-6
    # Odul = f(net): oturum basina en fazla 1 sn kesir kaybi (varsayilan 60 dk calisma / 10 dk mola).
    beklenen = earned_break_exact(toplam_net, 60, 10)
    assert beklenen - len(oturumlar) - 1 <= _odul_toplami(p) <= beklenen + 1
    p.kapat()
