"""Guvenlik turu 15, PC duzeltmeleri (K01-K08; /home/claude/wt/g15/DUZELTILECEK.md). Qt'siz.
Gercek derslik.db, hosts, ProgramData ve kayit defterine dokunulmaz: yalniz bellek ve tmp_path."""
import json
import os
import socket
import sqlite3
import stat
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

TR = timezone(timedelta(hours=3))
ANAHTAR_HEX = "ab" * 32


# ============================================================================ K01: "bugun" +03'e sabit
def test_k01_clock_now_sabit_arti_uc():
    from core.clock import Clock
    assert Clock().now().utcoffset() == timedelta(hours=3)


@pytest.mark.parametrize("saat", [5, 9, 14, 18])
def test_k01_windows_dilimi_utc_eksi_12_bugunu_kaydirmaz(saat):
    from core import gun
    gercek = datetime(2026, 12, 12, saat, 0, tzinfo=TR)
    saat_nesnesi = SimpleNamespace(now=lambda: gercek.astimezone(timezone(timedelta(hours=-12))))
    assert gun.mantiksal_bugun(saat_nesnesi) == date(2026, 12, 12)
    assert gun.servis_bugunu(SimpleNamespace(clock=saat_nesnesi, settings=None)) == date(2026, 12, 12)


def test_k01_naive_sahte_saat_ve_gun_baslangici_aynen():
    from core import gun
    assert gun.mantiksal_bugun(SimpleNamespace(now=lambda: datetime(2026, 12, 12, 3, 0))) == date(2026, 12, 11)
    assert gun.mantiksal_bugun(SimpleNamespace(now=lambda: datetime(2026, 12, 12, 3, 0, tzinfo=TR))) == date(2026, 12, 11)
    beklenen = (datetime.now(timezone.utc).astimezone(TR).replace(tzinfo=None) - timedelta(hours=4)).date()
    assert gun.servis_bugunu(None) in (beklenen, beklenen + timedelta(days=1))
    tr_bugun = datetime.now(timezone.utc).astimezone(TR).date()
    assert gun.mantiksal_bugun(None) in (tr_bugun, tr_bugun - timedelta(days=1))


# ============================================================================ K02: sayac sisirme
def _makine(S):
    from core import oturum_makinesi as om
    m = om.OturumMakinesi(saat=lambda: datetime.fromtimestamp(S["duvar"], timezone.utc), monoton=lambda: S["mono"])
    m.baslat({"id": 1, "course_id": 1})
    m.yenile()
    return m


def test_k02_her_saniye_55_sn_ileri_alinan_saat_sayaci_sisirmez():
    S = {"duvar": 1_765_290_600.0, "mono": 1000.0}
    m = _makine(S)
    for _ in range(60):
        S["mono"] += 1
        S["duvar"] += 1 + 55
        m.yenile()
    assert m.durum.gecen_sn <= 61
    S["duvar"] -= 60 * 55                            # saat duzeltilir: sayac dusmez, sismez
    S["mono"] += 1
    m.yenile()
    assert 60 <= m.durum.gecen_sn <= 62


def test_k02_normal_akis_ve_monotonsuz_eski_davranis():
    S = {"duvar": 1_765_290_600.0, "mono": 1000.0}
    m = _makine(S)
    for _ in range(60):
        S["mono"] += 1
        S["duvar"] += 1
        m.yenile()
    assert m.durum.gecen_sn == pytest.approx(60, abs=0.5)
    from core import oturum_makinesi as om
    S2 = {"duvar": 1_765_290_600.0}
    m2 = om.OturumMakinesi(saat=lambda: datetime.fromtimestamp(S2["duvar"], timezone.utc))   # monoton yok (testler)
    m2.baslat({"id": 1, "course_id": 1})
    m2.yenile()
    for _ in range(10):
        S2["duvar"] += 5
        m2.yenile()
    assert m2.durum.gecen_sn == pytest.approx(50, abs=0.5)


