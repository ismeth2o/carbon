"""Koc: model secici (Sonnet/Opus) + internet kapsami + kisisel not okuma izni (kullanici karari 2026-12-02).
SAHTE surec; gercek claude cagrisi YOK; gercek derslik.db / C:\\Beyin / koc_ayar.json'a YAZILMAZ (hepsi tmp)."""
import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QLabel

from core import eklenti_yukleyici as ey
from core import olay_yolu as oy
from core.clock import Clock
from core.durum_api import DurumAPI
from database.db import Database
from database.migrations import migrate
from eklentiler.koc import claude_istemci as ci
from services.container import ServiceContainer

KOK = Path(__file__).resolve().parent.parent
KOC = KOK / "eklentiler" / "koc"
EXE = r"C:\sahte\claude.exe" if os.name == "nt" else "/sahte/claude.exe"   # platformun mutlak yolu
KANCA = 5000                      # guvenlik 8: internet acikken kapi kancasi zorunlu
YARDIM = ('  --json-schema <schema>\n  --tools <tools...>\n  --strict-mcp-config\n  --model <model>\n'
          '  --permission-mode <mode>  (choices: "acceptEdits", "auto", "manual", "plan")\n')
SABIT = ("Read(~/.claude/**)", "Read(~/.ssh/**)", "Edit", "Write", "Bash", "PowerShell")
TZ = timezone(timedelta(hours=3))


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz():
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()
    ey.etkin_yukleyici_ayarla(None)


class Sahte:
    def __init__(self):
        self.cagrilar = []

    def __call__(self, args, girdi, cwd, ortam, zaman_asimi, iptal=None):
        ayar = json.loads(Path(args[args.index("--settings") + 1]).read_text(encoding="utf-8"))
        self.cagrilar.append({"args": args, "girdi": girdi, "ortam": ortam, "zaman_asimi": zaman_asimi, "ayar": ayar})
        return (0, json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "",
                               "session_id": "S", "structured_output": {"yanit": "Tamam", "oneri": None}}), "")


def _istemci(tmp_path, sahte, **kw):
    cwd = tmp_path / "calisma"
    cwd.mkdir(exist_ok=True)
    b = tmp_path / "Beyin"
    (b / ".obsidian").mkdir(parents=True, exist_ok=True)
    (b / "notes" / "ders-takip").mkdir(parents=True, exist_ok=True)
    (b / ci.COMPANION_KLASORU).mkdir(exist_ok=True)
    return ci.ClaudeIstemci(calisma_klasoru=cwd, prompt_dosyasi=KOC / "koc_prompt.md", beyin_yolu=lambda: str(b),
                            calistirici=sahte, yardim_okuyucu=lambda e: YARDIM, which=lambda n: EXE,
                            var_mi=lambda p: p == EXE, db_yolu=tmp_path / "derslik.db", **kw)


def _deger(args, bayrak):
    return args[args.index(bayrak) + 1]


def _sabitler_tamam(c):
    deny = c["ayar"]["permissions"]["deny"]
    for k in SABIT:
        assert k in deny, k
    for ad in ("Journal*", "Last-Session*", "Threads*"):
        assert any(k.endswith(f"{ci.COMPANION_KLASORU}/{ad})") for k in deny), ad
    assert any("derslik.db" in k for k in deny)
    p = c["ayar"]["permissions"]
    # guvenlik 8: internet izni (allow) varsa kapi kancasi ZORUNLU, yoksa hook'lar kapali
    assert c["ayar"]["disableAllHooks"] is (not p.get("allow"))
    if p.get("allow"):
        assert ci.kanca_dogrula(c["ayar"]["hooks"])
    assert p["defaultMode"] == "default" and p["blockReadsOutsideWorkingDirectories"] is True
    a = c["args"]
    assert _deger(a, "--permission-mode") == "manual"
    assert {"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "PowerShell"} <= set(_deger(a, "--disallowedTools").split(","))
    for y in ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "bypassPermissions"):
        assert y not in a
    assert "--allowedTools" not in a and "--strict-mcp-config" in a
    for k in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
        assert k not in c["ortam"]


# ============================================================================ link ayiklama
@pytest.mark.parametrize("url,host", [
    ("https://tr.wikipedia.org/wiki/Mol", "tr.wikipedia.org"),
    ("http://Example.COM:8080/a?b=1#c", "example.com"),
    ("https://ornek.com.", "ornek.com"),
    ("https://xn--rnek-4qa.com/x", "xn--rnek-4qa.com"),
    ("https://örnek.com/x", "xn--rnek-4qa.com"),                         # IDN -> punycode
])
def test_url_hostu_gecerli(url, host):
    assert ci.url_hostu(url) == host


