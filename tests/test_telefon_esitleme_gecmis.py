"""Telefon esitleme: GET /v2/gecmis (ders gecmisi; docs/sozlesme-esitleme.md §9).

PC Istatistik servisleriyle (StatsService, stats_grafik_veri, KapanisServisi.bloklar) sayi esitligi, gun siniri (04:00),
sayfalama (bas/adet/sonraki), bos veri, sorgu dogrulamasi, zlib + 60 KiB siniri (gun sayisi kendiliginden azalir),
ana is parcaciginda yalniz veri toplama; ag uzerinden muhurlu istek (gercek Denetleyici + sunucu + servis), yetkisiz /
muhursuz / tekrar istek reddi, onay bekleyen cihaz 403.
Gecici veritabani: gercek derslik.db'ye ve uygulama ayarlarina yazilmaz."""
import http.client
import ipaddress
import json
import os
import threading
import time
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from araclar import esitleme_deneme_istemci as ei
from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import DurumAPI
from core.gun import mantiksal_gun_araligi
from database.db import Database
from database.migrations import migrate
from eklentiler.site_engeli import dns_sunucu as dns
from eklentiler.telefon_esitleme import kimlik as km
from eklentiler.telefon_esitleme import sorgu_ve_gecmis as sg
from eklentiler.telefon_esitleme import servis as sv
from eklentiler.telefon_esitleme.denetleyici import AnaKopru, Denetleyici
from eklentiler.telefon_esitleme.servis import SEMA, TABLO, EsitlemeServisi, GecmisGovdesi, gecmis_sorgusu
from services.container import ServiceContainer
from services.stats_grafik_veri import saatlik_dakika

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent
ANAHTAR = bytes(range(48))


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


def _t(gun, hh, mm=0, ay=12):
    return datetime(2026, ay, gun, hh, mm, tzinfo=TZ)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(_t(7, 12))
    s = ServiceContainer(db, clock)
    s.clock = clock
    s.kimya = s.courses.create("Kimya", "#38bdf8")["id"]
    s.fizik = s.courses.create("Fizik", "#f97316")["id"]
    s.tarih = s.courses.create("Tarih", "#22c55e")["id"]
    bilgi = ey.EklentiBilgisi(kimlik="telefon_esitleme", yol=KOK / "eklentiler" / "telefon_esitleme")
    izinler = {"yerel_ag_sunucusu", "oturum_yazma"}
    api = DurumAPI(s).izinli(izinler)
    baglam = ey.EklentiBaglami(bilgi, oy.OlayYolu(), api, ey.ServisKaydi(), Ayar(), db=db, verilen_izinler=izinler)
    baglam.ek_sema_kaydet(SEMA)
    s.api, s.baglam = api, baglam
    s.servis = EsitlemeServisi(api, lambda: None, baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi="EV-PC",
                               saat=lambda: clock.now().timestamp())
    yield s
    baglam.geri_al()
    db.close()


def _ekle(s, ders, bas, net, bit=None):
    bit = bit or bas + timedelta(seconds=net)
    with s.db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                    (ders, bas.isoformat(), bit.isoformat() if bit else None, net))
        return cur.lastrowid


def _yoksay(s, sid):
    with s.db.cursor() as cur:
        cur.execute("INSERT INTO oturum_meta(session_id, yoksay) VALUES (?, 1)", (sid,))


