"""Planli saatler (2026-12-11): saf kurallar, PlanliSaatServisi (gecici SQLite) ve telefon /v2/program uzantisi
(gunlerde `saatler` / `yapilan`, {islem: saat} yazma; izin, gecmis gun, imza, bicim). Gercek derslik.db'ye dokunulmaz."""
import json
import os
import sqlite3
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from services import planli_saat_servisi as ps
from services import program_uzak as pu
from tests.test_telefon_esitleme_program import CRS, PZT, _kur, _temel

M, F = 1, 2


# ---------------------------------------------------------------- saf kurallar
def test_dakika_ve_saat_yaz():
    assert ps.dakika("00:00") == 0 and ps.dakika("15:30") == 930 and ps.dakika("23:59") == 1439
    assert ps.saat_yaz(930) == "15:30" and ps.saat_yaz(5) == "00:05"
    for kotu in ("24:00", "7:00", "07:60", "07:5", "", None, 900, "15.00", " 15:00", "15:00\n"):
        assert not ps.saat_gecerli_mi(kotu)
        with pytest.raises(ValueError):
            ps.dakika(kotu)


def test_dogrula_siralar_ve_uc_uca_kabul_eder():
    s = ps.bloklari_dogrula([(F, "16:00", "17:00"), (M, "15:00", "16:00")])
    assert s == [(M, "15:00", "16:00"), (F, "16:00", "17:00")]
    assert ps.bloklari_dogrula([]) == []


@pytest.mark.parametrize("bloklar, parca", [
    ([(M, "15:00", "15:00")], "bitiş saati"),
    ([(M, "16:00", "15:00")], "bitiş saati"),
    ([(M, "15:00", "15:04")], "en az 5"),
    ([(M, "08:00", "20:01")], "en çok 12"),
    ([(M, "15:00", "16:00"), (F, "15:30", "16:30")], "çakışıyor"),
    ([(M, "15:00", "16:00"), (M, "15:00", "16:00")], "çakışıyor"),
    ([(M, "15:00", "16:00"), (F, "09:00", "18:00")], "çakışıyor"),
    ([(0, "15:00", "16:00")], "Geçersiz ders"),
    ([(True, "15:00", "16:00")], "Geçersiz ders"),
])
def test_dogrula_reddeder(bloklar, parca):
    with pytest.raises(ValueError) as e:
        ps.bloklari_dogrula(bloklar)
    assert parca in str(e.value)


def test_dogrula_blok_siniri_ve_bilinmeyen_ders():
    cok = [(M, ps.saat_yaz(i * 60), ps.saat_yaz(i * 60 + 30)) for i in range(13)]
    with pytest.raises(ValueError, match="en çok 12"):
        ps.bloklari_dogrula(cok)
    assert len(ps.bloklari_dogrula(cok[:12])) == 12
    with pytest.raises(ValueError, match="listede yok"):
        ps.bloklari_dogrula([(9, "15:00", "16:00")], gecerli_dersler={M, F})


def test_etkin_bloklar_surum_ve_isaret():
    pzt = date(2026, 12, 7)
    satirlar = [
        (0, M, "15:00", "16:00", "2026-11-30"),
        (0, F, "10:00", "11:00", "2026-11-30"),
        (0, 0, "00:00", "00:00", "2026-12-14"),          # 14 Aralik'tan itibaren Pazartesi bos
        (0, M, "17:00", "18:00", "2026-12-21"),
        (1, M, "09:00", "10:00", "2026-11-30"),
    ]
    assert [b["baslangic"] for b in ps.etkin_bloklar_hesapla(pzt, satirlar)] == ["10:00", "15:00"]
    assert ps.etkin_bloklar_hesapla(pzt, satirlar)[0] == {"ders_id": F, "baslangic": "10:00", "bitis": "11:00", "dk": 60}
    assert ps.etkin_bloklar_hesapla(pzt - timedelta(weeks=2), satirlar) == []          # surumden once
    assert ps.etkin_bloklar_hesapla(pzt + timedelta(weeks=1), satirlar) == []          # bos surum
    assert [b["baslangic"] for b in ps.etkin_bloklar_hesapla(pzt + timedelta(weeks=2), satirlar)] == ["17:00"]
    assert ps.etkin_bloklar_hesapla(pzt, satirlar, gecerli_dersler={M}) == [
        {"ders_id": M, "baslangic": "15:00", "bitis": "16:00", "dk": 60}]


