"""Site engeli: telefon Wi-Fi engeli (eklentiler/site_engeli/dns_sunucu.py).

Gercek UDP sorgulari YALNIZ 127.0.0.1 uzerinde ve isletim sisteminin verdigi yuksek/rastgele kapilarda (port=0);
gercek 53 numarali kapi acilmaz, ust DNS sahte bir yerel sunucudur. Ayarlar bellekte (derslik.db'ye yazilmaz),
yardimci sahte istemcidir (hosts'a / ProgramData'ya dokunulmaz).
"""
import ipaddress
import random
import re
import socket
import struct
import threading

import pytest

from eklentiler.site_engeli import dns_sunucu as dns
from eklentiler.site_engeli import motor as mt

ZAMAN = 3.0


# ---------------------------------------------------------------- yardimcilar
def sorgu(ad, tur=1, kimlik=0x1234, bayrak=0x0100):
    soru = b"".join(bytes([len(p)]) + p.encode() for p in ad.split(".") if p) + b"\0" + struct.pack("!HH", tur, 1)
    return struct.pack("!HHHHHH", kimlik, bayrak, 1, 0, 0, 0) + soru


def cevap_coz(veri):
    """(kimlik, rcode, [(tur, ttl, rdata)]) - testteki basit cevaplar icin (soru tek, cevap adlari isaretci)."""
    kimlik, bayrak, qd, an = struct.unpack("!HHHH", veri[:8])
    i = dns._ad_atla(veri, 12) + 4
    kayitlar = []
    for _ in range(an):
        i = dns._ad_atla(veri, i)
        tur, _s, ttl, n = struct.unpack("!HHIH", veri[i:i + 10])
        kayitlar.append((tur, ttl, veri[i + 10:i + 10 + n]))
        i += 10 + n
    return kimlik, bayrak & 0xF, kayitlar


class SahteUst:
    """Sahte ust DNS: her soruya A 1.2.3.4 TTL 300 ile cevap verir (sessiz=True ise hic cevap vermez)."""

    def __init__(self, sessiz=False):
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind(("127.0.0.1", 0))
        self.s.settimeout(0.2)
        self.port = self.s.getsockname()[1]
        self.sessiz = sessiz
        self.gelen = []
        self._dur = threading.Event()
        self.t = threading.Thread(target=self._calis, daemon=True)
        self.t.start()

    def _calis(self):
        while not self._dur.is_set():
            try:
                veri, adr = self.s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            self.gelen.append(veri)
            if self.sessiz:
                continue
            q = dns._ad_atla(veri, 12) + 4
            kayit = struct.pack("!HHHIH", 0xC00C, 1, 1, 300, 4) + bytes([1, 2, 3, 4])
            self.s.sendto(veri[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0) + veri[12:q] + kayit, adr)

    def kapat(self):
        self._dur.set()
        self.t.join(2)
        self.s.close()


class Istemci:
    def __init__(self, port):
        self.port = port
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.settimeout(ZAMAN)

    def sor(self, paket):
        self.s.sendto(paket, ("127.0.0.1", self.port))
        return self.s.recvfrom(4096)[0]

    def cevapsiz_mi(self, paket, sure=0.5):
        self.s.sendto(paket, ("127.0.0.1", self.port))
        self.s.settimeout(sure)
        try:
            self.s.recvfrom(4096)
            return False
        except socket.timeout:
            return True
        finally:
            self.s.settimeout(ZAMAN)


class SahteSoket:
    def __init__(self, liste):
        self.liste = liste

    def sendto(self, veri, adr):
        self.liste.append((veri, adr))

    def close(self):
        pass


@pytest.fixture
def ortam():
    ust = SahteUst()
    sv = dns.DnsSunucusu(["127.0.0.1"], adres="127.0.0.1", port=0, ust_port=ust.port)
    sv.engel_ayarla(True, ["youtube.com", "ytimg.com"], None)
    sv.baslat()
    ist = Istemci(sv.gercek_port)
    yield sv, ust, ist
    ist.s.close()
    sv.durdur()
    ust.kapat()


# ---------------------------------------------------------------- gercek UDP
def test_engelli_alan_a_sifir_ve_kisa_ttl(ortam):
    sv, ust, ist = ortam
    kimlik, rcode, kayit = cevap_coz(ist.sor(sorgu("youtube.com", kimlik=0xBEEF)))
    assert (kimlik, rcode) == (0xBEEF, 0)
    assert kayit == [(1, dns.ENGEL_TTL, b"\0\0\0\0")]
    assert ust.gelen == []                            # ust DNS'e hic gitmedi


