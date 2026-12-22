"""Koç: eski sohbet, kapı izin kaydı, İptal, model listesi, uzun adres (22 Aralık taraması). Ağ ve gerçek claude yok."""
import json
import os
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

import eklentiler.koc as koc
from eklentiler.koc import ana_is, claude_istemci as ci, denetci as dn, kapi, kapi_adres, kapi_eylem, saglayici as sg
from eklentiler.koc import sayfa
from eklentiler.koc.gecmis import SohbetGecmisi


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _bekle(app, kosul, sn=5):
    son = time.monotonic() + sn
    while not kosul() and time.monotonic() < son:
        app.processEvents()
        time.sleep(.005)
    app.processEvents()
    assert kosul()


# ---------------------------------------------------------------- eski sohbet
class _Baglam:                                    # ek_* tablolari bellekte
    def __init__(self):
        self.t = {}

    def ek_sema_kaydet(self, _s):
        pass

    def ek_satir_ekle(self, t, r):
        liste = self.t.setdefault(t, [])
        liste.append({**r, "id": len(liste) + 1})
        return len(liste)

    def ek_satirlar(self, t, kosul=None, limit=100):
        return [dict(r) for r in reversed(self.t.get(t, []))
                if all(r[k] == v for k, v in (kosul or {}).items())][:limit]


class _Claude:
    session_id = None
    kullaniciya_sor = None

    def mod(self):
        return "dusuk"

    def yeni_sohbet(self):
        self.session_id = None

    def mesgul_mu(self):
        return False

    def kisisel_acik_mi(self):
        return False


class _Kurulum:
    """Ayni gecmis veritabaniyla uygulamanin art arda acilislari."""

    def __init__(self, app):
        self.app, self.b, self.giden = app, _Baglam(), []
        self.ayar, self.kisisel = sg.SaglayiciAyari(sg.OLLAMA, "", "m1"), False

    def ac(self):
        def gonder(_url, _b, govde, _z, iptal=None):
            self.giden.append([m for m in json.loads(govde)["messages"] if m["role"] != "system"])
            return 200, {"message": {"content": "Merhaba Ada."}}
        api = sg.ApiIstemci(lambda: self.ayar, lambda a: None, gonderici=gonder)
        ist = sg.SaglayiciIstemcisi(_Claude(), api, lambda: self.ayar)

        def istem(m):
            api.kisisel_ayarla(self.kisisel)
            return sg._DisIstem(m)
        return sayfa.KocSayfasi(ist, istem, None, gecmis=SohbetGecmisi(self.b))

    def sor(self, s, m):
        n = len(self.giden)
        assert s.gonder(m)
        _bekle(self.app, lambda: s._is is None)
        assert len(self.giden) == n + 1
        return " | ".join(x["content"] for x in self.giden[-1])


def _not_var(s):
    from PySide6.QtWidgets import QLabel
    metin = sayfa.DEVAM_NOTLARI["hafiza"]
    return any(metin in e.text() for e in s.findChildren(QLabel)) or any(metin in m for _k, m in s.balonlar)


def test_ayni_saglayicida_acilan_eski_sohbet_hatirlanir(app):
    k = _Kurulum(app)
    k.sor(k.ac(), "Benim adım Ada")
    s = k.ac()
    assert not _not_var(s)
    assert "Benim adım Ada" in k.sor(s, "Adım neydi?")


@pytest.mark.parametrize("yeni", [sg.SaglayiciAyari(sg.OLLAMA, "http://127.0.0.1:9999", "m1"),
                                  sg.SaglayiciAyari(sg.OLLAMA, sg.VARSAYILAN_ADRES[sg.OLLAMA] + "/baska", "m1"),
                                  sg.SaglayiciAyari(sg.OPENAI, "http://127.0.0.1:1234/v1", "m1")])
def test_saglayici_ya_da_adres_degisince_eski_sohbet_gitmez_ve_not_cikar(app, yeni):
    k = _Kurulum(app)
    k.sor(k.ac(), "Benim adım Ada")
    k.ayar = yeni
    s = k.ac()
    assert _not_var(s) and s.istemci.session_id is None
    assert "Benim adım Ada" not in k.sor(s, "Adım neydi?")


