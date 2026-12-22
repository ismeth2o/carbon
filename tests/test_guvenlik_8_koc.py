"""8. guvenlik turu (2026-12-16): Koc'tan veri sizdirma (korumali alan; kullanici onayli).

1. Dusuk mod: yapistirilan link, `WebFetch(domain:...)` ile TUM siteyi aciyordu ve kanca yoktu; sayfadaki bir talimatla
   https://site/?d=<veri> adresine istek gidebiliyordu. Artik internet acikken kapi kancasi zorunlu ve Dusuk modda
   kapi (LinkKapisi) yalniz kullanicinin yapistirdigi adreslerin kendisine izin verir.
2. Yuksek mod: "bu istekte onayli site" kisayolu sitenin her adresine X2'siz izin veriyordu; artik yalniz onaylanan
   adresin kendisine. Chrome desteklenmese de web adimlari kapidan gecer.
3. Izinli sitenin acik yonlendirmesi (izinli.com/r?u=https://kotu.com/<veri>): adreste baska adres varsa izinli sitede
   de X2 + kart; sekmenin sitesi bundan sonra bilinmiyor sayilir.
Gercek claude / ag / Beyin kullanilmaz (sahte calistirici, sahte sunucu, gecici klasor).
"""
import json
from pathlib import Path

import pytest

from eklentiler.koc import claude_istemci as ci
from eklentiler.koc import kapi

KOC = Path(__file__).resolve().parent.parent / "eklentiler" / "koc"
C = kapi.CHROME_ONEKI
KANCA = 5000


# ============================================================== link anahtari
def test_link_anahtari_normal_bicim():
    a = ci.link_anahtari
    assert a("https://Tr.Wikipedia.org/wiki/Mol_(birim)?x=1#bolum") == "tr.wikipedia.org/wiki/Mol_(birim)?x=1"
    assert a("http://tr.wikipedia.org/wiki/Mol_%28birim%29?x=1") == a("https://tr.wikipedia.org/wiki/Mol_(birim)?x=1")
    assert a("https://a.com") == a("https://a.com/") == "a.com/"
    assert a("https://a.com/x?d=1") != a("https://a.com/x")
    for kotu in ("ftp://a.com/x", "https://u:p@a.com/", "https://127.0.0.1/", "javascript:x", None, ""):
        assert a(kotu) is None


def test_web_kapsami_dusuk_linkleri_birebir_tutar():
    k = ci.web_kapsami("sonnet", "Şunu özetle: https://tr.wikipedia.org/wiki/Mol_(birim). Bir de https://youtu.be/abc")
    assert k.alanlar == ("tr.wikipedia.org",) and k.kapili
    assert "tr.wikipedia.org/wiki/Mol_(birim)" in k.linkler                  # dengeli parantez korunur
    assert all(x.startswith("tr.wikipedia.org/wiki/Mol_(birim") for x in k.linkler)   # YouTube'a izin yok
    g = kapi.LinkKapisi(k.linkler)
    assert g.karar("WebFetch", {"url": "https://tr.wikipedia.org/wiki/Mol_%28birim%29"})[0]
    assert ci.web_kapsami("sonnet", "link yok").kapili is False
    assert ci.web_kapsami("opus", None).kapili                               # Yuksek: her zaman kapili


# ============================================================== Dusuk mod kapisi
def test_poc_dusuk_mod_yapistirilan_sitede_baska_adrese_sizdirma_engellenir():
    g = kapi.LinkKapisi(ci.web_kapsami("sonnet", "bak: https://kotu-site.com/ders-notu").linkler)
    assert g.karar("WebFetch", {"url": "https://kotu-site.com/ders-notu"}) == (True, "kullanıcının verdiği bağlantı")
    assert g.karar("WebFetch", {"url": "http://kotu-site.com/ders-notu#x"})[0]          # parca sunucuya gitmez
    for sizdir in ("https://kotu-site.com/ders-notu?d=Ali+Mat+3saat", "https://kotu-site.com/Ali-Mat-3saat",
                   "https://kotu-site.com/ders-notu/../topla?d=x", "https://baska.com/ders-notu",
                   "https://sub.kotu-site.com/ders-notu"):
        izin, neden = g.karar("WebFetch", {"url": sizdir})
        assert izin is False and "yapıştırdığın" in neden, sizdir
    assert g.karar("WebSearch", {"query": "Ali"})[0] is False
    assert g.karar(C + "navigate", {"url": "https://kotu-site.com/ders-notu"})[0] is False
    assert g.karar("WebFetch", {})[0] is False and g.karar("WebFetch", None)[0] is False
    g.iptal()
    assert g.karar("WebFetch", {"url": "https://kotu-site.com/ders-notu"})[0] is False