def test_alt_alan_ve_buyuk_harf_aaaa(ortam):
    _sv, ust, ist = ortam
    _k, rcode, kayit = cevap_coz(ist.sor(sorgu("M.YouTube.COM", tur=28)))
    assert rcode == 0 and kayit == [(28, dns.ENGEL_TTL, b"\0" * 16)]
    _k, rcode, kayit = cevap_coz(ist.sor(sorgu("i.ytimg.com", tur=65)))   # HTTPS kaydi: bos cevap
    assert rcode == 0 and kayit == []
    assert ust.gelen == []


def test_engelsiz_alan_iletilir_kimlik_korunur(ortam):
    _sv, ust, ist = ortam
    for ad in ("example.com", "notyoutube.com", "youtube.com.evil.net"):
        kimlik, rcode, kayit = cevap_coz(ist.sor(sorgu(ad, kimlik=0x4242)))
        assert (kimlik, rcode) == (0x4242, 0)
        assert kayit == [(1, 300, bytes([1, 2, 3, 4]))]
    assert len(ust.gelen) == 3                        # ust DNS'e yeni (rastgele) kimlikle gitti


def test_engel_yokken_her_sey_iletilir_listeli_ttl_sinirlanir(ortam):
    sv, ust, ist = ortam
    sv.engel_ayarla(False, ["youtube.com"], None)
    _k, rcode, kayit = cevap_coz(ist.sor(sorgu("www.youtube.com")))
    assert rcode == 0 and kayit == [(1, dns.LISTELI_TTL_TAVANI, bytes([1, 2, 3, 4]))]   # onbellek: TTL tavani
    assert len(ust.gelen) == 1


def test_suresi_dolan_engel_kendiliginden_kalkar(ortam):
    sv, _ust, ist = ortam
    sv.engel_ayarla(True, ["youtube.com"], bitis=1)   # 1970: sureli izin coktan doldu
    _k, _r, kayit = cevap_coz(ist.sor(sorgu("youtube.com")))
    assert kayit[0][2] == bytes([1, 2, 3, 4])


def test_bozuk_paketler_cokertmez(ortam):
    sv, _ust, ist = ortam
    rnd = random.Random(7)
    bozuklar = [b"", b"\x00", b"\xff" * 11, b"\xff" * 12, sorgu("youtube.com")[:15],
                struct.pack("!HHHHHH", 1, 0x0100, 1, 0, 0, 0) + b"\xc0\x0c\x00\x01\x00\x01",   # soruda isaretci
                struct.pack("!HHHHHH", 1, 0x0100, 1, 0, 0, 0) + b"\x7f" + b"a" * 127 + b"\0\0\1\0\1",
                struct.pack("!HHHHHH", 1, 0x0100, 9, 0, 0, 0) + b"\0\0\1\0\1",
                struct.pack("!HHHHHH", 1, 0x8100, 1, 0, 0, 0) + b"\0\0\1\0\1",                  # cevap bayragi
                sorgu("a" * 60 + ".com") + b"x" * 600]                                          # cok buyuk
    bozuklar += [bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 80))) for _ in range(40)]
    for b in bozuklar:
        ist.s.sendto(b, ("127.0.0.1", ist.port))
    assert ist.cevapsiz_mi(bozuklar[3])
    _k, _r, kayit = cevap_coz(ist.sor(sorgu("youtube.com")))         # sunucu hala ayakta
    assert kayit[0][2] == b"\0\0\0\0"
    assert sv.calisiyor() and sv.sayac["dusurulen"] >= 10


def test_ust_cevap_vermezse_servfail(monkeypatch):
    monkeypatch.setattr(dns, "TOPLAM_ZAMAN_ASIMI", 0.4)
    ust = SahteUst(sessiz=True)
    sv = dns.DnsSunucusu(["127.0.0.1"], adres="127.0.0.1", port=0, ust_port=ust.port)
    sv.baslat()
    ist = Istemci(sv.gercek_port)
    try:
        kimlik, rcode, kayit = cevap_coz(ist.sor(sorgu("example.com", kimlik=77)))
        assert (kimlik, rcode, kayit) == (77, dns.RCODE_SERVFAIL, [])
        assert sv._bekleyen == {}
    finally:
        ist.s.close()
        sv.durdur()
        ust.kapat()


