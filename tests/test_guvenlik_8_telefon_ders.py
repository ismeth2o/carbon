"""Telefonda eklenen ders bilgisayarda da olusur (POST /v2/dersler, durum_api.dis_ders_ekle; 2026-12-16).

Gecici veritabani (tests/test_telefon_esitleme_servis.py'deki `ortam`); gercek derslik.db'ye dokunulmaz.
Kurallar: ad temizlenir (denetim / yon karakterleri ve < > atilir, bosluk teke iner, en cok 40), ayni adli etkin
ders varsa o kullanilir (rengi degismez), arsivdeki ayni adli ders yeniden etkinlesir, renk "#RRGGBB" ise o, degilse
yedek paletten; izin (`oturum_yazma`) yoksa olusturulmaz; govde bicimi siki. Olusan ders kimligiyle oturum yazilir.
"""
import json
import os

import pytest

from core.durum_api import DIS_DERS_AD_EN_UZUN, DIS_DERS_EN_FAZLA, DurumAPI, dis_ders_adi_temizle
from tests.test_telefon_esitleme_servis import _gonder, _iso, _oturum, _t, _u, ortam  # noqa: F401  (fixture)


def _post(s, nesne=None, ham=None):
    govde = ham if ham is not None else json.dumps(nesne).encode()
    return s.servis.isle("POST", "/v2/dersler", govde)


def _ders_sayisi(s):
    return s.db.conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]


# ---------------------------------------------------------------- ad temizligi (saf)
def test_ad_temizligi():
    assert dis_ders_adi_temizle("  Tarih   Bölüm\t2 ") == "Tarih Bölüm 2"
    assert dis_ders_adi_temizle("<b>Fizik</b>") == "bFizik/b"
    assert dis_ders_adi_temizle("Ki‮mya​\x00") == "Kimya"          # yon / gorunmez / denetim atilir
    assert dis_ders_adi_temizle("Mat\nGeo") == "Mat Geo"
    for kotu in ("", "   ", "<>", "‮", None, 5, ["Kimya"], "x" * (DIS_DERS_AD_EN_UZUN + 1)):
        assert dis_ders_adi_temizle(kotu) is None
    assert dis_ders_adi_temizle("ğ" * DIS_DERS_AD_EN_UZUN) == "ğ" * DIS_DERS_AD_EN_UZUN


# ---------------------------------------------------------------- uc nokta
def test_yeni_ders_olusur_telefon_rengiyle_ve_oturum_yazilir(ortam):
    once = _ders_sayisi(ortam)
    durum, c = _post(ortam, {"ad": "  Biyoloji ", "renk": "#35C987"})
    assert durum == 200 and c["tamam"] is True and c["yeni"] is True
    d = c["ders"]
    assert d["ad"] == "Biyoloji" and d["renk"] == "#35C987" and isinstance(d["id"], int) and d["id"] > 0
    assert _ders_sayisi(ortam) == once + 1
    row = ortam.db.conn.execute("SELECT name, color, is_archived FROM courses WHERE id = ?", (d["id"],)).fetchone()
    assert tuple(row) == ("Biyoloji", "#35C987", 0)
    assert any(x["id"] == d["id"] for x in ortam.api.dersler())          # /v2/durum ders listesinde
    # ayni istek ikinci kez (telefon cevabi alamadiysa): ayni ders doner, yenisi acilmaz
    durum, c2 = _post(ortam, {"ad": "biyoloji", "renk": "#000000"})
    assert durum == 200 and c2["ders"]["id"] == d["id"] and c2["yeni"] is False and c2["ders"]["renk"] == "#35C987"
    assert _ders_sayisi(ortam) == once + 1
    # bu dersle telefon oturumu yazilir
    ortam.clock.set_fake(_t(12))
    cevap = _gonder(ortam, [_oturum(_u(1), d["id"], _t(10), _t(10, 30), 1800)])
    assert cevap["alinan"] == [_u(1)] and cevap["reddedilen"] == []


def test_ayni_adli_etkin_ders_kullanilir_rengi_degismez(ortam):
    once = _ders_sayisi(ortam)
    durum, c = _post(ortam, {"ad": " KIMYA  ", "renk": "#123456"})
    assert durum == 200 and c["yeni"] is False and c["ders"]["id"] == ortam.kimya
    assert ortam.db.conn.execute("SELECT color FROM courses WHERE id = ?", (ortam.kimya,)).fetchone()[0] == "#38bdf8"
    assert _ders_sayisi(ortam) == once


