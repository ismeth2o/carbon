"""Guvenlik G10 (Asama 3): site engeli acil hak beklemesi + tarayici korumasi okuyucusu.

- prefs.js / user.js ayristirici: satir basindaki "\\s*" bos satirlarla dolu dosyada karesel geri izleme yapiyordu
  (16 MB'lik dosya denetimi gunlerce surdurur; "Denetleniyor…" hic bitmez). Artik dogrusal.
- Acil hak 30 sn beklemesi: birden cok pencere / iptal / yeniden acilis beklemeyi kisaltmaz (tek ortak baslangic,
  her acilis sifirlar; iptal eden pencere digerinin onayini da gecersiz kilar).
"""
import time

from eklentiler.site_engeli import takvim as tkv
from eklentiler.site_engeli import tarayici_korumasi as tk


# ---------------------------------------------------------------- prefs.js ayristirici
def test_prefler_bos_satirlarla_dolu_dosyada_dogrusal():
    t = time.monotonic()
    assert tk._prefler("\n" * 400_000 + 'x\nuser_pref("network.trr.mode", 2);\n') == {"network.trr.mode": 2}
    assert time.monotonic() - t < 2.0


def test_prefler_bosluk_sekme_ve_crlf_ile_hala_okur():
    metin = ('\ufeffuser_pref("app.x", 1);\r\n  user_pref("network.trr.mode", 3);\r\n'
             '\tuser_pref( "doh-rollout.mode" , 2 ) ;\r\n')
    assert tk._prefler(metin) == {"network.trr.mode": 3, "doh-rollout.mode": 2}


def test_prefler_yorum_ve_satir_ici_eslesmez():
    metin = '// user_pref("network.trr.mode", 2);\nx; user_pref("network.trr.mode", 3);\n'
    assert tk._prefler(metin) == {}


class _Ok:
    windows = True

    def __init__(self, dosyalar):
        self.dosyalar = dosyalar

    def kayit(self, kok, yol, ad):
        return None

    def metin(self, yol):
        return self.dosyalar.get(yol)

    def ortam(self, ad):
        return {"APPDATA": r"C:\U\AppData\Roaming"}.get(ad)


def test_firefox_buyuk_bos_prefs_dosyasi_hizla_sonuclanir():
    kok = r"C:\U\AppData\Roaming\Mozilla\Firefox"
    ok = _Ok({kok + r"\profiles.ini": "[Profile0]\nPath=Profiles/a\nIsRelative=1\n",
              kok + r"\Profiles\a\prefs.js": "\n" * 300_000 + '// son\nuser_pref("network.trr.mode", 2);\n'})
    t = time.monotonic()
    s = tk.firefox_denetle(ok)
    assert time.monotonic() - t < 2.0
    assert s.durum == tk.EKSIK


# ---------------------------------------------------------------- acil hak 30 sn (birden cok pencere)
class _Api:
    def __init__(self):
        self.kullanim = 0

    def takvim_acil_kullan(self):
        self.kullanim += 1
        return {"tamam": True, "mesaj": "ok"}


def _sunucu():
    mono = [1000.0]
    api = _Api()
    return tkv.TakvimSunucusu(api, None, monoton=lambda: mono[0]), mono, api


def test_ikinci_pencere_beklemeyi_kisaltmaz():
    s, mono, api = _sunucu()
    s.acil_bekleme_baslat()                         # pencere A t=0
    mono[0] += 25
    s.acil_bekleme_baslat()                         # pencere B t=25: ortak baslangic sifirlanir
    mono[0] += 6                                    # A icin 31 sn, B icin 6 sn
    assert s.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)
    assert api.kullanim == 0


def test_iptal_eden_pencere_digerinin_onayini_gecersiz_kilar():
    s, mono, api = _sunucu()
    s.acil_bekleme_baslat()
    mono[0] += 31
    s.acil_iptal()                                  # baska pencere kapandi (Vazgec)
    assert s.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)
    assert api.kullanim == 0


def test_onaydan_sonra_ikinci_onay_beklemesiz_gecmez():
    s, mono, api = _sunucu()
    s.acil_bekleme_baslat()
    mono[0] += 30
    assert s.acil_onayla()[0] is True
    assert s.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)   # bekleme sifirlandi: cift tik / ikinci pencere yok
    assert api.kullanim == 1


def test_beklemeden_onay_yok():
    s, mono, api = _sunucu()
    assert s.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)   # pencere hic acilmadi
    s.acil_bekleme_baslat()
    mono[0] += 29.9
    assert s.acil_onayla() == (False, tkv.ACIL_BEKLE_HATA)
    assert api.kullanim == 0