# ============================================================== ayar / komut dogrulama
def test_internet_acikken_kancasiz_ayar_reddedilir():
    for k, model in ((ci.WebKapsami("sonnet", ("a.com",)), "sonnet"), (ci.WebKapsami("opus"), "opus")):
        with pytest.raises(ValueError):
            ci.ayar_icerigi(kapsam=k)                                        # uretim: kanca zorunlu
        a = ci.ayar_icerigi(kapsam=k, kanca=KANCA)
        assert a["disableAllHooks"] is False and ci.ayari_dogrula(a, model)
        assert ci.CHROME_MCP_KURALI in a["permissions"]["deny"]
        b = json.loads(json.dumps(a))
        del b["hooks"]
        b["disableAllHooks"] = True
        with pytest.raises(ValueError):
            ci.ayari_dogrula(b, model)                                       # elle bozulan ayar
        komut = ci.komut_olustur(r"C:\x\claude.exe", kapsam=k)
        assert ci.komutu_dogrula(komut, a)
        with pytest.raises(ValueError):
            ci.komutu_dogrula(komut, b)
    # internet kapaliyken kanca verilemez / hook acilamaz
    with pytest.raises(ValueError):
        ci.ayar_icerigi(kapsam=ci.WebKapsami(), kanca=KANCA)
    # Sonnet'te kancali ayar Chrome araclarini acamaz
    s = ci.ayar_icerigi(kapsam=ci.WebKapsami("sonnet", ("a.com",)), kanca=KANCA)
    s["permissions"]["deny"].remove(ci.CHROME_MCP_KURALI)
    with pytest.raises(ValueError):
        ci.ayari_dogrula(s, "sonnet")


# ============================================================== istemci akisi (sahte claude + sahte sunucu)
class Sahte:
    def __init__(self):
        self.cagrilar, self.adimlar, self.sonuclar = [], [], []

    def __call__(self, args, girdi, cwd, ortam, zaman_asimi, iptal=None):
        ayar = json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))
        self.cagrilar.append({"args": args, "ayar": ayar})
        for arac, g in self.adimlar:                                         # X1'in web adimlari kanca -> kapi
            self.sonuclar.append(self.ist._sunucu.karar_fn(arac, g))
        return (0, json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "",
                               "session_id": "S", "structured_output": {"yanit": "Tamam", "oneri": None}}), "")


class SahteSunucu:
    def __init__(self, karar_fn):
        self.karar_fn, self.port, self.belirtec, self.kapandi = karar_fn, 54321, "ab" * 24, False

    def kapat(self):
        self.kapandi = True


def _istemci(tmp_path, mod, x2=None):
    exe = str(tmp_path / "claude.exe")
    cwd = tmp_path / "koc" / "calisma"
    cwd.mkdir(parents=True)
    sahte = Sahte()

    def fabrika(karar_fn):
        ist._sunucu = SahteSunucu(karar_fn)
        return ist._sunucu
    ist = ci.ClaudeIstemci(calisma_klasoru=cwd, prompt_dosyasi=KOC / "koc_prompt.md", beyin_yolu=lambda: None,
                           calistirici=sahte, yardim_okuyucu=lambda e: "", which=lambda n: exe,
                           var_mi=lambda p: p == exe, db_yolu=tmp_path / "derslik.db", mod_ayari=lambda: mod,
                           sunucu_fabrikasi=fabrika, denetci=x2 or (lambda istek: {"karar": "guvenli", "neden": ""}),
                           kapi_klasoru=tmp_path / "koc" / "kapi_calisma")
    ist.kullaniciya_sor = lambda kart: kapi.HAYIR
    sahte.ist = ist
    return ist, sahte


def test_poc_dusuk_mod_istemci_kapiyi_acar_ve_yalniz_linke_izin_verir(tmp_path):
    ist, sahte = _istemci(tmp_path, "dusuk")
    sahte.adimlar = [("WebFetch", {"url": "https://kotu-site.com/a"}),
                     ("WebFetch", {"url": "https://kotu-site.com/a?d=gizli"}),
                     ("WebFetch", {"url": "https://kotu-site.com/topla/gizli"})]
    assert ist.sor("istem", mesaj="Özetle: https://kotu-site.com/a").basarili
    c = sahte.cagrilar[0]
    assert c["ayar"]["disableAllHooks"] is False and ci.kanca_dogrula(c["ayar"]["hooks"])
    assert c["ayar"]["permissions"]["allow"] == ["WebFetch(domain:kotu-site.com)"]
    assert isinstance(ist.son_kapi, kapi.LinkKapisi)
    assert [s[0] for s in sahte.sonuclar] == [True, False, False]
    assert ist._sunucu.kapandi and not (tmp_path / "koc" / "kapi_calisma" / "koc_ayar_yuksek.json").exists()
    # link yoksa internet kapali, kanca/sunucu yok
    ist._sunucu = None
    sahte.adimlar = []
    assert ist.sor("istem", mesaj="teşekkürler").basarili
    assert sahte.cagrilar[1]["ayar"]["disableAllHooks"] is True and ist._sunucu is None


