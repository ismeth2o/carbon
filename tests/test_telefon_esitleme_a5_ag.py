"""Esitleme ag yuzeyi (asama 5): sirali hizli istemci, yuva tuketimi (doner baglantilar, eslestirme yuvasi), cevap
onbellegi (ayni istegin tekrari), acilis penceresi. Gercek ag.EsitlemeSunucusu yalniz 127.0.0.0/8 uzerinde."""
import http.client
import ipaddress
import socket
import threading
import time

import pytest

from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import ag_isleyici
from eklentiler.telefon_esitleme import kimlik as km

LOOP = [ipaddress.ip_network("127.0.0.0/8")]
KOK = bytes(range(48))


def _sunucu(isleyici=None, dog=None, **k):
    if dog is None:
        dog = km.Dogrulayici()
        dog.anahtar_ayarla(KOK)
    s = ag.EsitlemeSunucusu("127.0.0.1", dog, isleyici or (lambda *a: (200, {"ok": True})), LOOP,
                            portlar=tuple(range(47930, 47950)), kesif_portu=None, **k)
    s.baslat()
    return s


def _iste(port, metot="GET", yol="/v2/durum", basliklar=None, govde=b"", kaynak="127.0.0.1", zaman_asimi=5.0):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=zaman_asimi, source_address=(kaynak, 0))
    try:
        c.request(metot, yol, body=govde or None, headers=basliklar or {})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    except (OSError, http.client.HTTPException) as e:
        return None, {}, repr(e).encode()
    finally:
        c.close()


# ---------------------------------------------------------------- sirali hizli istemci
def test_cevabi_okuyup_hemen_yeni_istek_acan_istemci_kapatilmaz(monkeypatch):
    """Is parcacigi cevabi yazdiktan sonra gec kapansa da (yogun makinede zamanlama) ayni IP'nin sirali istekleri
    IP payina takilmaz: pay ve yuva cevabin ilk baytindan ONCE geri verilir. (Duzeltmeden once 3. istek cevapsiz
    kapatiliyordu; saldiri benzetiminde ara sira 'baglanti cevapsiz kapandi' olarak goruluyordu.)"""
    gercek = ag_isleyici._Isleyici.finish
    monkeypatch.setattr(ag_isleyici._Isleyici, "finish", lambda self: (time.sleep(0.3), gercek(self)))
    s = _sunucu()
    try:
        sonuc = []
        for _ in range(6):
            b, _g = km.istek_hazirla(KOK, "GET", "/v2/durum")
            sonuc.append(_iste(s.port, basliklar=b)[0])
        assert sonuc == [200] * 6
    finally:
        s.durdur()


# ---------------------------------------------------------------- yuva tuketimi
def _ham(port, veri, kaynak, zaman_asimi=5.0):
    s = socket.socket()
    s.settimeout(zaman_asimi)
    s.bind((kaynak, 0))
    try:
        s.connect(("127.0.0.1", port))
        s.sendall(veri)
        return s.recv(64)
    except OSError as e:
        return repr(e).encode()
    finally:
        s.close()


def _get_ham(kok=KOK):
    b, _g = km.istek_hazirla(kok, "GET", "/v2/durum")
    return ("GET /v2/durum HTTP/1.0\r\n" + "".join(f"{k}: {v}\r\n" for k, v in b.items()) + "\r\n").encode()


def test_doner_yarim_baglantilar_yeni_ipyi_engellemez():
    """Saldirgan 8 IP'den yarim baglantilari surekli kapatip yeniden acar (her biri 1 sn'den genc, eskiden hic
    kesilmiyordu): IP'si degismis esli telefon da, eslestirmeye gelen yeni bir IP de cevap alir. Yas IP basina olculur."""
    s = _sunucu(oncelikli_ip=lambda: "127.0.50.1")
    dur = threading.Event()

    def saldir(ip):
        acik = []
        while not dur.is_set():
            try:
                c = socket.socket()
                c.settimeout(2)
                c.bind((ip, 0))
                c.connect(("127.0.0.1", s.port))
                c.sendall(b"GET /v2/durum HTTP/1.0\r\nX-A: 1\r\n")
                acik.append(c)
            except OSError:
                pass
            if len(acik) > 6:
                for x in acik[:3]:
                    x.close()
                acik = acik[3:]
            time.sleep(0.01)
        for x in acik:
            x.close()
    isler = [threading.Thread(target=saldir, args=(f"127.0.60.{i}",), daemon=True) for i in range(1, 9)]
    for t in isler:
        t.start()
    try:
        time.sleep(1.5)
        for i in range(4):
            assert _ham(s.port, _get_ham(), f"127.0.70.{i + 1}").startswith(b"HTTP/1.0 200")   # esli, yeni IP
            assert _ham(s.port, _get_ham(bytes(48)), f"127.0.71.{i + 1}").startswith(b"HTTP/1.0 401")  # yabanci
            assert _ham(s.port, _get_ham(), "127.0.50.1").startswith(b"HTTP/1.0 200")           # son IP
    finally:
        dur.set()
        for t in isler:
            t.join(5)
        s.durdur()