def test_arsivdeki_ayni_adli_ders_yeniden_etkinlesir(ortam):
    ortam.courses.archive(ortam.fizik)
    once = _ders_sayisi(ortam)
    durum, c = _post(ortam, {"ad": "Fizik", "renk": "#123456"})
    assert durum == 200 and c["ders"]["id"] == ortam.fizik and c["yeni"] is False
    row = ortam.db.conn.execute("SELECT color, is_archived FROM courses WHERE id = ?", (ortam.fizik,)).fetchone()
    assert tuple(row) == ("#f97316", 0) and _ders_sayisi(ortam) == once


def test_renk_yoksa_ya_da_gecersizse_yedek_palet(ortam):
    from ui.pages.stats_tokenlar import YEDEK_DERS_RENKLERI
    for i, renk in enumerate((None, "kirmizi", "#12345", "#GGGGGG", "javascript:1")):
        nesne = {"ad": f"Ders {i}"} if renk is None else {"ad": f"Ders {i}", "renk": renk}
        durum, c = _post(ortam, nesne)
        assert durum == 200 and c["yeni"] is True
        assert c["ders"]["renk"] in YEDEK_DERS_RENKLERI


def test_gecersiz_ad_ve_govde_reddedilir_ders_acilmaz(ortam):
    once = _ders_sayisi(ortam)
    for nesne in ({"ad": ""}, {"ad": "   "}, {"ad": "<>"}, {"ad": "x" * 41}, {"ad": "‮​"}):
        assert _post(ortam, nesne) == (400, {"hata": "gecersiz_ad"})
    for nesne in ({}, {"ad": 5}, {"ad": None}, {"ad": "Kimya", "renk": 5}, {"ad": "Kimya", "fazla": 1},
                  {"ad": ["Kimya"]}, {"renk": "#123456"}):
        assert _post(ortam, nesne) == (400, {"hata": "gecersiz_govde"})
    for ham in (b"", b"[]", b"{bozuk", b'"Kimya"', "\ud800".encode("utf-8", "surrogatepass")):
        assert _post(ortam, ham=ham)[0] == 400
    assert ortam.servis.isle("GET", "/v2/dersler", b"")[0] == 405
    assert _ders_sayisi(ortam) == once


def test_html_adi_temizlenerek_olusur(ortam):
    durum, c = _post(ortam, {"ad": "<img src=x onerror=1>Tarih", "renk": "#35C987"})
    assert durum == 200
    ad = c["ders"]["ad"]
    assert "<" not in ad and ">" not in ad and ad == "img src=x onerror=1Tarih"


def test_turkce_buyuk_kucuk_harf_farki_ayni_dersi_ikinci_kez_olusturmaz(ortam):
    ilk = [_post(ortam, {"ad": ad, "renk": "#35C987"})[1]["ders"]["id"] for ad in ("İngilizce", "FİZİK")]
    once = _ders_sayisi(ortam)
    ayni = [_post(ortam, {"ad": ad, "renk": "#35C987"})[1]["ders"]["id"]
            for ad in ("ingilizce", "Fizik", "İNGİLİZCE", "fizik")]
    assert ayni == [ilk[0], ilk[1], ilk[0], ilk[1]] and _ders_sayisi(ortam) == once


def test_eskiden_kalma_ikiz_derslerde_birebir_ad_secilir(ortam):
    a, b = (dict(ortam.courses.create(ad, "#35C987"))["id"] for ad in ("Almanca İleri", "almanca ileri"))
    bul = {ad: _post(ortam, {"ad": ad, "renk": "#35C987"})[1]["ders"]["id"]
           for ad in ("almanca ileri", "Almanca İleri", "ALMANCA İLERİ")}
    assert bul == {"almanca ileri": b, "Almanca İleri": a, "ALMANCA İLERİ": a}


def test_izin_yoksa_ders_olusturulamaz(ortam):
    once = _ders_sayisi(ortam)
    for api in (DurumAPI(ortam), DurumAPI(ortam).izinli({"yerel_ag_sunucusu"})):
        with pytest.raises(PermissionError):
            api.dis_ders_ekle("Yeni", "#35C987")
    eski = ortam.servis.api
    ortam.servis.api = DurumAPI(ortam).izinli({"yerel_ag_sunucusu"})
    try:
        assert _post(ortam, {"ad": "Yeni", "renk": "#35C987"}) == (403, {"hata": "izin_yok"})
    finally:
        ortam.servis.api = eski
    assert _ders_sayisi(ortam) == once


