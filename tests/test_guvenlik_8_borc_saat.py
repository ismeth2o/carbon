"""Tur 8: saat ileri alininca yasanmamis gunlere borc yazilmamali (services/debt_service.py).

Sahte duvar + monotonik saat, gecici (bellek) SQLite. Qt yok; gercek derslik.db'ye dokunulmaz.
"""
import sqlite3
from datetime import date, datetime, timedelta, timezone

from core import guvenli_saat as gs
from services.debt_service import DebtService

TZ = timezone(timedelta(hours=3))
GUN = 86400
D = date(2026, 12, 16)
MAT = 1


def an(d, sa=10):
    return datetime(d.year, d.month, d.day, sa, 0, tzinfo=TZ).timestamp()


class Saatler:
    """Duvar (elle degistirilebilir) + monotonik (yalniz gercek zamanla ilerler)."""

    def __init__(self, t):
        self.t = float(t)
        self.m = 5000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    # core.clock.Clock arayuzu (gercek saat gibi: _fake None)
    _fake = None

    def now(self):
        return datetime.fromtimestamp(self.t, TZ)

    def now_iso(self):
        return self.now().isoformat()


class Ayar:
    def get(self, k, v=None):
        return {"work.carry_over_enabled": True, "work.debt_max_minutes": 600, "general.day_start_hour": 4}.get(k, v)


class Prg:
    """ProgramServisi'nin borc servisinin kullandigi kismi: her gun MAT 60 dk plan."""
    hedef = None

    def __init__(self):
        self.calisma = {}                       # iso gun -> {ders: sn}

    def etkin_plan(self, d):
        return {MAT: 60}

    def iptal_mi(self, d):
        return False

    def gun_toplami(self, iso):
        return dict(self.calisma.get(iso, {}))

    def ders_idleri(self):
        return {MAT}, [MAT]


class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE debts (id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER, amount REAL,"
                          " reason TEXT, created_at TEXT)")


def _servis(db, prg, saat, iki=True):
    """iki=True: uygulama surec basinda guvenli saat kurar (gercek acilis gibi)."""
    k = gs.IkiSaat(duvar=lambda: saat.t, monoton=lambda: saat.m) if iki else gs.TekSaat(lambda: saat.t)
    return DebtService(db, Ayar(), saat, program=prg, iki_saat=k)


def _devirler(db):
    return sorted(r[0] for r in db.conn.execute("SELECT reason FROM debts WHERE reason LIKE 'deficit:%'"))


def test_acikken_saat_ileri_alininca_yasanmamis_gunlere_borc_yazilmaz():
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 0                       # baslangic = D
    saat.ilerle(3600)
    saat.t += 4 * GUN                                        # saat elle 4 gun ileri
    assert b.bugun() == D
    assert b.carry_over_missing() == 0
    assert _devirler(db) == []


def test_tek_saatle_eski_davranis_ayni_durumda_borc_yazardi():
    """Karsilastirma: guvenli saat olmadan (duvar saati) ayni senaryo 4 gun borc yazar (hatanin kendisi)."""
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    b = _servis(db, prg, saat, iki=False)
    b.carry_over_missing()
    saat.t += 4 * GUN
    assert b.carry_over_missing() == 4


def test_acilista_saat_ilerideyse_yazilan_borclar_saat_duzelince_silinir_ve_gercek_veriyle_hesaplanir():
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    _servis(db, prg, saat).carry_over_missing()              # baslangic = D (gercek gun)
    saat.t += 4 * GUN                                        # kapaliyken saat ileri alindi, uygulama acildi
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 4
    assert _devirler(db) == [f"deficit:{D + timedelta(days=i)}" for i in range(4)]
    saat.t -= 4 * GUN                                        # saat duzeltildi, uygulama yeniden acildi
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 0
    assert _devirler(db) == []                               # yasanmamis gunlerin borcu kalmadi
    prg.calisma[D.isoformat()] = {MAT: 3600}                 # D gunu gercekten calisildi
    saat.ilerle(GUN)                                         # gercek bir gun gecti
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 1
    assert b.borc_gunu(D + timedelta(days=1)) == {}          # D'nin hedefi tuttu: borc yok


