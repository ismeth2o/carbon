"""Site engeli: telefonu ev Wi-Fi'i uzerinden engelleyen kucuk DNS sunucusu (Qt'siz, yalniz standart kutuphane).

Telefonun Wi-Fi ayarinda DNS olarak bu bilgisayarin yerel IP'si yazilir. Engel donemi suruyorken (motor.paylasim_ozeti:
aktif=True; ders ya da elle engel) telefon hedefli alan adlari VE tum alt alanlari engel cevabi alir; geri kalan her
sorgu ust DNS'e (varsayilan: ag gecidi/yonlendirici, olmazsa sistemde ayarli DNS sunuculari) iletilir. Engel yokken
her sey iletilir.

Kararlar (gerekce: .calisma/2026-12-04-site-engel/kodcu-dns.md):
- Engel cevabi A -> 0.0.0.0, AAAA -> ::, diger turler -> bos cevap (NOERROR/NODATA); TTL kisa (ENGEL_TTL). NXDOMAIN
  degil: uygulamalar 0.0.0.0'da hemen vazgecer, "alan yok" cevabini baska cozuculerle yeniden deneyenler var.
- Sunucu yalniz yerel IP'ye baglanir (0.0.0.0 degil) ve yalniz o arayuzun alt agindan gelen kaynaklara cevap verir;
  digerleri sessizce dusurulur (acik cozucu / yansitma olmasin). Windows ag profili "Ozel" degilse (kafe/okul Wi-Fi'i
  "Genel") hic calismaz; IP/ag/profil ~2 sn'de bir denetlenir, degisince durur ya da yeniden baslar (TelefonDns.denetle).
  Sorgu boyutu, kaynak basina ve toplam hiz siniri, bekleyen sorgu siniri var (hiz tablosu dolunca en eski kaynak
  atilir: sahte kaynak IP'leri yeni gelen telefonu engelleyemez).
- Bozuk paket hicbir zaman donguyu cokertmez: ayristirma sinir denetimli, her paket try icinde.
- Engel durumu ana is parcaciginda motor'dan okunur ve `engel_ayarla` ile atomik bir demet olarak verilir; DNS is
  parcacigi motora/ayarlara dokunmaz. Durum bir bitis zamani tasir (sureli izin): yenilenmezse engel kendiliginden kalkar.
"""
import ipaddress
import logging
import secrets
import select
import socket
import struct
import threading
import time

from . import alanlar as al
# Paket ve Windows ag bilgisi ayri modullerde (tur 3); eski "dns_sunucu.X" yollari korunur.
from .dns_paket import (  # noqa: F401
    EN_FAZLA_SORGU, ENGEL_TTL, OZEL_AGLAR, RCODE_SERVFAIL, SINIF_IN, TUR_A, TUR_AAAA, TUR_OPT, _ad_atla, _baslik,
    alanda_mi, engel_cevabi, hata_cevabi, ozel_mi, soru_ayristir, ttl_sinirla)
from .dns_windows import (  # noqa: F401
    DNS_PORTU, PROFIL_ETKI_ALANI, PROFIL_GENEL, PROFIL_OZEL, _guid_metni, _kayit_degerleri, nlm_profili,
    ust_dns_adresleri, yerel_ip)
from .dns_windows import arayuz_bilgisi_oku as _arayuz_bilgisi_oku  # testler bu adi yamalar

_log = logging.getLogger("derstakip.eklenti.site_engeli")

