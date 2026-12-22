"""Telefon esitleme: HTTP sunucusu + UDP kesif (Qt'siz, yalniz stdlib; kendi is parcaciklarinda). Protokol:
docs/sozlesme-esitleme.md. Bu modul: sabitler, kaynak denetimi, EsitlemeSunucusu (yasam dongusu) ve UDP kesif;
baglanti/yuva yonetimi ag_baglanti.py, tek istegin islenmesi (dogrulama, cevap, muhur) ag_isleyici.py.

- HTTP yalniz verilen yerel adrese baglanir (0.0.0.0 degil), kapi 47815 (doluysa 47816-47820). Windows'ta
  SO_EXCLUSIVEADDRUSE (baska surec ayni kapiyi ele geciremez), SO_REUSEADDR yok.
- Kaynak IP ozel ag VE izinli alt ag degilse baglanti hic islenmeden kapanir (verify_request).
- Govde en fazla 64 KB; Transfer-Encoding reddedilir. En fazla EN_FAZLA_IS (8) baglanti ayni anda islenir (fazlasi
  hemen kapatilir); her baglantinin istegi okumak icin TOPLAM BAGLANTI_SURESI (8 sn, monotonic son tarih) vardir
  (yavas istemci kilitleyemez). durdur() acik baglantilari SHUT_RDWR ile keser, serve_forever'i ayri is parcaciginda
  sinirli surede bekler: cagiran (ana is parcacigi) donmaz.
- Dogrulanamayan istek (muhur/imza/tekrar) -> 401, kilitliyken 429; ikisi de BOS govde, sifresiz. Anahtarla dogrulanan
  ama zamani +-60 sn disindaki istek -> 401 + sifresiz {"hata":"saat","pc_zaman":sn} (saat farki teshisi). Muhur bu
  is parcaciginda acilir (kimlik.Dogrulayici). Eslesmis/aday istegin cevabi AES-256-GCM muhurudur (K_p2t, cevap AAD);
  eslestirme (kod anahtari) cevabi duz JSON + HMAC-SHA384 imzasi. Istek X-Opus-Adres: 1 tasiyorsa cevap AAD'si PC'nin
  ip:port'uyla biter; 64 KiB'i asan cevap yerine muhurlu 500 cevap_buyuk.
- Isleyici(metot, yol, duz_govde, tur, anahtar, ip, saat_farki) -> (durum, nesne|None) sunucu is parcaciginda cagrilir
  (saat_farki = PC saati - istegin dogrulanmis zaman damgasi);
  veritabani isini ana is parcacigina kendisi aktarir (denetleyici.AnaKopru). durum 401 -> bos, sifresiz cevap.
  nesnenin `govde_uret()` yontemi varsa duz govde (JSON yerine hazir baytlar, orn. /v2/gecmis zlib'i) BU is
  parcaciginda ondan uretilir; hata -> 500 {"hata": "ic_hata"}.
- UDP kesif (yalniz izinli kaynaklara, IP basina hiz sinirli; tablo dolunca en eski IP atilir): etiketsiz "OPUS?v2"ye
  YALNIZ eslestirme kodu acikken "OPUS!v2 <port> <kimlik.kesif_etiketi>" (kod anahtariyla HMAC; bu IP + kapi; kodu giren
  telefon sahte cevaplari ayiklar). Eslesmis telefonun yeniden kesfi HMAC'li istekle: "OPUS?v2 <zaman> <nonce>
  <etiket>" -> esli anahtarla dogrulanirsa "OPUS!v2 <port> <kimlik.kesif_cevap_etiketi>". Baska hicbir istege cevap
  yok: agdaki cihazlar uygulamanin varligini UDP'den ogrenemez (tur 3 B8). HTTP cevaplarinda Server basligi yok.
"""
import ipaddress
import logging
import re
import select
import socket
import threading
import time

from . import kimlik as km
from .cevap_onbellegi import CevapOnbellegi

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

