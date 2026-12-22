"""Koc: istenen yapay zeka modeline baglanma (saglayici.py, anahtar_kasasi.py). Qt gerekmez; ag sahte."""
import base64
import json
import threading

import pytest

from eklentiler.koc import anahtar_kasasi as ak
from eklentiler.koc import saglayici as sg
from eklentiler.koc.claude_istemci import Yanit

ANAHTAR = "sk-deneme-1234567890"


def _ayar(tur=sg.OPENAI, adres="", model="model-x"):
    return sg.SaglayiciAyari(tur, adres, model)


# ---------------------------------------------------------------- adres / model / anahtar
@pytest.mark.parametrize("tur,adres,beklenen", [
    (sg.OPENAI, "", "https://api.openai.com/v1"),
    (sg.OPENAI, "https://ornek.test/v1/", "https://ornek.test/v1"),
    (sg.OPENAI, "http://127.0.0.1:1234/v1", "http://127.0.0.1:1234/v1"),          # LM Studio gibi yerel sunucu
    (sg.OPENAI, "http://localhost:8080", "http://localhost:8080"),
    (sg.ANTHROPIC, "", "https://api.anthropic.com"),
    (sg.OLLAMA, "", "http://127.0.0.1:11434"),
    (sg.OLLAMA, "http://[::1]:11434", "http://[::1]:11434"),
])
def test_gecerli_adresler(tur, adres, beklenen):
    assert sg.adres_dogrula(tur, adres) == beklenen


@pytest.mark.parametrize("tur,adres", [
    (sg.OPENAI, "http://ornek.test/v1"),                  # duz http, yerel degil
    (sg.OPENAI, "http://192.168.1.5:1234"),               # yerel ag da http olamaz
    (sg.OPENAI, "https://kul:sifre@ornek.test"),
    (sg.OPENAI, "https://ornek.test/v1?x=1"),
    (sg.OPENAI, "https://ornek.test/v1#a"),
    (sg.OPENAI, "ftp://ornek.test"),
    (sg.OPENAI, "file:///etc/passwd"),
    (sg.OPENAI, "javascript:alert(1)"),
    (sg.OPENAI, "https://ornek.test/v1\r\nX: y"),
    (sg.OPENAI, "https://ornek.test:99999"),
    (sg.OLLAMA, "https://uzak.test"),                     # Ollama yalniz bu bilgisayar
    (sg.OLLAMA, "http://10.0.0.2:11434"),
])
def test_guvensiz_adresler_reddedilir(tur, adres):
    with pytest.raises(sg.SaglayiciHatasi) as e:
        sg.adres_dogrula(tur, adres)
    assert e.value.kod == sg.ADRES_HATASI


def test_model_ve_anahtar_dogrulama():
    assert sg.model_dogrula(" llama3.1:8b ") == "llama3.1:8b"
    for kotu in ("", "a b", "x\ny", "../x" + "a" * 200, "-x"):
        with pytest.raises(sg.SaglayiciHatasi):
            sg.model_dogrula(kotu)
    assert sg.anahtar_dogrula(f" {ANAHTAR} ") == ANAHTAR
    for kotu in ("", "kisa", "iki parca anahtar", "abc\r\nX-Kotu: 1", "ş" * 20):
        with pytest.raises(sg.SaglayiciHatasi):
            sg.anahtar_dogrula(kotu)


def test_ayar_oku_bilinmeyen_tur_claude_code():
    d = {"saglayici": "baska"}
    a = sg.ayar_oku(lambda k, v=None: d.get(k, v))
    assert a.tur == sg.CLAUDE_CODE and not a.harici_mi
    d = {"saglayici": sg.OLLAMA, "saglayici_model": "m"}
    assert sg.ayar_oku(lambda k, v=None: d.get(k, v)) == sg.SaglayiciAyari(sg.OLLAMA, "", "m")


def test_varsayilan_kapali():
    assert sg.VARSAYILAN == sg.CLAUDE_CODE
    assert sg.ayar_oku(lambda k, v=None: v).tur == sg.CLAUDE_CODE


