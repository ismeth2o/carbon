"""Telefon esitleme HTTP sunucusu: tek istegin islenmesi (Qt'siz, yalniz stdlib). Bkz. ag.py modul notu ve
docs/sozlesme-esitleme.md §1, §5-6.

Sira: govde siniri ve bicim -> kimlik.Dogrulayici (muhur/imza, zaman, nonce, IP kilidi) -> isleyici (ana is parcacigina
aktarim denetleyicide) -> cevap: dolgu, boyut siniri, adres baglama, muhur (eslestirmede HMAC). Sabitler ag.py'dedir ve
calisma aninda oradan okunur.
"""
import http.server
import io
import json
import time

from . import ag
from . import cevap_onbellegi as co
from . import kimlik as km
from .ag_baglanti import _SonTarihliOkuyucu, _Yazici

_log = ag._log

MESGUL = {"hata": "mesgul"}
# Ayni istegin tekrari ilk istegin cevabini en cok bu kadar bekler (ilk istegin isi denetleyici.KOPRU_ZAMAN_ASIMI = 5 sn).
TEKRAR_BEKLEME_SN = 8.0


class _Isleyici(http.server.BaseHTTPRequestHandler):
    server_version = "Opus"
    sys_version = ""
    protocol_version = "HTTP/1.0"

    def setup(self):
        self.connection = self.request
        self.connection.settimeout(ag.BAGLANTI_SURESI)
        srv, req = self.server, self.request
        kesildi = (lambda: srv.kesildi_mi(req)) if hasattr(srv, "kesildi_mi") else None
        self.rfile = io.BufferedReader(_SonTarihliOkuyucu(self.connection, time.monotonic() + ag.BAGLANTI_SURESI,
                                                         kesildi=kesildi))
        self.wfile = _Yazici(self.connection)

    def log_message(self, fmt, *args):            # stderr'e yazma
        _log.debug("esitleme %s - %s", self.client_address[0], fmt % args)

    def send_response(self, code, message=None):
        """Server basligi gonderilmez ("Opus" adi agdaki tarayiciya uygulamayi ele vermesin). Ilk bayt yazilmadan once
        baglantinin IP payi ve yuvasi geri verilir (ag_baglanti._HttpSunucu.cevap_basliyor)."""
        basliyor = getattr(self.server, "cevap_basliyor", None)
        if callable(basliyor):
            basliyor(self.request)
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())

    def send_error(self, code, message=None, explain=None):
        """Bozuk istek / desteklenmeyen metot: govdesiz, bilgisiz cevap."""
        try:
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
        except OSError:
            pass

    def do_GET(self):
        self._isle("GET")

    def do_POST(self):
        self._isle("POST")

    def _bos(self, durum):
        self.send_error(durum)

    def _saat_hatasi(self, srv):
        """Anahtarla dogrulanmis ama zamani +-60 sn disinda kalan istek: 401 + sifresiz {"hata": "saat", "pc_zaman": sn}.
        Gizli bir sey yok (PC'nin duvar saati); muhurlenmez cunku telefon farkli saatle cevap muhrunu dogrulayamaz.
        Telefon bunu YALNIZ teshis icin kullanir (kimlik karari degil): "telefonun saati X dk farkli" der."""
        veri = json.dumps({"hata": "saat", "pc_zaman": int(srv.saat())}, separators=(",", ":")).encode("ascii")
        try:
            self.send_response(401)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(veri)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(veri)
        except OSError:
            pass

    def _isle(self, metot):
        srv = self.server.esitleme
        dog = srv.dogrulayici
        ip = self.client_address[0]
        if self.headers.get("Transfer-Encoding") is not None:
            return self._bos(429 if dog.hata_say(ip) else 400)
        cl = self.headers.get("Content-Length")
        if cl is None or cl == "":
            uzunluk = 0
        elif ag._CL_RE.fullmatch(cl):                  # yalniz 1-6 hane ("1_0", "+10", "10 " -> 400)
            uzunluk = int(cl)
        else:
            uzunluk = -1
        if uzunluk < 0:
            return self._bos(429 if dog.hata_say(ip) else 400)
        if uzunluk > ag.EN_BUYUK_GOVDE:
            return self._bos(429 if dog.hata_say(ip) else 413)
        govde = self.rfile.read(uzunluk) if uzunluk else b""
        if len(govde) != uzunluk:
            return self._bos(400)
        # Yuva ancak govde de tamamen gelince "tamam" sayilir: basligi hizla bitirip govdeyi damla damla gonderen
        # baglanti da yuvalar doluyken kesilebilir.
        bildir = getattr(self.server, "basliklar_okundu", None)
        if callable(bildir) and bildir(self.request) is False:
            return                                    # yuvasi tam bu arada kesildi: islenmez (cevap gidemez)
        if metot == "GET" and govde:                 # GET'te govde yok (muhur baslikta)
            return self._bos(429 if dog.hata_say(ip) else 400)
        onbellek = getattr(srv, "cevap_onbellegi", None) if metot == "POST" else None
        nonce = self.headers.get(km.BASLIK_NONCE)
        iz = co.istek_izi(metot, self.path, self.headers.get(km.BASLIK_ZAMAN), govde) if onbellek is not None else None
        tekrar = (lambda n: onbellek.bul(n, iz) is not None) if onbellek is not None else None
        sonuc, tur, anahtar, duz = dog.dogrula(metot, self.path, self.headers, govde, ip, tekrar=tekrar)
        if sonuc == km.KILITLI:
            return self._bos(429)
        if sonuc == km.SAAT:
            return self._saat_hatasi(srv)
        if sonuc == km.ACILIS:
            # PC yeni acildi, istek acilistan once yakalanmis olabilir: islenmez. Muhurlu 503 mesgul: telefon "islenmedi"
            # bilir ve biraz sonra YENI istekle dener (kimlik.Dogrulayici.acilis_anahtarlari).
            return self._muhurlu_gonder(metot, tur, anahtar, nonce, 503, durum_dolgusu(_json(MESGUL)))
        if sonuc == km.TEKRAR:
            return self._tekrar_cevabi(metot, tur, anahtar, nonce, onbellek.bul(nonce, iz))
        if sonuc != km.TAMAM:
            return self._bos(401)
        dogrulandi = getattr(self.server, "kimlik_dogrulandi", None)
        if callable(dogrulandi):
            dogrulandi(self.request)                  # IP'nin yarim baglanti yasi sifirlanir (ag_baglanti)
        kayit = onbellek if onbellek is not None and tur == km.ESLI else None
        if kayit is not None:
            kayit.baslat(nonce, iz)
        try:
            durum, veri = self._cevap_uret(srv, metot, tur, anahtar, duz, ip)
        except BaseException:
            if kayit is not None:
                kayit.birak(nonce)
            raise
        if kayit is not None:
            kayit.bitir(nonce, durum, veri)
        if durum == 401:                           # anahtar bu arada gecersiz oldu: sifresiz, bos
            return self._bos(401)
        self._muhurlu_gonder(metot, tur, anahtar, nonce, durum, veri)

    def _cevap_uret(self, srv, metot, tur, anahtar, duz, ip):
        """Dogrulanmis istegi isler -> (durum, duz cevap baytlari; dolgulu, muhurlenmemis). 401 -> (401, None)."""
        # Dogrulanmis istek zamani (+-60 sn icinde): PC - telefon saat farki; oturum zamanlari PC saatine cevrilir.
        saat_farki = int(srv.saat()) - int(self.headers.get(km.BASLIK_ZAMAN))
        try:
            durum, nesne = srv.isleyici(metot, self.path, duz, tur, anahtar, ip, saat_farki)
        except Exception:                          # noqa: BLE001
            _log.exception("eşitleme isleyici hatası")
            durum, nesne = 500, {"hata": "ic_hata"}
        if durum == 401:
            return 401, None
        durum = int(durum)
        uret = getattr(nesne, "govde_uret", None)
        if uret is not None:                       # hazir bayt govde (orn. zlib'li gecmis): bu is parcaciginda uretilir
            try:
                veri = uret()
            except Exception:                      # noqa: BLE001
                _log.exception("eşitleme cevap gövdesi üretilemedi")
                durum, nesne, uret = 500, {"hata": "ic_hata"}, None
        if uret is None:
            veri = b"" if nesne is None else json.dumps(nesne, ensure_ascii=False, default=str).encode("utf-8")
            if tur != km.BEKLEYEN and veri:
                # Her muhurlu JSON cevabi (her durum kodu) kovaya doldurulur: boyu icerigi (engel acik mi, acil hak
                # kullanildi mi) agdaki dinleyiciye gostermesin.
                veri = durum_dolgusu(veri)
        if len(veri) > ag.EN_BUYUK_CEVAP:
            _log.warning("eşitleme cevabı çok büyük (%s, %d bayt); telefona gönderilmedi", self.path, len(veri))
            durum = 500
            veri = _json(ag.CEVAP_BUYUK)
            if tur != km.BEKLEYEN:
                veri = durum_dolgusu(veri)
        return durum, veri

    def _tekrar_cevabi(self, metot, tur, anahtar, nonce, kayit):
        """Ayni istegin (bayt bayt) tekrari: islem YAPILMAZ. Ilk istegin cevabi (gerekirse bitmesi beklenerek) yeni cevap
        zamaniyla yeniden muhurlenir. Ilk istek bekleme suresinde bitmediyse muhurlu 503 mesgul (pratikte olmaz: ilk
        istegin isi ana is parcaciginda en cok denetleyici.KOPRU_ZAMAN_ASIMI surer)."""
        sonuc = kayit.bekle(TEKRAR_BEKLEME_SN) if kayit is not None else None
        if sonuc is None:
            return self._muhurlu_gonder(metot, tur, anahtar, nonce, 503, durum_dolgusu(_json(MESGUL)))
        durum, veri = sonuc
        if durum == 401:
            return self._bos(401)
        self._muhurlu_gonder(metot, tur, anahtar, nonce, durum, veri or b"")

    def _muhurlu_gonder(self, metot, tur, anahtar, nonce, durum, veri):
        """Cevap: zaman + istegin nonce'u + (istendiyse) PC adresi AAD'ye baglanir; esli/aday anahtarla muhurlenir,
        eslestirme (kod anahtari) cevabi HMAC ile imzalanir."""
        srv = self.server.esitleme
        zaman = str(int(srv.saat()))
        # Adres baglama: istek istediyse cevap AAD'si PC'nin dinledigi ip:port ile biter. Telefon baglandigi adresle
        # dogrular; aradaki aktarici (baska IP) gecerli cevap uretemez. Eslestirme (HMAC) cevabinda yok.
        adres = None
        if tur != km.BEKLEYEN and self.headers.get(km.BASLIK_ADRES) == "1":
            adres = "%s:%d" % self.server.server_address[:2]
        aad = km.cevap_aad(metot, self.path, durum, zaman, nonce, adres)
        if tur == km.BEKLEYEN:
            tip, ek = "application/json; charset=utf-8", {km.BASLIK_IMZA: km.eslestirme_imzasi(anahtar, aad, veri)}
        else:
            tip, ek = "application/octet-stream", {}
            veri = km.muhurle(km.yon_anahtarlari(anahtar)[1], veri, aad)
        self.send_response(durum)
        self.send_header("Content-Type", tip)
        self.send_header("Content-Length", str(len(veri)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(km.BASLIK_ZAMAN, zaman)
        self.send_header(km.BASLIK_NONCE, nonce)
        for k, v in ek.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(veri)


def _json(nesne):
    return json.dumps(nesne, separators=(",", ":")).encode("ascii")


def durum_dolgusu(veri, kova=None):
    """JSON baytlarini sonuna ASCII bosluk ekleyerek bir sonraki `kova` katina tamamlar (muhurlemeden once). JSON
    sondaki boslugu yok sayar: Python json.loads ve telefon ag/Json.kt oku() (bosluk() sonra "fazla veri" denetimi) eski
    surumde de okur. Her muhurlu JSON cevabinda (bos govde ve zlib'li /v2/gecmis haric): duruma gore degisen uzunluk
    sifreli icerigi ele vermesin. Telefon da POST govdelerini ayni kovaya doldurur (Protokol.dolgu)."""
    return veri + b" " * ((-len(veri)) % int(ag.DURUM_DOLGU_KOVA if kova is None else kova))