def test_k02_tik_sanal_saniyeleri_gercek_monotonla_da_sayilir():
    from core import oturum_makinesi as om
    m = om.OturumMakinesi()                          # gercek saat + time.monotonic
    m.baslat({"id": 1, "course_id": 1})
    m.yenile()
    m.tik(30)
    m.tik(30)
    assert 59.5 <= m.durum.gecen_sn <= 62


def test_k02_askiya_alma_boslugu_yine_sayilmaz():
    S = {"duvar": 1_765_290_600.0, "mono": 1000.0}
    m = _makine(S)
    for _ in range(10):
        S["mono"] += 1
        S["duvar"] += 1
        m.yenile()
    S["mono"] += 3600                                # uyku (Windows monotonu uykuyu sayar)
    S["duvar"] += 3600
    m.yenile()
    assert m.durum.duraklatildi and m.durum.gecen_sn == pytest.approx(10, abs=1)


# ============================================================================ K03: saat geri alinip 'dun' iptali
class _Ders:
    def __init__(self, db):
        self.db = db

    def list_active(self):
        return [dict(r) for r in self.db.conn.execute("SELECT id, name, color FROM courses ORDER BY id")]


def _program(bugun, ys=None):
    from services.program_servisi import ProgramServisi
    db = SimpleNamespace(conn=sqlite3.connect(":memory:"))
    db.conn.row_factory = sqlite3.Row
    db.conn.executescript("""
        CREATE TABLE courses(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, color TEXT NOT NULL DEFAULT '#4F8EF7');
        CREATE TABLE saat_yuksek_su(anahtar TEXT PRIMARY KEY, deger INTEGER NOT NULL, guncelleme TEXT NOT NULL);
        INSERT INTO courses(name) VALUES ('Matematik');""")
    if ys is not None:
        db.conn.execute("INSERT INTO saat_yuksek_su VALUES ('takvim_engel', ?, 'x')", (int(ys.timestamp()),))
    gunler = {"d": bugun}
    prg = ProgramServisi(db, ders_listesi=_Ders(db).list_active, bugun_fonksiyonu=lambda: gunler["d"])
    prg.sablon_kaydet({(g, 1): 60 for g in range(7)}, date(2026, 11, 30))
    return prg, gunler


def _iptal_istegi(prg):
    from services import program_uzak as pu
    dersler = _Ders(prg.db).list_active()
    b = prg.bugun()
    imza = pu.hafta_ozeti(prg, dersler, pu.pazartesi_bul(b), yapilan=False)["imza"]
    return pu.duzenle(prg, dersler, {"islem": "iptal", "tarih": b.isoformat(), "sebep": "Hastalık", "imza": imza,
                                     "onay": True})


def test_k03_yuksek_su_sonrasindan_once_iptal_reddedilir_saat_duzelince_kabul():
    from services.program_servisi import M_IPTAL_SAAT_GERIDE
    prg, gunler = _program(date(2026, 12, 9), ys=datetime(2026, 12, 10, 12, 0, tzinfo=TR))
    assert prg.iptal_saat_tutarli(date(2026, 12, 9)) is False
    r = _iptal_istegi(prg)
    assert not r["tamam"] and r["kod"] == "saat" and r["mesaj"] == M_IPTAL_SAAT_GERIDE
    assert prg.db.conn.execute("SELECT COUNT(*) FROM program_iptal").fetchone()[0] == 0
    gunler["d"] = date(2026, 12, 10)                 # saat duzeldi
    r = _iptal_istegi(prg)
    assert r["tamam"] and prg.iptal_mi(date(2026, 12, 10))


def test_k03_yuksek_su_yoksa_ve_gun_baslangicindan_onceyse_eski_davranis():
    prg, _ = _program(date(2026, 12, 9))
    assert prg.iptal_saat_tutarli(date(2026, 12, 9))
    prg2, _ = _program(date(2026, 12, 9), ys=datetime(2026, 12, 10, 2, 0, tzinfo=TR))   # 04:00 oncesi: mantiksal 12-09
    assert prg2.iptal_saat_tutarli(date(2026, 12, 9))
    assert _iptal_istegi(prg2)["tamam"]