# ---------------------------------------------------------------- istek bicimi
def test_openai_istegi():
    url, b, g = sg.istek_olustur(_ayar(), ANAHTAR, "SISTEM", [{"role": "user", "content": "selam"}])
    assert url == "https://api.openai.com/v1/chat/completions"
    assert b["Authorization"] == "Bearer " + ANAHTAR and "x-api-key" not in b
    d = json.loads(g)
    assert d["model"] == "model-x" and d["messages"][0] == {"role": "system", "content": "SISTEM"}
    assert "tools" not in d and "functions" not in d                  # yalniz sohbet


def test_anthropic_istegi():
    url, b, g = sg.istek_olustur(_ayar(sg.ANTHROPIC), ANAHTAR, "SISTEM", [{"role": "user", "content": "selam"}])
    assert url == "https://api.anthropic.com/v1/messages"
    assert b["x-api-key"] == ANAHTAR and b["anthropic-version"] == sg.ANTHROPIC_SURUM and "Authorization" not in b
    d = json.loads(g)
    assert d["system"] == "SISTEM" and d["messages"] == [{"role": "user", "content": "selam"}] and "tools" not in d


def test_ollama_istegi_anahtarsiz():
    url, b, g = sg.istek_olustur(_ayar(sg.OLLAMA), None, "S", [{"role": "user", "content": "x"}])
    assert url == "http://127.0.0.1:11434/api/chat"
    assert "Authorization" not in b and "x-api-key" not in b
    assert json.loads(g)["stream"] is False


def test_anahtar_gereken_saglayicida_anahtarsiz_istek_yok():
    with pytest.raises(sg.SaglayiciHatasi) as e:
        sg.istek_olustur(_ayar(), None, "S", [])
    assert e.value.kod == sg.ANAHTAR_YOK


@pytest.mark.parametrize("tur,veri,metin", [
    (sg.OPENAI, {"choices": [{"message": {"content": " Merhaba "}}]}, "Merhaba"),
    (sg.ANTHROPIC, {"content": [{"type": "text", "text": "Mer"}, {"type": "tool_use"}, {"type": "text", "text": "haba"}]},
     "Merhaba"),
    (sg.OLLAMA, {"message": {"content": "Merhaba"}}, "Merhaba"),
])
def test_yanit_coz(tur, veri, metin):
    assert sg.yanit_coz(tur, veri) == metin


@pytest.mark.parametrize("veri", [None, {}, {"choices": []}, {"choices": [{"message": {"content": ""}}]},
                                  {"choices": [{"message": {"content": 5}}]}, "metin"])
def test_bozuk_yanit(veri):
    with pytest.raises(sg.SaglayiciHatasi):
        sg.yanit_coz(sg.OPENAI, veri)


# ---------------------------------------------------------------- istemci (sahte ag)
class SahteAg:
    def __init__(self, cevaplar):
        self.cevaplar, self.istekler = list(cevaplar), []

    def __call__(self, url, basliklar, govde, zaman, iptal=None):
        self.istekler.append((url, basliklar, json.loads(govde)))
        c = self.cevaplar.pop(0)
        if isinstance(c, Exception):
            raise c
        return c


def _istemci(ag, ayar=None, anahtar=ANAHTAR):
    return sg.ApiIstemci(lambda: ayar or _ayar(), lambda: anahtar, gonderici=ag, sistem_fn=lambda: "SISTEM")


def test_sohbet_ve_gecmis_veri_blogu_tekrar_gitmez():
    ag = SahteAg([(200, {"choices": [{"message": {"content": "C1"}}]}),
                  (200, {"choices": [{"message": {"content": "C2"}}]})])
    i = _istemci(ag)
    y = i.sor("<uygulama_verisi>V1</uygulama_verisi>\nKullanıcı mesajı:\nS1", mesaj="S1")
    assert y.basarili and y.yanit == "C1" and y.oneri is None and y.session_id.startswith("api-")
    y2 = i.sor("<uygulama_verisi>V2</uygulama_verisi>\nKullanıcı mesajı:\nS2", mesaj="S2")
    assert y2.yanit == "C2" and y2.session_id == y.session_id
    mesajlar = ag.istekler[1][2]["messages"]
    assert [m["content"] for m in mesajlar] == ["SISTEM", "S1", "C1",
                                                "<uygulama_verisi>V2</uygulama_verisi>\nKullanıcı mesajı:\nS2"]


