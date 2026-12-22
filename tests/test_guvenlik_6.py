"""6. guvenlik taramasi (2026-12-11): planli ders saatleri (355a06e) ve /v2/program `islem: saat`.

- Saat bicimi yalniz ASCII rakam kabul eder (Python `\\d` Unicode rakamlarini da eslerdi).
- DB'deki kurala uymayan satirlar (veri_birlestir ya da elle duzenleme) telefona / arayuze gitmez: cakisan, cok kisa,
  cok uzun, bozuk saatli bloklar atlanir, gunde en cok 12 blok. Telefon `saatler`i kati cozer (bozuk gun = hafta yok).
- veri_birlestir planli_saat'i surum surum birlestirir: ayni (tarih, gun) surumu KOPYA'da varsa ANA'nin bloklari
  karistirilmaz (cakisan saatler olusmaz).
- Sinirlar: izin kapaliyken yazilmaz, gecmis gun yazilmaz, bayat imza yazilmaz, SQL metni veri olarak kalir.
Gercek derslik.db'ye dokunulmaz.
"""
import json
import os
import sqlite3
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from services import planli_saat_servisi as ps
from tests.test_telefon_esitleme_program import CRS, _kur

M, F = 1, 2
PZT = date(2026, 12, 7)


# ---------------------------------------------------------------- saat bicimi
@pytest.mark.parametrize("kotu", ["1٥:00", "15:0٠", "１５:00", "15:00​", "１5:00"])
def test_unicode_rakamli_saat_reddedilir(kotu):
    assert not ps.saat_gecerli_mi(kotu)
    with pytest.raises(ValueError):
        ps.bloklari_dogrula([(M, kotu, "16:00")])


# ---------------------------------------------------------------- DB'deki bozuk satirlar
def test_kurala_uymayan_db_satirlari_gosterilmez():
    v = "2026-11-30"
    satirlar = [(0, M, "15:00", "16:00", v),
                (0, F, "15:30", "17:00", v),             # cakisiyor: atlanir (once baslayan kalir)
                (0, M, "16:00", "16:03", v),             # 3 dk: atlanir
                (0, M, "00:00", "23:59", v),             # 12 saatten uzun ve cakisiyor
                (0, M, "1٥:00", "19:00", v),        # Unicode rakam: atlanir
                (0, M, None, "19:00", v),                # bozuk tur
                (0, "x", "20:00", "21:00", v),           # bozuk ders
                (0, F, "18:00", "17:00", v)]             # ters
    l = ps.etkin_bloklar_hesapla(PZT, satirlar)
    assert [(b["ders_id"], b["baslangic"], b["bitis"]) for b in l] == [(M, "15:00", "16:00")]


def test_gunde_en_cok_12_blok_gider():
    v = "2026-11-30"
    satirlar = [(0, M, ps.saat_yaz(i * 30), ps.saat_yaz(i * 30 + 10), v) for i in range(40)]
    l = ps.etkin_bloklar_hesapla(PZT, satirlar)
    assert len(l) == ps.GUNLUK_EN_FAZLA_BLOK
    ps.bloklari_dogrula([(b["ders_id"], b["baslangic"], b["bitis"]) for b in l])     # telefonun kati kurali da gecer