def test_sahte_ust_cevabi_yok_sayilir(ortam):
    """Yanlis kaynaktan gelen ya da sorusu uyusmayan 'cevap' istemciye iletilmez."""
    sv, _ust, _ist = ortam
    gonderilen = []
    gercek, sv._dinle = sv._dinle, SahteSoket(gonderilen)
    sv._bekleyen[5] = [("192.168.1.9", 5000), 9, sorgu("example.com")[12:].lower(), 0, 0, 0, False, None, b""]
    cvp = struct.pack("!HHHHHH", 5, 0x8180, 1, 0, 0, 0) + sorgu("baska.com")[12:]
    sv._ust_cevabi(cvp, ("127.0.0.1", sv.ust_port))                 # soru uyusmuyor
    sv._ust_cevabi(struct.pack("!H", 5) + sorgu("example.com")[2:], ("10.0.0.9", sv.ust_port))   # yanlis kaynak
    sv._dinle = gercek
    assert gonderilen == [] and 5 in sv._bekleyen


def test_ozel_olmayan_kaynak_sessizce_duser():
    sv = dns.DnsSunucusu(["127.0.0.1"], adres="127.0.0.1", port=0)
    sv.engel_ayarla(True, ["youtube.com"], None)
    gonderilen = []
    sv._dinle = sv._ust_soket = SahteSoket(gonderilen)
    for kaynak in ("8.8.8.8", "100.64.0.1", "203.0.113.5", "2001:db8::1"):
        sv._sorgu(sorgu("youtube.com"), (kaynak, 5353))
        sv._sorgu(sorgu("example.com"), (kaynak, 5353))
    assert gonderilen == [] and sv.sayac["dusurulen"] == 8
    sv._sorgu(sorgu("youtube.com"), ("192.168.1.30", 5353))
    assert len(gonderilen) == 1 and gonderilen[0][1] == ("192.168.1.30", 5353)


def test_hiz_siniri():
    t = [100.0]
    sv = dns.DnsSunucusu([], saat=lambda: t[0])
    sonuc = [sv._hiz_uygun("192.168.1.5") for _ in range(int(dns.KAYNAK_KOVA) + 20)]
    assert sonuc.count(True) == int(dns.KAYNAK_KOVA) and not sonuc[-1]
    t[0] += 1.0                                        # 1 sn sonra kova KAYNAK_HIZI kadar dolar
    assert sum(sv._hiz_uygun("192.168.1.5") for _ in range(100)) == int(dns.KAYNAK_HIZI)
    assert sv._hiz_uygun("192.168.1.6")                # baska kaynak etkilenmez


# ---------------------------------------------------------------- saf islevler
@pytest.mark.parametrize("ip, beklenen", [
    ("192.168.1.2", True), ("10.1.2.3", True), ("172.16.0.1", True), ("172.31.255.255", True),
    ("169.254.3.4", True), ("127.0.0.1", True), ("fe80::1%12", True), ("::1", True), ("::ffff:192.168.0.4", True),
    ("172.32.0.1", False), ("8.8.8.8", False), ("100.64.0.1", False), ("0.0.0.0", False), ("2001:db8::1", False),
    ("bozuk", False)])
def test_ozel_mi(ip, beklenen):
    assert dns.ozel_mi(ip) is beklenen


def test_ayristirma_rastgele_veride_istisna_atmaz():
    rnd = random.Random(11)
    taban = sorgu("www.youtube.com", tur=28)
    for _ in range(3000):
        b = bytearray(taban if rnd.random() < 0.5 else bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 64))))
        for _ in range(rnd.randint(0, 4)):
            if b:
                b[rnd.randrange(len(b))] = rnd.getrandbits(8)
        dns.soru_ayristir(bytes(b))
        assert dns.ttl_sinirla(bytes(b), 5) is not None


def test_alanda_mi_ve_korumali_atlanir():
    sv = dns.DnsSunucusu([])
    sv.engel_ayarla(True, ["YouTube.com.", "microsoft.com", " ytimg.com "], None)
    assert sv.engelli_mi("youtube.com") and sv.engelli_mi("a.b.youtube.com") and sv.engelli_mi("i.ytimg.com")
    assert not sv.engelli_mi("microsoft.com")         # korumali sonek hicbir zaman engellenmez
    assert not sv.engelli_mi("youtube.co") and not sv.engelli_mi("myoutube.com") and not sv.engelli_mi("")


