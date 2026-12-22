"""Asama 3 B4: tarayici korumasi denetimi (fikir 5, PC; Qt'siz, sahte kayit defteri/dosyalar) + fikir 6 PC notu
(telefon olay metni, prototip dili). Qt arayuzu burada kosmaz; kaynakta baglanti ve PySide6 varsa duman testi."""
import ast
import ntpath
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from eklentiler.site_engeli import tarayici_korumasi as tk
from eklentiler.telefon_esitleme import olaylar as ol

KOK = Path(__file__).resolve().parent.parent
YEREL = r"C:\Users\ornek\AppData\Local"
VERI = r"C:\Users\ornek\AppData\Roaming"
CHROME_LS = ntpath.join(YEREL, r"Google\Chrome\User Data\Local State")
EDGE_LS = ntpath.join(YEREL, r"Microsoft\Edge\User Data\Local State")
FF = ntpath.join(VERI, r"Mozilla\Firefox")
FF_INI = ntpath.join(FF, "profiles.ini")
CHROME_ILKE = r"Software\Policies\Google\Chrome"
EDGE_ILKE = r"Software\Policies\Microsoft\Edge"


class Sahte:
    """Okuyucu: kayit {(kok, yol, ad): deger | Exception}, dosya {yol: metin | Exception}."""

    def __init__(self, kayit=None, dosya=None, ortam=None, windows=True):
        self.windows = windows
        self._kayit = dict(kayit or {})
        self._dosya = dict(dosya or {})
        self._ortam = {"LOCALAPPDATA": YEREL, "APPDATA": VERI} if ortam is None else ortam
        self.yazildi = False

    def kayit(self, kok, yol, ad):
        d = self._kayit.get((kok, yol, ad))
        if isinstance(d, Exception):
            raise d
        return d

    def metin(self, yol):
        d = self._dosya.get(yol)
        if isinstance(d, Exception):
            raise d
        return d

    def ortam(self, ad):
        return self._ortam.get(ad)


def _ls(mod=None):
    import json
    return json.dumps({"browser": {}} if mod is None else {"dns_over_https": {"mode": mod, "templates": ""}})


def _satir(ok, kimlik):
    return next(s for s in tk.denetle(ok) if s.kimlik == kimlik)


# ----------------------------------------------------------------------------- chrome / edge
@pytest.mark.parametrize("kimlik,ls", [("chrome", CHROME_LS), ("edge", EDGE_LS)])
def test_chromium_kullanici_ayari(kimlik, ls):
    assert _satir(Sahte(dosya={ls: _ls("off")}), kimlik).durum == tk.TAMAM
    s = _satir(Sahte(dosya={ls: _ls("secure")}), kimlik)
    assert s.durum == tk.EKSIK and "engeli aşabilir" in s.aciklama and "Güvenli DNS kullan" in s.duzelt
    s = _satir(Sahte(dosya={ls: _ls("automatic")}), kimlik)
    assert s.durum == tk.EKSIK and "otomatik" in s.aciklama and "sağlayıcın destekliyorsa" in s.aciklama
    s = _satir(Sahte(dosya={ls: _ls(None)}), kimlik)                  # ayar yok: tarayici varsayilani otomatik
    assert s.durum == tk.EKSIK and "varsayılan" in s.aciklama
    assert _satir(Sahte(dosya={ls: _ls("garip")}), kimlik).durum == tk.BILINMIYOR


BRAVE_LS = ntpath.join(YEREL, r"BraveSoftware\Brave-Browser\User Data\Local State")
VIVALDI_LS = ntpath.join(YEREL, r"Vivaldi\User Data\Local State")
OPERA_LS = ntpath.join(VERI, r"Opera Software\Opera Stable\Local State")      # Opera: Roaming (APPDATA)


@pytest.mark.parametrize("kimlik,ls,sayfa", [("brave", BRAVE_LS, "brave://settings/security"),
                                             ("vivaldi", VIVALDI_LS, "vivaldi://settings/privacy"),
                                             ("opera", OPERA_LS, "opera://settings/privacy")])
def test_diger_chromium_tarayicilar_doh_ile_engeli_asabilir(kimlik, ls, sayfa):
    """Kendi guvenli DNS'i olan Brave / Vivaldi / Opera da denetlenir (eskiden yalniz Chrome/Edge/Firefox)."""
    assert _satir(Sahte(), kimlik).durum == tk.TAMAM and "kurulu değil" in _satir(Sahte(), kimlik).aciklama
    assert _satir(Sahte(dosya={ls: _ls("off")}), kimlik).durum == tk.TAMAM
    s = _satir(Sahte(dosya={ls: _ls("secure")}), kimlik)
    assert s.durum == tk.EKSIK and sayfa in s.duzelt
    assert _satir(Sahte(dosya={ls: _ls(None)}), kimlik).durum == tk.EKSIK        # varsayilan otomatik
    assert tk.denetle(Sahte(dosya={ls: _ls("secure")}))                          # diger satirlar etkilenmez