AYAR = "telefon_dns"                 # bool; varsayilan KAPALI
ALIM_TAMPONU = 4096                  # ust DNS cevabi (EDNS) icin
LISTELI_TTL_TAVANI = 60              # listedeki alanlarin ILETILEN cevaplarinda TTL tavani (engel basladiginda onbellek)
UST_ZAMAN_ASIMI = 1.5                # bir ust DNS'e verilen sure; sonra siradaki denenir
TOPLAM_ZAMAN_ASIMI = 4.0             # sonra istemciye SERVFAIL
EN_FAZLA_BEKLEYEN = 512
KAYNAK_HIZI = 30.0                   # kaynak IP basina sorgu/sn (kova dolum hizi)
KAYNAK_KOVA = 100.0                  # anlik patlama
TOPLAM_HIZ = 300.0                   # tum kaynaklar, sorgu/sn
EN_FAZLA_KAYNAK = 256                # hiz tablosu siniri
SECIM_ARALIGI = 0.25                 # durdurma bayragi en gec bu surede gorulur
UST_YENILEME_SN = 60.0               # ust DNS soketinin kaynak kapisi bu aralikla yenilenir (tahmin/zehirleme zorlasir)


# ---------------------------------------------------------------- ag bilgisi onbellegi (Windows okumalari: dns_windows)
# Bulgu 7 (20 Aralik): telefon esitleme ve Wi-Fi engeli ag bilgisini ~2 sn'de bir ANA is parcaciginda okur. Kayit
# defteri taramasi (arayuz GUID'i + maske; IP degismedikce degismez) ip basina ARAYUZ_ONBELLEK_SN saklanir; NLM (COM)
# profil sorgusu PROFIL_ONBELLEK_SN saklanir ki ayni denetim turundaki iki eklenti tek sorgu yapsin (profil degisikligine
# tepki suresi degismez). Okunamayan (None) sonuc saklanmaz: bir sonraki denetim yeniden dener.
ARAYUZ_ONBELLEK_SN = 30.0
PROFIL_ONBELLEK_SN = 1.5
_onbellek = {}
_onbellek_kilit = threading.Lock()


def _onbellekli(tur, ip, sure, f, saat=time.monotonic):
    simdi = saat()
    with _onbellek_kilit:
        k = _onbellek.get((tur, ip))
        if k is not None and simdi < k[0]:
            return k[1]
    deger = f(ip)
    if deger is not None and deger != (None, None):
        with _onbellek_kilit:
            if len(_onbellek) > 64:
                _onbellek.clear()
            _onbellek[(tur, ip)] = (simdi + sure, deger)
    return deger


def onbellegi_temizle():
    with _onbellek_kilit:
        _onbellek.clear()


def _arayuz_bilgisi(ip):
    """(arayuz GUID'i buyuk harf, alt ag maskesi|None): kayit defterinde IP'si `ip` olan arayuz. Yoksa (None, None).
    Ip basina ARAYUZ_ONBELLEK_SN saklanir (bulunamayan saklanmaz)."""
    if not ip:
        return None, None
    return _onbellekli("arayuz", ip, ARAYUZ_ONBELLEK_SN, _arayuz_bilgisi_oku)


def yerel_ag(ip):
    """`ip`'nin bagli oldugu alt ag (IPv4Network) ya da None. Maske okunamazsa /24 (dar ve guvenli varsayim);
    /16'dan genis maske /16'ya daraltilir (ev agi icin yeter, kaynak kapisi gereksiz genislemesin)."""
    if not ip or not ozel_mi(ip):
        return None
    _guid, maske = _arayuz_bilgisi(ip)
    try:
        ag = ipaddress.ip_network(f"{ip}/{maske}", strict=False) if maske else None
    except ValueError:
        ag = None
    if ag is None or ag.prefixlen == 0:
        ag = ipaddress.ip_network(f"{ip}/24", strict=False)
    if ag.prefixlen < 16:
        ag = ipaddress.ip_network(f"{ip}/16", strict=False)
    return ag


def ag_profili(ip):
    """`ip`'nin arayuzundeki Windows ag profili (PROFIL_GENEL/OZEL/ETKI_ALANI) ya da None (okunamadi).
    Salt okunur: Network List Manager (COM, ctypes; ek paket yok). Okunan sonuc PROFIL_ONBELLEK_SN saklanir."""
    if not ip:
        return None
    return _onbellekli("profil", ip, PROFIL_ONBELLEK_SN, _ag_profili_oku)