# ---------------------------------------------------------------- denetleyici + gercek motor
class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = v


class SahteIstemci:
    def engelle(self, alanlar, sure_sn):
        return True

    def temizle(self):
        return True

    def kurulu_mu(self):
        return True


def _ag24(ip):
    return ipaddress.ip_network(f"{ip}/24", strict=False)


def _denetleyici(ayar, ozet_f, ust_port, ag=None):
    """ag: degistirilebilir sozluk {ip, profil} (ag degisikligi testleri); verilmezse 192.168.1.20 + "Ozel"."""
    ag = ag if ag is not None else {"ip": "192.168.1.20", "profil": dns.PROFIL_OZEL}
    return dns.TelefonDns(ayar, ozet_f, port=0, adres="127.0.0.1", ip_f=lambda: ag["ip"],
                          ust_f=lambda _ip: ["127.0.0.1"], ust_port=ust_port, ag_f=_ag24,
                          profil_f=lambda _ip: ag["profil"])


def test_varsayilan_kapali_soket_acilmaz():
    t = dns.TelefonDns(Ayar(), lambda: {}, port=0, adres="127.0.0.1", ip_f=lambda: "192.168.1.20",
                       ust_f=lambda _ip: [], ag_f=_ag24, profil_f=lambda _ip: dns.PROFIL_OZEL)
    assert not t.acik() and t.baslat() is False and not t.calisiyor() and t.sunucu is None


def test_ders_basinda_engel_bitince_hemen_kalkar():
    ust = SahteUst()
    ayar = Ayar()
    motor = mt.SiteEngelMotoru(ayar, istemci=SahteIstemci(), saat=lambda: 1_800_000_000.0)
    t = _denetleyici(ayar, motor.paylasim_ozeti, ust.port)
    try:
        t.acik_ayarla(True)
        assert ayar[dns.AYAR] is True and t.calisiyor() and t.hata is None and t.ip == "192.168.1.20"
        ist = Istemci(t.sunucu.gercek_port)
        yt = sorgu("www.youtube.com")                  # hazir YouTube grubu: yalniz telefon hedefli
        assert cevap_coz(ist.sor(yt))[2][0][2] == bytes([1, 2, 3, 4])      # ders yok: iletilir
        motor.oturum_basladi()
        t.guncelle()
        assert cevap_coz(ist.sor(yt))[2][0][2] == b"\0\0\0\0"
        assert cevap_coz(ist.sor(sorgu("example.com")))[2][0][2] == bytes([1, 2, 3, 4])
        motor.oturum_bitti()
        t.guncelle()                                   # eklenti.py: sunucu dinleyicisi aninda cagirir
        assert cevap_coz(ist.sor(yt))[2][0][2] == bytes([1, 2, 3, 4])
        ist.s.close()
        t.acik_ayarla(False)
        assert ayar[dns.AYAR] is False and not t.calisiyor()
    finally:
        t.durdur()
        ust.kapat()


def test_kapi_doluysa_turkce_hata():
    tutan = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    tutan.bind(("127.0.0.1", 0))
    try:
        ayar = Ayar({dns.AYAR: True})
        t = dns.TelefonDns(ayar, lambda: {}, port=tutan.getsockname()[1], adres="127.0.0.1",
                           ip_f=lambda: "192.168.1.20", ust_f=lambda _ip: ["127.0.0.1"], ag_f=_ag24,
                           profil_f=lambda _ip: dns.PROFIL_OZEL)
        assert t.baslat() is False and not t.calisiyor()
        assert t.hata == dns.HATA_KAPI_DOLU
    finally:
        tutan.close()