def test_gecmis_sinirli():
    ag = SahteAg([(200, {"choices": [{"message": {"content": "C"}}]})] * 30)
    i = _istemci(ag)
    for n in range(20):
        i.sor("ist", mesaj="x" * 9000)
    m = ag.istekler[-1][2]["messages"]
    assert len(m) == 1 + 2 * sg.MAX_GECMIS_TUR + 1
    assert all(len(x["content"]) <= sg.MAX_GECMIS_KARAKTER for x in m[1:-1])


def test_yeni_sohbet_ve_baska_oturuma_gecis_gecmisi_siler():
    ag = SahteAg([(200, {"choices": [{"message": {"content": "C"}}]})] * 3)
    i = _istemci(ag)
    i.sor("a", mesaj="a")
    i.session_id = "api-baska"                       # sayfa eski sohbeti acti
    i.sor("b", mesaj="b")
    assert len(ag.istekler[1][2]["messages"]) == 2
    i.yeni_sohbet()
    assert i.session_id is None
    i.sor("c", mesaj="c")
    assert len(ag.istekler[2][2]["messages"]) == 2


@pytest.mark.parametrize("kod,hata", [(401, sg.ANAHTAR_RED), (403, sg.ANAHTAR_RED), (404, sg.BULUNAMADI),
                                      (429, sg.YOGUN), (529, sg.YOGUN), (302, sg.ADRES_HATASI), (500, sg.ULASILAMADI)])
def test_durum_kodlari(kod, hata):
    y = _istemci(SahteAg([(kod, None)])).sor("x", mesaj="x")
    assert not y.basarili and y.hata_kodu == hata and y.hata_mesaji == sg.HATA_METINLERI[hata]


def test_hata_metninde_anahtar_yok():
    for c in [(401, None), sg.SaglayiciHatasi(sg.ULASILAMADI), RuntimeError(f"patladi {ANAHTAR}")]:
        y = _istemci(SahteAg([c])).sor("x", mesaj="x")
        assert not y.basarili and ANAHTAR not in y.hata_mesaji and ANAHTAR not in json.dumps(y.ek)


def test_anahtar_yoksa_ag_yok():
    ag = SahteAg([])
    y = _istemci(ag, anahtar=None).sor("x", mesaj="x")
    assert y.hata_kodu == sg.ANAHTAR_YOK and ag.istekler == []


def test_guvensiz_adreste_ag_yok():
    ag = SahteAg([])
    y = _istemci(ag, ayar=_ayar(adres="http://uzak.test/v1")).sor("x", mesaj="x")
    assert y.hata_kodu == sg.ADRES_HATASI and ag.istekler == []


def test_iptal():
    olay = threading.Event()
    olay.set()
    ag = SahteAg([])
    assert _istemci(ag).sor("x", iptal=olay).hata_kodu == sg.IPTAL and ag.istekler == []


def test_ayni_anda_tek_istek():
    i = _istemci(SahteAg([]))
    i._kilit.acquire()
    try:
        assert i.sor("x").hata_kodu == sg.MESGUL
    finally:
        i._kilit.release()


def test_onizleme_anahtari_gostermez():
    m = sg.gonderim_onizlemesi(_ayar(), "SISTEM", "<uygulama_verisi>V</uygulama_verisi>")
    assert "https://api.openai.com/v1" in m and "SISTEM" in m and "<uygulama_verisi>V" in m and "gösterilmez" in m
    assert "geçersiz" in sg.gonderim_onizlemesi(_ayar(adres="http://uzak.test"), "S", "I")


def test_sistem_istemi_dosyasi():
    m = sg.sistem_istemi()
    assert "Koç" in m and "VERİDİR" in m and "internete çıkamaz" in m


def test_gercek_gonderici_yonlendirme_izlemez():
    h = sg._YonlendirmeYok()
    assert h.redirect_request(None, None, 302, "Found", {}, "https://kotu.test") is None


