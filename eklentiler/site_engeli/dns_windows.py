"""Site engeli DNS sunucusu: Windows ag bilgisi (yerel IP, ust DNS, arayuz, ag profili). Salt okunur; Windows disinda
None / bos doner. Onbellek ve test enjeksiyonu dns_sunucu.py'dedir (oradaki adlar yamalanir).

dns_sunucu.py'den ayrildi (tur 3 surdurulebilirlik).
"""
import ipaddress
import logging
import socket

from .dns_paket import ozel_mi

_log = logging.getLogger("derstakip.eklenti.site_engeli")

DNS_PORTU = 53
PROFIL_GENEL, PROFIL_OZEL, PROFIL_ETKI_ALANI = 0, 1, 2   # NLM_NETWORK_CATEGORY


def yerel_ip():
    """Varsayilan yoldaki yerel IPv4 (ozel agsa), yoksa None. UDP 'connect' paket gondermez; 192.0.2.1 belge adresi."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", DNS_PORTU))
            ip = s.getsockname()[0]
    except OSError:
        return None
    return ip if ozel_mi(ip) and not ip.startswith("127.") else None


def _kayit_degerleri(anahtar, ad):
    import winreg
    try:
        v, _t = winreg.QueryValueEx(anahtar, ad)
    except OSError:
        return []
    if isinstance(v, str):
        v = v.replace(",", " ").split()
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def ust_dns_adresleri(yerel=None):
    """Ust DNS adaylari, oncelik sirasiyla: ag gecidi (yonlendirici), sonra bu arayuzde/sistemde ayarli DNS sunuculari.
    Yalniz gecerli IPv4; loopback, 0.0.0.0 ve bilgisayarin kendi IP'si (dongu) atlanir. En fazla 3."""
    gecitler, sunucular = [], []
    try:
        import winreg
        kok = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, kok + r"\Interfaces") as ara:
            j = 0
            while True:
                try:
                    alt = winreg.EnumKey(ara, j)
                except OSError:
                    break
                j += 1
                try:
                    with winreg.OpenKey(ara, alt) as k:
                        ipler = _kayit_degerleri(k, "DhcpIPAddress") + _kayit_degerleri(k, "IPAddress")
                        if yerel is not None and yerel not in ipler:
                            continue
                        gecitler += _kayit_degerleri(k, "DhcpDefaultGateway") + _kayit_degerleri(k, "DefaultGateway")
                        sunucular += _kayit_degerleri(k, "NameServer") + _kayit_degerleri(k, "DhcpNameServer")
                except OSError:
                    continue
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, kok) as k:
            sunucular += _kayit_degerleri(k, "NameServer")
    except (ImportError, OSError) as e:
        _log.info("üst DNS kayıt defterinden okunamadı: %s", e)
    sonuc = []
    for a in gecitler + sunucular:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            continue
        if ip.version != 4 or ip.is_loopback or ip.is_unspecified or a == yerel or a in sonuc:
            continue
        sonuc.append(a)
    return sonuc[:3]


def arayuz_bilgisi_oku(ip):
    """Kayit defterinde IP'si `ip` olan arayuz: (GUID buyuk harf, alt ag maskesi|None) ya da (None, None)."""
    try:
        import winreg
        kok = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, kok) as ara:
            j = 0
            while True:
                try:
                    alt = winreg.EnumKey(ara, j)
                except OSError:
                    break
                j += 1
                try:
                    with winreg.OpenKey(ara, alt) as k:
                        for ip_ad, maske_ad in (("DhcpIPAddress", "DhcpSubnetMask"), ("IPAddress", "SubnetMask")):
                            ipler = _kayit_degerleri(k, ip_ad)
                            if ip in ipler:
                                maskeler = _kayit_degerleri(k, maske_ad)
                                i = ipler.index(ip)
                                return alt.upper(), (maskeler[i] if i < len(maskeler) else None)
                except OSError:
                    continue
    except (ImportError, OSError) as e:
        _log.info("arayüz bilgisi okunamadı: %s", e)
    return None, None


def _guid_metni(g):
    d4 = bytes(g.Data4)
    return "{%08X-%04X-%04X-%s-%s}" % (g.Data1, g.Data2, g.Data3, d4[:2].hex().upper(), d4[2:].hex().upper())


def nlm_profili(aranan):
    """Windows Network List Manager (COM, ctypes; ek paket yok): GUID'i `aranan` olan arayuzun ag profili
    (PROFIL_GENEL/OZEL/ETKI_ALANI) ya da None. Salt okunur. COM vtable sira numaralari elle yazilidir
    (INetworkListManager 9 GetNetworkConnections, IEnumNetworkConnections 8 Next, INetworkConnection 12 GetAdapterId /
    7 GetNetwork, INetwork 18 GetCategory); Linux'ta sinanamaz, Windows CI isinde sinanir."""
    try:
        import ctypes
        ole32 = ctypes.windll.ole32
    except (ImportError, AttributeError, OSError):
        return None

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    def guid(metin):
        g = GUID()
        if ole32.CLSIDFromString(ctypes.c_wchar_p(metin), ctypes.byref(g)) != 0:
            raise OSError("GUID")
        return g

    def cagir(p, sira, *tipler):
        tablo = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipler)(tablo[sira])

    def birak(p):
        if p:
            cagir(p, 2)(p)                                 # IUnknown::Release

    hr_init = ole32.CoInitializeEx(None, 2)                # STA; Qt ana is parcaciginda zaten acik olabilir (S_FALSE)
    nlm, numara, sonuc = ctypes.c_void_p(), ctypes.c_void_p(), None
    try:
        if ole32.CoCreateInstance(ctypes.byref(guid("{DCB00C01-570F-4A9B-8D69-199FDBA5723B}")), None, 0x17,
                                  ctypes.byref(guid("{DCB00000-570F-4A9B-8D69-199FDBA5723B}")),
                                  ctypes.byref(nlm)) != 0 or not nlm:
            return None
        if cagir(nlm, 9, ctypes.c_void_p)(nlm, ctypes.byref(numara)) != 0:     # GetNetworkConnections
            return None
        for _ in range(64):
            baglanti, alinan = ctypes.c_void_p(), ctypes.c_ulong()
            if cagir(numara, 8, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p)(
                    numara, 1, ctypes.byref(baglanti), ctypes.byref(alinan)) != 0 or alinan.value != 1:
                break                                      # IEnumNetworkConnections::Next
            try:
                g = GUID()
                if cagir(baglanti, 12, ctypes.c_void_p)(baglanti, ctypes.byref(g)) != 0:  # GetAdapterId
                    continue
                if _guid_metni(g) != aranan:
                    continue
                ag = ctypes.c_void_p()
                if cagir(baglanti, 7, ctypes.c_void_p)(baglanti, ctypes.byref(ag)) != 0:  # GetNetwork
                    continue
                try:
                    tur = ctypes.c_int(-1)
                    if cagir(ag, 18, ctypes.c_void_p)(ag, ctypes.byref(tur)) == 0:        # GetCategory
                        sonuc = tur.value
                finally:
                    birak(ag)
            finally:
                birak(baglanti)
            if sonuc is not None:
                break
    except (OSError, ValueError, AttributeError) as e:
        _log.info("ağ profili okunamadı: %s", e)
        sonuc = None
    finally:
        birak(numara)
        birak(nlm)
        if hr_init in (0, 1):
            ole32.CoUninitialize()
    return sonuc if sonuc in (PROFIL_GENEL, PROFIL_OZEL, PROFIL_ETKI_ALANI) else None