@pytest.mark.parametrize("url", [
    "https://kullanici:parola@evil.com/", "https://kullanici@evil.com", "https://evil.com@good.com/",
    "ftp://ornek.com/x", "file:///C:/x", "javascript:alert(1)", "https://*.evil.com/", "https://*/",
    "https:///yol", "https://", "http://localhost/", "https://127.0.0.1/", "https://[::1]/", "https://10.0.0.1:80/",
    "https://evil_com.com/", "https://-evil.com/", "https://evil.com:99999/", "https://a..com/", "https://evil",
    "https://ev il.com/", "https://evil.com%2f@x.com/",
])
def test_url_hostu_reddeder(url):
    assert ci.url_hostu(url) is None


def test_linkleri_incele_sinir_ve_noktalama():
    m = ("Şuna bak (https://a.com/x), sonra https://b.org/y. Bir de https://A.com/z; "
         "https://c.net https://d.io ve https://user:pw@e.com")
    d = ci.linkleri_incele(m)
    assert d["alanlar"] == ["a.com", "b.org", "c.net"] and d["fazla"] == 1 and d["reddedilen"] == 1
    assert ci.linkleri_ayikla("link yok, sadece www.ornek.com") == []                # yalniz http/https
    assert ci.linkleri_ayikla(None) == []


def test_web_kapsami_modlari():
    s = ci.web_kapsami("sonnet", "bak https://a.com")
    assert s.alanlar == ("a.com",) and s.fetch and not s.search and not s.tam
    assert ci.web_kapsami("sonnet", None).fetch is False
    o = ci.web_kapsami("opus", "https://a.com")
    assert o.tam and o.fetch and o.search and o.alanlar == ()
    for bilinmeyen in ("haiku", "", None, "OPUS ", "opus; rm"):
        k = ci.web_kapsami(bilinmeyen, "https://a.com")
        assert k.model == ("opus" if bilinmeyen == "OPUS " else "sonnet")


# ============================================================================ istemci: Sonnet
def test_sonnet_link_yok_web_kapali(tmp_path):
    sahte = Sahte()
    ist = _istemci(tmp_path, sahte)
    # baglam blogundaki (istem) link kapsami GENISLETMEZ; yalniz kullanicinin mesaji sayilir
    assert ist.sor("<uygulama_verisi>https://evil.com</uygulama_verisi> soru", mesaj="Bugün ne çalışayım?").basarili
    c = sahte.cagrilar[0]
    a = c["args"]
    assert _deger(a, "--model") == "sonnet" and _deger(a, "--tools") == "Read,Grep,Glob"
    assert {"WebFetch", "WebSearch"} <= set(_deger(a, "--disallowedTools").split(","))
    assert _deger(a, "--max-turns") == "4" and c["zaman_asimi"] == 90
    assert "allow" not in c["ayar"]["permissions"]
    assert {"WebFetch", "WebSearch"} <= set(c["ayar"]["permissions"]["deny"])
    assert c["ortam"]["CLAUDE_CODE_DISABLE_WEB_FETCH"] == "1"
    assert c["girdi"].startswith("<uygulama_verisi>")
    _sabitler_tamam(c)
    ci.komutu_dogrula(a, c["ayar"])


def test_sonnet_tek_link_yalniz_o_alan(tmp_path):
    sahte = Sahte()
    ist = _istemci(tmp_path, sahte)
    mesaj = "Şu konuyu özetler misin: https://tr.wikipedia.org/wiki/Mol_(birim)?x=1."
    assert ist.sor("istem", mesaj=mesaj).basarili
    c = sahte.cagrilar[0]
    a = c["args"]
    assert _deger(a, "--model") == "sonnet" and _deger(a, "--tools") == "Read,Grep,Glob,WebFetch"
    yasak = set(_deger(a, "--disallowedTools").split(","))
    assert "WebSearch" in yasak and "WebFetch" not in yasak
    izin = c["ayar"]["permissions"]
    assert izin["allow"] == ["WebFetch(domain:tr.wikipedia.org)"]
    assert "WebSearch" in izin["deny"] and "WebFetch" not in izin["deny"]
    assert "CLAUDE_CODE_DISABLE_WEB_FETCH" not in c["ortam"]
    assert _deger(a, "--max-turns") == "8" and c["zaman_asimi"] == 180
    assert ist.son_kapsam.alanlar == ("tr.wikipedia.org",)
    _sabitler_tamam(c)
    # sonraki mesajda link yoksa izin geri alinir (her istekte yeniden uretilir)
    ist.sor("istem", mesaj="teşekkürler")
    c2 = sahte.cagrilar[1]
    assert "allow" not in c2["ayar"]["permissions"] and "WebFetch" in c2["ayar"]["permissions"]["deny"]