def test_ayarlar_karti_telefon_wifi():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from eklentiler.site_engeli import gorunum as gr
    from eklentiler.site_engeli.sunucu import ListeSunucusu
    QApplication.instance() or QApplication([])
    ust = SahteUst()
    ayar = Ayar()
    motor = mt.SiteEngelMotoru(ayar, istemci=SahteIstemci(), saat=lambda: 1_800_000_000.0)
    sunucu = ListeSunucusu(motor)
    sunucu.telefon_dns = _denetleyici(ayar, motor.paylasim_ozeti, ust.port)
    sunucu.dinle(sunucu.telefon_dns.guncelle)          # eklenti.kur() boyle baglar
    w = gr.SiteAyarBolumu(sunucu)
    try:
        alan = w.tel_wifi
        assert alan is not None and alan.chk.text() == "Telefonu Wi-Fi'dan engelle"
        assert not alan.chk.isChecked() and alan.lbl.isHidden()
        assert w.kart_telefon.lbl_durum.text().endswith("henüz bağlı değil")
        alan.chk.setChecked(True)
        assert sunucu.telefon_dns.calisiyor()
        metin = alan.lbl.text()
        assert "192.168.1.20" in metin and "Özel DNS'i kapat" in metin and "Statik" in metin
        assert "Güvenlik duvarı" in metin and "Bilgisayar kapalıyken bu Wi-Fi'da site açılmaz" in metin
        assert w.kart_telefon.lbl_ek.text() == "Wi-Fi engeli hazır"
        motor.oturum_basladi()
        sunucu._bildir()
        assert "engelli · Wi-Fi'da" in w.kart_telefon.lbl_durum.text()
        alan.chk.setChecked(False)
        assert not sunucu.telefon_dns.calisiyor() and alan.lbl.isHidden()
        assert "oturum" not in metin
    finally:
        sunucu.telefon_dns.durdur()
        w.deleteLater()
        ust.kapat()


# ---------------------------------------------------------------- guvenlik turu (2026-12-06)
def test_alt_ag_disindaki_ozel_ip_sessizce_duser():
    """Bulgu 1: yalniz arayuzun alt agindan gelen kaynaklara cevap; baska ozel aglar (VPN, misafir agi) da duser."""
    sv = dns.DnsSunucusu(["192.168.1.1"], adres="192.168.1.20", port=0, izinli_aglar=["192.168.1.0/24"])
    sv.engel_ayarla(True, ["youtube.com"], None)
    gonderilen = []
    sv._dinle = sv._ust_soket = SahteSoket(gonderilen)
    for kaynak in ("192.168.2.5", "10.0.0.5", "172.16.1.1", "127.0.0.1", "169.254.1.1", "8.8.8.8", "fe80::1"):
        sv._sorgu(sorgu("youtube.com"), (kaynak, 5353))
    assert gonderilen == [] and sv.sayac["dusurulen"] == 7
    sv._sorgu(sorgu("youtube.com"), ("192.168.1.30", 5353))
    assert [a for _v, a in gonderilen] == [("192.168.1.30", 5353)]


def test_yerel_ipye_baglanir_tum_arayuzlere_degil():
    """Bulgu 1: adres verilmezse sunucu 0.0.0.0'a degil yerel IP'ye baglanir; izinli ag o IP'nin alt agidir."""
    ust = SahteUst()
    t = dns.TelefonDns(Ayar({dns.AYAR: True}), lambda: {}, port=0, ip_f=lambda: "127.0.0.1",
                       ust_f=lambda _ip: ["127.0.0.1"], ust_port=ust.port, ag_f=_ag24,
                       profil_f=lambda _ip: dns.PROFIL_OZEL)
    try:
        assert t.baslat() and t.sunucu.adres == "127.0.0.1"
        assert t.sunucu._dinle.getsockname()[0] == "127.0.0.1"
        assert t.sunucu.izinli_aglar == (ipaddress.ip_network("127.0.0.0/24"), ipaddress.ip_network("127.0.0.0/8"))
        ist = Istemci(t.sunucu.gercek_port)
        assert cevap_coz(ist.sor(sorgu("example.com")))[2][0][2] == bytes([1, 2, 3, 4])
        ist.s.close()
    finally:
        t.durdur()
        ust.kapat()


def test_ag_ya_da_ip_degisince_yeniden_baslar():
    """Bulgu 1: denetle() (~2 sn) IP ya da alt ag degisince sunucuyu yeni adres/ag ile yeniden kurar."""
    ust = SahteUst()
    ag = {"ip": "192.168.1.20", "profil": dns.PROFIL_OZEL}
    t = _denetleyici(Ayar({dns.AYAR: True}), lambda: {}, ust.port, ag)
    try:
        assert t.baslat()
        ilk = t.sunucu
        t.denetle()
        assert t.sunucu is ilk                         # degisiklik yok: ayni sunucu
        ag["ip"] = "10.0.5.7"                          # baska aga gecti (DHCP / baska Wi-Fi)
        t.denetle()
        assert t.sunucu is not ilk and not ilk.calisiyor() and t.calisiyor()
        assert t.ip == "10.0.5.7" and ipaddress.ip_network("10.0.5.0/24") in t.sunucu.izinli_aglar
        assert not t.sunucu.kaynak_uygun("192.168.1.30") and t.sunucu.kaynak_uygun("10.0.5.9")
        ag["ip"] = None                                # ag yok: durur, bekler
        t.denetle()
        assert not t.calisiyor() and t.bekliyor and t.hata == dns.HATA_AG
        ag["ip"] = "192.168.1.20"
        t.denetle()
        assert t.calisiyor() and not t.bekliyor and t.hata is None
    finally:
        t.durdur()
        ust.kapat()