def test_siradaki_blok():
    g = date(2026, 12, 9)
    gunler = [(g, [{"ders_id": M, "baslangic": "15:00", "bitis": "16:00", "dk": 60},
                   {"ders_id": F, "baslangic": "17:00", "bitis": "17:30", "dk": 30}]),
              (g + timedelta(days=1), [{"ders_id": F, "baslangic": "09:00", "bitis": "10:00", "dk": 60}])]
    s = ps.siradaki_blok(gunler, datetime(2026, 12, 9, 14, 0))
    assert s["ders_id"] == M and s["tarih"] == "2026-12-09" and s["suruyor"] is False
    s = ps.siradaki_blok(gunler, datetime(2026, 12, 9, 15, 30))
    assert s["ders_id"] == M and s["suruyor"] is True
    assert ps.siradaki_blok(gunler, datetime(2026, 12, 9, 16, 0))["ders_id"] == F       # bitti -> sonraki
    s = ps.siradaki_blok(gunler, datetime(2026, 12, 9, 22, 0))
    assert s["tarih"] == "2026-12-10" and s["baslangic"] == "09:00"
    assert ps.siradaki_blok(gunler, datetime(2026, 12, 10, 11, 0)) is None


# ---------------------------------------------------------------- servis (gecici SQLite)
class DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row


@pytest.fixture
def srv():
    db = DB()
    dersler = [{"id": M, "name": "Matematik"}, {"id": F, "name": "Fizik"}]
    s = ps.PlanliSaatServisi(db, bugun_fonksiyonu=lambda: CRS, ders_listesi=lambda: dersler,
                             simdi_fonksiyonu=lambda: datetime(2026, 12, 9, 14, 0))
    s.dersler = dersler
    yield s
    db.conn.close()


def _satirlar(s):
    return [tuple(r) for r in s.db.conn.execute(
        "SELECT gun, ders_id, baslangic, bitis, gecerli_baslangic FROM planli_saat ORDER BY gecerli_baslangic, gun, baslangic")]


def test_servis_bu_gunden_itibaren_her_hafta(srv):
    assert srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00"), (F, "16:30", "17:00")]) is True
    for h in range(3):
        assert [b["ders_id"] for b in srv.gun_bloklari(CRS + timedelta(weeks=h))] == [M, F]
    assert srv.gun_bloklari(CRS - timedelta(weeks=1)) == []           # gecmis degismez
    assert srv.gun_bloklari(CRS + timedelta(days=1)) == []            # baska gun
    assert srv.hafta_bloklari(PZT)[2][0]["baslangic"] == "15:00"
    assert srv.hafta_bloklari(PZT)[0] == []


def test_servis_gecmis_gun_reddedilir_ve_tablo_degismez(srv):
    with pytest.raises(ValueError, match="Geçmiş"):
        srv.gunden_itibaren_kaydet(CRS - timedelta(days=1), [(M, "15:00", "16:00")])
    assert _satirlar(srv) == []


def test_servis_ayni_tarih_surumu_yerine_gecer_sonraki_surum_korunur(srv):
    ileri = CRS + timedelta(weeks=2)
    srv.gunden_itibaren_kaydet(ileri, [(F, "10:00", "11:00")])
    srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00")])
    srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "17:00")])            # ayni tarih: yerine gecer
    assert [b["bitis"] for b in srv.gun_bloklari(CRS + timedelta(weeks=1))] == ["17:00"]
    assert [b["ders_id"] for b in srv.gun_bloklari(ileri)] == [F]       # sonraki surum korunur
    assert len([r for r in _satirlar(srv) if r[4] == CRS.isoformat()]) == 1


def test_servis_bos_kayit_isaret_yazar_ve_degisiklik_yoksa_yazmaz(srv):
    srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00")])
    gelecek = CRS + timedelta(weeks=1)
    assert srv.gunden_itibaren_kaydet(gelecek, [(M, "15:00", "16:00")]) is False      # ayni: surum eklenmez
    assert len(_satirlar(srv)) == 1
    assert srv.gunden_itibaren_kaydet(gelecek, []) is True
    assert srv.gun_bloklari(gelecek) == [] and srv.gun_bloklari(CRS) != []
    assert (2, 0, "00:00", "00:00", gelecek.isoformat()) in _satirlar(srv)


def test_servis_gecersiz_blok_tabloya_yazilmaz(srv):
    with pytest.raises(ValueError):
        srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00"), (F, "15:59", "17:00")])
    with pytest.raises(ValueError):
        srv.gunden_itibaren_kaydet(CRS, [(99, "15:00", "16:00")])
    assert _satirlar(srv) == []


def test_servis_arsivlenen_dersin_blogu_gosterilmez(srv):
    srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00"), (F, "17:00", "18:00")])
    srv.dersler[:] = [d for d in srv.dersler if d["id"] != F]
    assert [b["ders_id"] for b in srv.gun_bloklari(CRS)] == [M]


def test_servis_siradaki(srv):
    srv.gunden_itibaren_kaydet(CRS, [(M, "15:00", "16:00")])
    srv.gunden_itibaren_kaydet(CRS + timedelta(days=1), [(F, "09:00", "10:00")])
    assert srv.siradaki()["ders_id"] == M
    assert srv.siradaki(datetime(2026, 12, 9, 20, 0))["ders_id"] == F


