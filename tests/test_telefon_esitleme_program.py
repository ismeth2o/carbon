"""Telefon esitleme /v2/program (haftalik program okuma/duzenleme): gecici veritabani, gercek ServiceContainer +
DurumAPI + EsitlemeServisi. Kurallar PC Program sayfasinin aynisi (ui/pages/program_dialoglari.py):
gecmis hafta, yalniz bugun duzenlenir/iptal edilir, bugunu dusurme onay ister, "bu haftadan itibaren" bugunu sabitler,
iptal sebep + onay ister ve geri alinamaz, gunluk 24 saat siniri; izin (`program_yazma`), imza (bayat hafta), bicim.
Gercek derslik.db'ye dokunulmaz."""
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
from eklentiler.telefon_esitleme.servis import SEMA, EsitlemeServisi, program_sorgusu
from services import program_uzak as pu
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
KOK = Path(__file__).resolve().parent.parent
PZT = date(2026, 12, 7)                   # bu hafta Pazartesi
CRS = date(2026, 12, 9)                   # bugun (Carsamba)


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class AnaSahte:
    def __init__(self):
        self.hedef = 0

    def hedef_yenile(self):
        self.hedef += 1


def _kur(tmp_path, izinler):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 9, 10, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    s.clock = clock
    s.mat = s.courses.create("Matematik", "#38bdf8")["id"]
    s.fiz = s.courses.create("Fizik", "#f97316")["id"]
    s.kim = s.courses.create("Kimya", "#22c55e")["id"]
    s.ana = AnaSahte()
    api = DurumAPI(s, ana_sayfa=lambda: s.ana).izinli(izinler)
    bilgi = ey.EklentiBilgisi(kimlik="telefon_esitleme", yol=KOK / "eklentiler" / "telefon_esitleme")
    baglam = ey.EklentiBaglami(bilgi, oy.OlayYolu(), api, ey.ServisKaydi(), Ayar(), db=db, verilen_izinler=izinler)
    baglam.ek_sema_kaydet(SEMA)
    s.api, s.baglam, s.db_ = api, baglam, db
    s.servis = EsitlemeServisi(api, lambda: None, baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi="EV-PC",
                               saat=lambda: clock.now().timestamp())
    s.prg = api._prg()
    return s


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


def _sablon(s, hucreler, gecerli=PZT - timedelta(weeks=4)):
    """hucreler: {(gun, ders_id): dk}; bu haftadan once baslayan sablon surumu."""
    s.prg.sablon_kaydet(hucreler, gecerli)


def _temel(s):
    """Her gun Matematik 60 + Fizik 30."""
    _sablon(s, {**{(g, s.mat): 60 for g in range(7)}, **{(g, s.fiz): 30 for g in range(7)}})


def _get(s, yol="/v2/program"):
    return s.servis.isle("GET", yol, b"")


def _hafta(s, h=None):
    durum, c = _get(s, "/v2/program" + (f"?hafta={h}" if h else ""))
    assert durum == 200, c
    return c


def _post(s, govde, ham=False):
    return s.servis.isle("POST", "/v2/program", govde if ham else json.dumps(govde).encode())


def _hucreler(c):
    """Cevaptaki haftanin tum hucreleri [[gun, ders_id, dk]] (telefonun gonderdigi bicim)."""
    return [[g["gun"], p["ders_id"], p["dk"]] for g in c["gunler"] for p in g["plan"]]


def _haftali(s, hedefler, kapsam, h=PZT, onay=None, imza=None):
    g = {"islem": "hafta", "hafta": h.isoformat(), "kapsam": kapsam, "hedefler": hedefler,
         "imza": imza or _hafta(s, h.isoformat())["imza"]}
    if onay is not None:
        g["onay"] = onay
    return _post(s, g)


def _plan(s, d):
    return dict(s.prg.etkin_plan(d))