PROFIL_TOLERANS = 3     # calisan sunucu, ayni ag/IP'de art arda bu kadar "okunamadi" (None) gelince kapanir (bulgu 7)


def _ag_profili_oku(ip):
    """Arayuz GUID'i (onbellekli kayit defteri okumasi) + NLM profil sorgusu. Testler bu adi yamalar."""
    aranan, _maske = _arayuz_bilgisi(ip)
    if aranan is None:
        return None
    return nlm_profili(aranan)


# ---------------------------------------------------------------- sunucu
class _Kova:
    __slots__ = ("jeton", "zaman")

    def __init__(self, jeton, zaman):
        self.jeton, self.zaman = jeton, zaman


class DnsSunucusu:
    """Tek is parcacikli UDP DNS iletici + engelleyici. baslat() soketi senkron acar (hata OSError olarak doner);
    durdur() bayragi kaldirir, soketleri kapatir ve is parcacigini bekler."""

    def __init__(self, ust_sunucular, adres="127.0.0.1", port=DNS_PORTU, ust_port=DNS_PORTU, saat=time.monotonic,
                 duvar=time.time, izinli_aglar=None):
        """izinli_aglar: cevap verilecek kaynak aglari (ipaddress agi listesi); None -> yalniz ozel_mi (birim testleri).
        TelefonDns her zaman arayuzun alt agini verir."""
        self.ust = [str(u) for u in ust_sunucular][:3]
        self.izinli_aglar = None if izinli_aglar is None else tuple(ipaddress.ip_network(a) for a in izinli_aglar)
        self.adres, self.port, self.ust_port = adres, int(port), int(ust_port)
        self._saat, self._duvar = saat, duvar
        self._engel = (False, frozenset(), None)          # (aktif, alanlar, bitis epoch|None): tek atomik atama
        self._dinle = self._ust_soket = None
        self._is = None
        self._dur = threading.Event()
        self._bekleyen = {}                                # yeni kimlik -> [istemci, eski kimlik, soru, ilk, son, ust no, listeli, ayrisik, paket]
        self._kovalar = {}
        self._toplam = _Kova(TOPLAM_HIZ, saat())
        self.sayac = {"engellenen": 0, "iletilen": 0, "dusurulen": 0}

    # ---- durum (ana is parcacigindan)
    def engel_ayarla(self, aktif, alanlar, bitis=None):
        temiz = frozenset(a for a in (str(x).strip().lower().rstrip(".") for x in alanlar or ())
                          if a and not al.korumali_mi(a))
        self._engel = (bool(aktif), temiz, bitis)

    def engel_suruyor(self):
        aktif, _alanlar, bitis = self._engel
        return aktif and (bitis is None or self._duvar() < bitis)

    def engelli_mi(self, ad):
        aktif, alanlar, bitis = self._engel
        return aktif and (bitis is None or self._duvar() < bitis) and alanda_mi(ad, alanlar)

    def calisiyor(self):
        return self._is is not None and self._is.is_alive()

    @property
    def gercek_port(self):
        return self._dinle.getsockname()[1] if self._dinle is not None else None

    # ---- yasam dongusu
    def _ust_soket_ac(self):
        ust = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            ust.bind((self.adres, 0))                      # yeni rastgele kaynak kapisi, yalniz bu arayuzde
            ust.setblocking(False)
        except OSError:
            ust.close()
            raise
        return ust

    def baslat(self):
        if self.calisiyor():
            return
        dinle = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):    # Windows: baska bir surec ayni kapiyi ele geciremesin
                dinle.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            dinle.bind((self.adres, self.port))
            ust = self._ust_soket_ac()
        except OSError:
            dinle.close()
            raise
        dinle.setblocking(False)
        # Her calisma kendi durdurma bayragini ve bekleyen tablosunu alir: durdur()'un join'i zaman asimina ugrasa
        # da eski dongu yeni calismanin durumuna dokunamaz (temizligini kendi cikisinda yapar).
        self._dur = threading.Event()
        self._bekleyen = {}
        self._dinle, self._ust_soket = dinle, ust
        self._is = threading.Thread(target=self._dongu, args=(self._dur, self._bekleyen), name="opus-site-dns",
                                    daemon=True)
        self._is.start()

    def durdur(self, bekle=2.0):
        self._dur.set()
        t = self._is
        if t is not None and t is not threading.current_thread():
            t.join(bekle)
        for s in (self._dinle, self._ust_soket):
            if s is not None:
                try:
                    s.close()
                except OSError:
                    pass
        self._dinle = self._ust_soket = None
        self._is = None                                    # bekleyen tablosunu dongu kendi cikisinda temizler

    # ---- dongu (DNS is parcacigi)
    def _dongu(self, dur, bekleyen):
        dinle, ust = self._dinle, self._ust_soket          # bu calismanin kendi soketleri
        eski, eski_zaman = None, 0.0                       # yenilenen ust soket: gec cevaplar icin kisa sure acik
        yenilendi = self._saat()
        try:
            while not dur.is_set():
                soketler = [dinle, ust] + ([eski] if eski is not None else [])
                try:
                    hazir, _, _ = select.select(soketler, [], [], SECIM_ARALIGI)
                except (OSError, ValueError):
                    if dur.is_set():
                        break
                    time.sleep(SECIM_ARALIGI)
                    continue
                for s in hazir:
                    for _ in range(64):                    # bir turda en fazla 64 paket; sonra zaman asimlari
                        try:
                            veri, adr = s.recvfrom(ALIM_TAMPONU)
                        except (BlockingIOError, InterruptedError):
                            break
                        except OSError:                    # Windows: ICMP "ulasilamaz" sonrasi WSAECONNRESET
                            continue
                        try:
                            if s is dinle:
                                self._sorgu(veri, adr)
                            else:
                                self._ust_cevabi(veri, adr)
                        except Exception as e:             # noqa: BLE001 - bozuk paket donguyu durdurmaz
                            self.sayac["dusurulen"] += 1
                            _log.debug("DNS paketi işlenemedi: %s", e)
                try:
                    self._zaman_asimlari()
                except Exception as e:                     # noqa: BLE001
                    _log.debug("DNS zaman aşımı işlenemedi: %s", e)
                simdi = self._saat()
                if eski is not None and simdi - eski_zaman >= TOPLAM_ZAMAN_ASIMI:
                    self._kapat(eski)
                    eski = None
                if eski is None and simdi - yenilendi >= UST_YENILEME_SN and not dur.is_set():
                    yenilendi = simdi
                    try:
                        yeni = self._ust_soket_ac()
                    except OSError as e:
                        _log.debug("üst DNS soketi yenilenemedi: %s", e)
                    else:
                        eski, eski_zaman, ust = ust, simdi, yeni
                        if not dur.is_set():
                            self._ust_soket = yeni
        finally:
            for s in (eski, ust, dinle):                   # kapatma tekrarlanabilir; durdur() da kapatir
                self._kapat(s)
            bekleyen.clear()

    @staticmethod
    def _kapat(s):
        if s is not None:
            try:
                s.close()
            except OSError:
                pass

    def kaynak_uygun(self, ip):
        """Sorguya cevap verilecek kaynak mi: ozel ag VE (verildiyse) arayuzun alt agi."""
        if not ozel_mi(ip):
            return False
        if self.izinli_aglar is None:
            return True
        try:
            a = ipaddress.ip_address(str(ip).split("%", 1)[0])
        except ValueError:
            return False
        if a.version == 6 and a.ipv4_mapped is not None:
            a = a.ipv4_mapped
        return any(a in ag for ag in self.izinli_aglar if ag.version == a.version)

    def _hiz_uygun(self, ip):
        simdi = self._saat()
        t = self._toplam
        t.jeton = min(TOPLAM_HIZ, t.jeton + (simdi - t.zaman) * TOPLAM_HIZ)
        t.zaman = simdi
        k = self._kovalar.get(ip)
        if k is None:
            if len(self._kovalar) >= EN_FAZLA_KAYNAK:
                self._kovalar = {a: v for a, v in self._kovalar.items() if simdi - v.zaman < 10}
                if len(self._kovalar) >= EN_FAZLA_KAYNAK:
                    # Tablo dolu: yeni geleni reddetmek yerine en eski kayit atilir (telefon_esitleme/ag.py kesfi gibi).
                    # UDP kaynak IP'si yerel agda kolayca taklit edilir; reddetmek, 256 sahte IP ile telefonun DNS'ini
                    # kesmeye yeterdi. Toplam hiz siniri (TOPLAM_HIZ) yine gecerli.
                    del self._kovalar[min(self._kovalar, key=lambda a: self._kovalar[a].zaman)]
            k = self._kovalar[ip] = _Kova(KAYNAK_KOVA, simdi)
        k.jeton = min(KAYNAK_KOVA, k.jeton + (simdi - k.zaman) * KAYNAK_HIZI)
        k.zaman = simdi
        if k.jeton < 1 or t.jeton < 1:
            return False
        k.jeton -= 1
        t.jeton -= 1
        return True

    def _gonder(self, soket, veri, adr):
        try:
            soket.sendto(veri, adr)
        except OSError as e:
            _log.debug("DNS gönderilemedi: %s", e)

    def _sorgu(self, veri, adr):
        if not self.kaynak_uygun(adr[0]) or len(veri) > EN_FAZLA_SORGU or not self._hiz_uygun(adr[0]):
            self.sayac["dusurulen"] += 1                   # sessizce: acik cozucu / yansitma olmasin
            return
        s = soru_ayristir(veri)
        if s is None:
            self.sayac["dusurulen"] += 1
            return
        if self.engelli_mi(s["ad"]):
            self.sayac["engellenen"] += 1
            self._gonder(self._dinle, engel_cevabi(s), adr)
            return
        if not self.ust or len(self._bekleyen) >= EN_FAZLA_BEKLEYEN:
            self._gonder(self._dinle, hata_cevabi(s), adr)
            return
        yeni = secrets.randbelow(65536)
        while yeni in self._bekleyen:
            yeni = secrets.randbelow(65536)
        listeli = alanda_mi(s["ad"], self._engel[1])
        simdi = self._saat()
        iletilecek = struct.pack("!H", yeni) + bytes(veri[2:])
        self._bekleyen[yeni] = [adr, s["kimlik"], s["soru"].lower(), simdi, simdi, 0, listeli, s, iletilecek]
        self._gonder(self._ust_soket, iletilecek, (self.ust[0], self.ust_port))

    def _ust_cevabi(self, veri, adr):
        if len(veri) < 12 or adr[0] not in self.ust or adr[1] != self.ust_port:
            return
        kimlik, bayrak, qd = struct.unpack("!HHH", veri[:6])
        b = self._bekleyen.get(kimlik)
        if b is None or not bayrak & 0x8000 or qd != 1:
            return
        if adr[0] != self.ust[b[5]]:                       # yalniz sorgunun SON gittigi ust sunucudan
            return
        if bytes(veri[12:12 + len(b[2])]).lower() != b[2]:  # soru uyusmuyor: sahte/karisik cevap
            return
        del self._bekleyen[kimlik]
        cevap = struct.pack("!H", b[1]) + bytes(veri[2:])
        if b[6]:
            cevap = ttl_sinirla(cevap, LISTELI_TTL_TAVANI)
        self.sayac["iletilen"] += 1
        self._gonder(self._dinle, cevap, b[0])

    def _zaman_asimlari(self):
        if not self._bekleyen:
            return
        simdi = self._saat()
        for kimlik, b in list(self._bekleyen.items()):
            if simdi - b[3] >= TOPLAM_ZAMAN_ASIMI:
                del self._bekleyen[kimlik]
                self._gonder(self._dinle, hata_cevabi(b[7]), b[0])
            elif simdi - b[4] >= UST_ZAMAN_ASIMI and b[5] + 1 < len(self.ust):
                b[5] += 1
                b[4] = simdi
                self._gonder(self._ust_soket, b[8], (self.ust[b[5]], self.ust_port))