def test_claude_sohbeti_harici_saglayiciya_tasinmaz(app):
    k = _Kurulum(app)
    g = SohbetGecmisi(k.b)
    no = g.yeni("gizli konu")
    g.mesaj_ekle(no, "kullanici", "gizli konu", mod="dusuk", kisisel=False)
    g.mesaj_ekle(no, "koc", "yanıt", "0123abcd-claude", mod="dusuk", kisisel=False)
    s = k.ac()
    assert _not_var(s)
    assert "gizli konu" not in k.sor(s, "devam")


def test_kisisel_kutusu_kapaninca_kayitli_eski_turlar_da_gitmez(app):
    k = _Kurulum(app)
    k.kisisel = True
    k.sor(k.ac(), "kapanış notum")
    k.kisisel = False
    s = k.ac()
    assert "kapanış notum" not in k.sor(s, "devam")
    assert "kapanış notum" not in k.sor(k.ac(), "yine")          # ayni kayitli sohbet, bir acilis daha


def test_kutu_sohbet_ortasinda_acilip_kapaninca_kisisel_turlar_kayittan_da_gitmez(app):
    """Kapali -> acik -> kapali: kutu her degistiginde sohbet yeni kimlik alir; acikken gecen tur kapali kimlikle durmaz."""
    k = _Kurulum(app)
    s = k.ac()
    k.sor(s, "genel soru")
    k.kisisel = True
    k.sor(s, "kapanış notum")
    k.kisisel = False
    assert "kapanış notum" not in k.sor(s, "üçüncü")
    assert "kapanış notum" not in k.sor(k.ac(), "devam")
    turlar = [m["session_id"] for m in SohbetGecmisi(k.b).mesajlar(s._sohbet_id) if m["rol"] == "koc"]
    assert len(set(turlar[:3])) == 3


def test_istek_surerken_saglayici_degisirse_yanit_kendi_kimligiyle_saklanir(app):
    """Claude yanitlarken ayar harici saglayiciya donerse Claude turu harici kimlikle kaydedilmez (sonra oraya gitmez)."""
    k = _Kurulum(app)
    s = k.ac()
    k.sor(s, "Merhaba")
    harici = s.istemci.session_id
    assert harici.startswith("api-")
    s._bitti(ci.Yanit(durum="tamam", yanit="Claude'un gizli yanıtı", session_id="0123abcd-claude"))
    assert SohbetGecmisi(k.b).mesajlar(s._sohbet_id)[-1]["session_id"] == "0123abcd-claude"
    assert s.istemci.session_id == harici


@pytest.mark.parametrize("izin, kutu, sonuc", [(True, True, True), (False, True, False), (True, False, False)])
def test_kisisel_metin_icin_izin_ve_kutu_birlikte_gerekir(izin, kutu, sonuc):
    b = SimpleNamespace(izin_var=lambda ad: izin and ad == "kisisel_notlar", ayarlar=_Ayar(saglayici_kisisel=kutu))
    assert koc.kisisel_dis_acik_mi(b) is sonuc


# ---------------------------------------------------------------- kapi izin kaydi
def test_site_karari_ana_is_parcaciginda_yazilir(app):
    yazan, depo = [], []

    def yaz(v):
        yazan.append(threading.get_ident())
        depo[:] = v
    iz = kapi.SiteIzinleri(lambda: list(depo), yaz, ana_is=ana_is.AnaIs())
    t = threading.Thread(target=lambda: iz.kaydet("ornek.com", kapi.HER_ZAMAN))
    t.start()
    t.join(5)                                     # arayuz beklerken kilitlenmez
    assert not t.is_alive() and yazan == []
    _bekle(app, lambda: yazan)
    assert yazan == [threading.get_ident()] and iz.izinli_mi("ornek.com")
    iz.kaydet("baska.com", kapi.HAYIR)            # ana is parcacigindan: hemen
    assert len(yazan) == 2


