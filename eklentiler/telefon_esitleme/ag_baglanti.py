"""Telefon esitleme HTTP sunucusu: baglanti ve yuva yonetimi (Qt'siz, yalniz stdlib). Bkz. ag.py modul notu.

- _SonTarihliOkuyucu: baglanti basina TOPLAM okuma suresi (monotonic son tarih) ve bayt siniri; yuvasi geri alinan
  baglanti en gec bir okuma diliminde birakilir.
- _HttpSunucu: en cok EN_FAZLA_IS baglanti (IP basina EN_FAZLA_IP_BAGLANTI); yuvalar doluyken istegini bitirmemis bir
  baglanti kesilebilir; esli telefonun son IP'sine bir yuva ayrilir ve o baglanti hic kesilmez; eslestirme kodu acikken
  yeni gelen bir IP'ye bir yuva daha ayrilir.

Yarim baglantinin "yasi" IP basina olculur: IP'nin kimligi dogrulanmis son isteginden (yoksa ilk gorulmesinden) beri.
Baglantilarini surekli kapatip yeniden acan (her biri YARIM_ESIK_SN'den genc) ama hicbir istegi dogrulanmayan IP de
boylece kesilebilir; gercek telefonun her istegi milisaniyeler icinde biter ve dogrulanir, yasi sifirlanir.
Sabitler ag.py'dedir ve calisma aninda oradan okunur (testler ag.X'i degistirebilir).
"""
import http.server
import io
import socket
import sys
import threading
import time

from . import ag

_log = ag._log


class _SonTarihliOkuyucu(io.RawIOBase):
    """Soketten okur; her okumada kalan sure = son tarih - simdi (yavas istemci toplam sureyi uzatamaz). Toplam
    okunan bayt da sinirli: kimlik dogrulamadan once megabaytlarca baslik ayristirilmasin."""

    def __init__(self, soket, son_tarih, en_cok=None, kesildi=None):
        super().__init__()
        self._s, self._son = soket, son_tarih
        self._kalan_bayt = ag.BASLIK_PAYI + ag.EN_BUYUK_GOVDE if en_cok is None else en_cok
        self._kesildi = kesildi

    def readable(self):
        return True

    def readinto(self, b):
        kalan = self._son - time.monotonic()
        if kalan <= 0:
            raise TimeoutError("bağlantı süresi doldu")
        if self._kalan_bayt <= 0:
            raise ConnectionError("istek çok büyük")
        while True:
            if self._kesildi is not None and self._kesildi():
                raise ConnectionError("yuva baska baglantiya verildi")
            kalan = self._son - time.monotonic()
            if kalan <= 0:
                raise TimeoutError("bağlantı süresi doldu")
            # Kisa dilimlerle beklenir: yuvasi kesilen baglanti (Windows'ta shutdown bekleyen recv'i uyandirmayabilir)
            # en gec bir dilimde birakir.
            self._s.settimeout(min(kalan, ag.OKUMA_DILIMI) if self._kesildi is not None else kalan)
            try:
                n = self._s.recv_into(memoryview(b)[:self._kalan_bayt])
            except (TimeoutError, socket.timeout):
                if self._kesildi is None:
                    raise
                continue
            except OSError:
                # Windows: yerel shutdown sonrasi recv duz OSError (WSAESHUTDOWN) verebilir; kesilen yuva icin
                # ConnectionError'a cevrilir ki uyari/traceback yazilmasin.
                if self._kesildi is not None and self._kesildi():
                    raise ConnectionError("yuva baska baglantiya verildi") from None
                raise
            self._kalan_bayt -= n
            return n


class _Yazici(io.RawIOBase):
    def __init__(self, soket):
        super().__init__()
        self._s = soket

    def writable(self):
        return True

    def write(self, b):
        self._s.settimeout(ag.YAZMA_SURESI)
        self._s.sendall(b)
        return len(b)