def test_chromium_duzelt_metinleri():
    c = _satir(Sahte(dosya={CHROME_LS: _ls("secure")}), "chrome")
    e = _satir(Sahte(dosya={EDGE_LS: _ls("secure")}), "edge")
    assert c.duzelt == "Chrome'un adres çubuğuna chrome://settings/security yaz → \"Güvenli DNS kullan\" seçeneğini kapat."
    assert "edge://settings/privacy" in e.duzelt and e.duzelt.startswith("Edge'in")
    assert c.metin() == "Chrome: güvenli DNS (DoH) açık; engeli aşabilir." and c.isaret == "!"


def test_chromium_kurulu_degil_tamam():
    s = _satir(Sahte(), "chrome")
    assert s.durum == tk.TAMAM and s.aciklama == "kurulu değil." and s.duzelt == "" and s.isaret == "✓"


@pytest.mark.parametrize("kok", ["HKLM", "HKCU"])
def test_chromium_ilke_kullanici_ayarini_ezer(kok):
    ok = Sahte(kayit={(kok, CHROME_ILKE, "DnsOverHttpsMode"): "off"}, dosya={CHROME_LS: _ls("secure")})
    assert _satir(ok, "chrome").durum == tk.TAMAM and "ilkeyle kapalı" in _satir(ok, "chrome").aciklama
    ok = Sahte(kayit={(kok, EDGE_ILKE, "DnsOverHttpsMode"): "secure"}, dosya={EDGE_LS: _ls("off")})
    s = _satir(ok, "edge")
    assert s.durum == tk.EKSIK and "edge://policy" in s.duzelt
    ok = Sahte(kayit={(kok, CHROME_ILKE, "DnsOverHttpsMode"): "automatic"}, dosya={CHROME_LS: _ls("off")})
    assert _satir(ok, "chrome").durum == tk.EKSIK


def test_chromium_hklm_ilkesi_hkcuyu_ezer():
    ok = Sahte(kayit={("HKLM", CHROME_ILKE, "DnsOverHttpsMode"): "secure",
                      ("HKCU", CHROME_ILKE, "DnsOverHttpsMode"): "off"}, dosya={CHROME_LS: _ls("off")})
    assert _satir(ok, "chrome").durum == tk.EKSIK


@pytest.mark.parametrize("bozuk", ["{bozuk", "[1, 2]", "", "null"])
def test_chromium_bozuk_json_bilinmiyor(bozuk):
    s = _satir(Sahte(dosya={CHROME_LS: bozuk}), "chrome")
    assert s.durum == tk.BILINMIYOR and s.isaret == "?" and s.duzelt == ""


def test_chromium_okuma_hatasi_bilinmiyor_ve_digerleri_etkilenmez():
    ok = Sahte(dosya={CHROME_LS: PermissionError("kilitli"), EDGE_LS: _ls("off")},
               kayit={("HKLM", EDGE_ILKE, "DnsOverHttpsMode"): OSError("erisim yok")})
    assert _satir(ok, "chrome").durum == tk.BILINMIYOR
    assert _satir(ok, "edge").durum == tk.BILINMIYOR                   # ilke okunamadi: tahmin yok
    assert _satir(ok, "proxy").durum == tk.TAMAM


def test_ortam_yoksa_bilinmiyor():
    satirlar = tk.denetle(Sahte(ortam={}))
    assert [s.durum for s in satirlar[:3]] == [tk.BILINMIYOR] * 3


# ----------------------------------------------------------------------------- firefox
def _ini(*profiller):
    parca = ["[General]\nStartWithLastProfile=1\n", "[Install308046B0AF4A39CB]\nDefault=Profiles/x\n"]
    for i, (yol, goreli) in enumerate(profiller):
        parca.append(f"[Profile{i}]\nName=p{i}\nIsRelative={1 if goreli else 0}\nPath={yol}\n")
    return "\n".join(parca)


def _prefs(**d):
    return "// Mozilla User Preferences\n" + "".join(
        f'user_pref("{k.replace("_", ".").replace("doh.rollout", "doh-rollout")}", {v});\n' for k, v in d.items()) + \
        'user_pref("browser.startup.page", 3);\n'


P1 = ntpath.join(FF, r"Profiles\abc.default-release")
P2 = r"D:\FirefoxProfil"