def test_migrate_tabloyu_olusturur(tmp_path):
    from database.db import Database
    from database.migrations import migrate
    d = Database(str(tmp_path / "m.db"))
    migrate(d)
    migrate(d)
    adlar = {r[0] for r in d.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "planli_saat" in adlar and "schedules" in adlar          # eski tablo yerinde
    d.close()


# ---------------------------------------------------------------- /v2/program uzantisi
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


def _saat(s, tarih, bloklar, imza=None, **ek):
    g = {"islem": "saat", "tarih": tarih.isoformat(), "bloklar": bloklar,
         "imza": imza or _hafta(s, tarih.isoformat())["imza"], **ek}
    return s.servis.isle("POST", "/v2/program", json.dumps(g).encode())


def test_get_saatler_yapilan_ve_kurallar(ortam):
    s = ortam
    _temel(s)
    c = _hafta(s)
    assert c["saat_kurallari"] == {"en_kisa_dk": 5, "en_uzun_dk": 720, "en_fazla_blok": 12}
    assert all(g["saatler"] == [] for g in c["gunler"])
    assert ["yapilan" in g for g in c["gunler"]] == [True, True, True, False, False, False, False]
    durum, r = _saat(s, CRS, [[s.mat, "15:00", "16:00"], [s.fiz, "17:00", "17:45"]])
    assert durum == 200 and r["tamam"] and r["mesaj"] == pu.M_SAAT_KAYDEDILDI
    assert r["hafta"]["gunler"][2]["saatler"] == [{"ders_id": s.mat, "bas": "15:00", "bit": "16:00"},
                                                   {"ders_id": s.fiz, "bas": "17:00", "bit": "17:45"}]
    gel = _hafta(s, "2026-12-14")
    assert gel["gunler"][2]["saatler"][0]["bas"] == "15:00"            # her hafta tekrarlanir
    assert all("yapilan" not in g for g in gel["gunler"])


def test_bloksuz_haftanin_imzasi_degismez_bloklu_degisir(ortam):
    s = ortam
    _temel(s)
    eski = pu.hafta_ozeti(s.prg, s.api.dersler(), PZT)["imza"]             # saat servisi olmadan (eski PC)
    assert _hafta(s)["imza"] == eski
    _saat(s, CRS, [[s.mat, "15:00", "16:00"]])
    assert _hafta(s)["imza"] != eski


def test_yapilan_calisma_dakikasi(ortam):
    s = ortam
    _temel(s)
    s.db_.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) "
                       "VALUES (?,?,?,?)", (s.mat, "2026-12-08T15:00:00+03:00", "2026-12-08T15:50:00+03:00",
                                              50 * 60 + 30))
    s.db_.conn.commit()
    c = _hafta(s)
    assert c["gunler"][1]["yapilan"] == [{"ders_id": s.mat, "dk": 50}]
    assert c["gunler"][0]["yapilan"] == []


def test_saat_gecmis_gun_ve_uzak_reddedilir(ortam):
    s = ortam
    _temel(s)
    durum, r = _saat(s, CRS - timedelta(days=1), [[s.mat, "15:00", "16:00"]])
    assert durum == 200 and not r["tamam"] and r["kod"] == "gecmis" and r["mesaj"] == ps.M_GECMIS_GUN
    assert r["hafta"]["hafta"] == PZT.isoformat()
    uzak = PZT + timedelta(weeks=pu.ILERI_EN_COK_HAFTA + 1)
    durum, r = _saat(s, uzak, [], imza="0" * 16)
    assert r["kod"] == "uzak"
    assert s.db_.conn.execute("SELECT COUNT(*) FROM planli_saat").fetchone()[0] == 0


def test_saat_kural_reddi_mesaji(ortam):
    s = ortam
    _temel(s)
    durum, r = _saat(s, CRS, [[s.mat, "15:00", "16:00"], [s.fiz, "15:30", "16:30"]])
    assert durum == 200 and not r["tamam"] and r["kod"] == "saat" and "çakışıyor" in r["mesaj"]
    durum, r = _saat(s, CRS, [[s.mat, "16:00", "15:00"]])
    assert r["kod"] == "saat"
    assert s.db_.conn.execute("SELECT COUNT(*) FROM planli_saat").fetchone()[0] == 0


def test_saat_bayat_imza(ortam):
    s = ortam
    _temel(s)
    imza = _hafta(s)["imza"]
    _saat(s, CRS, [[s.mat, "15:00", "16:00"]])                    # PC'de / baska istekle degisti
    durum, r = _saat(s, CRS, [[s.mat, "18:00", "19:00"]], imza=imza)
    assert r["kod"] == "degisti" and r["mesaj"] == pu.M_DEGISTI
    assert s.prg is not None and _hafta(s)["gunler"][2]["saatler"][0]["bas"] == "15:00"