def _veri(s):
    """Cesitli gunler: gun siniri (03:30 onceki gune), gece yarisini asan, molali (net < sure), ayni ders arasi
    <= 2 dk (tek blok), yoksayilan, 0 sn, bitmemis (NULL), arsivlenmis ders. Donus: telefon oturumu id'leri."""
    k, f, t = s.kimya, s.fizik, s.tarih
    _ekle(s, k, _t(1, 9), 3000)
    _ekle(s, k, _t(1, 9, 52), 1200)                              # 9:50'de bitenin 2 dk sonrasi: ayni blok
    _ekle(s, f, _t(1, 14), 2400, _t(1, 15, 10))                  # molali
    _ekle(s, f, _t(2, 3, 30), 1800)                              # 03:30 -> 1 Aralik'a sayilir
    _ekle(s, t, _t(2, 23, 20), 3600, _t(3, 0, 40))               # gece yarisini asar
    sid_yok = _ekle(s, k, _t(3, 10), 60)                         # yoksay: hicbir toplama ve bloga girmez (PC gibi)
    _yoksay(s, sid_yok)
    _ekle(s, k, _t(3, 11), 0)                                    # 0 sn: hicbir yerde yok
    _ekle(s, f, _t(4, 8), 1500)
    _ekle(s, f, _t(4, 9), 0, None)                               # bitmemis gibi
    with s.db.cursor() as cur:
        cur.execute("UPDATE work_sessions SET net_seconds = NULL, ended_at = NULL WHERE started_at = ?",
                    (_t(4, 9).isoformat(),))
    tel1 = _ekle(s, k, _t(5, 16), 2700)
    tel2 = _ekle(s, t, _t(6, 20), 900)
    _ekle(s, t, _t(6, 21), 1800)
    s.courses.archive(t)
    s.baglam.ek_satir_ekle(TABLO, {"uuid": "00000000-0000-4000-8000-000000000001", "session_id": tel1,
                                   "alindi": "2026-12-05T17:00:00+03:00"})
    s.baglam.ek_satir_ekle(TABLO, {"uuid": "00000000-0000-4000-8000-000000000002", "session_id": tel2,
                                   "alindi": "2026-12-06T21:00:00+03:00"})
    s.baglam.ek_satir_ekle(TABLO, {"uuid": "00000000-0000-4000-8000-000000000003", "session_id": None,
                                   "alindi": "2026-12-06T21:00:00+03:00"})       # cakisma: hic yazilmamis
    return {tel1: 2700, tel2: 900}


def _ac(govde):
    return json.loads(zlib.decompress(govde).decode("utf-8"))


def _gecmis(s, sorgu=""):
    durum, nesne = s.servis.isle("GET", sv.GECMIS_YOLU + (f"?{sorgu}" if sorgu else ""), b"")
    if durum != 200:
        return durum, nesne
    assert isinstance(nesne, GecmisGovdesi)                      # ana is parcaciginda sikistirma yok
    return durum, _ac(nesne.govde_uret())


def _hepsi(s, adet):
    gunler, bas, sayfa = [], None, 0
    while True:
        durum, c = _gecmis(s, f"adet={adet}" + (f"&bas={bas}" if bas else ""))
        assert durum == 200
        sayfa += 1
        gunler += c["gunler"]
        if c["sonraki"] is None:
            return gunler, sayfa
        assert c["gunler"] and c["sonraki"] > c["gunler"][-1]["g"]
        bas = c["sonraki"]