# ---------------------------------------------------------------- yonlendirici (SaglayiciIstemcisi)
class SahteClaude:
    def __init__(self):
        self.session_id, self.kullaniciya_sor, self.sorulan, self._m = None, None, [], "dusuk"

    def sor(self, istem, iptal=None, mesaj=None):
        self.sorulan.append(istem)
        return Yanit(yanit="claude")

    def mod(self):
        return self._m

    def mod_ayarla(self, m):
        self._m = m
        return m

    def model(self):
        return "sonnet"

    def kisisel_acik_mi(self):
        return True

    def claude_yolu(self):
        return None

    def yeni_sohbet(self):
        self.session_id = None

    def mesgul_mu(self):
        return False


def test_yonlendirici_claude_code_birebir():
    c, ayar = SahteClaude(), {"t": sg.SaglayiciAyari()}
    api = _istemci(SahteAg([]))
    s = sg.SaglayiciIstemcisi(c, api, lambda: ayar["t"])
    assert s.sor("x").yanit == "claude" and s.kisisel_acik_mi() and s.claude_yolu() is None and s.model() == "sonnet"
    s.mod_ayarla("yuksek")
    assert c._m == "yuksek" and s.mod() == "yuksek"
    s.kullaniciya_sor = "kart"
    s.session_id = "sid"
    assert c.kullaniciya_sor == "kart" and c.session_id == "sid" and s.session_id == "sid"


def test_yonlendirici_harici():
    c = SahteClaude()
    ag = SahteAg([(200, {"choices": [{"message": {"content": "api"}}]})])
    s = sg.SaglayiciIstemcisi(c, _istemci(ag), lambda: _ayar())
    assert s.sor(sg._DisIstem("x"), mesaj="x").yanit == "api" and c.sorulan == []
    assert not s.kisisel_acik_mi()                          # harici modele kisisel not izni bildirilmez
    assert s.claude_yolu() == sg.ADLAR[sg.OPENAI] and s.mod() == "dusuk" and s.model() == "model-x"
    with pytest.raises(ValueError):
        s.mod_ayarla("yuksek")
    s.mod_ayarla("dusuk")


def test_yonlendirici_ayar_okunamazsa_claude():
    def bozuk():
        raise RuntimeError
    s = sg.SaglayiciIstemcisi(SahteClaude(), _istemci(SahteAg([])), bozuk)
    assert s.sor("x").yanit == "claude"


# ---------------------------------------------------------------- anahtar kasasi
def _kasa(kasa_var=True):
    d = {}
    k = ak.AnahtarKasasi(lambda a, v=None: d.get(a, v), d.__setitem__,
                         koru=lambda b: b"KORUNDU:" + b[::-1], coz=lambda b: b[len(b"KORUNDU:"):][::-1],
                         kasa_var=lambda: kasa_var)
    return k, d


def test_kasa_sifreli_saklar():
    k, d = _kasa()
    assert k.kaydet(ANAHTAR) is True
    ham = d[ak.AYAR_ANAHTARI]
    assert ANAHTAR not in ham and ANAHTAR not in base64.b64decode(ham).decode("latin-1")
    assert k.oku() == ANAHTAR and k.var_mi()
    k.sil()
    assert d[ak.AYAR_ANAHTARI] == "" and k.oku() is None


def test_kasa_yoksa_kalici_saklamaz():
    k, d = _kasa(kasa_var=False)
    assert k.kaydet(ANAHTAR) is False
    assert ak.AYAR_ANAHTARI not in d and k.oku() == ANAHTAR       # yalniz bellekte


def test_bozuk_blok_anahtar_yok():
    k, d = _kasa()
    d[ak.AYAR_ANAHTARI] = "!!!bozuk"
    assert k.oku() is None


def test_gercek_kasa_windows_disinda_yok(monkeypatch):
    monkeypatch.setattr(ak.sys, "platform", "linux")
    assert not ak.kasa_var_mi()
    with pytest.raises(ak.KasaYok):
        ak._cagir(True, b"x")