class _HttpSunucu(http.server.HTTPServer):
    allow_reuse_address = False
    # Isletim sistemi baglanti kuyrugu: 8 iken yarim baglanti acan 8 IP kuyrugu doldurup esli telefonun baglantisini ara
    # sira reddettiriyordu; bekleyen baglanti en gec bir okuma diliminde siraya girer.
    request_queue_size = 64
    timeout = ag.SECIM_ARALIGI

    def __init__(self, *a, **k):
        self._yer = threading.BoundedSemaphore(ag.EN_FAZLA_IS)
        self._ayrilmis = threading.BoundedSemaphore(1)  # yalniz esli telefonun son IP'si (yuvalar doluyken)
        self._aktif = {}                               # baglanti -> [baslangic (monoton), istek tamam mi, ayrilmis mi]
        # baglanti -> (ip, yuva): henuz geri verilmemis IP payi ve yuva. Cevap yazilmaya baslamadan ONCE geri verilir
        # (cevap_basliyor): istemci cevabi okuyup hemen yeni istek acarsa onceki baglantinin is parcacigi henuz
        # bitmemis olsa da IP payi dolu sayilmaz (sirali hizli istemci cevapsiz kapatilmaz).
        self._tutulan = {}
        self._ip_sayac = {}
        self._aktif_kilit = threading.Lock()
        self._kesilen = set()                          # yuvasi geri alinan (yarim) baglantilar
        self._eslestirme = threading.BoundedSemaphore(1)   # kod acikken yeni gelen IP (yuvalar doluyken)
        self._ip_ilk = {}                              # ip -> [dogrulanmamis etkinligin basi, son gorulme] (monoton)
        super().__init__(*a, **k)

    def server_bind(self):
        ag._ozel_baglama(self.socket)
        super().server_bind()

    def verify_request(self, request, client_address):
        return ag.kaynak_uygun(client_address[0], self.esitleme.izinli_aglar)

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self._aktif_kilit:
            if self._ip_sayac.get(ip, 0) >= ag.EN_FAZLA_IP_BAGLANTI:
                ip = None                              # bu IP'nin payi dolu: bekletme, kapat
            else:
                self._ip_sayac[ip] = self._ip_sayac.get(ip, 0) + 1
                self._ip_gordu(ip, time.monotonic())
        if ip is None:
            self.shutdown_request(request)
            return
        yer = self._yer_al(ip)
        if yer is None and self._yarim_birini_kes():   # yuvalari yarim istekle tutan biri yeni gelenleri kilitlemesin
            yer = self._yer_al(ip, bekle=ag.YER_BEKLE_SN)
        if yer is None:
            self._ip_birak(ip)
            self.shutdown_request(request)
            return
        # Esli telefon (son IP'si) hangi yuvada olursa olsun kesilmez: yavas Wi-Fi'de normal yuvaya dusse de korunur.
        korunan = yer is self._ayrilmis or self._oncelikli_mi(ip)
        with self._aktif_kilit:
            self._aktif[request] = [time.monotonic(), False, korunan, ip]
            self._tutulan[request] = (ip, yer)
        try:
            threading.Thread(target=self._isle_ve_birak, args=(request, client_address, yer), daemon=True,
                             name="telefon-esitleme-istek").start()
        except RuntimeError:                           # is parcacigi acilamadi: yuva ve IP payi geri verilir
            with self._aktif_kilit:
                self._aktif.pop(request, None)
            self.shutdown_request(request)
            self._tutulani_birak(request)

    def _yer_al(self, ip, bekle=0.0):
        """Bos yuva; hepsi mesgulse esli telefonun son IP'sine ayrilmis yuva, eslestirme kodu acikken de yeni gelen bir
        IP'ye (yasi YARIM_ESIK_SN'den kucuk) eslestirme yuvasi. Bulunamazsa None."""
        son = time.monotonic() + bekle
        while True:
            if self._yer.acquire(blocking=False):
                return self._yer
            if self._oncelikli_mi(ip) and self._ayrilmis.acquire(blocking=False):
                return self._ayrilmis
            if self._eslestirme_acik() and self._yeni_ip_mi(ip) and self._eslestirme.acquire(blocking=False):
                return self._eslestirme
            if time.monotonic() >= son:
                return None
            time.sleep(0.02)

    # ---- IP yasi (dogrulanmamis etkinlik)
    def _ip_gordu(self, ip, simdi):
        """(kilit altinda) Yeni baglanti: IP'nin dogrulanmamis etkinligi yoksa simdi baslar. Tablo sinirli: uzun suredir
        gorulmeyenler atilir; yine doluysa en eski atilir (atilan IP yeniden gelirse yasi sifirdan baslar)."""
        k = self._ip_ilk.get(ip)
        if k is None:
            if len(self._ip_ilk) >= ag.EN_FAZLA_YAS_IP:
                self._ip_ilk = {a: v for a, v in self._ip_ilk.items() if simdi - v[1] < ag.YAS_UNUTMA_SN}
                if len(self._ip_ilk) >= ag.EN_FAZLA_YAS_IP:
                    del self._ip_ilk[min(self._ip_ilk, key=lambda a: self._ip_ilk[a][1])]
            self._ip_ilk[ip] = [simdi, simdi]
        else:
            if simdi - k[1] >= ag.YAS_UNUTMA_SN:
                k[0] = simdi                           # uzun sessizlikten sonra yeniden basliyor
            k[1] = simdi

    def _ip_yasi(self, ip, simdi):
        k = self._ip_ilk.get(ip)
        return simdi - k[0] if k is not None else 0.0

    def _yeni_ip_mi(self, ip):
        with self._aktif_kilit:
            return self._ip_yasi(ip, time.monotonic()) < ag.YARIM_ESIK_SN

    def kimlik_dogrulandi(self, request):
        """Isleyici: istek anahtarla dogrulandi (esli/aday/eslestirme). IP'nin yasi sifirlanir."""
        with self._aktif_kilit:
            k = self._aktif.get(request)
            if k is not None:
                self._ip_ilk.pop(k[3], None)

    def _eslestirme_acik(self):
        try:
            f = getattr(self.esitleme, "eslestirme_acik", None)
            return bool(f()) if callable(f) else False
        except Exception:                              # noqa: BLE001
            return False

    def kesildi_mi(self, request):
        with self._aktif_kilit:
            return request in self._kesilen

    def basliklar_okundu(self, request):
        """Istek (basliklar + govde) tamam: artik kesilemez. Bu arada kesildiyse False (istek islenmez, cevap
        zaten gidemez; telefon yeniden dener)."""
        with self._aktif_kilit:
            if request in self._kesilen:
                return False
            k = self._aktif.get(request)
            if k is not None:
                k[1] = True
            return True

    def _yarim_birini_kes(self):
        """Yuvalar doluyken: istegini (satir, basliklar, govde) bitirmemis ve IP'sinin yasi (modul notu) en az
        ag.YARIM_ESIK_SN olan en yasli baglantiyi keser. Gercek telefon istegi milisaniyeler icinde biter ve dogrulanir;
        yarim baglantiyla (doner baglantilarla da) yuva tutan kesilir. Esli telefona ayrilmis yuvadaki ya da esli
        telefonun son IP'sinden gelen baglanti hic kesilmez (yavas Wi-Fi'deki telefon korunur)."""
        simdi = time.monotonic()
        # Secim ve isaretleme TEK kilit altinda: arada baglanti biterse (finally _aktif'ten silerse) kapanmis soket
        # _kesilen'de kalmaz, basligini yeni bitiren gercek istek de kesilmez.
        with self._aktif_kilit:
            adaylar = []
            for r, (t0, tamam, ayrilmis, ip) in self._aktif.items():
                if tamam or ayrilmis or r in self._kesilen:
                    continue
                yas = max(simdi - t0, self._ip_yasi(ip, simdi))
                if yas >= ag.YARIM_ESIK_SN:
                    adaylar.append((yas, -t0, r))
            if not adaylar:
                return False
            _yas, _t, r = max(adaylar, key=lambda x: x[:2])
            self._kesilen.add(r)
            # Kilit altinda: isleyici soketi bu arada kapatip ayni numara yeni baglantiya verilemez (shutdown bloklamaz).
            try:
                r.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        return True

    def _oncelikli_mi(self, ip):
        """LAN'daki baska cihazlar tum yuvalari yarim baglantiyla doldursa da esli telefon gecebilsin (kimlik yine
        muhurle dogrulanir; bu yalniz yuva onceligi)."""
        try:
            f = getattr(self.esitleme, "oncelikli_ip", None)
            hedef = f() if callable(f) else None
            return bool(hedef) and str(hedef) == str(ip)
        except Exception:                              # noqa: BLE001
            return False

    def _isle_ve_birak(self, request, client_address, yer=None):
        try:
            self.finish_request(request, client_address)
        except Exception:                              # noqa: BLE001
            self.handle_error(request, client_address)
        finally:
            with self._aktif_kilit:
                self._aktif.pop(request, None)
                self._kesilen.discard(request)
            self.shutdown_request(request)
            self._tutulani_birak(request)

    def cevap_basliyor(self, request):
        """Isleyici cevabin ilk baytini yazmadan once cagirir: IP payi ve yuva hemen geri verilir. Istemci bu cevabi
        okumadan yeni istek gonderemeyecegi icin (ag uzerinden once-sonra iliskisi) sirali istemcinin sonraki baglantisi
        onceki is parcacigi henuz kapanmamis olsa da reddedilmez. Cevap kisa (en cok 64 KiB + muhur, YAZMA_SURESI)."""
        self._tutulani_birak(request)

    def _tutulani_birak(self, request):
        """Baglantinin IP payini ve yuvasini TEK kez geri verir (cevap_basliyor ya da baglanti sonu, hangisi once)."""
        with self._aktif_kilit:
            tutulan = self._tutulan.pop(request, None)
            if tutulan is None:
                return
            ip, yer = tutulan
            self._ip_azalt(ip)
        yer.release()

    def _ip_azalt(self, ip):
        n = self._ip_sayac.get(ip, 0) - 1
        if n > 0:
            self._ip_sayac[ip] = n
        else:
            self._ip_sayac.pop(ip, None)

    def _ip_birak(self, ip):
        with self._aktif_kilit:
            self._ip_azalt(ip)

    def aktifleri_kes(self):
        with self._aktif_kilit:
            for s in list(self._aktif):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def aktif_sayisi(self):
        with self._aktif_kilit:
            return len(self._aktif)

    def handle_error(self, request, client_address):
        """Kapanista kasitli kesilen ya da istemcinin kopardigi baglanti olagandir: yalniz ayiklama kaydi."""
        hata = sys.exc_info()[1]
        if self.esitleme._dur.is_set() or isinstance(hata, (ConnectionError, TimeoutError)):
            _log.debug("eşitleme bağlantısı kapandı (%s): %s", client_address[0], hata)
            return
        _log.warning("eşitleme isteği işlenemedi (%s)", client_address[0], exc_info=True)