# ---------------------------------------------------------------- okuma
def test_get_bu_hafta(ortam):
    s = ortam
    _temel(s)
    c = _hafta(s)
    assert c["surum"] == 1 and c["hafta"] == "2026-12-07" and c["bugun"] == "2026-12-09"
    assert [g["tarih"] for g in c["gunler"]] == [(PZT + timedelta(days=i)).isoformat() for i in range(7)]
    assert [g["ad"] for g in c["gunler"]][:3] == ["Pazartesi", "Salı", "Çarşamba"]
    assert [g["gecmis"] for g in c["gunler"]] == [True, True, False, False, False, False, False]
    assert [g["bugun"] for g in c["gunler"]] == [False, False, True, False, False, False, False]
    assert c["gunler"][0]["plan"] == [{"ders_id": s.mat, "dk": 60}, {"ders_id": s.fiz, "dk": 30}]
    assert c["gunler"][0]["toplam_dk"] == 90
    assert [d["ad"] for d in c["dersler"]] == ["Matematik", "Fizik", "Kimya"]
    assert c["duzenlenebilir"] and c["bugun_duzenlenebilir"] and c["bugun_iptal_edilebilir"]
    assert c["duzenleme_izni"] is True and c["not"] is None
    assert c["kapsamlar"] == ["itibaren", "sadece"] and c["iptal_sebepleri"] == pu.IPTAL_SEBEPLERI
    assert c["gunluk_azami_dk"] == 1440 and len(c["imza"]) == 16


def test_get_hafta_pazartesiye_hizalanir_ve_gecmis_hafta_salt_okunur(ortam):
    s = ortam
    _temel(s)
    assert _hafta(s, "2026-12-17")["hafta"] == "2026-12-14"
    g = _hafta(s, "2026-12-01")
    assert g["hafta"] == "2026-11-30" and not g["duzenlenebilir"] and not g["bugun_duzenlenebilir"]
    assert g["not"] == pu.M_GECMIS_HAFTA and all(x["gecmis"] for x in g["gunler"])
    gel = _hafta(s, "2026-12-14")
    assert gel["duzenlenebilir"] and not gel["bugun_duzenlenebilir"] and not gel["bugun_iptal_edilebilir"]


def test_get_izinsiz_okunur_ama_duzenleme_izni_yok(izinsiz):
    c = _hafta(izinsiz)
    assert c["duzenleme_izni"] is False and len(c["gunler"]) == 7


def test_get_iptal_sebebi_ve_ders_yokken_not(ortam):
    s = ortam
    _temel(s)
    s.prg.gunu_iptal_et(CRS, "Sınav")
    c = _hafta(s)
    assert c["gunler"][2]["iptal"] and c["gunler"][2]["iptal_sebebi"] == "Sınav"
    assert not c["bugun_iptal_edilebilir"]
    for cid in (s.mat, s.fiz, s.kim):
        s.courses.archive(cid)
    c = _hafta(s)
    assert c["dersler"] == [] and not c["duzenlenebilir"] and c["not"] == pu.M_DERS_YOK


@pytest.mark.parametrize("yol", [
    "/v2/program?hafta=2026-13-01", "/v2/program?hafta=2026-12-1", "/v2/program?x=1", "/v2/program?hafta=",
    "/v2/program?hafta=2026-12-07&hafta=2026-12-14", "/v2/program?hafta=2026-12-07&x=1", "/v2/program?hafta",
])
def test_get_gecersiz_sorgu(ortam, yol):
    assert _get(ortam, yol) == (400, {"hata": "gecersiz_sorgu"})


def test_get_aralik_disi_ve_govdeli(ortam):
    durum, c = _get(ortam, "/v2/program?hafta=2035-01-01")
    assert durum == 400 and c["hata"] == "gecersiz_sorgu"
    assert ortam.servis.isle("GET", "/v2/program", b"{}") == (400, {"hata": "gecersiz_govde"})
    assert ortam.servis.isle("PUT", "/v2/program", b"")[0] == 405
    assert _post(ortam, b"{}", ham=True)[0] == 400
    assert ortam.servis.isle("POST", "/v2/program?hafta=2026-12-07", b"{}") == (400, {"hata": "gecersiz_sorgu"})


def test_program_sorgusu_saf():
    assert program_sorgusu("") == (True, None)
    assert program_sorgusu("hafta=2026-12-07") == (True, "2026-12-07")
    assert program_sorgusu("hafta=2026-02-30") == (False, None)