# ---------------------------------------------------------------- /v2/program ucu
@pytest.fixture
def ortam(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.baglam.geri_al()
    s.db_.close()


@pytest.fixture
def izinsiz(tmp_path):
    s = _kur(tmp_path, {"yerel_ag_sunucusu", "oturum_yazma"})
    yield s
    s.baglam.geri_al()
    s.db_.close()


def _hafta(s, h=None):
    durum, c = s.servis.isle("GET", "/v2/program" + (f"?hafta={h}" if h else ""), b"")
    assert durum == 200, c
    return c


def _post(s, govde):
    return s.servis.isle("POST", "/v2/program", json.dumps(govde).encode())


def _saat(s, tarih, bloklar, imza=None):
    return _post(s, {"islem": "saat", "tarih": tarih.isoformat(), "bloklar": bloklar,
                     "imza": imza or _hafta(s, tarih.isoformat())["imza"]})


def _tablo(s):
    return [tuple(r) for r in s.db_.conn.execute("SELECT gun, ders_id, baslangic, bitis, gecerli_baslangic FROM planli_saat")]


def test_bozuk_db_satiri_telefon_cevabini_bozmaz(ortam):
    s = ortam
    c = s.db_.conn
    c.executemany("INSERT INTO planli_saat(gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani) "
                  "VALUES (?,?,?,?,?,?)",
                  [(2, M, ps.saat_yaz(i * 20), ps.saat_yaz(i * 20 + 15), "2026-11-30", "t") for i in range(60)]
                  + [(2, F, "09:05", "10:00", "2026-11-30", "t")])
    c.commit()
    gun = _hafta(s)["gunler"][2]
    assert len(gun["saatler"]) == ps.GUNLUK_EN_FAZLA_BLOK
    for a, b in zip(gun["saatler"], gun["saatler"][1:]):
        assert a["bit"] <= b["bas"]


@pytest.mark.parametrize("bloklar", [
    [[M, "24:00", "24:30"]], [[M, "15:00", "1٥:30"]], [[M, "15:00", 960]], [[2 ** 63, "15:00", "16:00"]],
    [[-1, "15:00", "16:00"]], [[M, "15:00", "16:00", "x"]], [[M, "15:00"]], [{"ders_id": M}], "15:00",
    [[M, "15:00", "16:00"]] * 13, [[M, "15:00'); DROP TABLE planli_saat;--", "16:00"]],
])
def test_bicim_hatasi_400_ve_tablo_degismez(ortam, bloklar):
    s = ortam
    once = _tablo(s)
    durum, c = _saat(s, CRS, bloklar)
    assert durum == 400 and c["hata"] == "gecersiz_govde"
    assert _tablo(s) == once
    assert s.db_.conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 'planli_saat'").fetchone()[0] == 1


def test_gecerli_saat_yazimi_tek_surum_satiri(ortam):
    s = ortam
    durum, c = _saat(s, CRS, [[M, "15:00", "16:00"]])
    assert durum == 200 and c["tamam"], c
    assert _tablo(s) == [(CRS.weekday(), M, "15:00", "16:00", CRS.isoformat())]


def test_izin_kapaliyken_saat_yazilmaz(izinsiz):
    s = izinsiz
    durum, c = _saat(s, CRS, [[M, "15:00", "16:00"]])
    assert durum == 200 and not c["tamam"] and c["kod"] == "izin_yok"
    assert _tablo(s) == []


def test_gecmis_gun_ve_bayat_imza_yazilmaz(ortam):
    s = ortam
    durum, c = _saat(s, CRS - timedelta(days=1), [[M, "15:00", "16:00"]])
    assert not c["tamam"] and c["kod"] == "gecmis"
    eski_imza = _hafta(s)["imza"]
    durum, c = _saat(s, CRS, [[M, "15:00", "16:00"]], imza=eski_imza)
    assert c["tamam"], c
    # Ayni muhurlu istek (ayni govde, eski imza) yeniden gelse bile: imza artik bayat, yazilmaz.
    durum, c = _saat(s, CRS, [[F, "18:00", "19:00"]], imza=eski_imza)
    assert not c["tamam"] and c["kod"] == "degisti"
    assert _tablo(s) == [(CRS.weekday(), M, "15:00", "16:00", CRS.isoformat())]


def test_bilinmeyen_islem_alani_ve_onay_turu(ortam):
    s = ortam
    imza = _hafta(s)["imza"]
    for govde in ({"islem": "saat", "tarih": CRS.isoformat(), "bloklar": [], "imza": imza, "gun": 0},
                  {"islem": "saat", "tarih": CRS.isoformat(), "bloklar": [], "imza": imza, "onay": "evet"},
                  {"islem": ["saat"], "tarih": CRS.isoformat(), "bloklar": [], "imza": imza},
                  {"islem": "saat", "tarih": "2026-12-1٩", "bloklar": [], "imza": imza}):
        durum, c = _post(s, govde)
        assert durum == 400, govde
    assert _tablo(s) == []


# ---------------------------------------------------------------- veri_birlestir
def _db(yol, satirlar):
    from database.db import Database
    from database.migrations import migrate
    db = Database(yol)
    migrate(db)
    c = db.conn
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT INTO courses(id, name) VALUES (1, 'Mat')")
    c.execute("INSERT INTO courses(id, name) VALUES (2, 'Fiz')")
    c.executemany("INSERT INTO planli_saat(gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani) "
                  "VALUES (?,?,?,?,?,?)", satirlar)
    c.commit()
    db.conn.close()


def test_birlestirme_surumleri_karistirmaz(tmp_path):
    from araclar import veri_birlestir as vb
    z = "2026-12-10T10:00:00"
    _db(tmp_path / "kopya.db", [(0, M, "15:00", "16:00", "2026-12-14", z)])
    _db(tmp_path / "ana.db", [(0, M, "15:30", "17:00", "2026-12-14", z),          # ayni surum: alinmaz
                              (0, F, "18:00", "19:00", "2026-12-14", z),
                              (0, M, "09:00", "10:00", "2026-12-21", z),          # yeni surum: butun olarak alinir
                              (0, F, "10:00", "11:00", "2026-12-21", z)])
    rapor = vb.birlestir(tmp_path / "ana.db", tmp_path / "kopya.db", tmp_path / "cikti.db",
                         ayrilma=datetime.fromisoformat("2026-12-01T00:00:00+03:00"))
    c = sqlite3.connect(tmp_path / "cikti.db")
    satirlar = sorted(c.execute("SELECT gecerli_baslangic, gun, ders_id, baslangic, bitis FROM planli_saat"))
    c.close()
    assert satirlar == [("2026-12-14", 0, M, "15:00", "16:00"),
                        ("2026-12-21", 0, M, "09:00", "10:00"), ("2026-12-21", 0, F, "10:00", "11:00")]
    r = rapor["tablolar"]["planli_saat"]
    assert r["cakisma"] == 2 and r["eklenen"] == 2


def test_yapilan_dakikasi_gunde_24_saati_asmaz():
    from services import program_uzak as pu

    class Prg:
        def gun_calismasi(self, g):
            return {M: 10 ** 12, F: 90, 99: 7200, 3: 59}
    assert pu._yapilan(Prg(), CRS, {M, F, 3}) == [{"ders_id": M, "dk": 24 * 60}, {"ders_id": F, "dk": 1}]