def test_k03_pc_diyalogu_ayni_denetimi_kullanir(monkeypatch):
    """PC'deki "Bugunu iptal et" penceresi de saat geride ise iptal etmez ve bunu soyler; tutarliysa iptal eder."""
    pytest.importorskip("PySide6")
    from ui.pages import program_dialoglari as D
    gosterilen, iptaller = [], []

    class Prg:
        tutarli = False

        def bugun(self):
            return date(2026, 12, 9)

        def iptal_mi(self, g):
            return False

        def etkin_plan(self, g):
            return {"x": 1}

        def iptal_saat_tutarli(self, g):
            return self.tutarli

        def gunu_iptal_et(self, g, sebep):
            iptaller.append((g, sebep))
    prg = Prg()
    sayfa = SimpleNamespace(program=prg, yenile=lambda: None)
    monkeypatch.setattr(D, "bilgi_goster", lambda s, m: gosterilen.append(m))
    monkeypatch.setattr(D, "iptal_sebebi_sor", lambda s: "Hastalık")
    monkeypatch.setattr(D, "onay_sor", lambda *a, **k: True)
    D.bugunu_iptal_et_ac(sayfa)
    assert gosterilen == [D.M_IPTAL_SAAT_GERIDE] and iptaller == []
    prg.tutarli = True
    D.bugunu_iptal_et_ac(sayfa)
    assert iptaller == [(date(2026, 12, 9), "Hastalık")]


# ============================================================================ K04: uc tarih
@pytest.mark.parametrize("metin", ["0001-01-01T00:30:00+14:00", "9999-12-31T23:59:59-12:00",
                                   "1999-12-31T23:00:00+03:00", "2101-01-01T10:00:00+03:00"])
def test_k04_uc_tarih_none(metin):
    from core.durum_api import _zaman_coz
    assert _zaman_coz(metin) is None


def test_k04_uc_tarih_partiyi_dusurmez(tmp_path):
    from araclar.saldiri.ortam import servis_kur
    from core.durum_api import _zaman_coz
    assert _zaman_coz("2026-12-09T08:00:00+03:00") == datetime(2026, 12, 9, 8, 0, tzinfo=TR)
    s = servis_kur(tmp_path, {"oturum_yazma"}, bugun=datetime(2026, 12, 9, 10, 0, tzinfo=TR))
    iyi = {"uuid": "aaaaaaaa-bbbb-4ccc-8ddd-000000000010", "ders_id": s.mat, "basladi": "2026-12-09T08:00:00+03:00",
           "bitti": "2026-12-09T08:30:00+03:00", "net_sn": 1800,
           "araliklar": [["2026-12-09T08:00:00+03:00", "2026-12-09T08:30:00+03:00"]]}
    kotu = dict(iyi, uuid="aaaaaaaa-bbbb-4ccc-8ddd-000000000011", basladi="0001-01-01T00:30:00+14:00")
    with pytest.raises(ValueError, match="zaman"):
        s.api.dis_oturum_ekle(s.mat, kotu["basladi"], kotu["bitti"], 1800)
    s.servis.oturumlar({"oturumlar": [kotu, iyi]})   # istisna yok (eskiden OverflowError -> 500)
    assert s.db_.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0] == 1


# ============================================================================ K05: site yardimcisi izi
class _Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class _Saat:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class _Istemci:
    def __init__(self):
        self.kod = "tamam"
        self.yazilir = True
        self.cagrilar = []
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append("engelle")
        return self.yazilir

    def temizle(self):
        self.cagrilar.append("temizle")
        return self.yazilir

    def kurulu_mu(self):
        return self.kod != "kurulu_degil"

    def yardimci_durumu(self):
        return {"kod": self.kod, "aktif": False, "bitis": None, "alan_sayisi": 0, "hata": None}