# ---------------------------------------------------------------- hafta duzenleme
def test_gelecek_hafta_itibaren_sablon_yazar(ortam):
    s = ortam
    _temel(s)
    gel = PZT + timedelta(weeks=1)
    h = [[g, s.mat, 90] for g in range(7)]
    durum, c = _haftali(s, h, "itibaren", gel)
    assert durum == 200 and c["tamam"] and c["kod"] is None and c["mesaj"] == pu.M_KAYDEDILDI
    assert _plan(s, gel) == {s.mat: 90} and _plan(s, gel + timedelta(weeks=3)) == {s.mat: 90}
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}                    # bu hafta degismez
    assert c["hafta"]["hafta"] == gel.isoformat() and c["hafta"]["gunler"][0]["plan"] == [{"ders_id": s.mat, "dk": 90}]
    assert s.ana.hedef == 1                                           # PC ana sayfa tazelendi


def test_gelecek_hafta_sadece_istisna_yazar(ortam):
    s = ortam
    _temel(s)
    gel = PZT + timedelta(weeks=1)
    durum, c = _haftali(s, [[0, s.kim, 45]], "sadece", gel)
    assert durum == 200 and c["tamam"]
    assert _plan(s, gel) == {s.kim: 45} and _plan(s, gel + timedelta(days=1)) == {}
    assert _plan(s, gel + timedelta(weeks=1)) == {s.mat: 60, s.fiz: 30}   # sonraki hafta sablondan


def test_bu_hafta_sadece_gecmis_gunlere_dokunmaz(ortam):
    s = ortam
    _temel(s)
    c = _hafta(s)
    h = [[g, cid, dk + 15] for g, cid, dk in _hucreler(c)]           # her hucre artar (gecmis gunler dahil gonderildi)
    durum, r = _haftali(s, h, "sadece")
    assert durum == 200 and r["tamam"], r
    assert _plan(s, PZT) == {s.mat: 60, s.fiz: 30}                     # Pazartesi gecmiste: degismez
    assert _plan(s, CRS) == {s.mat: 75, s.fiz: 45}
    assert _plan(s, PZT + timedelta(weeks=1)) == {s.mat: 60, s.fiz: 30}


def test_bu_hafta_sadece_bugunu_dusurmek_onay_ister(ortam):
    s = ortam
    _temel(s)
    h = [[g, s.mat, 60] for g in range(7)]                             # Fizik kalkiyor -> bugun duser
    durum, r = _haftali(s, h, "sadece")
    assert durum == 200 and not r["tamam"] and r["onay_gerekli"] and r["kod"] == "onay" and r["mesaj"] == pu.M_DUSURME
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}                     # hicbir sey yazilmadi
    durum, r = _haftali(s, h, "sadece", onay=False)
    assert not r["tamam"] and r["onay_gerekli"]
    durum, r = _haftali(s, h, "sadece", onay=True)
    assert r["tamam"] and _plan(s, CRS) == {s.mat: 60}


def test_bu_hafta_itibaren_bugunu_dusururse_bugun_sabitlenir(ortam):
    s = ortam
    _temel(s)
    h = [[g, s.mat, 30] for g in range(7)]
    durum, r = _haftali(s, h, "itibaren")
    assert durum == 200 and r["tamam"] and r["mesaj"] == pu.M_SABITLENDI
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}                     # bugun eski planla sabit
    assert _plan(s, CRS + timedelta(days=1)) == {s.mat: 30}
    assert _plan(s, PZT + timedelta(weeks=2)) == {s.mat: 30}


def test_bu_hafta_itibaren_artirma_sabitlemez(ortam):
    s = ortam
    _temel(s)
    h = _hucreler(_hafta(s)) + [[g, s.kim, 20] for g in range(7)]
    durum, r = _haftali(s, h, "itibaren")
    assert r["tamam"] and r["mesaj"] == pu.M_KAYDEDILDI
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30, s.kim: 20}


def test_gecmis_hafta_duzenlenemez(ortam):
    s = ortam
    _temel(s)
    once = PZT - timedelta(weeks=1)
    durum, r = _haftali(s, [[0, s.mat, 10]], "sadece", once, imza="0" * 16)
    assert durum == 200 and not r["tamam"] and r["kod"] == "gecmis" and r["mesaj"] == pu.M_GECMIS_HAFTA
    assert _plan(s, once) == {s.mat: 60, s.fiz: 30}