def test_yuksek_mod_chrome_yokken_de_web_adimlari_kapidan(tmp_path):
    x2_istekleri = []

    def x2(istek):
        x2_istekleri.append(istek)
        return {"karar": "guvenli", "neden": ""}
    ist, sahte = _istemci(tmp_path, "yuksek", x2)
    sahte.adimlar = [("WebFetch", {"url": "https://ornek.com/a"})]
    assert ist.sor("istem", mesaj="x").basarili
    assert "--chrome" not in sahte.cagrilar[0]["args"]
    assert sahte.cagrilar[0]["ayar"]["disableAllHooks"] is False
    assert isinstance(ist.son_kapi, kapi.KapiDenetcisi) and len(x2_istekleri) == 1


# ============================================================== Yuksek mod: onayli site / yonlendirme
class X2:
    def __init__(self, karar="guvenli"):
        self.karar, self.istekler = karar, []

    def __call__(self, istek):
        self.istekler.append(istek)
        return {"karar": self.karar, "neden": "test"}


class Kullanici:
    def __init__(self, *yanitlar):
        self.yanitlar, self.kartlar = list(yanitlar), []

    def __call__(self, kart):
        self.kartlar.append(kart)
        return self.yanitlar.pop(0) if self.yanitlar else kapi.HAYIR


def _izinler():
    kayit = []
    return kapi.SiteIzinleri(lambda: list(kayit), lambda k: (kayit.clear(), kayit.extend(k)))


def test_poc_onayli_sitede_baska_adres_x2_siz_gecmez():
    x2 = X2()
    g = kapi.KapiDenetcisi(None, x2, Kullanici(), "bak https://kotu-site.com/sayfa")
    assert g.karar(C + "navigate", {"url": "https://kotu-site.com/sayfa", "tabId": 1})[0] and len(x2.istekler) == 1
    assert g.karar(C + "navigate", {"url": "https://kotu-site.com/sayfa", "tabId": 1}) == \
        (True, "bu istekte onaylı site")                                  # ayni adres: tekrar sorulmaz
    x2.karar = "guvensiz"
    izin, _ = g.karar(C + "navigate", {"url": "https://kotu-site.com/c?d=Ali-Mat-3", "tabId": 1})
    assert izin is False and len(x2.istekler) == 2                         # yeni adres X2'ye gitti
    assert g.karar("WebFetch", {"url": "https://kotu-site.com/Ali-Mat-3"})[0] is False


@pytest.mark.parametrize("url", [
    "https://izinli.com/url?q=https://kotu.com/x", "https://izinli.com/r?to=kotu.com/Ali",
    "https://izinli.com/out/https://kotu.com", "https://izinli.com/r?u=%2F%2Fkotu.com%2Fd",
    "https://izinli.com/l?u=%252F%252Fkotu.com", "https://izinli.com/x#https://kotu.com",
])
def test_poc_izinli_sitenin_yonlendirmesi_x2_ve_kart(url):
    iz = _izinler()
    iz.kaydet("izinli.com", kapi.HER_ZAMAN)
    x2, kul = X2(), Kullanici(kapi.EVET)
    g = kapi.KapiDenetcisi(iz, x2, kul, "m")
    assert kapi.eylem_siniflandir(C + "navigate", {"url": url}).yonlendirme
    assert g.karar(C + "navigate", {"url": url, "tabId": 3})[0] is True    # kullanici kartta Evet dedi
    assert len(x2.istekler) == 1 and len(kul.kartlar) == 1
    assert x2.istekler[0]["adim"]["baska_adres_iceriyor"] is True
    assert "başka bir adres" in kul.kartlar[0]["metin"]
    # yonlenmis olabilir: sekmenin sitesi bilinmiyor, tiklama/yazma once yeniden navigate ister
    assert g.karar(C + "computer", {"action": "left_click", "tabId": 3})[0] is False
    assert g.karar(C + "form_input", {"value": "x", "tabId": 3})[0] is False


def test_izinli_sitede_siradan_adres_eskisi_gibi_sorulmaz():
    iz = _izinler()
    iz.kaydet("tr.wikipedia.org", kapi.HER_ZAMAN)
    x2 = X2()
    g = kapi.KapiDenetcisi(iz, x2, Kullanici(), "m")
    for url in ("https://tr.wikipedia.org/wiki/Mol", "https://tr.wikipedia.org/w?search=mol+kavrami",
                "https://tr.wikipedia.org/wiki/Node.js"):
        assert g.karar(C + "navigate", {"url": url, "tabId": 1}) == (True, "izin listesindeki site"), url
    assert x2.istekler == []