def _site_motoru():
    from eklentiler.site_engeli import motor as mt
    c = SimpleNamespace(saat=_Saat(int(datetime(2026, 12, 12, 14, 5, tzinfo=TR).timestamp())), ayar=_Ayar(),
                        istemci=_Istemci())
    c.motor = mt.SiteEngelMotoru(c.ayar, istemci=c.istemci, saat=c.saat)
    c.motor.oturum_basladi()
    return c


def _yenile(c, kod=None, dk=1):
    if kod is not None:
        c.istemci.kod = kod
    c.saat.t += dk * 60
    c.motor.yenile()


def test_k05_reddedince_ikinci_yenilemede_aralik_acilir_tamamda_kapanir():
    from eklentiler.site_engeli import istemci as ist
    from eklentiler.site_engeli import uygulama_izi as uiz
    c = _site_motoru()
    assert c.motor.engel_aktif()
    _yenile(c, ist.REDDETTI, dk=0)                   # 14:05 ilk sorun
    assert c.motor.iz.kayitlar() == []
    _yenile(c)                                        # 14:06 ikinci: aralik acik
    k = c.motor.iz.kayitlar()
    assert len(k) == 1 and k[0]["bit"] is None
    assert c.motor.uygulanamadi_metni() == "PC site engeli 14:05 itibarıyla uygulanamıyor."
    _yenile(c, ist.TAMAM, dk=34)                      # 14:40 duzeldi
    k = c.motor.iz.kayitlar()
    assert k[0]["bit"] is not None
    assert c.motor.uygulanamadi_metni() == "PC site engeli 14:05–14:40 arası uygulanamadı."
    c.saat.t += uiz.GOSTERIM_SN + 60
    assert c.motor.uygulanamadi_metni() == ""


def test_k05_yazilamayan_istek_ve_yanit_yok_da_iz_birakir_tek_seferlik_iz_yok():
    from eklentiler.site_engeli import istemci as ist
    c = _site_motoru()
    c.istemci.yazilir = False                         # istek.json acik tutuluyor / salt okunur
    _yenile(c)
    _yenile(c, ist.TAMAM)
    assert len(c.motor.iz.kayitlar()) == 1
    c.istemci.yazilir = True
    _yenile(c)
    assert c.motor.iz.kayitlar()[-1]["bit"] is not None
    _yenile(c, ist.YANIT_YOK)                         # tek seferlik: kayit yok
    _yenile(c, ist.TAMAM)
    assert len(c.motor.iz.kayitlar()) == 1


def test_k05_kurulu_degilken_ve_engel_yokken_iz_yok():
    from eklentiler.site_engeli import istemci as ist
    c = _site_motoru()
    for _ in range(5):
        _yenile(c, ist.KURULU_DEGIL)
    assert c.motor.iz.kayitlar() == []
    _yenile(c, ist.HATA)
    _yenile(c, ist.HATA)
    assert c.motor.iz.acik_kayit() is not None
    c.motor.oturum_bitti()                            # engel bitti: aralik kapanir
    _yenile(c, ist.HATA)
    assert c.motor.iz.acik_kayit() is None
    _yenile(c, ist.HATA)
    _yenile(c, ist.HATA)
    assert len(c.motor.iz.kayitlar()) == 1


def test_k05_en_fazla_20_kayit():
    from eklentiler.site_engeli import istemci as ist
    from eklentiler.site_engeli import uygulama_izi as uiz
    a, s = _Ayar(), _Saat(1_800_000_000)
    iz = uiz.UygulamaIzi(a, s)
    for _ in range(25):
        iz.gozlemle(True, ist.REDDETTI, True)
        iz.gozlemle(True, ist.REDDETTI, True)
        s.t += 60
        iz.gozlemle(True, ist.TAMAM, True)
    assert len(iz.kayitlar()) == uiz.EN_FAZLA