def test_cok_ileri_hafta_duzenlenemez(ortam):
    s = ortam
    uzak = PZT + timedelta(weeks=pu.ILERI_EN_COK_HAFTA + 1)
    durum, r = _haftali(s, [[0, s.mat, 10]], "itibaren", uzak, imza="0" * 16)
    assert durum == 200 and r["kod"] == "uzak"


def test_gunluk_24_saat_siniri(ortam):
    s = ortam
    _temel(s)
    h = [[3, s.mat, 1000], [3, s.fiz, 500]]
    durum, r = _haftali(s, h, "sadece")
    assert durum == 200 and not r["tamam"] and r["kod"] == "plan" and "24 saati" in r["mesaj"]
    assert _plan(s, CRS + timedelta(days=1)) == {s.mat: 60, s.fiz: 30}


def test_bayat_imza_reddedilir(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})  # PC'de arada degisti
    durum, r = _haftali(s, [[4, s.mat, 10]], "sadece", imza=eski)
    assert durum == 200 and not r["tamam"] and r["kod"] == "degisti" and r["mesaj"] == pu.M_DEGISTI
    assert r["hafta"]["imza"] != eski                                    # guncel hafta geri doner
    assert _plan(s, CRS + timedelta(days=2)) == {s.mat: 60, s.fiz: 30}


# ---------------------------------------------------------------- bugun
def _bugun(s, plan, tarih=CRS, onay=None, imza=None):
    g = {"islem": "bugun", "tarih": tarih.isoformat(), "plan": plan, "imza": imza or _hafta(s)["imza"]}
    if onay is not None:
        g["onay"] = onay
    return _post(s, g)


def test_bugunu_artirmak_onaysiz(ortam):
    s = ortam
    _temel(s)
    durum, r = _bugun(s, [[s.mat, 60], [s.fiz, 30], [s.kim, 25]])
    assert durum == 200 and r["tamam"]
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30, s.kim: 25}
    assert _plan(s, CRS + timedelta(days=1)) == {s.mat: 60, s.fiz: 30}   # yalniz bugun


def test_bugunu_dusurmek_onay_ister(ortam):
    s = ortam
    _temel(s)
    durum, r = _bugun(s, [[s.mat, 60], [s.fiz, 0]])
    assert not r["tamam"] and r["onay_gerekli"] and r["kod"] == "onay"
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}
    durum, r = _bugun(s, [[s.mat, 60], [s.fiz, 0]], onay=True)
    assert r["tamam"] and _plan(s, CRS) == {s.mat: 60}


def test_baska_gun_tek_basina_duzenlenemez(ortam):
    s = ortam
    _temel(s)
    for t in (CRS + timedelta(days=1), CRS - timedelta(days=1)):
        durum, r = _bugun(s, [[s.mat, 120]], tarih=t, onay=True)
        assert durum == 200 and not r["tamam"] and r["kod"] == "gun"
        assert _plan(s, t) == {s.mat: 60, s.fiz: 30}


def test_bugun_24_saati_asamaz(ortam):
    s = ortam
    _temel(s)
    durum, r = _bugun(s, [[s.mat, 1000], [s.fiz, 441]])
    assert not r["tamam"] and r["kod"] == "plan"


# ---------------------------------------------------------------- iptal
def _iptal(s, sebep="Hastalık", tarih=CRS, onay=True):
    g = {"islem": "iptal", "tarih": tarih.isoformat(), "sebep": sebep, "imza": _hafta(s)["imza"]}
    if onay is not None:
        g["onay"] = onay
    return _post(s, g)