def test_ana_is_hatasi_disari_tasmaz(app):
    ana_is.AnaIs()(lambda: 1 / 0)


def test_eklenti_kurulumu_ana_is_kullanir():
    import inspect
    assert "ana_is=ana_is.AnaIs()" in inspect.getsource(koc.kur)


# ---------------------------------------------------------------- iptal
def test_iptal_suren_denetci_cagrisina_ulasir(tmp_path, monkeypatch):
    gelen = {}

    def calistirici(args, girdi, cwd, ortam, sure, iptal=None):
        gelen["iptal"] = iptal
        return 0, "{}", ""
    for ad in ("calisma", "denetci"):
        (tmp_path / ad).mkdir()
    asil = dn.Denetci
    monkeypatch.setattr(dn, "Denetci", lambda *a, **k: asil(*a, klasor=tmp_path / "denetci", **k))
    i = ci.ClaudeIstemci(calisma_klasoru=tmp_path / "calisma", kapi_klasoru=tmp_path / "kapi", calistirici=calistirici)
    i._destek = ci.bayrak_destegi(None)
    iptal = threading.Event()
    sunucu, _ = i._kapiyi_ac(r"C:\yok\claude.exe", "m", iptal, None)
    try:
        i.son_kapi._x2(kapi_eylem.eylem_siniflandir("WebFetch", {"url": "https://ornek.com/"}), "ornek.com")
    finally:
        sunucu.kapat()
    assert gelen["iptal"] is iptal


def test_denetci_guvenli_derken_iptal_edilirse_adim_yapilmaz():
    iptal = threading.Event()

    def x2(_istek):
        iptal.set()
        return {"karar": "guvenli", "neden": "-"}
    k = kapi.KapiDenetcisi(None, x2, lambda kart: "evet", "", iptal_olayi=iptal)
    izin, neden = k.karar("mcp__claude-in-chrome__navigate", {"url": "https://ornek.com/", "tabId": 1})
    assert not izin and "iptal" in neden


# ---------------------------------------------------------------- model listesi
class _Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


def test_gec_gelen_model_listesi_yeni_saglayiciya_yazilmaz(app, monkeypatch):
    birak, sorulan = threading.Event(), []

    def listele(a, _anahtar):
        sorulan.append(a.adres)
        if len(sorulan) == 1:
            birak.wait(5)
            return ["eski-model"]
        return ["yeni-model"]
    monkeypatch.setattr(sg, "modelleri_listele", listele)
    kasa = SimpleNamespace(oku=lambda x: None, var_mi=lambda x: False, baska_yere_ait_mi=lambda x: False)
    w = koc._saglayici_bolumu(SimpleNamespace(ayarlar=_Ayar(), izin_var=lambda i: False, durum_api=None), kasa)
    gelen = []
    w.haber.bitti.connect(lambda ad, s: gelen.append(s))
    w.hazir.setCurrentIndex(1)                    # Ollama: istek suruyor
    _bekle(app, lambda: len(sorulan) == 1)
    w.hazir.setCurrentIndex(2)                    # LM Studio: yeniden sorulur
    _bekle(app, lambda: len(gelen) == 1)
    birak.set()
    _bekle(app, lambda: len(gelen) == 2)
    adlar = [w.liste.itemText(i) for i in range(w.liste.count())]
    assert len(sorulan) == 2 and "yeni-model" in adlar and "eski-model" not in adlar
    assert w.getir.isEnabled() and w.test.isEnabled()


# ---------------------------------------------------------------- uzun adres
def test_cok_uzun_adres_taranmadan_hassas_sayilir(monkeypatch):
    monkeypatch.setattr(kapi_adres, "_hassas_sozcuk_var_mi", lambda m: False)
    assert kapi_adres.hassas_sayfa_mi("https://ornek.com/" + "a" * 5000)
    assert not kapi_adres.hassas_sayfa_mi("https://ornek.com/" + "a" * 500)