def test_genel_profilde_durur_ozelde_kendiliginden_baslar():
    """Bulgu 1: Windows ag profili "Genel" (kafe/okul) ya da okunamiyorsa sunucu calismaz; "Ozel" olunca baslar."""
    ust = SahteUst()
    ag = {"ip": "192.168.1.20", "profil": dns.PROFIL_GENEL}
    t = _denetleyici(Ayar({dns.AYAR: True}), lambda: {}, ust.port, ag)
    try:
        assert t.baslat() is False and t.sunucu is None and t.bekliyor and t.hata == dns.HATA_GENEL
        ag["profil"] = dns.PROFIL_OZEL
        t.denetle()
        assert t.calisiyor() and not t.bekliyor
        ag["profil"] = dns.PROFIL_GENEL               # kullanici agi "Genel" yapti
        t.denetle()
        assert not t.calisiyor() and t.sunucu is None and t.hata == dns.HATA_GENEL
        ag["profil"] = None
        t.denetle()
        assert not t.calisiyor() and t.hata == dns.HATA_PROFIL
        ag["profil"] = dns.PROFIL_ETKI_ALANI          # is yeri agi da "Ozel" degil
        t.denetle()
        assert not t.calisiyor()
        t.acik_ayarla(False)
        assert not t.bekliyor and t.hata is None
    finally:
        t.durdur()
        ust.kapat()


def test_ag_profili_okuma_istisna_atmaz():
    """Gercek Windows API'si salt okunur cagrilir; sonuc gecerli bir profil ya da None olmali."""
    assert dns.ag_profili("192.0.2.77") is None       # boyle bir arayuz yok
    ip = dns.yerel_ip()
    assert dns.ag_profili(ip) in (None, dns.PROFIL_GENEL, dns.PROFIL_OZEL, dns.PROFIL_ETKI_ALANI)
    if ip:
        ag = dns.yerel_ag(ip)
        assert ag is not None and ipaddress.ip_address(ip) in ag and ag.prefixlen >= 16


def _ust_cevap(paket):
    q = dns._ad_atla(paket, 12) + 4
    return (paket[:2] + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0) + paket[12:q]
            + struct.pack("!HHHIH", 0xC00C, 1, 1, 300, 4) + bytes([1, 2, 3, 4]))


def test_yanlis_ust_sunucudan_cevap_duser():
    """Bulgu 3: cevap yalniz sorgunun gittigi ust sunucudan kabul edilir (listedeki baska ust bile olsa)."""
    sv = dns.DnsSunucusu(["10.0.0.1", "10.0.0.2"], port=0)
    istemciye, uste = [], []
    sv._dinle, sv._ust_soket = SahteSoket(istemciye), SahteSoket(uste)
    sv._sorgu(sorgu("example.com", kimlik=7), ("192.168.1.30", 5000))
    (giden, hedef), = uste
    assert hedef == ("10.0.0.1", sv.ust_port)
    sv._ust_cevabi(_ust_cevap(giden), ("10.0.0.2", sv.ust_port))       # sorgu oraya gitmedi
    assert istemciye == [] and len(sv._bekleyen) == 1
    sv._ust_cevabi(_ust_cevap(giden), ("10.0.0.1", sv.ust_port))
    assert len(istemciye) == 1 and istemciye[0][1] == ("192.168.1.30", 5000) and sv._bekleyen == {}