def test_iptal_onay_ister_sonra_kaydeder_ve_geri_alinmaz(ortam):
    s = ortam
    _temel(s)
    durum, r = _iptal(s, onay=None)
    assert not r["tamam"] and r["onay_gerekli"] and "geri alınamaz" in r["mesaj"] and "Hastalık" in r["mesaj"]
    assert not s.prg.iptal_mi(CRS)
    durum, r = _iptal(s)
    assert r["tamam"] and r["mesaj"] == pu.M_IPTAL_EDILDI
    assert s.prg.iptal_kaydi(CRS)["sebep"] == "Hastalık"
    assert r["hafta"]["gunler"][2]["iptal"]
    durum, r = _iptal(s, sebep="Sınav")
    assert not r["tamam"] and r["kod"] == "iptal_yok"
    assert s.prg.iptal_kaydi(CRS)["sebep"] == "Hastalık"               # ilk kayit korunur


def test_iptal_yalniz_bugun_ve_plan_varsa(ortam):
    s = ortam
    durum, r = _iptal(s)
    assert not r["tamam"] and r["kod"] == "iptal_yok"                  # plan yok
    _temel(s)
    durum, r = _iptal(s, tarih=CRS + timedelta(days=1))
    assert not r["tamam"] and r["kod"] == "gun"
    assert not s.prg.iptal_mi(CRS + timedelta(days=1))


def test_iptal_gecersiz_sebep_400(ortam):
    s = ortam
    _temel(s)
    durum, r = _iptal(s, sebep="Canım istemedi")
    assert durum == 400 and r["hata"] == "gecersiz_govde" and r["mesaj"]
    assert not s.prg.iptal_mi(CRS)


# ---------------------------------------------------------------- izin
def test_izinsiz_yazilmaz(izinsiz):
    s = izinsiz
    _temel(s)
    durum, r = _bugun(s, [[s.mat, 120]])
    assert durum == 200 and not r["tamam"] and r["kod"] == "izin_yok" and "Eklentiler" in r["mesaj"]
    assert r["hafta"]["duzenleme_izni"] is False
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}
    durum, r = _iptal(s)
    assert r["kod"] == "izin_yok" and not s.prg.iptal_mi(CRS)
    with pytest.raises(PermissionError):
        s.api.program_duzenle({"islem": "iptal"})


def test_izin_eklenti_bilgisinde_istege_bagli():
    kaynak = (KOK / "eklentiler" / "telefon_esitleme" / "__init__.py").read_text(encoding="utf-8")
    import ast
    agac = ast.parse(kaynak)
    veri = next(ast.literal_eval(n.value) for n in agac.body if isinstance(n, ast.Assign)
                and any(getattr(h, "id", "") == "EKLENTI" for h in n.targets))
    assert veri["istege_bagli_izinler"] == ["program_yazma"]
    assert "program_yazma" not in veri["izinler"]                      # zorunlu degil: eslesme bozulmaz
    assert len(ey.IZIN_ACIKLAMALARI["program_yazma"]) < 80


# ---------------------------------------------------------------- bicim (hep 400, asla 500, hicbir sey yazilmaz)
def _gecerli(s):
    return {"islem": "hafta", "hafta": "2026-12-14", "kapsam": "sadece", "hedefler": [[0, s.mat, 30]],
            "imza": _hafta(s, "2026-12-14")["imza"]}