def profil_suruyor(sahip, profil):
    """Calisan sunucu (ag/IP ayni) icin profil karari: OZEL -> surer (sayac sifirlanir); kesin GENEL/ETKI_ALANI -> HEMEN
    kapanir; okunamadi (None; gecici COM hatasi, ag degisirken) -> ancak PROFIL_TOLERANS kez art arda olunca kapanir.
    Bulgu 7: eskiden tek bir okunamama sunucuyu kapatip suren baglantilari kesiyordu. sahip._profil_okunamadi tutulur."""
    if profil == PROFIL_OZEL:
        sahip._profil_okunamadi = 0
        return True
    if profil is None and sahip._profil_okunamadi + 1 < PROFIL_TOLERANS:
        sahip._profil_okunamadi += 1
        return True
    sahip._profil_okunamadi = 0
    return False


# ---------------------------------------------------------------- denetleyici (ana is parcacigi; Ayarlar karti)
HATA_KAPI_DOLU = ("53 numaralı kapıyı başka bir program kullanıyor (ör. Mobil etkin nokta ya da İnternet "
                  "Bağlantı Paylaşımı). O kapanınca yeniden dene.")
HATA_IZIN = "Windows bu kapıyı açmaya izin vermedi."
HATA_AG = "Bilgisayar bir ev ağına bağlı görünmüyor."
HATA_UST = "Yönlendiricinin adresi bulunamadı; sorgular iletilemez."
HATA_GENEL = "Bu ağ Windows'ta “Genel” ağ; Wi-Fi engeli yalnız “Özel” ağda çalışır."
HATA_PROFIL = "Ağ türü okunamadı; Wi-Fi engeli yalnız “Özel” ağda çalışır."
_LOOPBACK = ipaddress.ip_network("127.0.0.0/8")


