"""Site engeli DNS sunucusu: paket ayristirma ve cevap uretimi (Qt'siz, yalniz standart kutuphane; ag yok).

dns_sunucu.py'den ayrildi (tur 3 surdurulebilirlik: tek dosyada paket + COM + kayit defteri + sunucu). Bozuk paket
hicbir zaman istisna disina tasmaz: ayristirma sinir denetimli. dns_sunucu tum adlari eski yoldan da verir.
"""
import ipaddress
import struct

EN_FAZLA_SORGU = 512                 # gelen sorgu (UDP) bayt siniri; daha buyugu dusurulur
ENGEL_TTL = 10                       # engel cevabinin TTL'i: engel kalkinca telefon en gec ~10 sn'de yeniden sorar
TUR_A, TUR_AAAA, TUR_OPT, SINIF_IN = 1, 28, 41, 1
RCODE_SERVFAIL = 2

OZEL_AGLAR = tuple(ipaddress.ip_network(a) for a in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",            # RFC1918
    "169.254.0.0/16", "127.0.0.0/8",                            # link-local, loopback
    "fe80::/10", "::1/128", "fc00::/7"))                        # IPv6 link-local, loopback, ULA


def ozel_mi(ip):
    """Kaynak/hedef adres ozel ag mi (RFC1918, link-local, loopback; IPv6 esdegerleri)."""
    try:
        a = ipaddress.ip_address(str(ip).split("%", 1)[0])
    except ValueError:
        return False
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    return any(a in ag for ag in OZEL_AGLAR if ag.version == a.version)


# ---------------------------------------------------------------- DNS paketleri
def _ad_atla(veri, i):
    """Sikistirmali (0xC0 isaretcili) bir adi atlar; adin bittigi konumu dondurur. Bozuksa ValueError."""
    adim = 0
    while True:
        if i >= len(veri):
            raise ValueError("ad tasti")
        n = veri[i]
        if n == 0:
            return i + 1
        if n & 0xC0 == 0xC0:
            if i + 2 > len(veri):
                raise ValueError("isaretci tasti")
            return i + 2
        if n & 0xC0:
            raise ValueError("gecersiz etiket")
        i += 1 + n
        adim += 1
        if adim > 128:
            raise ValueError("ad cok uzun")


def soru_ayristir(veri):
    """Gelen sorguyu ayristirir. Gecerli tek soruluk standart sorgu degilse None.
    Donus: {kimlik, bayrak, ad (kucuk harf, sonda nokta yok), tur, sinif, soru (baslik sonrasi soru baytlari)}."""
    if not isinstance(veri, (bytes, bytearray)) or not 12 <= len(veri) <= EN_FAZLA_SORGU:
        return None
    kimlik, bayrak, qd, an, ns, ar = struct.unpack("!HHHHHH", veri[:12])
    if bayrak & 0x8000 or (bayrak >> 11) & 0xF != 0:          # cevap ya da standart olmayan islem
        return None
    if qd != 1 or an != 0 or ns != 0 or ar > 1:
        return None
    i, etiketler, toplam = 12, [], 1
    while True:
        if i >= len(veri):
            return None
        n = veri[i]
        i += 1
        if n == 0:
            break
        if n > 63 or i + n > len(veri):                        # sorgu sorusunda sikistirma olmaz
            return None
        toplam += n + 1
        if toplam > 255:
            return None
        etiketler.append(bytes(veri[i:i + n]).lower())
        i += n
    if i + 4 > len(veri):
        return None
    tur, sinif = struct.unpack("!HH", veri[i:i + 4])
    i += 4
    return {"kimlik": kimlik, "bayrak": bayrak, "ad": b".".join(etiketler).decode("latin-1"), "tur": tur,
            "sinif": sinif, "soru": bytes(veri[12:i])}


def _baslik(kimlik, bayrak, rcode, an):
    """Cevap basligi: QR=1, RD sorgudan, RA=1."""
    return struct.pack("!HHHHHH", kimlik, 0x8000 | (bayrak & 0x0100) | 0x0080 | (rcode & 0xF), 1, an, 0, 0)


def engel_cevabi(s):
    """A -> 0.0.0.0, AAAA -> :: (TTL kisa); diger turler -> bos cevap (NODATA)."""
    if s["sinif"] == SINIF_IN and s["tur"] in (TUR_A, TUR_AAAA):
        veri = b"\0" * (4 if s["tur"] == TUR_A else 16)
        kayit = struct.pack("!HHHIH", 0xC00C, s["tur"], SINIF_IN, ENGEL_TTL, len(veri)) + veri
        return _baslik(s["kimlik"], s["bayrak"], 0, 1) + s["soru"] + kayit
    return _baslik(s["kimlik"], s["bayrak"], 0, 0) + s["soru"]


def hata_cevabi(s):
    return _baslik(s["kimlik"], s["bayrak"], RCODE_SERVFAIL, 0) + s["soru"]


def ttl_sinirla(veri, tavan):
    """Cevaptaki kayitlarin TTL'ini `tavan` ile sinirlar (OPT haric). Ayristirilamazsa veriyi aynen dondurur."""
    try:
        b = bytearray(veri)
        qd, an, ns, ar = struct.unpack("!HHHH", b[4:12])
        i = 12
        for _ in range(qd):
            i = _ad_atla(b, i) + 4
        for _ in range(an + ns + ar):
            i = _ad_atla(b, i)
            if i + 10 > len(b):
                raise ValueError("kayit tasti")
            tur, _sinif, ttl, uzunluk = struct.unpack("!HHIH", b[i:i + 10])
            if tur != TUR_OPT and ttl > tavan:
                struct.pack_into("!I", b, i + 4, tavan)
            i += 10 + uzunluk
            if i > len(b):
                raise ValueError("veri tasti")
        return bytes(b)
    except (ValueError, struct.error):
        return bytes(veri)


def alanda_mi(ad, kume):
    """ad kumedeki bir alan ya da onun alt alani mi?"""
    if not ad or not kume:
        return False
    parcalar = ad.split(".")
    return any(".".join(parcalar[i:]) in kume for i in range(len(parcalar)))