# ---------------------------------------------------------------- guvenlik incelemesi duzeltmeleri
def test_anahtar_bagi_adres_ve_saglayiciya_bagli():
    assert sg.anahtar_bagi(_ayar()) == "openai_uyumlu|https://api.openai.com:443"
    assert sg.anahtar_bagi(_ayar(adres="https://Baska.test/v1")) == "openai_uyumlu|https://baska.test:443"
    assert sg.anahtar_bagi(_ayar(sg.ANTHROPIC)) == "anthropic|https://api.anthropic.com:443"
    assert sg.anahtar_bagi(_ayar(adres="http://uzak.test")) == "openai_uyumlu|"


def test_kasa_anahtari_baska_adrese_vermez():
    k, d = _kasa()
    k.kaydet(ANAHTAR, "openai_uyumlu|api.openai.com")
    assert k.oku("openai_uyumlu|api.openai.com") == ANAHTAR
    assert k.oku("openai_uyumlu|sahte.test") is None and k.oku("anthropic|api.anthropic.com") is None
    assert k.baska_yere_ait_mi("openai_uyumlu|sahte.test") and not k.baska_yere_ait_mi("openai_uyumlu|api.openai.com")
    k2, _ = _kasa(kasa_var=False)
    k2.kaydet(ANAHTAR, "a|b")
    assert k2.oku("a|b") == ANAHTAR and k2.oku("a|c") is None


def test_yerel_adreste_proxy_kullanilmaz():
    def proxyler(acici):
        return [h for h in acici.handlers if isinstance(h, sg.urllib.request.ProxyHandler)]
    # ProxyHandler({}) hic proxy yontemi eklemez: acicida ortam proxy'si olan bir isleyici kalmamali
    assert all(not h.proxies for h in proxyler(sg._acici("http://127.0.0.1:11434/api/chat")))
    assert any(isinstance(h, sg._YonlendirmeYok) for h in sg._acici("https://api.openai.com/v1").handlers)


class _SahteYanit:
    def __init__(self, parcalar, status=200, bekle=0):
        self.parcalar, self.status, self.bekle = list(parcalar), status, bekle

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        if self.bekle:
            import time
            time.sleep(self.bekle)
        return self.parcalar.pop(0) if self.parcalar else b""


def _sahte_acici(monkeypatch, yanit):
    class A:
        handlers = []

        def open(self, istek, timeout=None):
            return yanit
    monkeypatch.setattr(sg, "_acici", lambda url: A())


def test_gonderici_parca_parca_okur(monkeypatch):
    _sahte_acici(monkeypatch, _SahteYanit([b'{"message": ', b'{"content": "x"}}']))
    assert sg.varsayilan_gonderici("http://127.0.0.1:1/api/chat", {}, b"{}", 5) == (200, {"message": {"content": "x"}})


def test_gonderici_toplam_sure_ve_boyut(monkeypatch):
    _sahte_acici(monkeypatch, _SahteYanit([b"a"] * 100, bekle=0.02))
    with pytest.raises(sg.SaglayiciHatasi) as e:
        sg.varsayilan_gonderici("http://127.0.0.1:1/x", {}, b"{}", 5, toplam_sure=0.05)
    assert e.value.kod == sg.ZAMAN
    monkeypatch.setattr(sg, "MAX_YANIT_BAYT", 10)
    _sahte_acici(monkeypatch, _SahteYanit([b"x" * 8, b"x" * 8]))
    with pytest.raises(sg.SaglayiciHatasi) as e:
        sg.varsayilan_gonderici("http://127.0.0.1:1/x", {}, b"{}", 5)
    assert e.value.kod == sg.BOZUK


def test_gonderici_iptal(monkeypatch):
    olay = threading.Event()
    olay.set()
    _sahte_acici(monkeypatch, _SahteYanit([b"{}"]))
    with pytest.raises(sg.SaglayiciHatasi) as e:
        sg.varsayilan_gonderici("http://127.0.0.1:1/x", {}, b"{}", 5, iptal=olay)
    assert e.value.kod == sg.IPTAL


def test_cok_uzun_yanit_kirpilir():
    ag = SahteAg([(200, {"choices": [{"message": {"content": "y" * (sg.MAX_GOSTERIM_KARAKTER + 50)}}]})])
    y = _istemci(ag).sor("x", mesaj="x")
    assert len(y.yanit) < sg.MAX_GOSTERIM_KARAKTER + 100 and "kısaltıldı" in y.yanit