class TelefonDns:
    """Ayar + sunucu yasam dongusu. ozet_f: motor.paylasim_ozeti. baslat/denetle/guncelle ana is parcacigindan.

    Sunucu yalniz su kosullarda calisir: ayar acik, yerel ozel IP var, Windows ag profili "Ozel". denetle() (~2 sn)
    IP/alt ag/ust DNS/profil degisince sunucuyu durdurur ya da yeniden kurar. `bekliyor`: kosul saglanmadigi icin
    calismiyor (hata metni nedenini soyler; kosul duzelince kendiliginden baslar).
    adres: testler icin baglanma adresi (verilmezse yerel IP); loopback verilirse 127/8 de kabul edilir."""

    def __init__(self, ayarlar, ozet_f, port=DNS_PORTU, adres=None, ip_f=yerel_ip, ust_f=ust_dns_adresleri,
                 ust_port=DNS_PORTU, ag_f=yerel_ag, profil_f=ag_profili):
        self.ayarlar = ayarlar
        self._ozet_f = ozet_f
        self._port, self._adres, self._ust_port = port, adres, ust_port
        self._ip_f, self._ust_f, self._ag_f, self._profil_f = ip_f, ust_f, ag_f, profil_f
        self.sunucu = None
        self.hata = None
        self.bekliyor = False
        self.ip = self.ag = None
        self.ust = ()
        self._profil_okunamadi = 0                         # calisirken art arda okunamayan profil (bulgu 7)

    def acik(self):
        try:
            v = self.ayarlar.get(AYAR) if self.ayarlar is not None else None
        except Exception:                                  # noqa: BLE001
            return False
        return v is True or v in (1, "1", "true", "True")

    def acik_ayarla(self, v):
        try:
            self.ayarlar.set(AYAR, bool(v))
        except Exception as e:                             # noqa: BLE001
            _log.warning("ayar yazılamadı: %s", e)
        if v:
            self.baslat()
        else:
            self.durdur()

    def calisiyor(self):
        return self.sunucu is not None and self.sunucu.calisiyor()

    @staticmethod
    def _dene(f, *a, varsayilan=None):
        try:
            return f(*a)
        except Exception:                                  # noqa: BLE001
            return varsayilan

    def _ag_oku(self):
        ip = self._dene(self._ip_f)
        if not ip:
            return None, None, (), None
        ag = self._dene(self._ag_f, ip)
        ust = tuple(self._dene(self._ust_f, ip, varsayilan=None) or ())
        return ip, ag, ust, self._dene(self._profil_f, ip)

    def baslat(self):
        """Ayar aciksa ve ag uygunsa sunucuyu baslatir; calisiyorsa ve ag degismediyse yalniz durumu tazeler.
        Ag/IP/ust DNS degistiyse yeniden kurar, ag uygun degilse durdurur. Donus: calisiyor mu."""
        if not self.acik():
            if self.sunucu is not None:
                self.durdur()
            return False
        ip, ag, ust, profil = self._ag_oku()
        if self.calisiyor() and (ip, ag, ust) == (self.ip, self.ag, self.ust) and profil_suruyor(self, profil):
            self.guncelle()
            return True
        if self.sunucu is not None:
            _log.info("telefon DNS: ağ değişti ya da uygun değil, sunucu yeniden kuruluyor")
        self._sunucuyu_kapat()
        self.ip, self.ag, self.ust = ip, ag, ust
        if ip is None or ag is None:
            return self._bekle(HATA_AG)
        if profil != PROFIL_OZEL:
            return self._bekle(HATA_GENEL if profil is not None else HATA_PROFIL)
        adres = self._adres or ip
        aglar = [ag] + ([_LOOPBACK] if ipaddress.ip_address(adres).is_loopback else [])
        sunucu = DnsSunucusu(list(ust), adres=adres, port=self._port, ust_port=self._ust_port, izinli_aglar=aglar)
        self.sunucu = sunucu
        self.guncelle()
        try:
            sunucu.baslat()
        except OSError as e:
            kod = getattr(e, "winerror", None) or e.errno
            hata = (HATA_KAPI_DOLU if kod in (10048, 98, 48) else HATA_IZIN if kod in (10013, 13)
                    else f"Wi-Fi engeli başlatılamadı ({kod}).")
            if hata != self.hata:
                _log.warning("telefon DNS başlatılamadı: %s", e)
            self.sunucu, self.hata, self.bekliyor = None, hata, False
            return False
        self.bekliyor = False
        self.hata = None if ust else HATA_UST
        _log.info("telefon DNS açıldı (%s, ağ %s, üst DNS: %s)", adres, ag, ", ".join(ust) or "yok")
        return True

    def _bekle(self, neden):
        if neden != self.hata:
            _log.info("telefon DNS bekliyor: %s", neden)
        self.hata, self.bekliyor = neden, True
        return False

    def denetle(self, *_a):
        """~2 sn'lik zamanlayici: ag/IP/profil degisikligini yakalar, engel durumunu tazeler."""
        self.baslat()

    def _sunucuyu_kapat(self):
        if self.sunucu is not None:
            self.sunucu.durdur()
            _log.info("telefon DNS kapandı")
        self.sunucu = None

    def durdur(self):
        self._sunucuyu_kapat()
        self.hata = None
        self.bekliyor = False

    def guncelle(self, *_a):
        """Engel durumunu motordan okuyup sunucuya verir (dinleyici + zamanlayici)."""
        if self.sunucu is None:
            return
        try:
            oz = self._ozet_f() or {}
            alanlar = [a for s in oz.get("liste") or [] for a in (s.get("alanlar") or [])]
            self.sunucu.engel_ayarla(oz.get("aktif"), alanlar, oz.get("bitis_zamani"))
        except Exception as e:                             # noqa: BLE001
            _log.warning("telefon engel durumu okunamadı: %s", e)

    def engel_suruyor(self):
        return self.calisiyor() and self.sunucu.engel_suruyor()