def test_ust_kaynak_kapisi_yenilenir(monkeypatch):
    """Bulgu 3: ust DNS soketi (kaynak kapisi) belirli araliklarla yenilenir; sorgular kesintisiz iletilir."""
    monkeypatch.setattr(dns, "UST_YENILEME_SN", 0.3)
    ust = SahteUst()
    sv = dns.DnsSunucusu(["127.0.0.1"], adres="127.0.0.1", port=0, ust_port=ust.port)
    sv.baslat()
    ist = Istemci(sv.gercek_port)
    try:
        ilk = sv._ust_soket.getsockname()[1]
        assert cevap_coz(ist.sor(sorgu("example.com")))[2][0][2] == bytes([1, 2, 3, 4])
        for _ in range(40):
            if sv._ust_soket.getsockname()[1] != ilk:
                break
            threading.Event().wait(0.05)
        assert sv._ust_soket.getsockname()[1] != ilk
        assert cevap_coz(ist.sor(sorgu("example.org")))[2][0][2] == bytes([1, 2, 3, 4])
    finally:
        ist.s.close()
        sv.durdur()
        ust.kapat()


def test_durdurunca_bekleyenleri_dongu_temizler():
    """Bulgu 5: bekleyen tablosu dongu cikisinda temizlenir; yeni calisma eskisinin tablosunu paylasmaz."""
    ust = SahteUst(sessiz=True)
    sv = dns.DnsSunucusu(["127.0.0.1"], adres="127.0.0.1", port=0, ust_port=ust.port)
    sv.baslat()
    ist = Istemci(sv.gercek_port)
    try:
        ist.s.sendto(sorgu("example.com"), ("127.0.0.1", sv.gercek_port))
        for _ in range(40):
            if sv._bekleyen:
                break
            threading.Event().wait(0.05)
        eski = sv._bekleyen
        assert len(eski) == 1
        sv.durdur()
        assert eski == {} and not sv.calisiyor()
        sv.baslat()
        assert sv._bekleyen is not eski and sv.calisiyor()
    finally:
        ist.s.close()
        sv.durdur()
        ust.kapat()


def test_ozellik_kullanilmiyorken_wifi_kutusu_tiklanabilir():
    """Bulgu 2: "Site engelini kullan" isaretsizken Wi-Fi DNS calisiyorsa kart durumu durustce soyler ve kutu
    tiklanabilir kalir (sunucu gorunmez/durdurulamaz olmasin)."""
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from eklentiler.site_engeli import gorunum as gr
    from eklentiler.site_engeli.sunucu import ListeSunucusu
    QApplication.instance() or QApplication([])
    ust = SahteUst()
    ayar = Ayar()
    motor = mt.SiteEngelMotoru(ayar, istemci=SahteIstemci(), saat=lambda: 1_800_000_000.0)
    sunucu = ListeSunucusu(motor)
    ag = {"ip": "192.168.1.20", "profil": dns.PROFIL_OZEL}
    sunucu.telefon_dns = _denetleyici(ayar, motor.paylasim_ozeti, ust.port, ag)
    sunucu.dinle(sunucu.telefon_dns.guncelle)
    w = gr.SiteAyarBolumu(sunucu)
    try:
        w.tel_wifi.chk.setChecked(True)
        assert sunucu.telefon_dns.calisiyor()
        w.chk_acik.setChecked(False)
        assert not sunucu.acik() and not w.govde.isEnabled()
        assert w.kart_telefon.isEnabled() and w.tel_wifi.chk.isEnabled() and w.tel_wifi.chk.isChecked()
        assert w.kart_telefon.lbl_durum.text() == gr.TEL_WIFI_ILETIYOR
        assert w.kart_telefon.lbl_ek.text() == gr.KULLANILMIYOR
        ag["profil"] = dns.PROFIL_GENEL               # Genel ag: durur, kart tek satirla soyler
        sunucu.telefon_dns.denetle()
        w._durum_tazele()
        assert w.kart_telefon.lbl_durum.text() == "Wi-Fi engeli bekliyor"
        assert w.kart_telefon.lbl_ek.text() == dns.HATA_GENEL and w.tel_wifi.chk.isEnabled()
        for m in (gr.TEL_WIFI_ILETIYOR, dns.HATA_GENEL, dns.HATA_PROFIL, "Wi-Fi engeli bekliyor"):
            assert not re.search(r"\b(kapalı|açık|oturum)\b", m.lower())
        w.tel_wifi.chk.setChecked(False)              # durdurulabilir
        assert not sunucu.telefon_dns.calisiyor() and not w.kart_telefon.isEnabled()
        assert w.kart_telefon.lbl_durum.text() == gr.KULLANILMIYOR
    finally:
        sunucu.telefon_dns.durdur()
        w.deleteLater()
        ust.kapat()