def test_sonnet_kotu_linkler_izin_vermez(tmp_path):
    sahte = Sahte()
    ist = _istemci(tmp_path, sahte)
    ist.sor("istem", mesaj="https://u:p@evil.com/ http://localhost/ https://127.0.0.1/ ftp://x.com https://*.evil.com/")
    c = sahte.cagrilar[0]
    assert "allow" not in c["ayar"]["permissions"] and "WebFetch" in c["ayar"]["permissions"]["deny"]
    assert _deger(c["args"], "--tools") == "Read,Grep,Glob"
    # en fazla MAX_LINK farkli alan
    ist.sor("istem", mesaj=" ".join(f"https://site{i}.com/a" for i in range(6)))
    izin = sahte.cagrilar[1]["ayar"]["permissions"]["allow"]
    assert izin == [f"WebFetch(domain:site{i}.com)" for i in range(ci.MAX_LINK)]


# ============================================================================ istemci: Opus
def test_opus_tam_web(tmp_path):
    sahte = Sahte()
    kayit = {}
    ist = _istemci(tmp_path, sahte, mod_ayari=lambda: kayit.get("mod", "dusuk"),
                   mod_kaydet=lambda m: kayit.__setitem__("mod", m))
    assert ist.model() == "sonnet"
    ist.mod_ayarla("yuksek")
    assert kayit == {"mod": "yuksek"} and ist.model() == "opus"
    with pytest.raises(ValueError):
        ist.mod_ayarla("haiku")
    assert ist.sor("istem", mesaj="TYT paragraf taktikleri neler?").basarili
    c = sahte.cagrilar[0]
    a = c["args"]
    assert _deger(a, "--model") == "opus" and _deger(a, "--tools") == "Read,Grep,Glob,WebFetch,WebSearch"
    yasak = set(_deger(a, "--disallowedTools").split(","))
    assert not yasak & {"WebFetch", "WebSearch"}
    izin = c["ayar"]["permissions"]
    assert izin["allow"] == ["WebFetch", "WebSearch"]
    assert not {"WebFetch", "WebSearch"} & set(izin["deny"])
    assert "CLAUDE_CODE_DISABLE_WEB_FETCH" not in c["ortam"]
    assert c["zaman_asimi"] == 180
    _sabitler_tamam(c)
    # --add-dir kapsami degismez
    i = a.index("--add-dir")
    assert [os.path.basename(x) for x in a[i + 1:i + 3]] == ["ders-takip", ci.COMPANION_KLASORU]


# ============================================================================ dogrulama: Sonnet'te web acilamaz
def test_dogrulama_sonnet_web_yasak():
    taban = ci.komut_olustur(EXE)                                           # Sonnet, link yok
    k = list(taban)
    k[k.index("--tools") + 1] = "Read,Grep,Glob,WebSearch"
    with pytest.raises(ValueError):
        ci.komutu_dogrula(k)
    k = list(taban)
    k[k.index("--disallowedTools") + 1] = ",".join(ci.YASAKLI_ARACLAR + ("WebFetch",))      # WebSearch yasaktan cikti
    with pytest.raises(ValueError):
        ci.komutu_dogrula(k)
    for kural in ("WebFetch", "WebSearch", "WebFetch(domain:*)", "WebFetch(domain:*.com)", "WebSearch(x)",
                  "WebFetch(domain:localhost)"):
        with pytest.raises(ValueError):
            ci.komutu_dogrula(taban + ["--allowedTools", kural])
    for model in ("haiku", "fable", "claude-opus-4"):
        k = list(taban)
        k[k.index("--model") + 1] = model
        with pytest.raises(ValueError):
            ci.komutu_dogrula(k)
    # Sonnet'te WebFetch acik ama ayarda alan adi kurali yok -> kisitsiz WebFetch: hata
    tek = ci.WebKapsami("sonnet", ("a.com",))
    k = ci.komut_olustur(EXE, kapsam=tek)
    with pytest.raises(ValueError):
        ci.komutu_dogrula(k, ci.ayar_icerigi(kapsam=ci.WebKapsami()) | {"permissions": {
            **ci.ayar_icerigi(kapsam=ci.WebKapsami())["permissions"],
            "deny": [d for d in ci.ayar_icerigi(kapsam=ci.WebKapsami())["permissions"]["deny"] if d != "WebFetch"]}})
    kancasiz = ci.ayar_icerigi(kapsam=tek, kanca=KANCA)
    del kancasiz["hooks"]
    kancasiz["disableAllHooks"] = True
    with pytest.raises(ValueError):
        ci.komutu_dogrula(k, kancasiz)                                     # internet acik, kanca yok (guvenlik 8)
    ci.komutu_dogrula(k, ci.ayar_icerigi(kapsam=tek, kanca=KANCA))         # dogru eslesme gecer
    # Opus komutu + Sonnet ayari (WebSearch deny) gecerli ama Sonnet komutu + Opus ayari GECMEZ
    with pytest.raises(ValueError):
        ci.komutu_dogrula(taban, ci.ayar_icerigi(kapsam=ci.WebKapsami("opus"), kanca=KANCA))


