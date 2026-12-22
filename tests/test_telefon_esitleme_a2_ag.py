"""Duzeltme asamasi 2 (esitleme): ag duzeyi ust veri sizintisi (bulgu 6) ve kesif cevabi (bulgu 9). Gercek sunucu,
gercek denetleyici, gecici veritabani (araclar/saldiri/ortam.Ortam; yalniz 127.0.0.1)."""
import json
import time

import pytest

from araclar.saldiri.ortam import Ortam
from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


class _Motor:
    def __init__(self, aktif, neden="elle"):
        self.aktif, self.neden = aktif, neden

    def paylasim_ozeti(self):
        return {"aktif": self.aktif, "liste": [{"ad": "YouTube", "alanlar": ["youtube.com"], "grup": None}],
                "gruplar": [], "surum": 4,
                "nedenler": [{"kaynak": self.neden, "ad": "Elle engel"}] if self.aktif else [],
                "bitis_zamani": time.time() + 1500 if self.aktif else None}


def _ham(o, metot, yol, nesne=None):
    b, g = km.istek_hazirla(o.kok, metot, yol, nesne, zaman=o.saat())
    durum, cb, veri = o.gonder(metot, yol, b, g)
    duz = km.cevap_ac(o.kok, metot, yol, durum, b[km.BASLIK_NONCE], cb, veri, simdi=o.saat())
    return durum, len(veri), json.loads(duz)


def test_engel_cevabinin_boyu_engelin_acik_olup_olmadigini_gostermez(o):
    o.s.servis.engel_f = lambda: _Motor(False)
    d1, n1, c1 = _ham(o, "GET", "/v2/engel")
    o.s.servis.engel_f = lambda: _Motor(True)
    d2, n2, c2 = _ham(o, "GET", "/v2/engel")
    assert (d1, d2) == (200, 200) and c1["etkin"] is False and c2["etkin"] is True and c2["neden"] == "elle"
    assert n1 == n2                                                           # eskiden boyutlar farkliydi


@pytest.mark.parametrize("yol,metot,nesne", [("/v2/engel", "GET", None), ("/v2/durum", "GET", None),
                                              ("/v2/yok", "GET", None), ("/v2/elle-engel", "POST", {"islem": "x"}),
                                              ("/v2/oturumlar", "POST", {"oturumlar": []})])
def test_her_muhurlu_json_cevabi_kovaya_doldurulur(o, yol, metot, nesne):
    durum, n, _c = _ham(o, metot, yol, nesne)
    assert (n - km.MUHUR_EN_KISA) % ag.DURUM_DOLGU_KOVA == 0, (yol, durum, n)


def test_dolgu_json_okunurlugunu_bozmaz():
    for veri in (b'{"a":1}', b"[]", "{\"ş\":\"ğ\"}".encode()):
        d = ag.durum_dolgusu(veri)
        assert len(d) % ag.DURUM_DOLGU_KOVA == 0 and json.loads(d) == json.loads(veri)


# ---------------------------------------------------------------- bulgu 7: ag profili okunamama toleransi + onbellek
from eklentiler.site_engeli import dns_sunucu as dns  # noqa: E402


def test_esitleme_sunucusu_tek_okunamamada_kapanmaz_kesin_genelde_hemen_kapanir(o):
    from araclar.saldiri.ortam import dn
    durum = {"p": dns.PROFIL_OZEL}
    o.d._profil_f = lambda _ip: durum["p"]
    port = o.d.port()
    assert o.d.calisiyor()
    durum["p"] = None                                                         # gecici COM hatasi
    for _ in range(dns.PROFIL_TOLERANS - 1):
        o.d.denetle()
        assert o.d.calisiyor() and o.d.port() == port and o.d.hata is None
    assert o.muhurlu("GET", "/v2/durum")[0] == 200                           # suren esitleme kesilmedi
    o.d.denetle()                                                             # art arda TOLERANS kez: kapanir
    assert not o.d.calisiyor() and o.d.hata == dn.HATA_PROFIL
    durum["p"] = dns.PROFIL_OZEL
    o.d.denetle()
    assert o.d.calisiyor()
    durum["p"] = None
    o.d.denetle()                                                             # sayac OZEL'de sifirlandi
    durum["p"] = dns.PROFIL_OZEL
    o.d.denetle()
    durum["p"] = None
    for _ in range(dns.PROFIL_TOLERANS - 1):
        o.d.denetle()
        assert o.d.calisiyor()
    durum["p"] = dns.PROFIL_GENEL                                             # kesin "Genel": hemen
    o.d.denetle()
    assert not o.d.calisiyor() and o.d.hata == dn.HATA_GENEL


def test_wifi_engeli_dns_tek_okunamamada_kapanmaz():
    import ipaddress

    class Ayar(dict):
        def get(self, k, v=None):
            return super().get(k, v)

        def set(self, k, v):
            self[k] = v
    durum = {"p": dns.PROFIL_OZEL}
    t = dns.TelefonDns(Ayar({dns.AYAR: True}), lambda: {}, port=0, adres="127.0.0.1", ip_f=lambda: "192.168.1.20",
                       ust_f=lambda _ip: ["127.0.0.1"], ag_f=lambda ip: ipaddress.ip_network(f"{ip}/24", strict=False),
                       profil_f=lambda _ip: durum["p"])
    try:
        assert t.baslat() and t.calisiyor()
        sunucu = t.sunucu
        durum["p"] = None
        for _ in range(dns.PROFIL_TOLERANS - 1):
            t.denetle()
            assert t.calisiyor() and t.sunucu is sunucu
        t.denetle()
        assert not t.calisiyor() and t.hata == dns.HATA_PROFIL
        durum["p"] = dns.PROFIL_OZEL
        t.denetle()
        durum["p"] = dns.PROFIL_GENEL
        t.denetle()
        assert not t.calisiyor() and t.hata == dns.HATA_GENEL
    finally:
        t.durdur()