# ---------------------------------------------------------------- PC Istatistik ile sayi esitligi
def test_pc_istatistik_sayilariyla_ayni(ortam):
    s = ortam
    tel = _veri(s)
    durum, c = _gecmis(s)
    assert durum == 200 and c["surum"] == 1 and c["sonraki"] is None
    assert c["gun_baslangic_saati"] == 4 and c["gunluk_hedef_sn"] == s.stats._get_goal_seconds() == 14400
    assert c["uretim"] == int(_t(7, 12).timestamp())
    assert {d["id"]: (d["ad"], d["renk"], d["arsiv"]) for d in c["dersler"]} == {
        s.kimya: ("Kimya", "#38bdf8", False), s.fizik: ("Fizik", "#f97316", False), s.tarih: ("Tarih", "#22c55e", True)}
    gunler = c["gunler"]
    assert [g["g"] for g in gunler] == ["2026-12-01", "2026-12-02", "2026-12-04", "2026-12-05",
                                        "2026-12-06"]                       # yalniz verili gunler, artan (3 Aralik:
                                                                            # yalniz yoksay + 0 sn -> gun yok)
    bas, bit = s.stats.get_all_time_range()
    assert (bas, bit) == (gunler[0]["g"], gunler[-1]["g"])

    # Ozet kartlari (get_summary) gunluk/ders toplamlarindan aynen cikar
    oz = s.stats.get_summary(bas, bit)
    gun_top = {g["g"]: sum(g["d"].values()) for g in gunler}
    assert sum(gun_top.values()) == oz["total_seconds"]
    assert len([v for v in gun_top.values() if v > 0]) == oz["days_worked"]
    assert max(gun_top.values()) == oz["longest_day_seconds"]
    assert max(gun_top, key=gun_top.get) == oz["longest_day_date"]
    # Gunluk seri (alan grafigi)
    seri = s.stats.get_daily_work_series(bas, bit)
    assert {t: sn for t, sn in zip(seri["dates"], seri["seconds"]) if sn} == {g: v for g, v in gun_top.items() if v}
    # Ders dagilimi
    ders_top = {}
    for g in gunler:
        for cid, sn in g["d"].items():
            ders_top[int(cid)] = ders_top.get(int(cid), 0) + sn
    assert ders_top == {d["course_id"]: d["seconds"] for d in s.stats.get_subject_distribution(bas, bit)}
    assert ders_top == {d["course_id"]: d["total_seconds"] for d in s.stats.get_subject_breakdown(bas, bit)}
    # Bloklar (oturum sayisi / medyan)
    assert sum((g["k"] for g in gunler), []) == s.stats.get_block_stats(bas, bit)["blok_sureleri"]
    # Saatlik dagilim: gun basina PC'nin saatlik_dakika'si, dakikaya yuvarlanmis
    for g in gunler:
        pc = saatlik_dakika(s.db, *mantiksal_gun_araligi(g["g"], s.settings))["toplam"]
        assert len(g["s"]) == 24 and g["s"] == [int(round(x / 60)) for x in pc]
    # Ders bazli saatlik dagilim (telefonun gunluk grafigi ders renkleri): ayni kaynak, ders basina dakika
    for g in gunler:
        dersler = saatlik_dakika(s.db, *mantiksal_gun_araligi(g["g"], s.settings))["dersler"]
        beklenen = {str(x["ders_id"]): [int(round(v / 60)) for v in x["saniye"]] for x in dersler
                    if str(x["ders_id"]) in g["d"]}
        assert g.get("sd", {}) == {k: v for k, v in beklenen.items() if any(v)}
        assert set(g.get("sd", {})) <= set(g["d"])
        for h in range(24):                                  # yuvarlama farki ders basina en cok 1 dk
            assert abs(sum(v[h] for v in g.get("sd", {}).values()) - g["s"][h]) <= len(g["d"])
    # Somut beklenenler (kural kontrolu)
    g1, g2 = gunler[0], gunler[1]
    assert g1["d"] == {str(s.kimya): 4200, str(s.fizik): 2400 + 1800}        # 03:30 onceki gune
    assert sorted(g1["k"]) == [1800, 2400, 4200]                             # 2 dk arali kimya tek blok
    assert g1["s"][3] == 30 and g1["s"][9] == 50 + 8 and g1["s"][10] == 12 and g1["s"][14] + g1["s"][15] == 40
    assert g2["d"] == {str(s.tarih): 3600} and g2["s"][23] + g2["s"][0] == 60 and g2["s"][0] > 0   # gece yarisini asan: kendi saatlerine dagilir (guvenlik 8)
    assert "2026-12-03" not in {g["g"] for g in gunler}                       # yoksay: toplamda da blokta da yok
    assert set(g1["sd"]) == {str(s.kimya), str(s.fizik)} and g1["sd"][str(s.fizik)][3] == 30
    assert g2["sd"] == {str(s.tarih): g2["s"]}                               # tek ders: toplamla ayni
    # t: telefondan gelen net saniye
    assert {g["g"]: g["t"] for g in gunler if g["t"]} == {"2026-12-05": tel[min(tel)], "2026-12-06": tel[max(tel)]}
    assert all(g["t"] <= sum(g["d"].values()) for g in gunler)


