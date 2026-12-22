"""Asama 3, fikir 2 (B2): saatli engel icin gunluk acil hak + bekleyen gevsetme Vazgec + gevsetme gunlugu.

Kurallar services/takvim_engel_servisi.py (acil_hakki / acil_kullan / vazgec): gunde 1 (PC + telefon toplami), saati
geri ya da ileri almak ikinci hak vermez, acil gunu pencereler etkisiz ve ertesi 00:00'da kendiliginden doner.
Telefon ucu POST /v2/takvim-engel/acil (esdeger /v2/takvim/acil). Sahte duvar + monotonik saat, gecici DB; gercek
derslik.db, yardimci ve hosts dosyasina dokunulmaz. Qt kismi PySide6 yoksa atlanir.
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from core import guvenli_saat as gs
from core.gevsetme_gunlugu import ACIL, VAZGECILDI, YARIN, GevsetmeGunlugu
from eklentiler.site_engeli import motor as mt
from eklentiler.site_engeli import takvim as tkv
from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
HER_GUN = [[g, 1020, 1140] for g in range(7)]           # her gun 17:00-19:00


def an(g, sa, dk=0):
    """2026-12-<g> sa:dk (+03:00) epoch sn. 2026-12-09 Carsamba."""
    return int(datetime(2026, 12, g, sa, dk, tzinfo=TZ).timestamp())


def gun(g):
    return f"2026-12-{g:02d}"


class IkiSahte:
    """Duvar (elle degistirilebilir) + monotonik (yalniz ilerler)."""

    def __init__(self, t):
        self.t = float(t)
        self.m = 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    def duvar(self):
        return self.t

    def monoton(self):
        return self.m


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class DB:
    def __init__(self, yol):
        self.conn = sqlite3.connect(str(yol))


def _servis(tmp_path, s, ayar=None):
    """Her cagri ayni DB dosyasina yeni servis (yeni iki saat = uygulama yeniden acildi)."""
    return tk.TakvimEngelServisi(DB(tmp_path / "t.db"), saat=s.duvar, ayarlar=ayar,
                                 iki_saat=gs.IkiSaat(duvar=s.duvar, monoton=s.monoton))


@pytest.fixture
def kur(tmp_path):
    s = IkiSahte(an(7, 9))
    ayar = Ayar()
    srv = _servis(tmp_path, s, ayar)
    assert srv.duzenle(HER_GUN)["kod"] == tk.HEMEN
    s.ilerle(an(9, 17, 30) - s.t)                    # Carsamba 17:30: pencere suruyor
    return SimpleNamespace(s=s, srv=srv, ayar=ayar, yeni=lambda: _servis(tmp_path, s, ayar))


def _gunluk(c):
    return [(k["tur"], k["kaynak"]) for k in GevsetmeGunlugu(c.ayar, saat=c.s.duvar).son_gunler()]


# ================================================================== saf kurallar
def test_iso_gun_ve_geri():
    g = tk.gun_indeksi(an(9, 12))
    assert tk.gun_iso(g) == "2026-12-09" and tk.iso_gun("2026-12-09") == g
    for kotu in ("2026-13-01", "2026-12-9", "26-12-09", "", None, 5, "2026-12-09T00:00", " 2026-12-09"):
        assert tk.iso_gun(kotu) is None


def test_acil_hakki_iki_saat_kurali():
    d = tk.gun_indeksi(an(9, 12))
    assert tk.acil_hakki(set(), an(9, 12), an(9, 12))["kalan"] == 1
    assert tk.acil_hakki({d}, an(9, 12), an(9, 12))["kalan"] == 0
    assert tk.acil_hakki({d}, an(8, 12), an(9, 12))["kalan"] == 0               # geri alinmis duvar: ust gun korur
    h = tk.acil_hakki(set(), an(9, 12), an(10, 1))                                # saatler farkli gunde: hak yok
    assert h["kalan"] == 0 and h["tutarsiz"]
    assert tk.acil_hakki({d}, an(10, 9), an(10, 9)) == {"kalan": 1, "gun": d, "bugun": d + 1, "tutarsiz": False}


def test_pencere_fonksiyonlari_acil_gununu_atlar():
    s = [(an(1, 0), tk.normallestir([tuple(p) for p in HER_GUN]))]
    d = frozenset({tk.gun_indeksi(an(9, 0))})
    assert tk.aktif_pencere(s, an(9, 17, 30)) is not None
    assert tk.aktif_pencere(s, an(9, 17, 30), acil=d) is None
    assert tk.aktif_pencere(s, an(10, 17, 30), acil=d) is not None              # yarin geri doner
    assert tk.siradaki_baslangic(s, an(9, 12), acil=d)["bas_an"] == an(10, 17)
    assert tk.sonraki_sinir(s, an(9, 17, 30), acil=d) == an(10, 0)                # acil gununun sonu
    assert tk.sonraki_sinir(s, an(9, 17, 30)) == an(9, 19)
    m = tk.durum_metinleri(s, an(9, 17, 30), acil=d)
    assert not m["aktif"] and m["siradaki"] == "Saatli engel yarın 17:00'de açılacak"


# ================================================================== servis: gunde 1 hak
def test_gunde_bir_hak_pencereler_etkisiz_yarin_doner(kur):
    srv, s = kur.srv, kur.s
    assert srv.aktif() is not None
    assert srv.acil_durumu() == {"kalan": 1, "gun": None, "bugun": gun(9), "saat_tutarsiz": False}
    r = srv.acil_kullan("pc")
    assert r["tamam"] and r["kod"] == tk.ACIL_TAMAM and r["acil"]["kalan"] == 0 and r["acil"]["gun"] == gun(9)
    assert srv.aktif() is None and srv.aktif(an(9, 18, 59)) is None
    o = srv.ozet()
    assert o["acil_bugun"] and not o["aktif"] and o["siradaki"] == "Saatli engel yarın 17:00'de açılacak"
    r2 = srv.acil_kullan("telefon")                                             # ikinci istek (PC + telefon toplami)
    assert not r2["tamam"] and r2["kod"] == tk.HAK_YOK and r2["mesaj"] == tk.M_HAK_YOK
    assert srv.db.conn.execute("SELECT COUNT(*) FROM takvim_acil").fetchone()[0] == 1
    s.ilerle(an(10, 0) - s.t)                                                   # gercekten yeni gun
    assert srv.acil_durumu()["kalan"] == 1 and srv.acil_durumu()["gun"] == gun(9)
    s.ilerle(an(10, 17, 30) - s.t)
    assert srv.aktif() is not None and not srv.ozet()["acil_bugun"]
    assert kur.yeni().aktif() is not None                                       # kalici: yeniden acilista da


def test_acil_kaydi_kalici_yeniden_acilista_hak_yok(kur):
    assert kur.srv.acil_kullan("pc")["tamam"]
    kur.s.ilerle(60)
    srv2 = kur.yeni()
    assert srv2.acil_durumu()["kalan"] == 0 and srv2.aktif() is None
    assert srv2.acil_kullan("pc")["kod"] == tk.HAK_YOK


def test_saat_geri_alinca_ikinci_hak_yok(kur):
    srv, s = kur.srv, kur.s
    assert srv.acil_kullan("pc")["tamam"]
    s.t = an(8, 17, 30)                                                         # duvar 1 gun geri (monotonik degil)
    assert srv.acil_durumu()["kalan"] == 0
    assert srv.acil_kullan("pc")["kod"] == tk.HAK_YOK
    assert srv.aktif() is not None                    # geri alinmis gunun penceresi suruyor (sikidan yana)
    assert kur.yeni().acil_kullan("pc")["kod"] == tk.HAK_YOK                   # + yeniden acilis: yuksek su korur
    assert srv.db.conn.execute("SELECT COUNT(*) FROM takvim_acil").fetchone()[0] == 1


def test_saat_ileri_alinca_ikinci_hak_yok_dunku_kullanim_bugunu_etkilemez(kur):
    srv, s = kur.srv, kur.s
    assert srv.acil_kullan("pc")["tamam"]
    gercek = s.t
    s.t = gercek + 86400                                                        # duvar ileri (Persembe 17:30)
    assert srv.acil_durumu()["kalan"] == 0                                      # monotonik tahmin hala Carsamba
    assert srv.acil_kullan("pc")["kod"] == tk.HAK_YOK
    assert srv.aktif() is not None                    # ileri alinmis gunun penceresi dunku acil hakla kalkmaz
    s.t = gercek                                                                # saat duzeldi
    s.ilerle(an(10, 10) - s.t)                                                  # gercekten Persembe
    assert srv.acil_durumu()["kalan"] == 1                                      # hak yenilendi


@pytest.mark.parametrize("yeniden_geri", [False, True])
def test_kontrol_ileri_yeniden_acilis_yarinin_hakki_gelecege_yazilinca_yanar(kur, yeniden_geri):
    """Kontrol B2: saat ileri + yeniden acilis ile yarinin hakki bugunden alinabilir (monotonik taban yok); saat
    duzelince o kayit yanar: o gun pencereler durmaz ve o gun yeniden hak yok (on almanin kazanci kalmaz)."""
    srv, s = kur.srv, kur.s
    assert srv.acil_kullan("pc")["tamam"]                                      # Carsamba (gercek)
    s.ilerle(60)
    s.t += 86400                                                                # duvar Persembe 17:31
    sahte = kur.yeni()                                                          # yeniden acilis: taban duvar
    assert sahte.acil_kullan("pc")["tamam"]                                     # bilinen sinir: kayit Persembe'ye
    s.ilerle(60)
    s.t -= 86400                                                                # saat duzeldi: Carsamba 17:32
    srv = kur.yeni() if yeniden_geri else sahte
    # Persembe kaydi yandi; G11-1: yuksek su (sahte ileri saatten) Persembe oldugu icin Carsamba'nin acili da artik
    # durdurmaz (sikidan yana: ileri alinan saat bugunun acilini harcatir; kalici kilit yok, pencereler normal biter)
    assert srv.acil_gunleri() == frozenset()
    assert srv.db.conn.execute("SELECT gun, yandi FROM takvim_acil ORDER BY gun").fetchall() == [
        (gun(9), 0), (gun(10), 1)]
    assert srv.acil_durumu()["gun"] == gun(9)
    s.ilerle(an(10, 17, 30) - s.t)                                              # gercekten Persembe 17:30
    srv = kur.yeni()
    assert srv.aktif() is not None and not srv.ozet()["acil_bugun"]             # pencere suruyor
    assert srv.acil_durumu()["kalan"] == 0 and srv.acil_kullan("pc")["kod"] == tk.HAK_YOK
    assert tk.telefon_nesnesi(srv.ozet(), False)["acil"]["gun"] is None         # yanmis / gecmis gun gitmez (G11-1)
    s.ilerle(86400)                                                             # Cuma: hak normal
    assert kur.yeni().acil_kullan("pc")["tamam"]


def test_kontrol_gece_yarisi_kucuk_geri_duzeltme_kaydi_yakmaz(tmp_path):
    s = IkiSahte(an(9, 23, 50))
    srv = _servis(tmp_path, s)
    srv.duzenle([[g, 0, 60] for g in range(7)])                                 # her gun 00:00-01:00
    s.ilerle(an(10, 0, 0) + 30 - s.t)
    assert srv.acil_kullan("pc")["tamam"]                                       # Persembe 00:00:30
    s.t -= 60                                                                   # NTP: Carsamba 23:59:30
    assert srv.acil_gunleri() == frozenset({tk.gun_indeksi(an(10, 12))})        # yanmadi
    s.ilerle(120)
    assert srv.aktif() is None and _servis(tmp_path, s).aktif() is None


def test_saat_ileri_alinmisken_kullanim_yok_tutarsiz_mesaj(kur):
    srv, s = kur.srv, kur.s
    s.t += 86400
    d = srv.acil_durumu()
    assert d["kalan"] == 0 and d["saat_tutarsiz"]
    r = srv.acil_kullan("pc")
    assert r["kod"] == tk.HAK_YOK and r["mesaj"] == tk.M_SAAT_TUTARSIZ
    assert srv.db.conn.execute("SELECT COUNT(*) FROM takvim_acil").fetchone()[0] == 0


def test_gun_parametresi_dogrulanir(kur):
    srv = kur.srv
    for kotu in ("2026-12-10", "2026-12-08", "bozuk", "2026-02-30"):
        with pytest.raises(tk.BicimHatasi):
            srv.acil_kullan("telefon", gun=kotu)
    assert srv.acil_durumu()["kalan"] == 1
    assert srv.acil_kullan("telefon", gun=gun(9))["tamam"]


def test_bozuk_acil_satiri_atlanir_ve_birlestirme_kurali(kur):
    from araclar.veri_birlestir import KURALLAR
    c = kur.srv.db.conn
    c.execute("INSERT INTO takvim_acil(kapsam, gun, an, kaynak, olusturma) VALUES ('site', 'x', 1, 'pc', 'x')")
    c.execute("INSERT INTO takvim_acil(kapsam, gun, an, kaynak, olusturma) VALUES ('site', '2026-12-05', 'y', 'pc', 'x')")
    assert kur.srv.acil_durumu()["kalan"] == 1 and kur.srv.aktif() is not None
    assert KURALLAR["takvim_acil"]["anahtar"] == ("kapsam", "gun")


def test_gevsetme_gunlugu_kayitlari(kur):
    srv = kur.srv
    srv.acil_kullan("telefon")
    assert _gunluk(kur) == [(ACIL, "telefon")]
    r = srv.duzenle([[g, 1020, 1080] for g in range(7)], kaynak="pc")           # kisaltma: ertelenir
    assert r["kod"] == tk.ERTELENDI and _gunluk(kur)[-1] == (YARIN, "pc")
    r = srv.duzenle(HER_GUN + [[0, 600, 660]], kaynak="pc")                     # sikilastirma: hemen, yazilmaz
    assert r["kod"] == tk.HEMEN and [t for t, _ in _gunluk(kur)] == [ACIL, YARIN]


def test_vazgec_yururlukteki_takvimi_geri_yazar(kur):
    srv, s = kur.srv, kur.s
    r = srv.duzenle([], kaynak="pc")
    assert r["kod"] == tk.ERTELENDI and srv.ozet()["bekleyen"]
    v = srv.vazgec("pc")
    assert v["tamam"] and v["kod"] == tk.HEMEN and not srv.ozet()["bekleyen"]
    assert _gunluk(kur)[-1] == (VAZGECILDI, "pc")
    s.ilerle(an(10, 17, 30) - s.t)
    assert srv.aktif() is not None                                              # yarin da surer
    assert srv.vazgec("pc")["kod"] == tk.DEGISIKLIK_YOK                         # bekleyen yok


def test_vazgec_eklenen_saati_korur(kur):
    srv = kur.srv
    srv.duzenle([[0, 600, 660]], kaynak="pc")                                   # ekle + digerlerini kaldir
    srv.vazgec("pc")
    istenen = set(srv.istenen())
    assert (0, 600, 660) in istenen and (3, 1020, 1140) in istenen


# ================================================================== telefon nesnesi + uc
def test_telefon_nesnesi_acil_alani(kur):
    n = tk.telefon_nesnesi(kur.srv.ozet(), False)
    assert n["acil"] == {"kalan": 1, "gun": None}
    kur.srv.acil_kullan("pc")
    n = tk.telefon_nesnesi(kur.srv.ozet(), False)
    assert n["acil"] == {"kalan": 0, "gun": gun(9)}
    assert n["surumler"]                                                        # surumler degismez
    eski = {k: v for k, v in kur.srv.ozet().items() if k != "acil"}
    assert "acil" not in tk.telefon_nesnesi(eski, False)                        # eski ozet: alan yok


def _uc(tmp_path, izinler, motor=None):
    from core.clock import Clock
    from core.durum_api import DurumAPI
    from database.db import Database
    from database.migrations import migrate
    from eklentiler.telefon_esitleme.servis import EsitlemeServisi
    from services.container import ServiceContainer
    db = Database(str(tmp_path / "u.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 9, 10, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.clock = clock
    api = DurumAPI(s).izinli(izinler)
    s.servis = EsitlemeServisi(api, lambda: motor, lambda t, r: None, lambda t, k, n: [],
                               saat=lambda: clock.now().timestamp())
    s.api, s.db_ = api, db
    pc = DurumAPI(s).izinli({"site_engelleme"})
    pc.takvim_engel_duzenle(HER_GUN)
    clock.set_fake(datetime(2026, 12, 9, 17, 30, tzinfo=TZ))
    return s


@pytest.fixture
def tel(tmp_path):
    s = _uc(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.db_.close()


def _post(s, nesne=None, ham=None, yol="/v2/takvim-engel/acil"):
    return s.servis.isle("POST", yol, ham if ham is not None else json.dumps(nesne).encode())


def test_uc_basari_ikinci_409_ve_get_bicimi(tel):
    d, c = tel.servis.isle("GET", "/v2/takvim-engel", b"")
    assert d == 200 and c["acil"] == {"kalan": 1, "gun": None}
    d, c = _post(tel, {"gun": gun(9)})
    assert d == 200 and c["acil"] == {"kalan": 0, "gun": gun(9)} and c["surum"] == 1 and c["imza"]
    assert tel.api.takvim_engel_simdi() is None                                 # PC'de de saatli engel kalkti
    d, c = _post(tel, {"gun": gun(9)}, yol="/v2/takvim/acil")                   # esdeger yol
    assert d == 409 and c["hata"] == "hak_yok"
    kayit = GevsetmeGunlugu(tel.settings, saat=lambda: tel.clock.now().timestamp()).son_gunler()
    assert [(k["tur"], k["kaynak"]) for k in kayit] == [(ACIL, "telefon")]


def test_uc_bicim_ve_gun_dogrulamasi(tel):
    kotu = [{"gun": "2026-12-9"}, {"gun": 20261209}, {"gun": gun(9), "fazla": 1}, {}, [gun(9)], {"gun": None},
            {"Gun": gun(9)}]
    for g in kotu:
        d, c = _post(tel, g)
        assert d == 400 and c["hata"] == "gecersiz_govde", g
    for ham in (b"", b"{", b"\xff\xfe", b"null", b'"2026-12-09"'):
        d, c = _post(tel, ham=ham)
        assert d == 400 and c["hata"] == "gecersiz_govde", ham
    for g in (gun(10), gun(8), "2025-12-09"):
        d, c = _post(tel, {"gun": g})
        assert d == 400 and c["hata"] == "gun_uyusmuyor", g
    assert tel.servis.isle("GET", "/v2/takvim-engel/acil", b"")[0] == 405
    assert tel.servis.isle("POST", "/v2/takvim-engel/acil?x=1", json.dumps({"gun": gun(9)}).encode())[0] == 400
    assert tel.api.takvim_acil_durumu()["kalan"] == 1                           # hicbiri hak harcamadi


def test_uc_izin_yoksa_403(tmp_path):
    s = _uc(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma"})                    # program_yazma yok
    try:
        d, c = _post(s, {"gun": gun(9)})
        assert d == 403 and c["hata"] == "izin_yok" and c["mesaj"] == tk.M_ACIL_IZIN_YOK
        assert s.api.takvim_engel_simdi() is not None and s.api.takvim_acil_durumu()["kalan"] == 1
    finally:
        s.db_.close()


def test_uc_motoru_uyarir(tmp_path):
    cagri = []
    motor = SimpleNamespace(takvim_degisti=lambda: cagri.append(1))
    s = _uc(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"}, motor=motor)
    try:
        assert _post(s, {"gun": gun(9)})[0] == 200 and cagri == [1]
    finally:
        s.db_.close()


# ================================================================== PC arayuz mantigi (Qt'siz) + site engeli motoru
class Api:
    def __init__(self, srv, kalan_dk=80):
        self.s, self.kalan_dk = srv, kalan_dk

    def takvim_engel_ozeti(self):
        return self.s.ozet()

    def takvim_engel_simdi(self, an_=None):
        return self.s.aktif(an_)

    def takvim_engel_duzenle(self, pencereler, taban_imza=None):
        return self.s.duzenle(pencereler, taban_imza=taban_imza, kaynak="pc")

    def takvim_engel_vazgec(self):
        return self.s.vazgec("pc")

    def takvim_acil_kullan(self, gun=None):
        return self.s.acil_kullan("pc", gun=gun)

    def hedef(self):
        return {"kalan_dk": self.kalan_dk}


class SahteIstemci:
    def __init__(self):
        self.son = None
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.son = "engelle"
        return True

    def temizle(self):
        self.son = "temizle"
        return True

    def kurulu_mu(self):
        return True


def _sunucu(kur):
    mono = [0.0]
    ist = SahteIstemci()
    motor = mt.SiteEngelMotoru(Ayar(), istemci=ist, saat=kur.s.duvar, monoton=kur.s.monoton,
                               takvim_f=lambda a: kur.srv.aktif(a))
    motor.liste.ekle("", "reddit.com", "ikisi")
    sun = tkv.TakvimSunucusu(Api(kur.srv), motor, monoton=lambda: mono[0])
    return SimpleNamespace(sun=sun, mono=mono, ist=ist, motor=motor)


def test_pc_acil_bekleme_30_sn_ve_site_engeli_kalkar(kur):
    c = _sunucu(kur)
    c.motor.yenile()
    assert c.ist.son == "engelle"
    g = c.sun.acil_gosterim()
    assert g == {"gorunur": True, "etkin": True, "dugme": "Acil hak kullan (bugün 1 kaldı)", "ipucu": "", "gri": ""}
    assert c.sun.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)                 # baslatilmadan
    c.sun.acil_bekleme_baslat()
    c.mono[0] = 29.5
    assert c.sun.acil_onayla()[0] is False and kur.srv.acil_durumu()["kalan"] == 1
    c.mono[0] = 30.0
    ok, mesaj = c.sun.acil_onayla()
    assert ok and mesaj == tk.M_ACIL_TAMAM
    assert c.ist.son == "temizle"                                               # PC site engeli kalkti
    g = c.sun.acil_gosterim()
    assert g["dugme"] == "Bugünkü acil hakkın kullanıldı" and not g["etkin"]
    assert g["ipucu"] == "Acil hak her gün 00:00'da yenilenir."
    assert g["gri"] == "Bugün acil hakla durduruldu. Yarın 00:00'da kendiliğinden döner."
    c.sun.acil_bekleme_baslat()
    c.mono[0] = 100.0
    assert c.sun.acil_onayla()[0] is False                                      # ikinci hak yok


def test_pc_bugun_pencere_kalmadiysa_dugme_pasif(kur):
    kur.s.ilerle(an(9, 20) - kur.s.t)
    g = _sunucu(kur).sun.acil_gosterim()
    assert g["gorunur"] and not g["etkin"] and g["ipucu"] == tkv.ACIL_PENCERE_YOK


def test_pc_bekleyen_rozet_ve_vazgec(kur):
    c = _sunucu(kur)
    assert c.sun.bekleyen_rozet() is None
    ok, _ = c.sun.ekle([0], "08:00", "09:00")
    assert ok and c.sun.son_rozet() == ("Hemen geçerli", "hemen")
    ok, _ = c.sun.kaldir(c.sun.satirlar()[0]["anahtar"])
    assert ok and c.sun.son_rozet() is None
    b = c.sun.bekleyen_rozet()
    assert b["rozet"] == "Yarın 00:00'da geçerli" and "yarından itibaren" in b["aciklama"]
    ok, _ = c.sun.vazgec()
    assert ok and c.sun.bekleyen_rozet() is None
    assert c.sun.kalan_hedef_metni() == "Bu arada kalan hedefin: 1 sa 20 dk"


def test_rozet_metni_ve_sure():
    assert tkv.rozet_metni(an(10, 0), an(9, 17)) == "Yarın 00:00'da geçerli"
    assert tkv.rozet_metni(an(11, 0), an(9, 23, 30)) == "11 Aralık 00:00'da geçerli"
    assert tkv.sure_metni(95) == "1 sa 35 dk" and tkv.sure_metni(120) == "2 sa" and tkv.sure_metni(40) == "40 dk"


# ================================================================== Qt (PySide6 varsa)
def test_qt_acil_alani_ve_bekleme_penceresi(kur):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication, QWidget
    QApplication.instance() or QApplication([])
    from eklentiler.site_engeli.acil_hak import AcilBeklemePenceresi, AcilHakAlani, BekleyenSatiri
    c = _sunucu(kur)
    ebeveyn = QWidget()
    alan = AcilHakAlani(c.sun, parent=ebeveyn)
    alan.yenile()
    assert alan.btn.isEnabled() and alan.btn.text() == "Acil hak kullan (bugün 1 kaldı)"
    p = AcilBeklemePenceresi(c.sun, sure_ms=30000)
    assert not p.btn_kaldir.isEnabled() and p.btn_vazgec.isDefault()
    p.reject()
    kur.srv.duzenle([], kaynak="pc")
    satir = BekleyenSatiri(c.sun, parent=ebeveyn)
    satir.yenile()
    assert satir.lbl_rozet.text() == "! Yarın 00:00'da geçerli" and not satir.btn_vazgec.isHidden()
    satir._vazgec()
    assert satir.isHidden()


# ================================================================== saldiri benzetimi (gercek sunucu, 127.0.0.1)
def test_saldiri_benzetimi_acil_hak():
    from araclar.saldiri import saldirilar as sd
    from araclar.saldiri.ortam import Ortam
    with Ortam() as o:
        o.eslestir()
        r = sd.acil_hak_hileleri(o)
    kotu = [(x.ad, x.sonuc, x.ayrinti) for x in r if x.sonuc not in (sd.ENGELLENDI, sd.BILGI)]
    assert not kotu, kotu
    assert [x.sonuc for x in r].count(sd.BILGI) == 1 and len(r) == 7


def test_durum_api_pc_kaynagi_vazgec_ve_izinler(tmp_path):
    from core.durum_api import DurumAPI
    s = _uc(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma"})
    try:
        pc = DurumAPI(s).izinli({"site_engelleme"})
        assert pc.takvim_engel_duzenle([])["kod"] == tk.ERTELENDI
        assert pc.takvim_engel_vazgec()["kod"] == tk.HEMEN
        assert pc.takvim_acil_kullan()["tamam"]
        kayit = GevsetmeGunlugu(s.settings, saat=lambda: s.clock.now().timestamp()).son_gunler()
        assert [(k["tur"], k["kaynak"]) for k in kayit] == [(YARIN, "pc"), (VAZGECILDI, "pc"), (ACIL, "pc")]
        bos = DurumAPI(s).izinli(set())
        for f in (bos.takvim_engel_vazgec, bos.takvim_acil_kullan, s.api.takvim_acil_kullan):
            with pytest.raises(PermissionError):
                f()
    finally:
        s.db_.close()