def test_ag_bilgisi_onbellegi_ayni_turda_tek_sorgu_okunamayan_saklanmaz(monkeypatch):
    dns.onbellegi_temizle()
    cagri = {"profil": 0, "arayuz": 0}
    sonuc = {"profil": dns.PROFIL_OZEL}

    def profil_oku(ip):
        cagri["profil"] += 1
        return sonuc["profil"]

    def arayuz_oku(ip):
        cagri["arayuz"] += 1
        return ("{GUID}", "255.255.255.0")
    monkeypatch.setattr(dns, "_ag_profili_oku", profil_oku)
    monkeypatch.setattr(dns, "_arayuz_bilgisi_oku", arayuz_oku)
    try:
        assert dns.ag_profili("192.168.1.20") == dns.PROFIL_OZEL
        assert dns.ag_profili("192.168.1.20") == dns.PROFIL_OZEL                # ikinci eklenti ayni turda
        assert cagri["profil"] == 1
        assert str(dns.yerel_ag("192.168.1.20")) == "192.168.1.0/24" and dns.yerel_ag("192.168.1.20") is not None
        assert cagri["arayuz"] == 1                                         # kayit defteri bir kez
        assert dns.ag_profili("192.168.1.21") == dns.PROFIL_OZEL and cagri["profil"] == 2   # baska IP ayri
        dns.onbellegi_temizle()
        sonuc["profil"] = None
        assert dns.ag_profili("192.168.1.20") is None and dns.ag_profili("192.168.1.20") is None
        assert cagri["profil"] == 4                                         # okunamayan saklanmaz: yeniden denenir
    finally:
        dns.onbellegi_temizle()


def test_onbellek_suresi_dolunca_yeniden_okunur():
    t = [100.0]
    n = [0]

    def f(_ip):
        n[0] += 1
        return n[0]
    dns.onbellegi_temizle()
    try:
        assert dns._onbellekli("x", "1.2.3.4", 5, f, saat=lambda: t[0]) == 1
        t[0] += 4.9
        assert dns._onbellekli("x", "1.2.3.4", 5, f, saat=lambda: t[0]) == 1
        t[0] += 0.2
        assert dns._onbellekli("x", "1.2.3.4", 5, f, saat=lambda: t[0]) == 2
    finally:
        dns.onbellegi_temizle()


# ---------------------------------------------------------------- bulgu 9: kesif cevabi
def _kesif(o, istek=b"OPUS?v2", bekle=2.0):
    """Kesif cevabi | None (cevap yok)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(bekle)
    try:
        s.sendto(istek, ("127.0.0.1", o.kesif_port))
        return s.recvfrom(256)[0].decode()
    except socket.timeout:
        return None
    finally:
        s.close()


def test_kesif_etiketi_yalniz_eslestirme_kodu_acikken_ve_kodla_dogrulanir(o):
    assert _kesif(o, bekle=0.6) is None                                       # esli, kod yok: cevap yok (tur 3 B8)
    kod = o.kod_al()
    cevap = _kesif(o).split(" ")
    ka = km.kod_anahtari(kod)
    assert cevap[:2] == ["OPUS!v2", str(o.port)] and cevap[2] == km.kesif_etiketi(ka, "127.0.0.1", o.port)
    assert km.kesif_etiketi(ka, "127.0.0.2", o.port) != cevap[2]              # baska IP'ye tasinamaz
    assert km.kesif_etiketi(ka, "127.0.0.1", o.port + 1) != cevap[2]          # baska kapiya
    assert km.kesif_etiketi(km.kod_anahtari(km.kod_uret()), "127.0.0.1", o.port) != cevap[2]
    o.d.eslestirme_iptal()
    assert _kesif(o, bekle=0.6) is None
    esli = _kesif(o, km.esli_kesif_istegi(o.kok, zaman=o.saat()))             # esli telefonun HMAC'li yeniden kesfi
    assert esli is not None and esli.split(" ")[:2] == ["OPUS!v2", str(o.port)]


def test_kesif_etiketi_ortak_vektor():
    """Telefon (KriptoV2.kesifEtiketi) ile ortak vektor: tests/vektorler/kripto_v2.json "kesif_etiketi"."""
    v = json.loads((__import__("pathlib").Path(__file__).parent / "vektorler" / "kripto_v2.json")
                   .read_text(encoding="utf-8"))["kesif_etiketi"]
    assert km.kesif_etiketi(km.kod_anahtari(v["kod"]), v["ip"], v["port"]) == v["etiket"]


def test_http_cevabinda_sunucu_adi_yok(o):
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    durum, basliklar, _ = o.gonder("GET", "/v2/durum", b, g)
    assert durum == 200 and not any(k.lower() == "server" for k in basliklar)
    durum, basliklar, _ = o.gonder("GET", "/v2/durum", {}, b"")               # dogrulanamayan istek de
    assert durum == 401 and not any(k.lower() == "server" for k in basliklar)