def test_ders_sayisi_siniri(ortam):
    conn = ortam.db.conn
    mevcut = len(ortam.courses.list_active())
    conn.executemany("INSERT INTO courses (name, color, is_archived) VALUES (?, '#123456', 0)",
                     [(f"Dolgu {i}",) for i in range(DIS_DERS_EN_FAZLA - mevcut)])
    conn.commit()
    once = _ders_sayisi(ortam)
    assert _post(ortam, {"ad": "Bir tane daha"}) == (409, {"hata": "cok_ders"})
    assert _ders_sayisi(ortam) == once
    durum, c = _post(ortam, {"ad": "dolgu 3"})                          # var olan yine kullanilabilir
    assert durum == 200 and c["yeni"] is False


def test_eslesmemis_telefon_ders_olusturamaz():
    """Denetleyici yalniz ESLI anahtarla servise iletir: bekleyen (kod) ve onay bekleyen aday ders olusturamaz."""
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from eklentiler.telefon_esitleme import kimlik as km
    from tests.test_telefon_esitleme import Ayar, _den, app as _app_fn  # noqa: F401

    class Sayan:
        def __init__(self):
            self.cagri = []

        def isle(self, metot, yol, govde, saat_farki=0):
            self.cagri.append((metot, yol))
            return 200, {"tamam": True}

    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    d = _den(None, Ayar({"acik": True}))
    d.servis = Sayan()
    govde = json.dumps({"ad": "Yeni"}).encode()
    try:
        d.dogrulayici.guncel_tur = lambda _a: km.BEKLEYEN
        assert d._ana_isle("POST", "/v2/dersler", govde, km.BEKLEYEN, b"k" * 48) == (401, None)
        d.dogrulayici.guncel_tur = lambda _a: km.ADAY
        assert d._ana_isle("POST", "/v2/dersler", govde, km.ADAY, b"k" * 48) == (403, {"hata": "onay_bekliyor"})
        d.dogrulayici.guncel_tur = lambda _a: None
        assert d._ana_isle("POST", "/v2/dersler", govde, km.ESLI, b"k" * 48) == (401, None)
        assert d.servis.cagri == []
        d.dogrulayici.guncel_tur = lambda _a: km.ESLI
        assert d._ana_isle("POST", "/v2/dersler", govde, km.ESLI, b"k" * 48)[0] == 200
        assert d.servis.cagri == [("POST", "/v2/dersler")]
    finally:
        d.durdur()


# ---------------------------------------------------------------- telefondaki "Hedef (dk)" (2026-12-16)
def _bugun(s):
    return s.api._prg().bugun()


def test_hedef_bugun_icin_yazilir_yalniz_artirir(ortam):
    prg = ortam.api._prg()
    bugun = _bugun(ortam)
    durum, c = _post(ortam, {"ad": "Biyoloji", "renk": "#35C987", "hedef_dk": 45, "tarih": bugun.isoformat()})
    assert durum == 200
    d = c["ders"]["id"]
    assert prg.etkin_plan(bugun).get(d) == 45
    # ayni istek tekrar (daha dusuk hedef): hedef dusmez
    durum, _ = _post(ortam, {"ad": "Biyoloji", "renk": "#35C987", "hedef_dk": 20, "tarih": bugun.isoformat()})
    assert durum == 200 and prg.etkin_plan(bugun).get(d) == 45
    # daha yuksek hedef: artar; diger derslerin hedefi degismez
    once = {k: v for k, v in prg.etkin_plan(bugun).items() if k != d}
    durum, _ = _post(ortam, {"ad": "biyoloji", "hedef_dk": 60, "tarih": bugun.isoformat()})
    assert durum == 200 and prg.etkin_plan(bugun).get(d) == 60
    assert {k: v for k, v in prg.etkin_plan(bugun).items() if k != d} == once


def test_hedef_baska_gun_icin_yazilmaz(ortam):
    import datetime as _dt
    prg = ortam.api._prg()
    bugun = _bugun(ortam)
    dun = (bugun - _dt.timedelta(days=1)).isoformat()
    durum, c = _post(ortam, {"ad": "Tarih", "hedef_dk": 30, "tarih": dun})
    assert durum == 200                                            # ders yine olusur
    assert prg.etkin_plan(bugun).get(c["ders"]["id"]) is None      # hedef yazilmaz