@pytest.mark.parametrize("mod,durum", [(0, tk.TAMAM), (5, tk.TAMAM), (2, tk.EKSIK), (3, tk.EKSIK), (1, tk.TAMAM)])
def test_firefox_trr_mode(mod, durum):
    ok = Sahte(dosya={FF_INI: _ini(("Profiles/abc.default-release", True)),
                      ntpath.join(P1, "prefs.js"): _prefs(network_trr_mode=mod)})
    s = _satir(ok, "firefox")
    assert s.durum == durum
    if durum == tk.EKSIK:
        assert "HTTPS üzerinden DNS" in s.duzelt and "Kapalı" in s.duzelt


def test_firefox_kurulu_degil_ve_prefs_yok():
    assert _satir(Sahte(), "firefox").aciklama == "kurulu değil."
    ok = Sahte(dosya={FF_INI: _ini(("Profiles/abc.default-release", True))})   # profil hic acilmamis
    assert _satir(ok, "firefox").durum == tk.TAMAM


def test_firefox_rollout_ve_user_js():
    ok = Sahte(dosya={FF_INI: _ini(("Profiles/abc.default-release", True)),
                      ntpath.join(P1, "prefs.js"): _prefs(doh_rollout_mode=2)})
    assert _satir(ok, "firefox").durum == tk.EKSIK                     # varsayilan 0 + yayim DoH'u acmis
    ok._dosya[ntpath.join(P1, "prefs.js")] = _prefs(network_trr_mode=5, doh_rollout_mode=2)
    assert _satir(ok, "firefox").durum == tk.TAMAM                     # kullanici "Kapali" secmis
    ok._dosya[ntpath.join(P1, "user.js")] = _prefs(network_trr_mode=3)
    assert _satir(ok, "firefox").durum == tk.EKSIK                     # user.js prefs.js'i ezer


def test_firefox_birden_cok_profil_ve_mutlak_yol():
    ok = Sahte(dosya={FF_INI: _ini(("Profiles/abc.default-release", True), (P2, False)),
                      ntpath.join(P1, "prefs.js"): _prefs(network_trr_mode=5),
                      ntpath.join(P2, "prefs.js"): _prefs(network_trr_mode=2)})
    s = _satir(ok, "firefox")
    assert s.durum == tk.EKSIK and "(1 profilde)" in s.aciklama
    ok._dosya[ntpath.join(P2, "prefs.js")] = PermissionError("x")
    assert _satir(ok, "firefox").durum == tk.BILINMIYOR                # okunamayan profil: tamam demeyiz


def test_firefox_ilke():
    yol = tk.FIREFOX_ILKE_YOLU
    dosya = {FF_INI: _ini(("Profiles/abc.default-release", True)),
             ntpath.join(P1, "prefs.js"): _prefs(network_trr_mode=2)}
    assert _satir(Sahte(kayit={("HKLM", yol, "Enabled"): 0, ("HKLM", yol, "Locked"): 1}, dosya=dosya),
                  "firefox").durum == tk.TAMAM
    assert _satir(Sahte(kayit={("HKLM", yol, "Enabled"): 0}, dosya=dosya),
                  "firefox").durum == tk.EKSIK                         # kilitsiz ilke kullanici ayarini ezmez
    s = _satir(Sahte(kayit={("HKCU", yol, "Enabled"): 1}, dosya={FF_INI: _ini()}), "firefox")
    assert s.durum == tk.EKSIK and "about:policies" in s.duzelt


@pytest.mark.parametrize("ini", ["bu bir ini degil [[[", "[Profile0\nPath=x"])
def test_firefox_bozuk_ini_bilinmiyor(ini):
    assert _satir(Sahte(dosya={FF_INI: ini}), "firefox").durum == tk.BILINMIYOR


def test_firefox_bozuk_prefs_satiri_yok_sayilir():
    ok = Sahte(dosya={FF_INI: _ini(("Profiles/abc.default-release", True)),
                      ntpath.join(P1, "prefs.js"): 'user_pref("network.trr.mode", "iki");\n\x00\x00çöp'})
    assert _satir(ok, "firefox").durum == tk.TAMAM


