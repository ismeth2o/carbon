"""Tur 3 esitleme incelemesi B2 + B9 (kimlik.Dogrulayici; gercek sunucuya karsi /tmp/r3-esitleme/poc1.py'nin ikinci yarisi).

B2: pencere disi (bayat) yeniden oynatma eskiden hata sayilmiyordu: yakalanmis bir esli istek sinirsiz kez gonderilip her
seferinde sifresiz {"hata": "saat"} aliyor, IP kilidi hic calismiyordu ve saldirgan anahtarin hala gecerli olup olmadigini
bedavaya ogreniyordu. Artik ayni nonce'un ikinci SAAT'i ve IP basina dakikada SAAT_SINIRI'ndan fazlasi hata sayilir.
B9: hata tablosu (256 IP) doluyken tabloda olmayan IP'ler ortak kovanin kilidine tabi degildi.

Linux'ta (CNG yok) saf Python AES-GCM kurulur (araclar/saldiri/yerel_kripto; Windows'ta etkisiz)."""
import hashlib

from araclar.saldiri import yerel_kripto as yk
from araclar.saldiri.ortam import Ortam
from eklentiler.telefon_esitleme import kimlik as km

yk.kur()

ANAHTAR = hashlib.sha384(b"tur3-kimlik").digest()
T0 = 1_800_000_000
IP = "192.168.1.9"


class Saat:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _dog():
    s = Saat(T0)
    d = km.Dogrulayici(saat=s)
    d.anahtar_ayarla(ANAHTAR)
    s.t = T0 + 600
    return d, s


# ------------------------------------------------------------------ B2
def test_b2_ayni_bayat_istek_ikinci_kez_saat_almaz_ve_kilide_sayilir():
    d, s = _dog()
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t - 120)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.SAAT          # ilk kez: telefon teshis edebilsin
    sonuclar = [d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] for _ in range(km.HATA_SINIRI + 2)]
    assert km.SAAT not in sonuclar                                            # anahtar gecerliligi bir daha sizmaz
    assert sonuclar[:km.HATA_SINIRI] == [km.RED] * km.HATA_SINIRI and sonuclar[-1] == km.KILITLI
    assert d.kilitli_mi(IP)


def test_b2_pencere_icinde_kabul_edilmis_istegin_bayat_tekrari_hata():
    """Saldirganin yakaladigi istek once (pencere icinde) kabul edildi; 61 sn sonra tekrari 'saat' degil hata alir."""
    d, s = _dog()
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.TAMAM
    s.t += 61
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.RED


def test_b2_farkli_noncelu_bayat_istek_selinde_dakikada_en_cok_sinir_kadar_saat():
    d, s = _dog()
    sonuclar = []
    for _ in range(km.SAAT_SINIRI + km.HATA_SINIRI + 2):
        b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t - 3600)
        sonuclar.append(d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0])
    assert sonuclar.count(km.SAAT) == km.SAAT_SINIRI
    assert sonuclar[-1] == km.KILITLI and d.kilitli_mi(IP)


def test_b2_saat_nonce_defteri_sinirli():
    d, s = _dog()
    d._saat_nonceleri = {f"{i:032x}": s.t for i in range(km.EN_FAZLA_SAAT_NONCE)}   # dolu (hepsi taze)
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t - 3600)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.RED                # dolu: bilgi verilmez
    s.t += km.SAAT_NONCE_SURESI_SN + 1                                               # eskiler temizlenir
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t - 3600)
    assert d.dogrula("GET", "/v2/durum", b, g, ip=IP)[0] == km.SAAT


def test_b2_gercek_sunucu_bayat_tekrar_kilitlenir_ve_govde_bos():
    """poc1.py (2): ayni bayat istek 60 kez. Eskiden hepsi 401 + {"hata":"saat"} ve kilit yoktu."""
    with Ortam() as o:
        o.eslestir()
        b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat() - 120)
        cevaplar = [o.gonder("GET", "/v2/durum", b, g) for _ in range(60)]
        assert cevaplar[0][0] == 401 and b'"saat"' in cevaplar[0][2]
        assert all(b'"saat"' not in c[2] for c in cevaplar[1:])
        assert {c[0] for c in cevaplar[1:]} == {401, 429}
        assert o.d.dogrulayici.kilitli_mi("127.0.0.1")


# ------------------------------------------------------------------ B9
def test_b9_tablo_doluyken_tabloda_olmayan_ip_ortak_kilide_tabi():
    d, s = _dog()
    yabanci = hashlib.sha384(b"yabanci").digest()
    for i in range(km.EN_FAZLA_IP):                         # tabloyu taze hatalarla doldur
        b, g = km.istek_hazirla(yabanci, "GET", "/v2/durum", zaman=s.t)
        d.dogrula("GET", "/v2/durum", b, g, ip=f"10.0.{i // 250}.{i % 250 + 1}")
    sonuc = []
    for i in range(km.HATA_SINIRI + 2):                     # her istek YENI bir IP'den (tabloya giremez -> "*")
        b, g = km.istek_hazirla(yabanci, "GET", "/v2/durum", zaman=s.t)
        sonuc.append(d.dogrula("GET", "/v2/durum", b, g, ip=f"10.9.0.{i + 1}")[0])
    assert sonuc[-1] == km.KILITLI                          # eskiden hep RED (kilit "*"'ta, aranan IP'de degil)
    assert d.kilitli_mi("10.9.9.9")                         # hic gorulmemis IP de kilitli
    assert not d.kilitli_mi("10.0.0.1")                     # tablodaki IP kendi kaydina bakar
    # Esli telefon kilitli ortak kovadan da calismaya devam eder (yalniz esli anahtar denenir).
    b, g = km.istek_hazirla(ANAHTAR, "GET", "/v2/durum", zaman=s.t)
    assert d.dogrula("GET", "/v2/durum", b, g, ip="10.9.9.9")[0] == km.TAMAM