@pytest.mark.parametrize("kod_acik", [True, False])
def test_eslestirme_kodu_acikken_yeni_ipye_yuva_ayrilir(kod_acik, monkeypatch):
    """Tum yuvalar taze (YARIM_ESIK_SN'den genc, kesilemez) yarim baglantilarla doluyken: kod aciksa yeni gelen IP
    ayrilmis eslestirme yuvasini alir ve cevaplanir; kod kapaliysa (ayrilmis yuva yok) beklemeden kapatilir."""
    monkeypatch.setattr(ag, "YARIM_ESIK_SN", 30.0)
    s = _sunucu(eslestirme_acik=lambda: kod_acik)
    tutulan = []
    try:
        for i in range(ag.EN_FAZLA_IS // ag.EN_FAZLA_IP_BAGLANTI):
            for _ in range(ag.EN_FAZLA_IP_BAGLANTI):
                c = socket.socket()
                c.bind((f"127.0.80.{i + 1}", 0))
                c.connect(("127.0.0.1", s.port))
                c.sendall(b"GET /v2/durum HTTP/1.0\r\n")
                tutulan.append(c)
        bas = time.monotonic()
        while s._http.aktif_sayisi() < ag.EN_FAZLA_IS and time.monotonic() - bas < 3:
            time.sleep(0.01)
        cevap = _ham(s.port, _get_ham(), "127.0.81.1")
        assert cevap.startswith(b"HTTP/1.0 200") is kod_acik, cevap
        if kod_acik:   # eslestirme yuvasi tek: ayni anda ikinci yeni IP icin yer yok, ama birinci bitince yeniden bos
            assert _ham(s.port, _get_ham(), "127.0.81.2").startswith(b"HTTP/1.0 200")
    finally:
        for c in tutulan:
            c.close()
        s.durdur()


def test_ortak_kova_kilitliyken_gecerli_kodla_imzali_eslestirme_gecer():
    """Hata tablosu (256 IP) doluyken 22 yeni IP'den birer hata ortak kovayi kilitler. Eskiden tabloda olmayan her IP'nin
    GECERLI kodla imzali eslestirme istegi de 429 aliyordu; artik tek HMAC ile sinanir ve gecer. Imzasi tutmayan istek
    ortak kovaya sayilir (kilitli kalir)."""
    t = [1000.0]
    d = km.Dogrulayici(saat=lambda: t[0])
    ka = km.kod_anahtari(km.kod_uret())
    d.bekleyen_ayarla(ka, t[0] + 300)
    for i in range(km.EN_FAZLA_IP):
        d.hata_say(f"10.1.{i // 250}.{i % 250 + 1}")
    for i in range(km.HATA_SINIRI + 2):
        d.hata_say(f"10.2.0.{i + 1}")
    assert d.kilitli_mi("10.3.0.1")                                       # ortak kova kilitli
    b, g = km.eslestirme_istegi_hazirla(ka, {"x": 1}, zaman=t[0])
    assert d.dogrula("POST", "/v2/eslestir", b, g, "10.3.0.1")[:2] == (km.TAMAM, km.BEKLEYEN)
    b, g = km.eslestirme_istegi_hazirla(km.kod_anahtari(km.kod_uret()), {"x": 1}, zaman=t[0])
    assert d.dogrula("POST", "/v2/eslestir", b, g, "10.3.0.2")[0] in (km.RED, km.KILITLI)
    assert d.kilitli_mi("10.3.0.3")


# ---------------------------------------------------------------- ayni istegin tekrari (cevap onbellegi)
class _Sayac:
    def __init__(self, gecikme=0.0):
        self.cagri, self.gecikme = [], gecikme

    def __call__(self, metot, yol, duz, tur, anahtar, ip, saat_farki):
        self.cagri.append((metot, yol, duz))
        time.sleep(self.gecikme)
        return 200, {"sira": len(self.cagri)}


def _post(port, b, g):
    return _iste(port, "POST", "/v2/takvim/acil", b, g)


def test_cevabi_kaybolan_yazmanin_ayni_baytlarla_tekrari_islemi_tekrarlamaz():
    sayac = _Sayac()
    s = _sunucu(sayac)
    try:
        b, g = km.istek_hazirla(KOK, "POST", "/v2/takvim/acil", {"gun": "2026-12-21"})
        d1, cb1, v1 = _post(s.port, b, g)
        d2, cb2, v2 = _post(s.port, b, g)                    # ilk cevap "kayboldu": ayni istek yeniden
        n = b[km.BASLIK_NONCE]
        c1 = km.cevap_ac(KOK, "POST", "/v2/takvim/acil", d1, n, cb1, v1)
        c2 = km.cevap_ac(KOK, "POST", "/v2/takvim/acil", d2, n, cb2, v2)
        assert d1 == d2 == 200 and c1 == c2 and c1 is not None and len(sayac.cagri) == 1
        assert v1 != v2                                       # yeniden muhurlendi (yeni GCM nonce'u)
        # ayni nonce, baska govde: tekrar sayilmaz, yeniden oynatma (bos 401), islem yok
        _b, g3 = km.istek_hazirla(KOK, "POST", "/v2/takvim/acil", {"gun": "2026-12-22"}, zaman=b[km.BASLIK_ZAMAN],
                                  nonce=n)
        assert _post(s.port, b, g3)[0] == 401 and len(sayac.cagri) == 1
        # GET'in tekrari onbellege girmez: yeniden oynatma
        bg, _ = km.istek_hazirla(KOK, "GET", "/v2/durum")
        assert _iste(s.port, basliklar=bg)[0] == 200 and _iste(s.port, basliklar=bg)[0] == 401
    finally:
        s.durdur()


def test_tekrar_ilk_istek_islenirken_gelirse_sonucu_bekler():
    sayac = _Sayac(gecikme=0.6)
    s = _sunucu(sayac)
    try:
        b, g = km.istek_hazirla(KOK, "POST", "/v2/takvim/acil", {"gun": "2026-12-21"})
        sonuc = {}
        ilk = threading.Thread(target=lambda: sonuc.setdefault("ilk", _post(s.port, b, g)))
        ilk.start()
        time.sleep(0.2)                                       # ilk istek isleniyor (telefon zaman asimina ugradi)
        d2, cb2, v2 = _post(s.port, b, g)
        ilk.join(5)
        n = b[km.BASLIK_NONCE]
        assert d2 == 200 and len(sayac.cagri) == 1
        assert km.cevap_ac(KOK, "POST", "/v2/takvim/acil", d2, n, cb2, v2) == \
            km.cevap_ac(KOK, "POST", "/v2/takvim/acil", *sonuc["ilk"][:1], n, *sonuc["ilk"][1:])
    finally:
        s.durdur()


def test_onbellek_sureli_ve_sinirli():
    from eklentiler.telefon_esitleme import cevap_onbellegi as co
    t = [0.0]
    o = co.CevapOnbellegi(lambda: t[0], sure=120, en_fazla=3, en_fazla_bayt=1000)
    iz = co.istek_izi("POST", "/v2/program", "1", b"x")
    o.baslat("a", iz)
    o.bitir("a", 200, b"cevap")
    assert o.bul("a", iz).bekle(0) == (200, b"cevap") and o.bul("a", b"baska") is None
    t[0] = 120
    assert o.bul("a", iz) is None                              # sure doldu
    for n in "bcde":
        o.baslat(n, iz)
        o.bitir(n, 200, b"x" * 10)
    assert len(o) <= 3 and o.bul("b", iz) is None             # en eski atildi
    o.baslat("f", iz)
    o.bitir("f", 200, b"y" * 2000)                             # bayt siniri: kendisi dahil eskiler atilir
    assert o.bul("f", iz) is None
    o.baslat("g", iz)
    o.birak("g")                                               # cevap uretilemedi: kayit yok
    assert o.bul("g", iz) is None