# ----------------------------------------------------------------------------- proxy
def test_proxy():
    y = tk.PROXY_YOLU
    assert _satir(Sahte(), "proxy").aciklama == "yok."
    assert _satir(Sahte(kayit={("HKCU", y, "ProxyEnable"): 0}), "proxy").durum == tk.TAMAM
    s = _satir(Sahte(kayit={("HKCU", y, "ProxyEnable"): 1}), "proxy")
    assert s.durum == tk.EKSIK and "Ara sunucu" in s.duzelt and s.metin().startswith("Sistem proxy'si: açık")
    assert _satir(Sahte(kayit={("HKCU", y, "AutoConfigURL"): "http://wpad/x.pac"}), "proxy").durum == tk.EKSIK
    assert _satir(Sahte(kayit={("HKCU", y, "AutoConfigURL"): "  "}), "proxy").durum == tk.TAMAM
    assert _satir(Sahte(kayit={("HKCU", y, "ProxyEnable"): OSError("x")}), "proxy").durum == tk.BILINMIYOR


# ----------------------------------------------------------------------------- genel
def test_windows_disi_hepsi_bilinmiyor():
    satirlar = tk.denetle(Sahte(windows=False, dosya={CHROME_LS: _ls("secure")}))
    assert [s.kimlik for s in satirlar] == list(tk.SIRA)
    assert all(s.durum == tk.BILINMIYOR and s.isaret == "?" for s in satirlar)
    assert tk.baslik_metni(satirlar) == "Tarayıcı koruması 0/7"


def test_ozet_ve_baslik():
    ok = Sahte(dosya={CHROME_LS: _ls("secure"), EDGE_LS: _ls("off")})
    satirlar = tk.denetle(ok)
    assert tk.ozet(satirlar) == (6, 7) and tk.baslik_metni(satirlar) == "Tarayıcı koruması 6/7"
    assert [s.isaret for s in satirlar] == ["!", "✓", "✓", "✓", "✓", "✓", "✓"]


def test_bozuk_okuyucu_hata_firlatmaz():
    class Bozuk:
        @property
        def windows(self):
            raise RuntimeError("x")
    assert all(s.durum == tk.BILINMIYOR for s in tk.denetle(Bozuk()))

    class Yarim:
        windows = True
    assert all(s.durum == tk.BILINMIYOR for s in tk.denetle(Yarim()))


def test_gercek_okuyucu_windows_disinda_bilinmiyor_ve_winreg_yoksa_ice_aktarilir():
    if sys.platform != "win32":
        assert tk.SistemOkuyucu().windows is False
        assert all(s.durum == tk.BILINMIYOR for s in tk.denetle())
        with pytest.raises(OSError):
            tk.SistemOkuyucu().kayit("HKCU", "x", "y")


def test_sistem_okuyucu_dosya(tmp_path):
    f = tmp_path / "Local State"
    f.write_text('{"a": 1}', encoding="utf-8")
    ok = tk.SistemOkuyucu()
    assert ok.metin(str(f)) == '{"a": 1}' and ok.metin(str(tmp_path / "yok")) is None


def test_arka_plan_denetim():
    import threading
    kapi = threading.Event()

    def yavas(ok):
        kapi.wait(2)
        return tk.denetle(Sahte(dosya={CHROME_LS: _ls("off")}))
    d = tk.ArkaPlanDenetim(denetle_f=yavas)
    assert d.sonuc() is None and d.baslat() is True
    assert d.baslat() is False and d.suruyor()                          # ikinci tik yeni is acmaz
    kapi.set()
    assert tk.ozet(d.bekle(2)) == (len(tk.SIRA), len(tk.SIRA)) and not d.suruyor()
    assert d.baslat() is True and d.bekle(2) is not None


def test_arka_plan_denetim_hata_yutar():
    def bozuk(ok):
        raise RuntimeError("x")
    d = tk.ArkaPlanDenetim(denetle_f=bozuk)
    d.baslat()
    sonuc = d.bekle(2)
    assert len(sonuc) == len(tk.SIRA) and all(s.durum == tk.BILINMIYOR for s in sonuc)
    d = tk.ArkaPlanDenetim(okuyucu_f=lambda: Sahte(windows=False))
    d.baslat()
    assert all(s.durum == tk.BILINMIYOR for s in d.bekle(2))