def test_b9_tablo_bayatlayinca_yeni_ip_ortak_kilitten_kurtulur():
    d, s = _dog()
    yabanci = hashlib.sha384(b"yabanci").digest()
    for i in range(km.EN_FAZLA_IP + km.HATA_SINIRI + 1):
        b, g = km.istek_hazirla(yabanci, "GET", "/v2/durum", zaman=s.t)
        d.dogrula("GET", "/v2/durum", b, g, ip=f"10.{i // 60000}.{(i // 250) % 240}.{i % 250 + 1}")
    assert d.kilitli_mi("10.9.9.9")
    s.t += km.KILIT_SURESI_SN + km.HATA_PENCERESI_SN + 1       # kilit ve hatalar bayatladi: tablo budanir
    assert not d.kilitli_mi("10.9.9.9")


# ------------------------------------------------------------------ B8 (esli kesif; ag duzeyi: test_telefon_esitleme.py)
def test_b8_esli_kesif_ortak_vektor():
    """Telefon (KriptoV2.esliKesifIstegi / esliKesifCevapEtiketi) ile ortak vektor."""
    import json
    from pathlib import Path
    v = json.loads((Path(__file__).parent / "vektorler" / "kripto_v2.json").read_text(encoding="utf-8"))
    kok = bytes.fromhex(v["hibrit_eslestirme"]["K_kok"])
    e = v["esli_kesif"]
    assert km.kesif_anahtari(kok).hex() == e["K_kesif"]
    assert km.esli_kesif_istegi(kok, zaman=e["zaman"], nonce=e["nonce"]).decode() == e["istek"]
    assert km.kesif_cevap_etiketi(kok, e["nonce"], e["ip"], e["port"]) == e["cevap_etiketi"]


def test_b8_kesif_dogrula_esli_ve_onceki_kabul_tekrar_bayat_yabanci_red():
    d, s = _dog()
    onceki = hashlib.sha384(b"onceki").digest()
    d.onceki_ayarla(onceki, s.t + 3600)
    for kok in (ANAHTAR, onceki):
        z, n, e = km.esli_kesif_istegini_coz(km.esli_kesif_istegi(kok, zaman=s.t))
        assert d.kesif_dogrula(z, n, e) == kok
        assert d.kesif_dogrula(z, n, e) is None                                  # ayni nonce: tekrar
    z, n, e = km.esli_kesif_istegini_coz(km.esli_kesif_istegi(ANAHTAR, zaman=s.t - km.ZAMAN_PAYI_SN - 1))
    assert d.kesif_dogrula(z, n, e) is None                                      # bayat
    z, n, e = km.esli_kesif_istegini_coz(km.esli_kesif_istegi(hashlib.sha384(b"x").digest(), zaman=s.t))
    assert d.kesif_dogrula(z, n, e) is None                                      # anahtari bilmeyen
    assert not d.kilitli_mi(IP)                                                  # hata sayilmaz (UDP taklit edilir)


def test_b8_kesif_istegi_bicim_denetimi():
    gecerli = km.esli_kesif_istegi(ANAHTAR, zaman=T0)
    assert km.esli_kesif_istegini_coz(gecerli) is not None
    for bozuk in (b"OPUS?v2", b"OPUS?v2 1 2 3", gecerli + b" x", gecerli.replace(b"OPUS?v2", b"OPUS?v1"),
                  gecerli.upper(), b"\xff" * 84):
        assert km.esli_kesif_istegini_coz(bozuk) is None


# ------------------------------------------------------------------ poc2: yuva tuketme (sorun bulunmadi; kalici gozlem)
def test_poc2_yarim_baglanti_saldirisinda_yabanci_ve_esli_telefon_cevap_alir():
    """/tmp/r3-esitleme/poc2.py: 4 saldirgan IP x 3 yarim baglanti (kesildikce yeniden acar) surerken hem yeni bir IP'nin
    basit istegi hem eslesmis telefonun muhurlu istegi cevap almali (yuva tuketme tutmamali)."""
    import socket
    import threading
    import time
    with Ortam() as o:
        o.eslestir(kaynak="127.0.0.50")
        dur = threading.Event()

        def saldirgan(ip):
            while not dur.is_set():
                try:
                    s = socket.create_connection((o.adres, o.port), timeout=5, source_address=(ip, 0))
                    s.sendall(b"GET /v2/durum HTTP/1.1\r\n")
                    while not dur.is_set():
                        s.sendall(b"X-a: b\r\n")
                        time.sleep(0.3)
                except OSError:
                    pass

        th = [threading.Thread(target=saldirgan, args=(f"127.0.0.{i}",), daemon=True) for i in range(2, 6) for _ in range(3)]
        for t in th:
            t.start()
        try:
            time.sleep(1.5)
            yabanci = sum(o.gonder("GET", "/v2/durum", {}, kaynak="127.0.0.9", zaman_asimi=10)[0] is not None
                          for _ in range(5))
            esli = sum(o.muhurlu("GET", "/v2/durum", kaynak="127.0.0.50")[0] == 200 for _ in range(5))
        finally:
            dur.set()
            for t in th:
                t.join(6)
        assert yabanci == 5 and esli == 5