def test_k05_salt_okunur_istek_dosyasi_bayragi_kaldirilip_yazilir(tmp_path, monkeypatch):
    from eklentiler.site_engeli import istemci as ist
    k = tmp_path / "OpusSiteEngel"
    (k / "istek").mkdir(parents=True)
    (k / "anahtar.txt").write_text(ANAHTAR_HEX, encoding="ascii")
    i = ist.YardimciIstemcisi(klasor=k, uyu=lambda s: None)
    gercek_replace, gercek_chmod = os.replace, os.chmod
    cagri = {"replace": 0, "chmod": []}

    def sahte_replace(a, b):
        cagri["replace"] += 1
        if not cagri["chmod"]:
            raise PermissionError(5, "Erişim engellendi")
        return gercek_replace(a, b)

    def sahte_chmod(yol, mod):
        cagri["chmod"].append(mod)
        return gercek_chmod(yol, mod) if os.path.exists(yol) else None

    monkeypatch.setattr(ist.os, "replace", sahte_replace)
    monkeypatch.setattr(ist.os, "chmod", sahte_chmod)
    assert i.engelle(["ornek.com"], 120) is True
    assert cagri["chmod"] and cagri["chmod"][0] & stat.S_IWRITE and cagri["replace"] == 2
    assert json.loads(i.istek_yolu.read_text(encoding="ascii"))["komut"] == ist.KOMUT_ENGELLE


# ============================================================================ K06: sessizlik izi yalniz /v2/engel
class _JAyar:
    def __init__(self):
        self.d = {}

    def get(self, k, v=None):
        return json.loads(self.d[k]) if k in self.d else v

    def set(self, k, v):
        self.d[k] = json.dumps(v)


def test_k06_yalniz_durum_alan_telefon_ders_surerken_sessiz_sayilir():
    from eklentiler.telefon_esitleme import olaylar as ol
    a = _JAyar()
    s = _Saat(int(datetime(2026, 12, 12, 14, 0, tzinfo=TR).timestamp()))
    kayit = ol.OlayKaydi(a, s)
    a.set(ol.AYAR_SON_ENGEL, None)                    # yeni eslesme (onayla)
    son_durum = None
    for _ in range(21):
        s.t += 60
        son_durum = datetime.fromtimestamp(s.t, TR).isoformat()   # /v2/durum 200 her dakika
        assert ol.engel_cevabi_mi("/v2/durum", 200) is False
        kayit.denetle(True, ol.sessizlik_esitlemesi(a.get, son_durum), [ol.NEDEN_DERS])
    s.t += 60
    assert kayit.denetle(True, ol.sessizlik_esitlemesi(a.get, son_durum), [ol.NEDEN_DERS]) is True
    assert kayit.son(1)[0]["tur"] == ol.SESSIZ and kayit.son(1)[0]["bit"] is None
    s.t += 60
    assert ol.engel_cevabi_mi("/v2/engel", 503)       # PC site engeli kapali: mesru cevap
    a.set(ol.AYAR_SON_ENGEL, datetime.fromtimestamp(s.t, TR).isoformat())
    assert kayit.denetle(True, ol.sessizlik_esitlemesi(a.get, son_durum), [ol.NEDEN_DERS]) is True
    assert kayit.son(1)[0]["bit"] == s.t


def test_k06_engel_cevabi_kurali_ve_eski_kurulum_yedegi():
    from eklentiler.telefon_esitleme import olaylar as ol
    assert ol.engel_cevabi_mi("/v2/engel", 200) and ol.engel_cevabi_mi("/v2/engel", 503)
    assert not ol.engel_cevabi_mi("/v2/engel", 400) and not ol.engel_cevabi_mi("/v2/engel", 401)
    assert not ol.engel_cevabi_mi("/v2/oturumlar", 200)
    a = _JAyar()
    assert ol.sessizlik_esitlemesi(a.get, "X") == "X"   # anahtar hic yazilmadi: eski davranis
    a.set(ol.AYAR_SON_ENGEL, "Y")
    assert ol.sessizlik_esitlemesi(a.get, "X") == "Y"