def test_claude_oturumu_api_istemcisine_gecmez():
    i = _istemci(SahteAg([]))
    i.session_id = "0f1e2d3c-claude-uuid"
    assert i.session_id is None
    c = SahteClaude()
    s = sg.SaglayiciIstemcisi(c, i, lambda: _ayar())
    s.session_id = "api-12"
    assert i.session_id == "api-12" and c.session_id is None
    s.session_id = "uuid-claude"
    assert c.session_id == "uuid-claude" and i.session_id is None


class _SahteDurum:
    def __init__(self, izinler):
        self.izinler = frozenset(izinler)

    def izinli(self, izinler):
        return _SahteDurum(self.izinler & frozenset(izinler))


def test_dis_saglayiciya_kisisel_varsayilan_gitmez():
    api = _SahteDurum({"kisisel_notlar", "ag_erisimi"})
    assert sg.dis_veri_api(api, False).izinler == {"ag_erisimi"}
    assert sg.dis_veri_api(api, True) is api
    assert sg.dis_veri_api(None, False) is None
    assert sg.dis_veri_api(object(), False) is None                    # daraltilamazsa veri gitmez


def test_istem_olustur_harici_kisisel_bilgisi_yok(monkeypatch):
    from eklentiler.koc import baglam as bag
    cagri = []
    monkeypatch.setattr(bag, "istem_olustur", lambda m, api, k: cagri.append((api.izinler, k)) or "ISTEM")
    api = _SahteDurum({"kisisel_notlar"})
    s = sg.SaglayiciIstemcisi(SahteClaude(), _istemci(SahteAg([])), lambda: _ayar())
    assert s.istem_olustur("m", api) == "ISTEM" and cagri[-1] == (frozenset(), None)
    s.istem_olustur("m", api, lambda: True)
    assert cagri[-1] == (frozenset({"kisisel_notlar"}), None)
    c = sg.SaglayiciIstemcisi(SahteClaude(), _istemci(SahteAg([])), lambda: sg.SaglayiciAyari())
    c.istem_olustur("m", api)
    assert cagri[-1] == (frozenset({"kisisel_notlar"}), True)          # Claude Code: eskisi gibi


def test_saglayici_degisince_gecmis_tasinmaz():
    ayar = {"a": _ayar()}
    ag = SahteAg([(200, {"choices": [{"message": {"content": "C"}}]})] * 2)
    i = sg.ApiIstemci(lambda: ayar["a"], lambda: ANAHTAR, gonderici=ag, sistem_fn=lambda: "S")
    i.sor("a", mesaj="a")
    ayar["a"] = _ayar(adres="https://baska.test/v1")
    i.sor("b", mesaj="b")
    assert [m["content"] for m in ag.istekler[1][2]["messages"]] == ["S", "b"]


def test_gercek_sunucu_damla_damla_toplam_sure(tmp_path):
    """Yerel sunucu her 0.3 sn'de bir bayt gonderir: bekci toplam sure dolunca keser."""
    import http.server
    import time

    class Yavas(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            try:
                for _ in range(100):
                    self.wfile.write(b" ")
                    self.wfile.flush()
                    time.sleep(0.3)
            except OSError:
                pass

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Yavas)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        bas = time.monotonic()
        with pytest.raises(sg.SaglayiciHatasi) as e:
            sg.varsayilan_gonderici(f"http://127.0.0.1:{srv.server_address[1]}/api/chat", {}, b"{}", 5,
                                    toplam_sure=1.0)
        assert e.value.kod == sg.ZAMAN and time.monotonic() - bas < 3
        olay = threading.Event()
        threading.Timer(0.5, olay.set).start()
        bas = time.monotonic()
        with pytest.raises(sg.SaglayiciHatasi) as e:
            sg.varsayilan_gonderici(f"http://127.0.0.1:{srv.server_address[1]}/api/chat", {}, b"{}", 5, iptal=olay)
        assert e.value.kod == sg.IPTAL and time.monotonic() - bas < 2.5
    finally:
        srv.shutdown()
        srv.server_close()