def test_hedef_iptal_gununde_yazilmaz(ortam):
    prg = ortam.api._prg()
    bugun = _bugun(ortam)
    prg.gunu_iptal_et(bugun, "Diğer")
    durum, c = _post(ortam, {"ad": "Tarih", "hedef_dk": 30, "tarih": bugun.isoformat()})
    assert durum == 200 and prg.iptal_mi(bugun)
    assert prg.etkin_plan(bugun).get(c["ders"]["id"]) is None


@pytest.mark.parametrize("ek", [
    {"hedef_dk": 30},                                  # tarih yok
    {"tarih": "2026-12-16"},                           # hedef yok
    {"hedef_dk": 0, "tarih": "2026-12-16"},
    {"hedef_dk": 601, "tarih": "2026-12-16"},
    {"hedef_dk": True, "tarih": "2026-12-16"},
    {"hedef_dk": "30", "tarih": "2026-12-16"},
    {"hedef_dk": 30.5, "tarih": "2026-12-16"},
    {"hedef_dk": 30, "tarih": "16.12.2026"},
    {"hedef_dk": 30, "tarih": 20261216},
])
def test_hedef_govdesi_siki(ortam, ek):
    once = _ders_sayisi(ortam)
    assert _post(ortam, {"ad": "Yeni", **ek}) == (400, {"hata": "gecersiz_govde"})
    assert _ders_sayisi(ortam) == once


def test_hedef_izin_yoksa_yazilmaz(ortam):
    api = DurumAPI(ortam).izinli({"yerel_ag_sunucusu"})
    with pytest.raises(PermissionError):
        api.dis_ders_hedefi(ortam.kimya, 30, _bugun(ortam).isoformat())


def test_hedef_yukseltme_en_yeni_sirasini_ilerletmez(ortam):
    """Tarama (2026-12-16): hedef yukseltme birlestirmedir; telefonda sirada bekleyen (daha once yapilmis) program
    degisikligi bu yazma yuzunden "bilgisayardaki daha yeni" sayilip dusmemeli."""
    from services.program_uzak import son_degisiklik
    prg = ortam.api._prg()
    bugun = _bugun(ortam)
    once = son_degisiklik(prg, bugun)
    durum, c = _post(ortam, {"ad": "Biyoloji", "hedef_dk": 45, "tarih": bugun.isoformat()})
    assert durum == 200 and prg.etkin_plan(bugun).get(c["ders"]["id"]) == 45
    assert son_degisiklik(prg, bugun) <= max(once, 86400.0)
    # PC'de bu hafta bir degisiklik varken de: hedef yazmasi onun anini gecmez
    prg.gun_istisnasi_kaydet(bugun, dict(prg.etkin_plan(bugun)), "2026-01-05T10:00:00")
    once = son_degisiklik(prg, bugun)
    durum, _ = _post(ortam, {"ad": "Kimya3", "hedef_dk": 50, "tarih": bugun.isoformat()})
    assert durum == 200 and son_degisiklik(prg, bugun) == once


def test_hedef_gece_telefonun_takvim_gunu_bugune_yazilir(ortam, monkeypatch):
    """Gun baslangic saatinden once telefon takvim gununu (PC'nin mantiksal bugununden bir sonraki) yollar."""
    import datetime as _dt
    prg = ortam.api._prg()
    bugun = _bugun(ortam)
    yarin = bugun + _dt.timedelta(days=1)
    # gece degilken (takvim gunu de bugun) yarinin tarihi yazilmaz
    assert ortam.api._takvim_gunu() == bugun
    durum, c = _post(ortam, {"ad": "Tarih", "hedef_dk": 30, "tarih": yarin.isoformat()})
    assert durum == 200 and prg.etkin_plan(bugun).get(c["ders"]["id"]) is None

    # gece 01:30 (+03): takvim gunu yarin, mantiksal gun hala bugun (uygulama saatine gore; OS dilimi onemsiz)
    ortam.clock.set_fake(_dt.datetime(yarin.year, yarin.month, yarin.day, 1, 30,
                                      tzinfo=_dt.timezone(_dt.timedelta(hours=3))))
    assert _bugun(ortam) == bugun and ortam.api._takvim_gunu() == yarin
    durum, c = _post(ortam, {"ad": "Felsefe", "hedef_dk": 40, "tarih": yarin.isoformat()})
    assert durum == 200 and prg.etkin_plan(bugun).get(c["ders"]["id"]) == 40
    assert prg.etkin_plan(yarin).get(c["ders"]["id"]) is None