# ============================================================================ K07: acilistan once zamanlanmis istek
def test_k07_yeniden_acilista_eski_istek_islenmez_ip_kilitlenmez():
    from araclar.saldiri import yerel_kripto as yk
    yk.kur()                                          # CNG yoksa (Linux) saf Python AES-GCM; Windows'ta etkisiz
    from eklentiler.telefon_esitleme import kimlik as km
    kok = bytes(range(48))
    T = 1_800_000_000
    s = _Saat(T)
    d = km.Dogrulayici(saat=s)
    d.anahtar_ayarla(kok)
    assert d.acilis_anahtarlari([kok]) is True        # defter yok (cokme): pencere acik
    for i in range(12):                               # yakalanmis istekler: acilistan 40 sn once
        b, g = km.istek_hazirla(kok, "POST", "/v2/elle-engel", {"x": i}, zaman=T - 40)
        # islenmez; dakikada SAAT_SINIRI'ndan fazlasi bilgi vermeden hata sayilir (kilit esigi alti)
        beklenen = km.ACILIS if i < km.SAAT_SINIRI else km.RED
        assert d.dogrula("POST", "/v2/elle-engel", b, g, ip="192.168.1.9")[0] == beklenen
    s.t = T + km.ZAMAN_PAYI_SN                        # pencere bitti: telefon gecer, IP kilidi yok
    b, g = km.istek_hazirla(kok, "GET", "/v2/durum", zaman=s.t)
    sonuc = d.dogrula("GET", "/v2/durum", b, g, ip="192.168.1.9")
    assert sonuc[0] == km.TAMAM and sonuc[1] == km.ESLI


def test_k07_saat_acilistan_geri_alininca_esitleme_kalici_durmaz():
    """PC saati ileri baslayip (acilis ileride) sonra duzeltilince esli istekler saatlerce reddedilmesin."""
    from araclar.saldiri import yerel_kripto as yk
    yk.kur()
    from eklentiler.telefon_esitleme import kimlik as km
    kok = bytes(range(48))
    T = 1_800_000_000
    s = _Saat(T + 3 * 3600)                          # uygulama, saat 3 sa ileriyken acildi
    d = km.Dogrulayici(saat=s)
    d.anahtar_ayarla(kok)
    d.acilis_anahtarlari([kok])
    s.t = T                                           # saat duzeldi
    b, g = km.istek_hazirla(kok, "GET", "/v2/durum", zaman=T - 30)
    assert d.dogrula("GET", "/v2/durum", b, g, ip="192.168.1.9")[0] == km.ACILIS  # sinir yeni ana indi
    s.t = T + km.ZAMAN_PAYI_SN                        # 3 saat degil, pencere kadar beklenir
    b, g = km.istek_hazirla(kok, "GET", "/v2/engel", zaman=s.t)
    sonuc = d.dogrula("GET", "/v2/engel", b, g, ip="192.168.1.9")
    assert sonuc[0] == km.TAMAM and sonuc[1] == km.ESLI


# ============================================================================ K08: Content-Length
def _ham_istek(port, cl, govde=b""):
    k = socket.create_connection(("127.0.0.1", port), timeout=5)
    try:
        k.sendall(b"POST /v2/oturumlar HTTP/1.0\r\nHost: x\r\nContent-Length: " + cl.encode() + b"\r\n\r\n" + govde)
        return int(k.recv(64).split(b" ")[1])
    finally:
        k.close()


@pytest.mark.parametrize("cl,beklenen", [("1_0", 400), ("+10", 400), ("10 ", 400), ("10 x", 400), ("１０", 400),
                                          ("10", 401), ("0010", 401)])
def test_k08_content_length_kati(cl, beklenen):
    import ipaddress
    from eklentiler.telefon_esitleme import ag
    from eklentiler.telefon_esitleme import kimlik as km
    s = ag.EsitlemeSunucusu("127.0.0.1", km.Dogrulayici(), lambda *a: (200, {}),
                            [ipaddress.ip_network("127.0.0.0/8")], portlar=(0,), kesif_portu=None)
    s.baslat()
    try:
        assert _ham_istek(s.port, cl, b"0123456789") == beklenen
    finally:
        s.durdur()