def test_acikken_saat_geri_duzeltilince_de_temizlenir():
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    _servis(db, prg, saat).carry_over_missing()
    saat.t += 3 * GUN
    b = _servis(db, prg, saat)                               # saat ilerideyken acildi
    assert b.carry_over_missing() == 3
    saat.ilerle(60)
    saat.t -= 3 * GUN                                        # acikken duzeltildi
    assert b.bugun() == D
    b.carry_over_missing()
    assert _devirler(db) == []


def test_gelecekte_yazilmis_gecmis_gun_satiri_yeniden_hesaplanir():
    """Kaynak gunu gecmis ama yazildigi an simdiden ileride: saat ilerideyken (calisma yokken) hesaplanmis; silinip
    gercek veriyle yeniden yazilir. Zincirde sonraki gunler de yeniden hesaplanir."""
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    _servis(db, prg, saat).carry_over_missing()              # baslangic = D
    gelecek = (datetime.fromtimestamp(saat.t, TZ) + timedelta(days=5)).isoformat()
    db.conn.execute("INSERT INTO debts(course_id, amount, reason, created_at) VALUES (?, 3600, ?, ?)",
                    (MAT, f"deficit:{D}", gelecek))
    db.conn.commit()
    prg.calisma[D.isoformat()] = {MAT: 3600}
    saat.ilerle(GUN)
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 1
    assert b.borc_gunu(D + timedelta(days=1)) == {}


def test_ileride_yazilmis_baslangic_bugune_cekilir():
    db, prg, saat = DB(), Prg(), Saatler(an(D) + 10 * GUN)
    _servis(db, prg, saat).carry_over_missing()              # ilk acilis saat 10 gun ileride
    saat.t -= 10 * GUN
    b = _servis(db, prg, saat)
    b.carry_over_missing()
    saat.ilerle(GUN)
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 1                       # D gercekten yasandi, borcu yazilir
    assert b.borc_gunu(D + timedelta(days=1)) == {MAT: 3600}


def test_kapaliyken_gercekten_gecen_gunler_eskisi_gibi_islenir_ve_zincirlenir():
    db, prg, saat = DB(), Prg(), Saatler(an(D))
    _servis(db, prg, saat).carry_over_missing()
    prg.calisma[(D + timedelta(days=1)).isoformat()] = {MAT: 6000}
    saat.ilerle(3 * GUN)                                     # uygulama kapali, 3 gercek gun gecti
    b = _servis(db, prg, saat)
    assert b.carry_over_missing() == 3
    assert b.borc_gunu(D + timedelta(days=1)) == {MAT: 3600}
    assert b.borc_gunu(D + timedelta(days=2)) == {MAT: 1200}     # 60+60-100 = 20 dk
    assert b.borc_gunu(D + timedelta(days=3)) == {MAT: 4800}     # 60+20


def test_acikken_gece_yarisini_gecen_gercek_gun_islenir():
    db, prg, saat = DB(), Prg(), Saatler(an(D, 22))
    b = _servis(db, prg, saat)
    b.carry_over_missing()
    saat.ilerle(8 * 3600)                                    # ertesi gun 06:00 (gun basi 04:00)
    assert b.bugun() == D + timedelta(days=1)
    assert b.carry_over_missing() == 1
    assert b.borc_gunu(D + timedelta(days=1)) == {MAT: 3600}


def test_sahte_uygulama_saatinde_guvenli_saat_kullanilmaz():
    """Testlerdeki sahte Clock (set_fake) eski davranisi korur: guvenli saat devreye girmez."""
    from core.clock import Clock
    c = Clock()
    c.set_fake(datetime(2030, 1, 1, 12, tzinfo=TZ))
    b = DebtService(DB(), Ayar(), c, program=Prg())
    assert b._guvenli_saat() is None and b.bugun() == date(2030, 1, 1)
