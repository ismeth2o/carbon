"""Saatli engel guvenlik incelemesi (2026-12-12) gerileme testleri (PC).

1. "hemen" birlesim surumu (simdiki U istenen) gunde 6'dan fazla pencere icerebilir; okurken atlanirsa eklenen saatler
   hemen gecerli olmaz ve telefona da gitmez. Artik yapi denetimiyle okunur.
2. Bozuk / dusmanca DB satiri (dev liste, derin ic ice JSON, yanlis tur) cokertmez, yalniz atlanir.
3. Kenarlar: 24:00'te biten pencere, gece yarisini asan cift, 23:30'da kaldirilan ertesi gun 00:00 penceresi.
4. /v2/takvim-engel: telefon kurala uymayan girdiyi (gunde 7) yine yazamaz; GET birlesim surumunu tasir.
Gercek derslik.db'ye dokunulmaz (bellek ici / gecici DB)."""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
CRS = 2                                      # 2026-12-09 Carsamba
A = [[CRS, 480 + i * 120, 510 + i * 120] for i in range(6)]      # 08:00-08:30, 10:00-10:30, ... 18:00-18:30
B = [[CRS, 540 + i * 120, 570 + i * 120] for i in range(6)]      # 09:00-09:30, 11:00-11:30, ... 19:00-19:30


def an(gun, sa, dk=0):
    return int(datetime(2026, 12, gun, sa, dk, tzinfo=TZ).timestamp())


class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")


class Saat:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def srv():
    saat = Saat(an(9, 7))
    s = tk.TakvimEngelServisi(DB(), saat=saat)
    s.zaman = saat
    yield s
    s.db.conn.close()


def _satir_ekle(srv, gecerli, metin):
    srv.db.conn.execute("INSERT INTO takvim_engel(kapsam, gecerli_baslangic, pencereler, olusturma_zamani) "
                        "VALUES ('site', ?, ?, 'x')", (gecerli, metin))


# ------------------------------------------------------------------ 1. hemen birlesimi
def test_hemen_birlesimi_gunde_altidan_fazla_olsa_da_okunur(srv):
    assert srv.duzenle(A)["kod"] == tk.HEMEN
    srv.zaman.t = an(9, 8, 10)                                        # A'nin 08:00-08:30 penceresi suruyor
    r = srv.duzenle(B)                                                # A yerine B: azaltma + ekleme
    assert r["tamam"] and r["kod"] == tk.ERTELENDI and r["gecerli"] == an(10, 0)
    s = srv.surumler()
    assert any(sum(1 for p in t if p[0] == CRS) == 12 for _, t in s), s
    assert srv.aktif(an(9, 8, 20)) is not None                         # suren A penceresi kisalmadi
    assert srv.aktif(an(9, 9, 10)) is not None                         # eklenen B hemen gecerli (once atlaniyordu)
    assert srv.aktif(an(9, 18, 10)) is not None                        # bugunku A saatleri de suruyor
    assert srv.aktif(an(16, 9, 10)) is not None and srv.aktif(an(16, 8, 10)) is None   # gelecek hafta yalniz B
    # Kullanicinin istedigi (bekleyen) takvim B; arayuzun istenen'i birlesim degil
    assert [list(p) for p in srv.istenen()] == B
    # Sonraki duzenleme birlesim surumunu kaybetmez (budanmis + yeniden yazim)
    assert srv.duzenle(B + [[0, 600, 660]])["kod"] == tk.ERTELENDI
    assert srv.aktif(an(9, 9, 10)) is not None


def test_kullanici_girdisi_gunluk_siniri_degismedi(srv):
    r = srv.duzenle(A + [[CRS, 1320, 1380]])
    assert not r["tamam"] and r["kod"] == tk.KURAL and "en çok 6" in r["mesaj"]
    with pytest.raises(tk.BicimHatasi):
        srv.duzenle([[CRS, 0, 60]] * (tk.EN_FAZLA_GIRDI + 1))


# ------------------------------------------------------------------ 2. bozuk / dusmanca satirlar
def test_bozuk_ve_dev_satirlar_atlanir_cokmez(srv):
    srv.duzenle([[CRS, 1020, 1140]])
    dev = json.dumps([[CRS, 0, 60]] * (tk.EN_FAZLA_KAYIT_PENCERE + 1))
    derin = "[" * 100000 + "]" * 100000
    for i, metin in enumerate((dev, derin, '{"a": 1}', '[[2, 0, 5]]', '[[2, "0", 60]]', '[[true, 0, 60]]', "null")):
        _satir_ekle(srv, f"2026-12-09T0{i}:30:00+03:00", metin)
    _satir_ekle(srv, "bozuk-tarih", "[]")
    s = srv.surumler()
    assert len(s) == 1 and s[0][1] == ((CRS, 1020, 1140),)
    assert srv.aktif(an(9, 17, 30)) is not None
    o = srv.ozet()
    assert o["metin"] == "" and o["siradaki"]