PORTLAR = tuple(range(47815, 47821))
KESIF_PORTU = 47815
EN_BUYUK_GOVDE = 64 * 1024
# Muhurlenecek cevap govdesinin (duz) ust siniri: telefon muhurlu govdeyi en cok 64 KiB + 28 bayt okur (Tasima.kt
# SoketHttp.GOVDE_SINIRI). Asan cevap yerine muhurlu 500 {"hata": "cevap_buyuk"} gider; telefon bunu "ulasilamiyor"dan
# ayri gosterir.
EN_BUYUK_CEVAP = 64 * 1024
CEVAP_BUYUK = {"hata": "cevap_buyuk"}
_CL_RE = re.compile(r"[0-9]{1,6}")             # Content-Length: yalniz ASCII rakam
DURUM_DOLGU_KOVA = 512              # muhurlu JSON cevaplari bu kadar baytin katina boslukla doldurulur
DURUM_YOLU = "/v2/durum"
BAGLANTI_SURESI = 8.0                # istegi okuma icin baglanti basina toplam sure
YAZMA_SURESI = 5.0                   # cevabi yazma icin
EN_FAZLA_IS = 8                      # ayni anda islenen baglanti (IP basina 2: dolduran 4 ayri IP ister)
EN_FAZLA_IP_BAGLANTI = 2             # tek IP ayni anda en cok bu kadar yuva tutar
KESIF_ISTEGI = b"OPUS?v2"
KESIF_ADI = "Opus"                   # (eski) kesif cevabi; tur 3 B8'den beri gonderilmez, eski testler/araclar icin
KESIF_EN_UZUN = 128                  # kesif istegi en cok (esli istek 84 bayt)
KESIF_HIZI = 2.0                     # IP basina cevap/sn (kova dolum hizi)
KESIF_KOVA = 4.0
EN_FAZLA_KESIF_IP = 64
SECIM_ARALIGI = 0.25
BASLIK_PAYI = 16 * 1024              # istek satiri + basliklar icin bayt payi (govde ayrica EN_BUYUK_GOVDE)
YARIM_ESIK_SN = 1.0                  # yuvalar doluyken bu kadar suredir basligini bitirmemis baglanti kesilebilir
OKUMA_DILIMI = 0.1                   # yarim baglanti okurken kesilme isareti bu aralikla yoklanir
YER_BEKLE_SN = 0.5                   # yarim baglanti kesildikten sonra yuvanin bosalmasi icin bekleme
EN_FAZLA_YAS_IP = 1024               # IP yasi tablosu (ag_baglanti modul notu) siniri
YAS_UNUTMA_SN = 30.0                 # bu kadar suredir gorulmeyen IP'nin yasi unutulur

_OZEL = tuple(ipaddress.ip_network(a) for a in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                                                 "127.0.0.0/8"))


def _ip(metin):
    try:
        a = ipaddress.ip_address(str(metin).split("%", 1)[0])
    except ValueError:
        return None
    if a.version == 6 and a.ipv4_mapped is not None:
        a = a.ipv4_mapped
    return a


def kaynak_uygun(ip, izinli_aglar):
    """Ozel (RFC1918/link-local/loopback) IPv4 VE izinli alt aglardan birinde mi."""
    a = _ip(ip)
    if a is None or a.version != 4 or not any(a in ag for ag in _OZEL):
        return False
    return any(a in ag for ag in izinli_aglar if ag.version == 4)


def _ozel_baglama(sock):
    ex = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
    if ex is not None:
        sock.setsockopt(socket.SOL_SOCKET, ex, 1)


# Baglanti/yuva yonetimi ve tek istegin islenmesi ayri modullerde (sabitler burada kalir, calisma aninda okunur).
from .ag_baglanti import _HttpSunucu, _SonTarihliOkuyucu, _Yazici  # noqa: E402,F401
from .ag_isleyici import _Isleyici, durum_dolgusu  # noqa: E402,F401