def test_ayari_dogrula_kurallari():
    s = ci.ayar_icerigi(kapsam=ci.WebKapsami("sonnet", ("a.com",)), kanca=KANCA)
    assert ci.ayari_dogrula(s, "sonnet")
    o = ci.ayar_icerigi(kapsam=ci.WebKapsami("opus"), kanca=KANCA)
    assert ci.ayari_dogrula(o, "opus")
    with pytest.raises(ValueError):
        ci.ayari_dogrula(o, "sonnet")                                       # Sonnet'te kisitsiz web
    for kotu_allow in (["WebSearch"], ["WebFetch"], ["Read"], ["Bash(*)"], ["WebFetch(domain:*)"],
                       ["WebFetch(domain:*.a.com)"], ["WebFetch(domain:a.com) "]):
        v = json.loads(json.dumps(s))
        v["permissions"]["allow"] = kotu_allow
        with pytest.raises(ValueError):
            ci.ayari_dogrula(v, "sonnet")
    for bozuk in ({"defaultMode": "bypassPermissions"}, {"blockReadsOutsideWorkingDirectories": False},
                  {"additionalDirectories": ["C:\\"]}):
        v = json.loads(json.dumps(o))
        v["permissions"].update(bozuk)
        with pytest.raises(ValueError):
            ci.ayari_dogrula(v, "opus")
    v = json.loads(json.dumps(o))
    v["permissions"]["deny"].remove("Bash")
    with pytest.raises(ValueError):
        ci.ayari_dogrula(v, "opus")
    v = json.loads(json.dumps(o))
    del v["hooks"]
    with pytest.raises(ValueError):
        ci.ayari_dogrula(v, "opus")                                         # hook acik ama kapi kancasi yok
    v["disableAllHooks"] = True
    with pytest.raises(ValueError):
        ci.ayari_dogrula(v, "opus")                                         # internet acik, kanca yok (guvenlik 8)


# ============================================================================ kisisel notlar
def test_kisisel_izin_acik_kapali(tmp_path):
    for acik in (False, True):
        sahte = Sahte()
        ist = _istemci(tmp_path, sahte, kisisel_okuma=lambda acik=acik: acik)
        ist.sor("istem", mesaj="x")
        deny = sahte.cagrilar[0]["ayar"]["permissions"]["deny"]
        kisisel = [k for k in deny if k.endswith("*_kisisel.md)")]
        assert bool(kisisel) is (not acik)
        _sabitler_tamam(sahte.cagrilar[0])                                  # Journal/Threads/Last-Session hep kapali
    sahte = Sahte()
    ist = _istemci(tmp_path, sahte, kisisel_okuma=lambda: 1 / 0)          # okunamazsa kapali
    ist.sor("istem")
    assert any(k.endswith("*_kisisel.md)") for k in sahte.cagrilar[0]["ayar"]["permissions"]["deny"])


@pytest.fixture
def servis(tmp_path):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 20, 0, 0, tzinfo=TZ))
    s = ServiceContainer(db, clock)
    (tmp_path / "Beyin" / ".obsidian").mkdir(parents=True)
    s.settings.set("eklenti.koc.beyin_yol", str(tmp_path / "Beyin"))
    return s


def test_eklenti_kisisel_izin_yoksa_ayar_acik_olsa_da_kapali(servis, monkeypatch, tmp_path):
    from eklentiler.koc import oneri_kutusu
    monkeypatch.setattr(oneri_kutusu, "ONERI_KOKU", tmp_path / "oneriler")
    y = ey.EklentiYukleyici(ayarlar=servis.settings, yol=oy.varsayilan())
    y.tara()
    y.etkinlestir("koc")
    y.zorunlu_izinleri_onayla("koc")                                        # kisisel_notlar ONAYSIZ
    try:
        assert y.yukle("koc", DurumAPI(servis), servis.db).durum == ey.YUKLENDI, y.bilgiler["koc"].hata
        servis.settings.set("eklenti.koc.beyin_kisisel_notlar", True)
        ist = y.servisler.al("koc.istemci")
        assert not ist.kisisel_acik_mi()
    finally:
        y.kaldir_hepsi()