@pytest.mark.parametrize("bozuk", [
    lambda s, g: [],                                                   # nesne degil
    lambda s, g: "metin",
    lambda s, g: {**g, "islem": "sil"},
    lambda s, g: {**g, "fazla": 1},                                    # bilinmeyen anahtar
    lambda s, g: {k: v for k, v in g.items() if k != "kapsam"},       # eksik anahtar
    lambda s, g: {**g, "hafta": "2026-12-15"},                         # Pazartesi degil
    lambda s, g: {**g, "hafta": "14.12.2026"},
    lambda s, g: {**g, "hafta": 20261214},
    lambda s, g: {**g, "kapsam": "hep"},
    lambda s, g: {**g, "hedefler": {"0": 30}},
    lambda s, g: {**g, "hedefler": [[0, s.mat]]},
    lambda s, g: {**g, "hedefler": [[7, s.mat, 30]]},                  # gun araligi
    lambda s, g: {**g, "hedefler": [[-1, s.mat, 30]]},
    lambda s, g: {**g, "hedefler": [[0, s.mat, 1441]]},                # dakika araligi
    lambda s, g: {**g, "hedefler": [[0, s.mat, -5]]},
    lambda s, g: {**g, "hedefler": [[0, s.mat, 30.5]]},
    lambda s, g: {**g, "hedefler": [[0, s.mat, True]]},                # bool tam sayi sayilmaz
    lambda s, g: {**g, "hedefler": [[0, True, 30]]},
    lambda s, g: {**g, "hedefler": [[0, "1", 30]]},
    lambda s, g: {**g, "hedefler": [[0, 999, 30]]},                    # bilinmeyen ders
    lambda s, g: {**g, "hedefler": [[0, s.mat, 30], [0, s.mat, 40]]},  # tekrar
    lambda s, g: {**g, "hedefler": [[0, s.mat, 1]] * (pu.EN_FAZLA_KALEM + 1)},
    lambda s, g: {**g, "imza": "xyz"},
    lambda s, g: {**g, "imza": None},
    lambda s, g: {**g, "onay": "evet"},
    lambda s, g: {"islem": "bugun", "tarih": "2026-12-09", "plan": [[s.mat, 30, 1]], "imza": g["imza"]},
    lambda s, g: {"islem": "bugun", "tarih": "2026-12-09", "plan": [[s.mat, 30], [s.mat, 10]], "imza": g["imza"]},
    lambda s, g: {"islem": "bugun", "tarih": "2026-12-09", "plan": None, "imza": g["imza"]},
    lambda s, g: {"islem": "iptal", "tarih": "2026-12-09", "sebep": 3, "imza": g["imza"]},
    lambda s, g: {"islem": "iptal", "tarih": "dun", "sebep": "Sınav", "imza": g["imza"]},
])
def test_bicim_hatalari_400(ortam, bozuk):
    s = ortam
    _temel(s)
    durum, r = _post(s, bozuk(s, _gecerli(s)))
    assert durum == 400 and r["hata"] == "gecersiz_govde" and isinstance(r.get("mesaj"), str), r
    assert _plan(s, PZT + timedelta(weeks=1)) == {s.mat: 60, s.fiz: 30}
    assert not s.prg.iptal_mi(CRS) and _plan(s, CRS) == {s.mat: 60, s.fiz: 30}


def test_arsivlenmis_ders_reddedilir(ortam):
    s = ortam
    _temel(s)
    g = _gecerli(s)
    s.courses.archive(s.kim)
    durum, r = _post(s, {**g, "hedefler": [[0, s.kim, 30]], "imza": _hafta(s, "2026-12-14")["imza"]})
    assert durum == 400 and "ders" in r["mesaj"]


@pytest.mark.parametrize("ham", [b"", b"{", b"\xff\xfe", b"[" * 5000 + b"]" * 5000, b"null", b"1"])
def test_bozuk_json_400(ortam, ham):
    durum, r = _post(ortam, ham, ham=True)
    assert durum == 400 and r["hata"] == "gecersiz_govde"


def test_hata_mesajlari_turkce_ve_kisa():
    for m in (pu.M_GECMIS_HAFTA, pu.M_DUSURME, pu.M_SABITLENDI, pu.M_DEGISTI, pu.M_IZIN_YOK, pu.M_IPTAL_YOK):
        assert m and len(m) < 200


# ---------------------------------------------------------------- cevrimdisi telefon degisikligi (en yeni kazanir)
import time as _time  # noqa: E402


def test_cevrimdisi_telefon_daha_yeniyse_bayat_imzayla_uygulanir(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})       # PC'de degisti (simdi)
    hedefler = [[g_, s.mat, 90 if g_ == 4 else 60] for g_ in range(7)] + [[g_, s.fiz, 30] for g_ in range(7) if g_ != 4]
    g = {"islem": "hafta", "hafta": PZT.isoformat(), "kapsam": "sadece", "hedefler": hedefler,
         "imza": eski, "zaman": int(_time.time()) + 5}                          # telefon daha sonra degistirdi
    durum, r = _post(s, g)
    assert durum == 200 and r["tamam"], r
    assert _plan(s, CRS + timedelta(days=2)) == {s.mat: 90}