def test_gorunum_duman(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from eklentiler.site_engeli import gorunum_tarayici as gt
    w = gt.TarayiciKorumasiAlani(okuyucu_f=lambda: Sahte(dosya={CHROME_LS: _ls("secure")}))
    w._denetim.bekle(2)
    w._yokla()
    assert w.lbl_baslik.text() == "Tarayıcı koruması 6/7" and w.btn.isEnabled()
    assert w.satir_kutusu.count() == 7


# ----------------------------------------------------------------------------- fikir 6: olay metni
TZ = timezone(timedelta(hours=3))


def _an(*a):
    return int(datetime(*a, tzinfo=TZ).timestamp())


@pytest.mark.parametrize("saat,ek", [("18:10", "'dan"), ("18:20", "'den"), ("18:30", "'dan"), ("18:40", "'tan"),
                                     ("18:50", "'den"), ("18:00", "'den"), ("19:00", "'dan"), ("20:00", "'den"),
                                     ("13:00", "'ten"), ("14:00", "'ten"), ("15:00", "'ten"), ("16:00", "'dan"),
                                     ("17:00", "'den"), ("21:01", "'den"), ("21:02", "'den"), ("10:00", "'dan"),
                                     ("00:00", "'dan"), ("12:00", "'den"), ("11:00", "'den"), ("09:00", "'dan"),
                                     ("18:35", "'ten"), ("18:33", "'ten")])
def test_den_eki(saat, ek):
    assert ol.den_eki(saat) == ek


def test_sessiz_olay_metni_prototip_dili():
    o = {"tur": ol.SESSIZ, "an": _an(2026, 12, 12, 18, 10), "bit": _an(2026, 12, 12, 18, 35), "nedenler": ["ders"]}
    assert ol.olay_metni(o, _an(2026, 12, 12, 19, 0)) == \
        "bugün · Telefon 18:10–18:35 bağlantısızdı; engel telefonda sürdü."
    o["bit"] = None
    assert ol.olay_metni(o, _an(2026, 12, 12, 18, 40)) == \
        "bugün · Telefon 18:10'dan beri bağlantısız; engel telefonda sürüyor."


def test_sessiz_olay_metni_gun_asimi_ve_90_dk():
    o = {"tur": ol.SESSIZ, "an": _an(2026, 12, 11, 23, 50), "bit": _an(2026, 12, 12, 0, 20), "nedenler": ["saatli"]}
    assert ol.olay_metni(o, _an(2026, 12, 12, 9, 0)) == \
        "dün · Telefon 23:50 – bugün 00:20 bağlantısızdı; engel telefonda sürdü."
    o = {"tur": ol.SESSIZ, "an": _an(2026, 12, 12, 18, 0), "bit": _an(2026, 12, 12, 20, 0), "nedenler": ["ders"]}
    assert ol.olay_metni(o, _an(2026, 12, 12, 21, 0)) == \
        "bugün · Telefon 18:00–20:00 bağlantısızdı; engel telefonda en çok 90 dk sürdü."
    o["bit"] = None
    assert ol.olay_metni(o, _an(2026, 12, 12, 19, 30)) == \
        "bugün · Telefon 18:00'den beri bağlantısız; engel telefonda sürüyor."      # tam 90 dk: hala suruyor
    assert ol.olay_metni(o, _an(2026, 12, 12, 19, 31)) == \
        "bugün · Telefon 18:00'den beri bağlantısız; engel telefonda en çok 90 dk sürer."


def test_90_dk_tavani_yalniz_ders_icin_saatli_engel_surer():
    """Kontrol B4: A6'da 90 dk tavani yalniz DERS engeline uygulanir; saatli engel telefonda takvimle surer."""
    o = {"tur": ol.SESSIZ, "an": _an(2026, 12, 12, 18, 0), "bit": _an(2026, 12, 12, 21, 0), "nedenler": ["saatli"]}
    assert ol.olay_metni(o, _an(2026, 12, 12, 22, 0)) == \
        "bugün · Telefon 18:00–21:00 bağlantısızdı; engel telefonda sürdü."
    o["nedenler"] = ["ders", "saatli"]
    assert "90 dk" not in ol.olay_metni(o, _an(2026, 12, 12, 22, 0))
    o["bit"] = None
    assert ol.olay_metni(o, _an(2026, 12, 12, 21, 0)) == \
        "bugün · Telefon 18:00'den beri bağlantısız; engel telefonda sürüyor."
    o["nedenler"] = "bozuk"                          # bozuk kayit cokertmez; ders varsayilir (tavan metni)
    assert ol.olay_metni(o, _an(2026, 12, 12, 21, 0)).endswith("en çok 90 dk sürer.")


def test_olay_metni_suclamayan_ve_yeniden_eslesme_ayni():
    o = {"tur": ol.SESSIZ, "an": _an(2026, 12, 12, 18, 10), "bit": None, "nedenler": ["ders"]}
    m = ol.olay_metni(o, _an(2026, 12, 12, 18, 40)).lower()
    assert not any(k in m for k in ("kapattın", "hile", "ihlal", "uyarı"))
    y = {"tur": ol.YENIDEN_ESLESTI, "an": _an(2026, 12, 12, 15, 5)}
    assert ol.olay_metni(y, _an(2026, 12, 12, 16, 0)) == f"bugün 15:05 · {ol.M_YENIDEN}"