def test_saat_imzasi_plan_duzenlemesini_de_bayatlatir(ortam):
    s = ortam
    _temel(s)
    imza = _hafta(s)["imza"]
    _saat(s, CRS + timedelta(days=1), [[s.mat, "15:00", "16:00"]])
    durum, r = s.servis.isle("POST", "/v2/program", json.dumps(
        {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 90]], "imza": imza}).encode())
    assert r["kod"] == "degisti"


def test_saat_izinsiz(izinsiz):
    s = izinsiz
    durum, r = _saat(s, CRS, [[s.mat, "15:00", "16:00"]])
    assert durum == 200 and r["kod"] == "izin_yok" and not r["tamam"]
    assert s.db_.conn.execute("SELECT COUNT(*) FROM planli_saat").fetchone()[0] == 0


@pytest.mark.parametrize("bozuk", [
    {"bloklar": "x"},
    {"bloklar": [[1, "15:00"]]},
    {"bloklar": [["1", "15:00", "16:00"]]},
    {"bloklar": [[1, "15:00", "24:00"]]},
    {"bloklar": [[1, "1500", "16:00"]]},
    {"bloklar": [[999, "15:00", "16:00"]]},
    {"bloklar": [[1, 900, 960]]},
    {"bloklar": [[1, "00:00", "00:30"]] * 13},
    {"tarih": "2026-12-9"},
    {"fazla": 1},
])
def test_saat_bicim_hatasi_400(ortam, bozuk):
    s = ortam
    g = {"islem": "saat", "tarih": CRS.isoformat(), "bloklar": [], "imza": _hafta(s)["imza"]}
    g.update(bozuk)
    durum, r = s.servis.isle("POST", "/v2/program", json.dumps(g).encode())
    assert durum == 400 and r["hata"] == "gecersiz_govde"
    assert s.db_.conn.execute("SELECT COUNT(*) FROM planli_saat").fetchone()[0] == 0


def test_saat_bos_liste_gunu_temizler_ve_ders_yokken(ortam):
    s = ortam
    _temel(s)
    _saat(s, CRS, [[s.mat, "15:00", "16:00"]])
    durum, r = _saat(s, CRS, [])
    assert r["tamam"] and _hafta(s)["gunler"][2]["saatler"] == []


def test_durum_api_siradaki_blok(ortam):
    s = ortam
    _temel(s)
    assert s.api.siradaki_blok() is None
    _saat(s, CRS, [[s.mat, "15:00", "16:00"]])
    b = s.api.siradaki_blok()
    assert b["ders_id"] == s.mat and b["tarih"] == CRS.isoformat() and b["suruyor"] is False


def test_metinler():
    b = {"ders_id": M, "baslangic": "15:00", "bitis": "16:00", "dk": 60, "tarih": "2026-12-09", "suruyor": False}
    assert ps.siradaki_metni(b, "Matematik", date(2026, 12, 9)) == "Sıradaki: Matematik · 15:00"
    assert ps.siradaki_metni(dict(b, suruyor=True), "Matematik", date(2026, 12, 9)) == "Şimdi: Matematik · 16:00'e kadar"
    assert ps.siradaki_metni(dict(b, tarih="2026-12-10"), "Fizik", date(2026, 12, 9)) == "Yarın 15:00: Fizik"
    assert ps.siradaki_metni(None, "x", date(2026, 12, 9)) == ""
    assert ps.blok_metni(dict(b, dk=90, bitis="16:30"), "Kimya") == "15:00–16:30 · Kimya (1 sa 30 dk)"


def test_saatler_okunamazken_saat_yazilmaz(ortam, monkeypatch):
    """Saatler okunamazken imza saatleri kapsamaz: telefonun yazmasi PC'deki saatlerin ustune gecmesin."""
    from services.planli_saat_servisi import PlanliSaatServisi
    s = ortam
    _temel(s)
    _saat(s, CRS, [[s.mat, "15:00", "16:00"]])

    def bozuk(self, *a, **k):
        raise RuntimeError("tablo okunamadi")
    monkeypatch.setattr(PlanliSaatServisi, "hafta_bloklari", bozuk)
    c = _hafta(s)
    assert c["saatler_okunamadi"] is True and "saat_kurallari" not in c
    durum, r = _saat(s, CRS, [[s.fiz, "17:00", "18:00"]], imza=c["imza"])
    assert durum == 200 and not r["tamam"] and r["kod"] == "saat" and r["mesaj"] == pu.M_SAAT_OKUNAMADI
    monkeypatch.undo()
    assert _hafta(s)["gunler"][2]["saatler"] == [{"ders_id": s.mat, "bas": "15:00", "bit": "16:00"}]