def test_gun_baslangic_saati_ayari_izlenir(ortam):
    s = ortam
    s.settings.set("general.day_start_hour", 0)
    _ekle(s, s.kimya, _t(2, 3, 30), 1800)
    _, c = _gecmis(s)
    assert c["gun_baslangic_saati"] == 0 and [g["g"] for g in c["gunler"]] == ["2026-12-02"]
    assert s.stats.get_all_time_range() == ("2026-12-02", "2026-12-02")


def test_hedef_ayari_izlenir(ortam):
    s = ortam
    s.settings.set("work.daily_goal_minutes", 90)
    _, c = _gecmis(s)
    assert c["gunluk_hedef_sn"] == 5400 == s.stats._get_goal_seconds()


# ---------------------------------------------------------------- sayfalama
@pytest.mark.parametrize("adet", [1, 2, 4, 120])
def test_sayfalama_tum_gecmisi_bir_kez_verir(ortam, adet):
    s = ortam
    _veri(s)
    _, tam = _gecmis(s)
    gunler, sayfa = _hepsi(s, adet)
    assert gunler == tam["gunler"] and sayfa == -(-len(tam["gunler"]) // adet)


def test_bas_ve_adet(ortam):
    s = ortam
    _veri(s)
    _, c = _gecmis(s, "bas=2026-12-02&adet=2")
    assert [g["g"] for g in c["gunler"]] == ["2026-12-02", "2026-12-04"] and c["sonraki"] == "2026-12-05"
    _, c = _gecmis(s, "adet=2&bas=2026-11-01")                  # anahtar sirasi onemsiz; veriden onceki gun
    assert [g["g"] for g in c["gunler"]] == ["2026-12-01", "2026-12-02"]
    _, c = _gecmis(s, "bas=2026-12-06")
    assert [g["g"] for g in c["gunler"]] == ["2026-12-06"] and c["sonraki"] is None
    _, c = _gecmis(s, "bas=2026-12-07")                          # son veriden sonra: bos
    assert c["gunler"] == [] and c["sonraki"] is None


def test_varsayilan_adet_120(ortam):
    s = ortam
    for i in range(125):
        _ekle(s, s.kimya, datetime(2026, 6, 1, 10, tzinfo=TZ) + timedelta(days=i), 600)
    _, c = _gecmis(s)
    assert len(c["gunler"]) == 120 and c["sonraki"] == (date(2026, 6, 1) + timedelta(days=120)).isoformat()
    _, c2 = _gecmis(s, f"bas={c['sonraki']}")
    assert len(c2["gunler"]) == 5 and c2["sonraki"] is None


# ---------------------------------------------------------------- bos veri
def test_bos_veri(ortam):
    durum, c = _gecmis(ortam)
    assert durum == 200 and c["gunler"] == [] and c["sonraki"] is None
    assert len(c["dersler"]) == 3 and c["gunluk_hedef_sn"] == 14400


def test_yalniz_bitmemis_ve_sifir_oturum_bos_sayilir(ortam):
    s = ortam
    _ekle(s, s.kimya, _t(3, 10), 0)
    sid = _ekle(s, s.kimya, _t(4, 10), 100)
    with s.db.cursor() as cur:
        cur.execute("UPDATE work_sessions SET net_seconds = NULL WHERE id = ?", (sid,))
    _, c = _gecmis(s)
    assert c["gunler"] == [] and c["sonraki"] is None


# ---------------------------------------------------------------- sorgu / metot / govde dogrulamasi
@pytest.mark.parametrize("sorgu", ["adet=0", "adet=121", "adet=-1", "adet=abc", "adet=1.5", "adet=", "adet=0010",
                                   "bas=2026-13-01", "bas=2026-02-30", "bas=26-12-01", "bas=2026-12-01T00",
                                   "bas=", "x=1", "bas=2026-12-01&bas=2026-12-02", "adet=1&adet=2", "bas",
                                   "a=1&b=2&c=3&d=4&e=5"])
def test_gecersiz_sorgu_400(ortam, sorgu):
    assert ortam.servis.isle("GET", f"/v2/gecmis?{sorgu}", b"") == (400, {"hata": "gecersiz_sorgu"})


def test_gecmis_sorgusu():
    assert gecmis_sorgusu("") == (None, 120)
    assert gecmis_sorgusu("bas=2026-12-01") == ("2026-12-01", 120)
    assert gecmis_sorgusu("adet=7&bas=2026-01-31") == ("2026-01-31", 7)


def test_metot_govde_ve_yol(ortam):
    s = ortam.servis
    assert s.isle("POST", "/v2/gecmis", b"{}") == (405, {"hata": "metot"})
    assert s.isle("GET", "/v2/gecmis", b"x") == (400, {"hata": "gecersiz_govde"})
    assert s.isle("GET", "/v2/gecmisx", b"")[0] == 404
    assert s.isle("GET", "/v2/durum?bas=2026-12-01", b"")[0] == 404           # diger uclar sorgusuz kalir


# ---------------------------------------------------------------- boyut siniri
def _sahte_veri(n_gun, n_ders=3):
    gunler = [{"g": (date(2026, 1, 1) + timedelta(days=i)).isoformat(),
               "d": {str(c): 1000 + i * 7 + c for c in range(n_ders)},
               "saatlik_sn": [float((i * 37 + h * 11) % 3600) for h in range(24)],
               "k": [100 + (i * 13 + j) % 900 for j in range(6)], "t": i} for i in range(n_gun)]
    return {"gun_baslangic_saati": 4, "gunluk_hedef_sn": 14400,
            "dersler": [{"id": c, "ad": f"Ders {c}", "renk": "#123456", "arsiv": False} for c in range(n_ders)],
            "gunler": gunler, "sonraki": None}


def test_boyut_siniri_gunleri_azaltir_ve_sonraki_verir():
    v = _sahte_veri(120)
    tam = GecmisGovdesi(v, 1).govde_uret()
    assert len(tam) <= sv.GECMIS_EN_BUYUK and len(_ac(tam)["gunler"]) == 120
    sinir = len(tam) // 3
    kirpik = GecmisGovdesi(v, 1, sinir=sinir).govde_uret()
    c = _ac(kirpik)
    n = len(c["gunler"])
    assert len(kirpik) <= sinir and 1 <= n < 120
    assert c["gunler"] == _ac(tam)["gunler"][:n] and c["sonraki"] == v["gunler"][n]["g"]
    v["sonraki"] = "2026-06-01"                                      # kirpilmazsa veri katmaninin sonraki'si
    assert _ac(GecmisGovdesi(v, 1).govde_uret())["sonraki"] == "2026-06-01"
    with pytest.raises(ValueError):                                  # tek gun bile sigmiyor: bos sayfa yok
        GecmisGovdesi(_sahte_veri(3), 1, sinir=50).govde_uret()


def test_gercek_cevap_60_kib_altinda_ve_sikistirilmis(ortam, monkeypatch):
    s = ortam
    dersler = [s.kimya, s.fizik, s.tarih] + [s.courses.create(f"Ders {i}", "#abcdef")["id"] for i in range(12)]
    bas = datetime(2026, 5, 1, 7, tzinfo=TZ)
    satir = []
    for g in range(130):
        for j in range(8):
            b = bas + timedelta(days=g, minutes=j * 97 + g % 13)
            n = 600 + (g * 31 + j * 17) % 2400
            satir.append((dersler[(g + j) % len(dersler)], b.isoformat(), (b + timedelta(seconds=n + 120)).isoformat(), n))
    with s.db.cursor() as cur:
        cur.executemany("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)", satir)
    durum, nesne = s.servis.isle("GET", "/v2/gecmis?adet=120", b"")
    govde = nesne.govde_uret()
    assert durum == 200 and len(govde) <= sv.GECMIS_EN_BUYUK
    assert len(zlib.decompress(govde)) > len(govde)
    # sinir kucukse PC adet'i kendiliginden azaltir; telefon sonraki ile devam eder, hicbir gun kaybolmaz
    monkeypatch.setattr(sg, "GECMIS_EN_BUYUK", len(govde) // 4)
    gunler, sayfa = _hepsi(s, 120)
    assert len(gunler) == 130 and sayfa > 2 and len({g["g"] for g in gunler}) == 130


def test_ana_is_parcacigi_yalniz_veri_toplar_ve_hizli(ortam, monkeypatch):
    """Iki yillik veri (~2900 oturum): ana is parcacigi kismi (servis.isle) kisa; sikistirma govde_uret'te."""
    s = ortam
    bas = datetime(2024, 12, 1, 8, tzinfo=TZ)
    satir = [(s.kimya if (g + j) % 2 else s.fizik, (bas + timedelta(days=g, hours=3 * j)).isoformat(),
              (bas + timedelta(days=g, hours=3 * j, seconds=2000)).isoformat(), 1800)
             for g in range(730) for j in range(4)]
    with s.db.cursor() as cur:
        cur.executemany("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)", satir)
    sikistirma = []
    gercek = zlib.compress
    monkeypatch.setattr(sg.zlib, "compress", lambda *a, **k: sikistirma.append(1) or gercek(*a, **k))
    t0 = time.perf_counter()
    durum, nesne = s.servis.isle("GET", "/v2/gecmis", b"")
    sure = time.perf_counter() - t0
    assert durum == 200 and isinstance(nesne, GecmisGovdesi) and sikistirma == []
    assert sure < 1.5, sure
    assert len(_ac(nesne.govde_uret())["gunler"]) == 120 and sikistirma


# ---------------------------------------------------------------- ag uzerinden (gercek denetleyici + sunucu + servis)
def _pompala(fn):
    kutu = {}

    def calis():
        try:
            kutu["sonuc"] = fn()
        except BaseException as e:                 # noqa: BLE001
            kutu["hata"] = e
    t = threading.Thread(target=calis)
    t.start()
    son = time.monotonic() + 15
    while t.is_alive() and time.monotonic() < son:
        QApplication.processEvents()
        time.sleep(0.005)
    t.join(1)
    if "hata" in kutu:
        raise kutu["hata"]
    return kutu.get("sonuc")


@pytest.fixture
def den(app, ortam):
    saat = lambda: time.time()                                       # noqa: E731
    # Temiz kapanis defteri: onceki calisma coktan bitmis, acilis penceresi (503 mesgul) acilmaz.
    ayar = Ayar({"acik": True, "anahtar_v2_dpapi": "sarili",
                 "nonce_defteri": {"surum": km.DEFTER_SURUMU, "kapanis": time.time() - 3600, "nonceler": {}}})
    d = Denetleyici(ayar, ortam.servis, saat=saat, ip_f=lambda: "192.168.1.50",
                    ag_f=lambda _ip: ipaddress.ip_network("192.168.1.0/24"), profil_f=lambda _ip: dns.PROFIL_OZEL,
                    adres="127.0.0.1", portlar=(0,), kesif_portu=None, kopru=AnaKopru(5), pc_adi="EV-PC",
                    koru_f=lambda k: "sarili", coz_f=lambda v: ANAHTAR if v == "sarili" else None)
    assert d.baslat() and d.esli_mi()
    d.ortam = ortam
    yield d
    d.durdur()


def _http(d, yol, basliklar, govde=None):
    def yap():
        c = http.client.HTTPConnection("127.0.0.1", d.port(), timeout=10)
        c.request("GET", yol, body=govde, headers=basliklar)
        r = c.getresponse()
        return r.status, r.headers, r.read()
    return _pompala(yap)


def test_ag_uzerinden_muhurlu_gecmis(den):
    _veri(den.ortam)
    uretim_is_parcacigi = []
    asil = GecmisGovdesi.govde_uret
    GecmisGovdesi.govde_uret = lambda self: uretim_is_parcacigi.append(threading.current_thread()) or asil(self)
    try:
        yol = "/v2/gecmis?bas=2026-12-02&adet=3"
        b, _ = km.istek_hazirla(ANAHTAR, "GET", yol)
        durum, h, veri = _http(den, yol, b)
    finally:
        GecmisGovdesi.govde_uret = asil
    assert durum == 200 and h["Content-Type"] == "application/octet-stream"
    assert uretim_is_parcacigi and uretim_is_parcacigi[0] is not threading.main_thread()
    duz = km.cevap_ac(ANAHTAR, "GET", yol, 200, b[km.BASLIK_NONCE], h, veri)
    assert duz is not None and duz[:1] == b"\x78"                   # zlib (RFC 1950) basligi; sifreleme sonra
    c = _ac(duz)
    assert [g["g"] for g in c["gunler"]] == ["2026-12-02", "2026-12-04", "2026-12-05"] and c["sonraki"] == "2026-12-06"
    # sorgu AAD'ye girer: baska yol icin acilmaz
    assert km.cevap_ac(ANAHTAR, "GET", "/v2/gecmis", 200, b[km.BASLIK_NONCE], h, veri) is None


def test_ag_gecersiz_sorgu_muhurlu_400(den):
    yol = "/v2/gecmis?adet=999"
    b, _ = km.istek_hazirla(ANAHTAR, "GET", yol)
    durum, h, veri = _http(den, yol, b)
    duz = km.cevap_ac(ANAHTAR, "GET", yol, 400, b[km.BASLIK_NONCE], h, veri)
    assert durum == 400 and json.loads(duz) == {"hata": "gecersiz_sorgu"}


def test_ag_yetkisiz_muhursuz_ve_tekrar_reddedilir(den):
    _veri(den.ortam)
    yol = "/v2/gecmis"
    b, _ = km.istek_hazirla(bytes(48), "GET", yol)                  # yanlis anahtar
    assert _http(den, yol, b)[0::2] == (401, b"")
    assert _http(den, yol, {})[0::2] == (401, b"")                  # muhursuz
    b, _ = km.istek_hazirla(ANAHTAR, "GET", yol)
    eksik = {k: v for k, v in b.items() if k != km.BASLIK_MUHUR}
    assert _http(den, yol, eksik)[0::2] == (401, b"")               # muhur basligi yok
    b2, _ = km.istek_hazirla(ANAHTAR, "GET", "/v2/gecmis?adet=1")   # baska yol icin muhur: sorgu AAD'de
    assert _http(den, yol, b2)[0::2] == (401, b"")
    assert _http(den, yol, b)[0] == 200
    assert _http(den, yol, b)[0::2] == (401, b"")                   # tekrar oynatma
    b, _ = km.istek_hazirla(ANAHTAR, "GET", yol)
    assert _http(den, yol, b, govde=b"x")[0::2] == (400, b"")       # GET'te govde


def test_ag_onay_bekleyen_cihaz_403(den):
    den.dogrulayici.anahtar_ayarla(None)
    aday = bytes(range(1, 49))
    den.dogrulayici.aday_ayarla(aday, time.time() + 300)
    yol = "/v2/gecmis"
    b, _ = km.istek_hazirla(aday, "GET", yol)
    durum, h, veri = _http(den, yol, b)
    assert durum == 403 and json.loads(km.cevap_ac(aday, "GET", yol, 403, b[km.BASLIK_NONCE], h, veri)) == {
        "hata": "onay_bekliyor"}


# ---------------------------------------------------------------- deneme istemcisi
def test_istemci_gecmis_ac():
    nesne = {"surum": 1, "gunler": [], "sonraki": None}
    assert ei.gecmis_ac(zlib.compress(json.dumps(nesne).encode())) == nesne
    with pytest.raises(ValueError):                                  # 4 MiB acma siniri
        ei.gecmis_ac(zlib.compress(b" " * (4 * 1024 * 1024 + 1)))
    with pytest.raises(ValueError):
        ei.gecmis_ac(b"bozuk")


def test_ag_govde_uretilemezse_muhurlu_500(den, monkeypatch):
    _ekle(den.ortam, den.ortam.kimya, _t(3, 10), 600)
    monkeypatch.setattr(sg, "GECMIS_EN_BUYUK", 10)                   # tek gun bile sigmaz
    yol = "/v2/gecmis"
    b, _ = km.istek_hazirla(ANAHTAR, "GET", yol)
    durum, h, veri = _http(den, yol, b)
    assert durum == 500
    assert json.loads(km.cevap_ac(ANAHTAR, "GET", yol, 500, b[km.BASLIK_NONCE], h, veri)) == {"hata": "ic_hata"}