def test_cevrimdisi_bayat_gorunumdeki_dusurme_onayi_sayilmaz(ortam):
    """Tarama (2026-12-16): telefonda verilen dusurme onayi telefonun gordugu plan icindi. Arada PC'de hafta
    degistiyse (imza tutmuyor) PC'nin guncel planina gore yeniden sorulur; imza tutuyorsa onay gecerli."""
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})       # PC'de degisti
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 10]], "imza": eski,
         "zaman": int(_time.time()) + 5, "onay": True}
    durum, r = _post(s, g)
    assert not r["tamam"] and r["kod"] == "onay" and r["onay_gerekli"]
    assert _plan(s, CRS) == {s.mat: 60, s.fiz: 30}
    durum, r = _post(s, {**g, "imza": _hafta(s)["imza"]})                   # guncel gorunumle onay gecerli
    assert r["tamam"] and _plan(s, CRS) == {s.mat: 10}


def test_cevrimdisi_pc_daha_yeniyse_pc_kazanir(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})
    g = {"islem": "hafta", "hafta": PZT.isoformat(), "kapsam": "sadece", "hedefler": [[4, s.mat, 90]],
         "imza": eski, "zaman": int(_time.time()) - 3600}                      # telefon bir saat once degistirmisti
    durum, r = _post(s, g)
    assert durum == 200 and not r["tamam"] and r["kod"] == "pc_yeni" and r["mesaj"] == pu.M_PC_YENI
    assert _plan(s, CRS + timedelta(days=1)) == {s.kim: 10}
    assert r["hafta"]["imza"] != eski


def test_cevrimdisi_ileri_saat_pc_simdisine_cekilir(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    # PC'nin kaydi "gelecekte" (PC saati sonradan geri alinmis gibi): telefonun ileri zamani bunu gecemez.
    s.db_.conn.execute("UPDATE program_sablon SET olusturma_zamani = ?",
                       ((datetime.now() + timedelta(days=2)).isoformat(timespec="seconds"),))
    s.db_.conn.commit()
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 90], [s.fiz, 30]], "imza": eski,
         "zaman": int(_time.time()) + 10 * 86400}
    durum, r = _post(s, g)
    assert not r["tamam"] and r["kod"] == "pc_yeni"


def test_cevrimdisi_kurallar_gevsemez(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})
    z = int(_time.time()) + 5
    # bugunu dusurmek yine onay ister
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 10]], "imza": eski, "zaman": z}
    durum, r = _post(s, g)
    assert not r["tamam"] and r["kod"] == "onay"
    # dunku "yalniz bugun" degisikligi bugun uygulanmaz
    g = {"islem": "bugun", "tarih": (CRS - timedelta(days=1)).isoformat(), "plan": [[s.mat, 90]], "imza": eski, "zaman": z}
    durum, r = _post(s, g)
    assert not r["tamam"] and r["kod"] == "gun"
    # gecmis hafta
    g = {"islem": "hafta", "hafta": (PZT - timedelta(weeks=1)).isoformat(), "kapsam": "sadece",
         "hedefler": [[0, s.mat, 5]], "imza": eski, "zaman": z}
    durum, r = _post(s, g)
    assert not r["tamam"] and r["kod"] == "gecmis"


def test_cevrimdisi_tekrar_gelen_istek_ikinci_kez_islenmez(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 60], [s.fiz, 30], [s.kim, 20]], "imza": eski,
         "zaman": int(_time.time())}
    durum, r = _post(s, g)
    assert r["tamam"]
    durum, r = _post(s, {**g, "zaman": int(_time.time()) - 7200})          # cevap kaybolmus, yeniden geldi
    assert r["tamam"] and r["mesaj"] == pu.M_ZATEN
    i = _iptal(s)
    assert i[1]["tamam"]
    g = {"islem": "iptal", "tarih": CRS.isoformat(), "sebep": "Hastalık", "imza": eski, "onay": True,
         "zaman": int(_time.time()) - 7200}
    durum, r = _post(s, g)
    assert r["tamam"] and r["mesaj"] == pu.M_ZATEN


def test_cevrimdisi_zamansiz_bayat_imza_eskisi_gibi_reddedilir(ortam):
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})
    durum, r = _haftali(s, [[4, s.mat, 10]], "sadece", imza=eski)
    assert r["kod"] == "degisti"