def test_kayit_pencereleri_yapi_denetimi():
    assert tk.kayit_pencereleri([[CRS, 1020, 1140], [CRS, 1080, 1200]]) == ((CRS, 1020, 1200),)
    assert len(tk.kayit_pencereleri(A + B)) == 12
    for kotu in ([[7, 0, 60]], [[0, 1440, 1440]], [[0, 0, 1441]], [[0, 0, 10]], [[0, 0]], "x", [(0, 0, 60)]):
        with pytest.raises(tk.BicimHatasi):
            tk.kayit_pencereleri(kotu)


# ------------------------------------------------------------------ 3. kenarlar
def test_gece_yarisi_kenarlari(srv):
    srv.duzenle([[CRS, 1380, 1440], [3, 0, 60]])                     # Car 23:00-24:00 + Per 00:00-01:00
    assert srv.aktif(an(9, 23, 59) + 59) is not None
    assert srv.aktif(an(10, 0)) is not None                            # bosluksuz devam
    assert srv.aktif(an(10, 1)) is None                                # sinirda biten pencere
    assert tk.sonraki_sinir(srv.surumler(), an(9, 23, 30)) == an(10, 0)
    srv.zaman.t = an(9, 23, 30)
    r = srv.duzenle([[CRS, 1380, 1440]])                               # Persembe 00:00'i kaldir
    assert r["kod"] == tk.ERTELENDI and r["gecerli"] == an(11, 0)      # en az 1 saat: Cuma 00:00
    assert srv.aktif(an(10, 0, 30)) is not None                        # Persembe penceresi yine gecerli
    assert srv.aktif(an(17, 0, 30)) is None


def test_bekleyen_azaltma_one_cekilmez_saat_ileri_geri(srv):
    srv.duzenle([[CRS, 1020, 1140]])
    srv.zaman.t = an(9, 17, 30)
    assert srv.duzenle([])["gecerli"] == an(10, 0)
    srv.zaman.t = an(9, 23, 30)                                        # ayni istegi tekrar: degisiklik yok
    assert srv.duzenle([])["kod"] == tk.DEGISIKLIK_YOK
    # bekleyeni kapsayan (daha siki) yeni istek: bekleyen tarih korunur, one cekilmez, geri de itilmez
    assert srv.duzenle([[0, 600, 660]])["gecerli"] == an(10, 0)
    srv.zaman.t = an(9, 23, 45)
    assert srv.duzenle([])["gecerli"] == an(11, 0)                     # daha gevsek: tarih yeniden, erken olamaz
    assert srv.istenen() == () and srv.simdiki() == ((0, 600, 660), (CRS, 1020, 1140))


# ------------------------------------------------------------------ 4. /v2/takvim-engel
def _kur(tmp_path, izinler):
    from core.clock import Clock
    from core.durum_api import DurumAPI
    from database.db import Database
    from database.migrations import migrate
    from eklentiler.telefon_esitleme.servis import EsitlemeServisi
    from services.container import ServiceContainer
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 9, 7, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.clock = clock
    api = DurumAPI(s).izinli(izinler)
    s.servis = EsitlemeServisi(api, lambda: None, lambda t, r: None, lambda t, k, n: [],
                               saat=lambda: clock.now().timestamp())
    s.db_ = db
    return s


@pytest.fixture
def tel(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.db_.close()


def _get(s):
    d, c = s.servis.isle("GET", "/v2/takvim-engel", b"")
    assert d == 200, c
    return c


def _post(s, pencereler):
    govde = json.dumps({"pencereler": pencereler, "imza": _get(s)["imza"]}).encode()
    return s.servis.isle("POST", "/v2/takvim-engel", govde)


def test_telefon_birlesim_surumunu_alir_kural_disini_yazamaz(tel):
    assert _post(tel, A)[1]["kod"] == "hemen"
    tel.clock.set_fake(datetime(2026, 12, 9, 8, 10, tzinfo=TZ))
    d, c = _post(tel, B)
    assert d == 200 and c["kod"] == "ertelendi"
    sayilar = [len(v["pencereler"]) for v in _get(tel)["surumler"]]
    assert 12 in sayilar and len(sayilar) <= tk.EN_FAZLA_SURUM
    d, c = _post(tel, A + B)                                           # telefon girdisi yine gunde 6 ile sinirli
    assert d == 200 and c["kod"] == "kural" and not c["tamam"]
    d, c = tel.servis.isle("POST", "/v2/takvim-engel",
                           json.dumps({"pencereler": [[CRS, 0, 60]] * 61, "imza": _get(tel)["imza"]}).encode())
    assert d == 400