# ============================================================================ sayfa: model secici
def _bekle(sayfa, app):
    for _ in range(200):
        app.processEvents()
        if sayfa._is is None:
            app.processEvents()
            return
        sayfa._is.wait(50)
    raise AssertionError("istek bitmedi")


def test_sayfa_model_secici_ve_link(app, tmp_path):
    from eklentiler.koc import sayfa as sf
    sahte = Sahte()
    kayit = {}
    ist = _istemci(tmp_path, sahte, mod_ayari=lambda: kayit.get("mod", "dusuk"),
                   mod_kaydet=lambda m: kayit.__setitem__("mod", m), altyazi_getirici=lambda m: None)
    p = sf.KocSayfasi(ist, lambda m: "istem:" + m, lambda o, m: None)
    try:
        assert [p.cmb_model.itemText(i) for i in range(p.cmb_model.count())] == ["Düşük", "Yüksek"]
        assert p.secili_mod() == "dusuk" and p.lbl_model.text().startswith("Düşük:")
        assert p.lbl_uyari.isHidden()                                       # pahali uyarisi yalniz Yuksek'te
        assert "ayrı bir profil" in sf.YUKSEK_UYARISI                         # profil uyarisi Yuksek uyarisinda
        # Sonnet: mesajdaki link -> yalniz o alan
        assert p.gonder("Bunu açıklar mısın https://ornek.com/ders ve https://u:p@kotu.com")
        assert not p.cmb_model.isEnabled()                                  # istek surerken secim kilitli
        _bekle(p, app)
        assert p.cmb_model.isEnabled()
        c = sahte.cagrilar[0]
        assert c["ayar"]["permissions"]["allow"] == ["WebFetch(domain:ornek.com)"]
        assert c["girdi"].startswith("istem:")
        assert any(k == "not" and "1 link açılamaz" in m for k, m in p.balonlar)
        # Yuksek'e gec: ayar saklanir, etiket ve pahali uyarisi degisir
        p.cmb_model.setCurrentIndex(1)
        assert kayit["mod"] == "yuksek" and ist.model() == "opus"
        assert p.lbl_model.text().startswith("Yüksek:") and not p.lbl_uyari.isHidden()
        assert "pahalıdır" in p.lbl_uyari.text() and "iki Opus" in p.lbl_uyari.text()
        p.gonder("Paragraf taktikleri neler?")
        _bekle(p, app)
        c = sahte.cagrilar[1]
        assert _deger(c["args"], "--model") == "opus" and c["ayar"]["permissions"]["allow"] == ["WebFetch", "WebSearch"]
        # yeni sayfa kayitli secimi gosterir
        p2 = sf.KocSayfasi(ist, lambda m: m, lambda o, m: None)
        assert p2.secili_mod() == "yuksek"
        p2.close()
    finally:
        p.close()


def test_sayfa_model_kaydedilemezse_eski_secime_doner(app, tmp_path):
    from eklentiler.koc import sayfa as sf

    def bozuk(m):
        raise OSError("disk dolu")
    ist = _istemci(tmp_path, Sahte(), mod_kaydet=bozuk)
    p = sf.KocSayfasi(ist, lambda m: m, lambda o, m: None)
    try:
        p.cmb_model.setCurrentIndex(1)
        assert p.balonlar[-1][0] == "hata" and "Mod seçimi kaydedilemedi" in p.balonlar[-1][1]
        assert p.secili_mod() == "dusuk"
    finally:
        p.close()


def test_hakkinda_sayfadan_kalkti(app, tmp_path):
    """Kullanici karariyla: sohbet sayfasinda Hakkinda satiri / ipucu yok (baska yere de tasinmadi)."""
    from eklentiler.koc import sayfa as sf
    ist = _istemci(tmp_path, Sahte())
    p = sf.KocSayfasi(ist, lambda m: m, lambda o, m: None, hakkinda_ayari=lambda: False,
                      hakkinda_kaydet=lambda v: None)                       # eski parametreler kabul edilir
    try:
        assert not hasattr(sf, "HAKKINDA_METNI") and not hasattr(sf, "HAKKINDA_AYRINTI")
        for ad in ("lbl_hakkinda", "btn_hakkinda", "lbl_ayrinti"):
            assert not hasattr(p, ad), ad
        assert not p.findChildren(QLabel, "kocHakkinda")
    finally:
        p.close()