@pytest.mark.parametrize("zaman", [0, -5, "1", True, 2 ** 41, 1.5])
def test_cevrimdisi_zaman_bicimi(ortam, zaman):
    s = ortam
    _temel(s)
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 60]], "imza": _hafta(s)["imza"], "zaman": zaman}
    durum, r = _post(s, g)
    assert durum == 400


def test_son_degisiklik_bozuk_zamanda_pc_kazanir(ortam):
    s = ortam
    _temel(s)
    s.db_.conn.execute("UPDATE program_sablon SET olusturma_zamani = 'bozuk'")
    s.db_.conn.commit()
    assert pu.son_degisiklik(s.prg, PZT) == float("inf")
    assert pu.son_degisiklik(s.prg, PZT - timedelta(weeks=10)) == 0.0     # o hafta etkileyen kayit yok


def test_kabul_cevabi_nasil_gectigini_soyler(ortam):
    """Tarama (2026-12-17): telefon PC'nin yeni imzasini siradaki ogelere yalniz "imza"da onayla tasir; "zaten" ve
    "zaman"da onay dusurulur (arada PC'de olan degisiklik telefonda gorulmedi)."""
    s = ortam
    _temel(s)
    eski = _hafta(s)["imza"]
    s.prg.gun_istisnasi_kaydet(CRS + timedelta(days=1), {s.kim: 10})       # PC'de degisti
    hedefler = [[g_, s.mat, 90 if g_ == 4 else 60] for g_ in range(7)] + [[g_, s.fiz, 30] for g_ in range(7) if g_ != 4]
    durum, r = _post(s, {"islem": "hafta", "hafta": PZT.isoformat(), "kapsam": "sadece", "hedefler": hedefler,
                         "imza": eski, "zaman": int(_time.time()) + 5})
    assert r["tamam"] and r["sira"] == "zaman", r
    g = {"islem": "bugun", "tarih": CRS.isoformat(), "plan": [[s.mat, 60], [s.fiz, 30], [s.kim, 20]],
         "imza": _hafta(s)["imza"], "zaman": int(_time.time())}
    durum, r = _post(s, g)
    assert r["tamam"] and r["sira"] == "imza", r
    durum, r = _post(s, {**g, "zaman": int(_time.time()) - 7200})
    assert r["tamam"] and r["sira"] == "zaten", r
    durum, r = _post(s, {**g, "plan": [[s.mat, 1]], "imza": _hafta(s)["imza"]})
    assert not r["tamam"] and "sira" not in r


def test_derssiz_calisma_olan_gunde_program_yine_gelir(ortam):
    """Gercek kullanimda gorulen hata (2026-12-17): ayni gunde derssiz (course_id NULL) ve dersli calisma varsa
    yapilan ozeti None ile int'i siralamaya calisip 500 veriyordu; telefonda program hic gelmiyordu."""
    s = ortam
    c = s.db_.conn
    for cid in (None, s.mat):
        c.execute("INSERT INTO work_sessions (course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                  (cid, "2026-12-08T10:00:00+03:00", "2026-12-08T11:00:00+03:00", 3600))
    c.commit()
    durum, cevap = s.servis.isle("GET", "/v2/program", b"")
    assert durum == 200
    sali = cevap["gunler"][1]
    assert sali["yapilan"] == [{"ders_id": s.mat, "dk": 60}]


def test_planli_saatler_okunamazsa_program_yine_gelir(ortam, monkeypatch):
    """Tek bozuk ek parca (planli saatler) butun haftayi 500 yapmasin: hafta gelir, yalniz saatler eksik kalir."""
    from services.planli_saat_servisi import PlanliSaatServisi

    def bozuk(self, *a, **k):
        raise RuntimeError("tablo okunamadi")
    monkeypatch.setattr(PlanliSaatServisi, "hafta_bloklari", bozuk)
    durum, cevap = ortam.servis.isle("GET", "/v2/program", b"")
    assert durum == 200
    assert len(cevap["gunler"]) == 7
    assert all("saatler" not in g for g in cevap["gunler"])
    assert "saat_kurallari" not in cevap
    assert cevap["saatler_okunamadi"] is True                 # telefon eldeki saatleri silmesin