class EsitlemeSunucusu:
    """HTTP + UDP kesif. baslat() hata verirse (kapi dolu vb.) OSError yukari cikar ve hicbir soket acik kalmaz."""

    def __init__(self, adres, dogrulayici, isleyici, izinli_aglar, portlar=PORTLAR, kesif_portu=KESIF_PORTU,
                 pc_adi=None, saat=time.time, oncelikli_ip=None, eslestirme_acik=None):
        self.adres = adres
        self.dogrulayici = dogrulayici
        self.isleyici = isleyici
        self.izinli_aglar = list(izinli_aglar)
        self.portlar = tuple(portlar)
        self.kesif_portu = kesif_portu
        self.pc_adi = _pc_adi(pc_adi)
        self.saat = saat
        self.oncelikli_ip = oncelikli_ip               # () -> esli telefonun son IP'si | None
        self.eslestirme_acik = eslestirme_acik         # () -> eslestirme kodu acik / onay bekleniyor mu (yuva ayrilir)
        # Idempotent olmayan yazmalarin cevabi kaybolursa telefon AYNI istegi yeniden gonderir (cevap_onbellegi).
        self.cevap_onbellegi = CevapOnbellegi(time.monotonic)
        self._http = None
        self._udp = None
        self._dur = threading.Event()
        self._isler = []
        self.kesif_hatasi = None
        self._kovalar = {}                         # ip -> [jeton, zaman]

    @property
    def port(self):
        return self._http.server_address[1] if self._http is not None else None

    @property
    def kesif_port(self):
        try:
            return self._udp.getsockname()[1] if self._udp is not None else None
        except OSError:
            return None

    def calisiyor(self):
        return self._http is not None and any(t.is_alive() for t in self._isler)

    def baslat(self):
        son = None
        for p in self.portlar:
            try:
                h = _HttpSunucu((self.adres, p), _Isleyici)
            except OSError as e:
                son = e
                continue
            h.esitleme = self
            self._http = h
            break
        if self._http is None:
            raise son or OSError("kapı açılamadı")
        self._dur.clear()
        t = threading.Thread(target=self._http.serve_forever, kwargs={"poll_interval": SECIM_ARALIGI},
                             name="telefon-esitleme-http", daemon=True)
        t.start()
        self._isler = [t]
        if self.kesif_portu is not None:
            try:
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                try:
                    _ozel_baglama(u)
                    u.bind((self.adres, self.kesif_portu))
                except OSError:
                    u.close()
                    raise
                self._udp = u
                k = threading.Thread(target=self._kesif_dongusu, args=(u, self._dur), name="telefon-esitleme-kesif",
                                     daemon=True)
                k.start()
                self._isler.append(k)
            except OSError as e:
                self.kesif_hatasi = e
                _log.info("telefon keşfi açılamadı (elle IP girilebilir): %s", e)
        return self.port

    def durdur(self, bekle=1.0):
        """Acik baglantilari keser, dongulerin bitmesini en fazla ~bekle sn bekler (cagiran donmaz)."""
        self._dur.set()
        h, self._http = self._http, None
        if h is not None:
            h.aktifleri_kes()
            kapat = threading.Thread(target=h.shutdown, daemon=True, name="telefon-esitleme-kapat")
            kapat.start()
            kapat.join(bekle)
            h.server_close()
        u, self._udp = self._udp, None
        for t in self._isler:
            t.join(bekle)
        if u is not None:
            u.close()
        self._isler = []

    def aktif_baglanti(self):
        return self._http.aktif_sayisi() if self._http is not None else 0

    # ---- kesif
    def _hiz_uygun(self, ip):
        simdi = time.monotonic()
        k = self._kovalar.get(ip)
        if k is None:
            if len(self._kovalar) >= EN_FAZLA_KESIF_IP:
                self._kovalar = {a: v for a, v in self._kovalar.items() if simdi - v[1] < 10}
                if len(self._kovalar) >= EN_FAZLA_KESIF_IP:
                    # Tablo dolu: yeni geleni reddetmek yerine en eski kayit atilir. UDP kaynak IP'si yerel agda kolayca
                    # taklit edilir; reddetmek, 64 sahte IP ile telefonun kesfini engellemeye yeterdi.
                    del self._kovalar[min(self._kovalar, key=lambda a: self._kovalar[a][1])]
            k = self._kovalar[ip] = [KESIF_KOVA, simdi]
        k[0] = min(KESIF_KOVA, k[0] + (simdi - k[1]) * KESIF_HIZI)
        k[1] = simdi
        if k[0] < 1:
            return False
        k[0] -= 1
        return True

    def kesif_cevabi(self, veri=b""):
        """Kesif istegine cevap | None (cevap verilmez; tur 3 B8: parmak izi yok).
        - Etiketsiz "OPUS?v2": YALNIZ eslestirme kodu acikken, kod anahtariyla etiketli cevap (kodu giren telefon gercek
          PC'yi ayirir). Kod yokken etiketsiz istege hic cevap verilmez.
        - "OPUS?v2 <zaman> <nonce> <etiket>": esli (ya da onceki) anahtarla dogrulanirsa istegin nonce'una ve bu IP +
          kapiya bagli HMAC'li cevap (km.kesif_cevap_etiketi)."""
        if veri.strip() == KESIF_ISTEGI:
            f = getattr(self.dogrulayici, "bekleyen_anahtari", None)
            ka = f() if callable(f) else None
            if not ka:
                return None
            return f"OPUS!v2 {self.port} {km.kesif_etiketi(ka, self.adres, self.port)}".encode("utf-8")
        cozum = km.esli_kesif_istegini_coz(veri)
        f = getattr(self.dogrulayici, "kesif_dogrula", None)
        if cozum is None or not callable(f):
            return None
        zaman, nonce, etiket = cozum
        kok = f(zaman, nonce, etiket)
        if kok is None:
            return None
        return f"OPUS!v2 {self.port} {km.kesif_cevap_etiketi(kok, nonce, self.adres, self.port)}".encode("utf-8")

    def _kesif_dongusu(self, u, dur):
        while not dur.is_set():
            try:
                hazir, _, _ = select.select([u], [], [], SECIM_ARALIGI)
            except (OSError, ValueError):
                return
            if not hazir:
                continue
            try:
                veri, adr = u.recvfrom(KESIF_EN_UZUN)
            except OSError:
                continue
            if not kaynak_uygun(adr[0], self.izinli_aglar) or not self._hiz_uygun(adr[0]):
                continue
            cevap = self.kesif_cevabi(veri)
            if cevap is None:
                continue
            try:
                u.sendto(cevap, adr)
            except OSError:
                pass


def _pc_adi(ad=None):
    """Kesif ve /v2/durum icin kisa bilgisayar adi: yazdirilabilir, bosluksuz, en fazla 40 karakter."""
    ad = ad if ad is not None else socket.gethostname()
    temiz = "".join(ch for ch in str(ad) if ch.isprintable() and not ch.isspace())[:40]
    return temiz or "PC"
