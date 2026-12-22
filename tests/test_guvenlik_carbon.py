"""Carbon dali guvenlik turu (16-17 Aralik 2026): Koc'a giden veri, baslat menusu kisayolu, telefon dürtü aynasi.
Qt'siz; gercek derslik.db, ayarlar, registry ya da PowerShell'e dokunulmaz."""
from types import SimpleNamespace as N

from core.durum_api import KISISEL_NOTLAR, KOC_CEVABI_ETIKETI, DurumAPI


def _api(izinler, meta):
    sayfa = N(_makine=N(durum=N(aktif_oturum={"id": 7}, ders_id=None, mod="CALISMA")))
    return DurumAPI(N(oturum_meta=N(get=lambda _i: meta)), ana_sayfa=lambda: sayfa, izinler=izinler)


def test_niyet_eger_ise_serbest_metin_yalniz_izinle():
    meta = {"konu": "GIZLI-konu", "hedef_dk": 25, "eger_ise": "GIZLI-eger"}
    izinsiz = _api(set(), meta).niyet()
    assert izinsiz == {"konu": "", "hedef_dk": 25, "eger_ise": None}
    assert _api({KISISEL_NOTLAR}, meta).niyet()["eger_ise"] == "GIZLI-eger"


def test_son_kapanis_genel_notta_koc_cevabi_isaretli(monkeypatch):
    class _Db:
        conn = N(execute=lambda *a: N(fetchone=lambda: (1,)))

        def fetch_one(self, *a):
            return {"tarih": "2026-12-15", "ruh_hali": 3, "kotu_gun": 0, "yarin_hedef_dk": None}
    from database import daily_log_repo
    monkeypatch.setattr(daily_log_repo.DailyLogRepo, "_ensure_tables", lambda self: None)
    monkeypatch.setattr(daily_log_repo.DailyLogRepo, "get_notes",
                        lambda self, t: {"general_note": "benim notum\n— Koç, 21:00 —\nkoç dedi\n— Koç sonu —"})
    api = DurumAPI(N(db=_Db()), izinler={KISISEL_NOTLAR})
    genel = api.son_kapanis()["notlar"]["genel"]
    assert genel.splitlines()[0] == "benim notum"
    assert "koç dedi" in genel and KOC_CEVABI_ETIKETI in genel and "— Koç sonu —" not in genel


def test_kisayol_powershell_tam_yolla_ve_bypass_olmadan_calisir(monkeypatch):
    from core import baslat_kisayolu as bk
    cagri = {}
    monkeypatch.setattr(bk.subprocess, "run", lambda argv, **k: cagri.setdefault("argv", argv))
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    bk._ps_calistir({})
    argv = cagri["argv"]
    assert argv[0].lower().replace("/", "\\").endswith(r"system32\windowspowershell\v1.0\powershell.exe")
    assert argv[0] != "powershell.exe" and "Bypass" not in argv and "-ExecutionPolicy" not in argv

