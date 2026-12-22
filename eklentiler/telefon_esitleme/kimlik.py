"""Telefon esitleme v2: eslestirme kodu, kodla dogrulanan hibrit anahtar degisimi (P-384 ECDH + MODP-3072), iki adimli
taahhut-acma eslestirmesi, AES-256-GCM icerik muhru ve istek dogrulayici (Qt'siz; kripto temelleri kripto.py).

Tel bicimi, AAD alanlari, durum makinesi ve formuller: docs/sozlesme-esitleme.md (tek yazili tanim; telefon tarafi
telefon/.../ag/KriptoV2.kt + Protokol.kt ayni belgeye uyar). Tasarim gerekceleri ve tehdit modeli (ileri gizlilik,
ust veri, neden boyle): docs/kripto-v2-tasarim.md. Ortak test vektorleri: tests/vektorler/kripto_v2.json.

Ozet: kod 20 karakter (100 bit) -> kod_anahtari (yalniz /v2/eslestir HMAC'i). Eslestirme iki adim: telefon once
C = taahhut(cihaz_adi, A_ec, A_dh, r) gonderir, PC B_ec/B_dh doner, telefon ancak sonra A_ec/A_dh/r'yi acar. Boylece
kodu bilen araya giren kimse 6 haneli dogrulama kodunu ogutemez (bir tarafin degeri, oteki taraf kendininkini
sabitlemeden gorulmez). K_kok ve 6 hane T'den turer; icerik K_kok'tan tureyen iki yon anahtariyla muhurlenir.
"""
import hmac
import threading
import time
from collections import deque

from .kimlik_sabitleri import (  # noqa: F401
    SURUM, TAKIM, ALFABE, KOD_UZUNLUK, KOD_TUZU, T_ONEKI, BILGI_KOK, BILGI_SAS, BILGI_T2P, BILGI_P2T, AAD_ONEKI,
    ANAHTAR_BAYT, KOD_SURESI_SN, ZAMAN_PAYI_SN, NONCE_SURESI_SN, EN_FAZLA_NONCE, HATA_SINIRI, HATA_PENCERESI_SN,
    KILIT_SURESI_SN, EN_FAZLA_IP, DEFTER_SURUMU, SAAT_SINIRI, SAAT_NONCE_SURESI_SN, EN_FAZLA_SAAT_NONCE,
    CIHAZ_ADI_EN_UZUN, BASLIK_ZAMAN, BASLIK_NONCE, BASLIK_IMZA, BASLIK_MUHUR, BASLIK_ADRES, ADIM_TAAHHUT, ADIM_AC,
    TAAHHUT_ONEKI, TAAHHUT_SIR_BAYT, MUHUR_EN_KISA, _ZAMAN_RE, _NONCE_RE, _IMZA_RE, _MUHUR_RE, _EC_RE, _DH_RE,
    _TAAHHUT_RE, _SIR_RE, TAMAM, RED, KILITLI, SAAT, ACILIS, TEKRAR, ESLI, BEKLEYEN, ADAY, ONCEKI)
from .kimlik_bicim import (  # noqa: F401
    kod_uret, kod_bicimle, kod_normalle, kod_anahtari, lp, cihaz_adi_gecerli, ec_hex, ec_coz, dh_hex, dh_coz,
    eslestirme_ozeti, taahhut, taahhut_coz, sir_coz, anahtar_turet, sunucu_eslestir, yon_anahtarlari, istek_aad,
    cevap_aad, muhurle, muhur_ac, eslestirme_imzasi)
from .kimlik_kesif import (  # noqa: F401
    KESIF_BILGI, KESIF_ETIKET_HEX, kesif_etiketi, KESIF_ESLI_BILGI, KESIF_ISTEK_ONEKI, KESIF_CEVAP_ONEKI,
    _KESIF_ZAMAN_RE, kesif_anahtari, kesif_istek_etiketi, kesif_cevap_etiketi, esli_kesif_istegi,
    esli_kesif_istegini_coz)
from .kimlik_istemci import (  # noqa: F401
    istek_hazirla, eslestirme_istegi_hazirla, _cevap_zamani, cevap_ac, eslestirme_cevabi_dogru, IstemciEslestirmesi,
    _json)


# ---------------------------------------------------------------- sunucu tarafi dogrulayici
class Dogrulayici:
    """Istek dogrulayici (is parcacigi guvenli). Anahtarlar: esli (kalici), bekleyen (kod anahtari, sureli),
    aday (DH ile turetilmis, kullanici onayi bekleyen; sureli).

    Esli/aday anahtar = K_kok (istek AES-GCM ile acilir); bekleyen = kod_anahtari (yalniz HMAC imzali eslestirme).
    onceki: yeniden eslestirmede "Onayla"dan sonraki eski esli anahtar; taninir ama erisimi yoktur (RED, hata sayilir).
    dogrula(...) -> (TAMAM, ESLI|BEKLEYEN|ADAY, anahtar, duz_govde) | (ACILIS|TEKRAR, ESLI, anahtar, None)
                    | (RED|KILITLI|SAAT, None, None, None).
    SAAT yalniz muhuru/imzasi GECERLI (anahtari bilen) ama zamani pencere disinda olan istege, ACILIS acilis
    penceresindeki istege doner; dogrulanamayan her istek RED/KILITLI'dir (yabanciya bilgi verilmez)."""

    def __init__(self, saat=time.time):
        self._saat = saat
        self._kilit = threading.Lock()
        self._anahtar = None
        self._bekleyen = None                      # (anahtar, bitis_sn)
        self._aday = None                          # (anahtar, bitis_sn)
        self._onceki = None                        # (anahtar, bitis_sn)
        self._nonceler = {}                        # nonce -> gorulme zamani
        self._saat_nonceleri = {}                  # SAAT/ACILIS cevabi verilmis nonce -> zaman
        self._kesif_nonceleri = {}                 # dogrulanmis esli kesif istegi nonce -> zaman
        self._ipler = {}                           # ip -> {"hatalar": deque, "kilit": bitis}
        # Nonce defteri bellektedir. Diskten yuklenen (onceki calismada da gecerli olan) anahtarlar icin acilis penceresi:
        # bkz. acilis_anahtarlari. Acilistan sonra eslesen anahtarin onceden yakalanmis istegi olamaz: ona uygulanmaz.
        self._acilis = int(saat())
        self._acilis_kokleri = ()
        self._pencere = False
        self._onceki_goruldu = None                # onceki (erisimi kapali) anahtarla son dogrulanan istek
        self._donmus = False                       # defter_disa(dondur=True) sonrasi: yeni istek kabul edilmez

    # ---- anahtarlar
    def anahtar_ayarla(self, anahtar):
        with self._kilit:
            self._anahtar = bytes(anahtar) if anahtar else None

    def anahtar(self):
        with self._kilit:
            return self._anahtar

    def bekleyen_ayarla(self, anahtar, bitis=None):
        with self._kilit:
            self._bekleyen = (bytes(anahtar), float(bitis)) if anahtar else None

    def aday_ayarla(self, anahtar, bitis=None):
        with self._kilit:
            self._aday = (bytes(anahtar), float(bitis)) if anahtar else None

    def onceki_ayarla(self, anahtar, bitis=None):
        """bitis None: suresiz (kullanici karar verene ya da teyit gelene dek; anahtarin zaten erisimi yok)."""
        with self._kilit:
            self._onceki = (bytes(anahtar), float("inf") if bitis is None else float(bitis)) if anahtar else None
            self._onceki_goruldu = None

    def esli_mi(self):
        with self._kilit:
            return self._anahtar is not None

    # ---- acilis penceresi ve nonce defterinin kapanista saklanmasi
    def acilis_anahtarlari(self, kokler, defter=None):
        """Uygulama acilisinda diskten yuklenen anahtarlari bildirir. Onceki calismanin nonce defteri bellekteydi: o
        calismada kabul edilmis bir istek, telefonun saati PC'den ileride oldugu icin (z = t + fark, fark <= 60 sn)
        hizli bir yeniden acilistan sonra hala +-ZAMAN_PAYI_SN penceresinde olabilir ve bos defterle yeniden kabul
        edilirdi. Bu yuzden bu anahtarlarla gelen ve zamani `acilis + ZAMAN_PAYI_SN`'den once olan istek kabul edilmez
        (ACILIS): acilistan once yakalanan her istegin zamani bu sinirin altinda kalir (PC saati geri gitmedikce).

        defter: temiz kapanista saklanan defter_disa() ciktisi. Gecerliyse (kapanis bu andan once, bicim dogru) onceki
        calismanin son nonce'lari yuklenir ve pencere ACILMAZ (bekleme yok). Kapanistan beri 2 * ZAMAN_PAYI_SN gectiyse
        onceden kabul edilmis hicbir istek artik zaman penceresine giremez: pencere yine acilmaz. Donus: pencere acildi mi."""
        with self._kilit:
            simdi = self._saat()
            self._acilis = int(simdi)
            self._acilis_kokleri = tuple(bytes(k) for k in kokler if k)
            self._pencere = bool(self._acilis_kokleri) and not self._defter_yukle(defter, simdi)
            return self._pencere

    def _defter_yukle(self, defter, simdi):
        """Temiz kapanis defteri gecerliyse nonce'lari yukler (kilit altinda). Donus: defter onceki calismayi kapsiyor mu."""
        if not isinstance(defter, dict) or defter.get("surum") != DEFTER_SURUMU:
            return False
        kapanis, nonceler = defter.get("kapanis"), defter.get("nonceler")
        if isinstance(kapanis, bool) or not isinstance(kapanis, (int, float)) or not isinstance(nonceler, dict):
            return False
        gecen = simdi - kapanis
        if gecen < 0:
            return False                          # PC saati kapanistan bu yana geri gitti: deftere guvenilmez
        if gecen >= 2 * ZAMAN_PAYI_SN:
            return True                           # onceki calismanin hicbir istegi artik zaman penceresine giremez
        if len(nonceler) > EN_FAZLA_NONCE:
            return False
        yuklenen = {}
        for n, t in nonceler.items():
            if not (isinstance(n, str) and _NONCE_RE.fullmatch(n)) or isinstance(t, bool) \
                    or not isinstance(t, (int, float)) or t > kapanis:
                return False                      # bozuk kayit: hic guvenilmez, pencere acilir
            yuklenen[n] = float(t)
        self._nonceler.update(yuklenen)
        return True

    def defter_disa(self, dondur=True):
        """Temiz kapanista saklanacak defter: kapanis zamani + son 2 * ZAMAN_PAYI_SN icinde kabul edilmis nonce'lar
        (daha eskisi yeniden oynatilsa da zaman penceresinin disinda kalir). Sunucu durduktan SONRA alinmali. dondur:
        bundan sonra hicbir istek kabul edilmez (kapanista gec kalmis bir is parcacigi defterde olmayan bir nonce'u
        kabul etmesin); coz() ile kalkar (sunucu yeniden acilirsa).
        Acilis penceresi surerken None: cokmeden onceki nonce'lar bu defterde yoktur, eksik defter sonraki acilisi 'temiz'
        gostermesin (pencere yeniden acilir)."""
        with self._kilit:
            self._donmus = self._donmus or bool(dondur)
            simdi = self._saat()
            if self._pencere and simdi < self._acilis + 2 * ZAMAN_PAYI_SN:
                return None
            son = {n: t for n, t in self._nonceler.items() if simdi - t < 2 * ZAMAN_PAYI_SN or t > simdi}
            return {"surum": DEFTER_SURUMU, "kapanis": max([float(simdi)] + list(son.values())), "nonceler": son}

    def coz(self):
        """defter_disa(dondur=True) sonrasi sunucu yeniden acildi: istekler yine kabul edilir."""
        with self._kilit:
            self._donmus = False

    def bekleyen_anahtari(self):
        """Suresi dolmamis eslestirme kodu anahtari | None (kesif etiketi icin)."""
        with self._kilit:
            v = self._sureli(self._saat(), "_bekleyen")
            return v[0] if v is not None else None

    def bekleyen_var(self):
        with self._kilit:
            return self._sureli(self._saat(), "_bekleyen") is not None

    def aday_var(self):
        with self._kilit:
            return self._sureli(self._saat(), "_aday") is not None

    def guncel_tur(self, anahtar):
        """Kuyrukta bekleyen istek islenirken anahtarin SIMDIKI turu (ESLI/ADAY/BEKLEYEN) ya da None (iptal/kaldirildi).
        Ornek: aday olarak dogrulanan istek kuyruktayken onay geldiyse ESLI doner."""
        if not anahtar:
            return None
        with self._kilit:
            simdi = self._saat()
            for tur, gecerli in ((ESLI, self._anahtar), (ONCEKI, (self._sureli(simdi, "_onceki") or (None,))[0]),
                                 (ADAY, (self._sureli(simdi, "_aday") or (None,))[0]),
                                 (BEKLEYEN, (self._sureli(simdi, "_bekleyen") or (None,))[0])):
                if gecerli is not None and hmac.compare_digest(gecerli, anahtar):
                    return tur
            return None

    def _sureli(self, simdi, ad):
        v = getattr(self, ad)
        if v is not None and simdi >= v[1]:
            setattr(self, ad, None)
            v = None
        return v

    def kesif_dogrula(self, zaman, nonce, etiket):
        """Eslesmis telefonun HMAC'li kesif istegi. Zaman +-ZAMAN_PAYI_SN, nonce daha once gorulmemis, etiket esli
        ya da onceki anahtarla tutmali. Donus: o anahtar (cevap etiketi icin) | None. Hata sayilmaz (UDP kaynagi taklit
        edilebilir; IP kilidi baskasini kilitlemesin), yalniz sessizce cevapsiz kalir."""
        with self._kilit:
            simdi = self._saat()
            if abs(simdi - int(zaman)) > ZAMAN_PAYI_SN:
                return None
            if len(self._kesif_nonceleri) > EN_FAZLA_NONCE // 2:
                self._kesif_nonceleri = {n: t for n, t in self._kesif_nonceleri.items() if simdi - t < NONCE_SURESI_SN}
            if nonce in self._kesif_nonceleri or len(self._kesif_nonceleri) >= EN_FAZLA_NONCE:
                return None
            # Onceki (erisimsiz) anahtar da PC'yi bulabilir: yoklama cevabini kaybetmis telefonun tek anahtari olabilir ve
            # IP'si degismis PC'ye ulasip taninmazsa kullaniciya hic sorulamaz. Kesif yalniz adres verir, erisim vermez.
            adaylar = [a for a in (self._anahtar, (self._sureli(simdi, "_onceki") or (None,))[0]) if a is not None]
        for kok in adaylar:
            if hmac.compare_digest(kesif_istek_etiketi(kok, zaman, nonce), etiket):
                with self._kilit:
                    if nonce in self._kesif_nonceleri:
                        return None
                    self._kesif_nonceleri[nonce] = self._saat()
                return kok
        return None

    # ---- IP basina hata sayaci / kilit
    def _budama(self, simdi):
        self._ipler = {a: v for a, v in self._ipler.items()
                       if v["kilit"] > simdi or (v["hatalar"] and simdi - v["hatalar"][-1] <= HATA_PENCERESI_SN)
                       or (v.get("saatler") and simdi - v["saatler"][-1] <= HATA_PENCERESI_SN)}

    def _kayit(self, ip, simdi):
        ip = str(ip) if ip else "*"
        k = self._ipler.get(ip)
        if k is None:
            if len(self._ipler) >= EN_FAZLA_IP:
                self._budama(simdi)
            if len(self._ipler) >= EN_FAZLA_IP:
                ip = "*"                           # tablo dolu: ortak kova
                k = self._ipler.get(ip)
            if k is None:
                k = self._ipler[ip] = {"hatalar": deque(), "kilit": 0.0}
        return k

    def _kilit_kaydi(self, ip, simdi):
        """IP'nin kilit kaydi (yoksa None). Tablo doluyken tabloda olmayan IP ortak kovanin ("*") kilidine tabidir:
        hatalari oraya sayildigi icin (_kayit) kilidi de oradan okunur; yoksa 256'dan fazla kaynak IP kilidi asardi."""
        return self._kilit_durumu(ip, simdi)[0]

    def _kilit_durumu(self, ip, simdi):
        """-> (kayit | None, ortak_mi). ortak_mi: kayit tabloda olmayan IP'nin tabi oldugu ortak kova."""
        anahtar = str(ip) if ip else "*"
        k = self._ipler.get(anahtar)
        if k is None and len(self._ipler) >= EN_FAZLA_IP:
            self._budama(simdi)
            if len(self._ipler) >= EN_FAZLA_IP:
                return self._ipler.get("*"), anahtar != "*"
        return k, False

    def kilitli_mi(self, ip=None):
        with self._kilit:
            simdi = self._saat()
            k = self._kilit_kaydi(ip, simdi)
            return k is not None and simdi < k["kilit"]

    def _hata(self, simdi, ip):
        k = self._kayit(ip, simdi)
        if simdi < k["kilit"]:
            return KILITLI, None, None, None
        k["hatalar"].append(simdi)
        while k["hatalar"] and simdi - k["hatalar"][0] > HATA_PENCERESI_SN:
            k["hatalar"].popleft()
        if len(k["hatalar"]) > HATA_SINIRI:
            k["kilit"] = simdi + KILIT_SURESI_SN
            k["hatalar"].clear()
        return RED, None, None, None

    def hata_say(self, ip=None):
        """Imza disi hatalari (bozuk istek, buyuk govde) sayar. Donus: o IP kilitli mi."""
        with self._kilit:
            return self._hata(self._saat(), ip)[0] == KILITLI

    def _bilgi_cevabi(self, simdi, ip, n, sonuc=SAAT, bulunan=None):
        """Dogrulanmis ama kabul edilmeyen istek (kilit altinda): SAAT (zaman pencere disinda) ya da ACILIS (acilis
        penceresi). Bilgi veren cevap yalniz daha once hic gorulmemis nonce'a ve IP basina dakikada en cok SAAT_SINIRI
        kez verilir; aksi hata sayilir (bos 401, IP kilidine dahil). Yakalanmis bir istegi defalarca yeniden gonderen
        saldirgan boylece kilitlenir ve anahtar gecerliligini istek basina en cok bir kez gorur."""
        if len(self._saat_nonceleri) > EN_FAZLA_SAAT_NONCE // 2:
            self._saat_nonceleri = {a: t for a, t in self._saat_nonceleri.items() if simdi - t < SAAT_NONCE_SURESI_SN}
        t = self._nonceler.get(n)
        if (t is not None and simdi - t < NONCE_SURESI_SN) or n in self._saat_nonceleri \
                or len(self._saat_nonceleri) >= EN_FAZLA_SAAT_NONCE:
            return self._hata(simdi, ip)
        self._saat_nonceleri[n] = simdi
        k = self._kayit(ip, simdi)
        if simdi < k["kilit"]:
            return KILITLI, None, None, None
        saatler = k.setdefault("saatler", deque())
        while saatler and simdi - saatler[0] > HATA_PENCERESI_SN:
            saatler.popleft()
        if len(saatler) >= SAAT_SINIRI:
            return self._hata(simdi, ip)
        saatler.append(simdi)
        if sonuc == ACILIS and bulunan is not None:
            return ACILIS, bulunan[0], bulunan[1], None
        return SAAT, None, None, None

    def _nonce_temizle(self, simdi):
        if len(self._nonceler) > EN_FAZLA_NONCE // 2:
            self._nonceler = {n: t for n, t in self._nonceler.items() if simdi - t < NONCE_SURESI_SN}

    def _acilis_anahtari_mi(self, kok):
        return any(hmac.compare_digest(kok, a) for a in self._acilis_kokleri)

    def onceki_son_gorulme(self):
        """Onceki (yeniden eslesmede erisimi kapatilmis) anahtarla en son dogrulanan istegin zamani | None."""
        with self._kilit:
            return self._onceki_goruldu

    # ---- dogrulama
    def dogrula(self, metot, yol, basliklar, govde, ip=None, tekrar=None):
        """Bicim + zaman kilit altinda; GCM acma / HMAC kilit DISINDA (cagiran is parcaciginda); sonra nonce kaydi.
        tekrar: nonce -> bool (cevap onbellegi; kilit altinda cagrilir, kendisi bu nesneyi cagirmamali). Esli anahtarla
        dogrulanmis, zamani pencerede, nonce'u zaten kabul edilmis istek icin True ise sonuc TEKRAR (hata sayilmaz)."""
        with self._kilit:
            simdi = self._saat()
            if self._donmus:
                return RED, None, None, None
            z, n = basliklar.get(BASLIK_ZAMAN), basliklar.get(BASLIK_NONCE)
            i, m = basliklar.get(BASLIK_IMZA), basliklar.get(BASLIK_MUHUR)
            if not (isinstance(z, str) and _ZAMAN_RE.fullmatch(z) and isinstance(n, str) and _NONCE_RE.fullmatch(n)):
                return self._hata(simdi, ip)
            # Zamani pencere disindaki istek hemen reddedilmez; once anahtarla dogrulanir. Anahtari bilen (eslesmis
            # telefon) istekse cevap SAAT olur ve telefon "saatler farkli" der. Kabul EDILMEZ, nonce kaydedilmez.
            # Dogrulanamayan istek hata sayilir ve bos 401 alir.
            zaman_disi = abs(simdi - int(z)) > ZAMAN_PAYI_SN
            # Kendi kaydi kilitli IP kriptoya girmeden elenir: eslestirme (HMAC) hic denenmez, muhurlu istekte yalniz
            # esli anahtar denenir (tek GCM). Esli telefon kendi IP'si kilitlense de calismaya devam eder; saldirgan ise
            # kilitliyken sunucuya anahtar basina is yaptiramaz. Ortak kova (tablo dolu, IP tabloda yok) kilitliyse istek
            # yine sinanir (eslestirmede tek HMAC; muhurlu istekte esli + aday, onceki anahtar denenmez): 256'dan fazla
            # IP'den hata ureten saldirgan yeni bir telefonun gecerli kodla imzali eslestirmesini (ve aday anahtarli onay
            # yoklamasini) kilitleyemesin. Basarisizlik ortak kovaya sayilir.
            kayit, ortak = self._kilit_durumu(ip, simdi)
            kilitli = kayit is not None and simdi < kayit["kilit"]
            ortak_kilitli, kilitli = kilitli and ortak, kilitli and not ortak
            adaylar = []
            if i is not None:                       # yalniz eslestirme: kod anahtari, HMAC
                if kilitli:
                    return KILITLI, None, None, None
                v = self._sureli(simdi, "_bekleyen")
                if v is not None and isinstance(i, str) and _IMZA_RE.fullmatch(i) and m is None:
                    adaylar.append((BEKLEYEN, v[0]))
            else:
                if self._anahtar is not None:
                    adaylar.append((ESLI, self._anahtar))
                v = self._sureli(simdi, "_aday")
                if v is not None and not kilitli:
                    adaylar.append((ADAY, v[0]))
                v = self._sureli(simdi, "_onceki")
                if v is not None and not kilitli and not ortak_kilitli:
                    adaylar.append((ONCEKI, v[0]))
        aad = istek_aad(metot, yol, z, n)
        bulunan = None
        if i is not None:
            if adaylar and hmac.compare_digest(eslestirme_imzasi(adaylar[0][1], aad, govde), i):
                bulunan = (adaylar[0][0], adaylar[0][1], bytes(govde))
        else:
            if metot == "GET":
                muhur = bytes.fromhex(m) if isinstance(m, str) and _MUHUR_RE.fullmatch(m) and not govde else None
            else:
                muhur = govde if m is None else None
            for tur, kok in adaylar if muhur is not None else ():
                duz = muhur_ac(yon_anahtarlari(kok)[0], muhur, aad)
                if duz is not None:
                    bulunan = (tur, kok, duz)
                    break
        with self._kilit:
            simdi = self._saat()
            if bulunan is None:
                return self._hata(simdi, ip)
            if bulunan[0] == ONCEKI:
                # Yeniden eslesmede erisimi kapatilan eski anahtar: hicbir istek kabul edilmez (bos 401, hata sayilir).
                # Yalniz denetleyici "onceki telefon hala baglaniyor" diye kullaniciya sorabilsin diye zamani tutulur
                # (zamani pencerede ve nonce'u yeni olan istek; bayat tekrar sayilmaz).
                t = self._nonceler.get(n)
                if not zaman_disi and (t is None or simdi - t >= NONCE_SURESI_SN):
                    self._nonce_temizle(simdi)
                    if len(self._nonceler) < EN_FAZLA_NONCE:
                        self._nonceler[n] = simdi
                    self._onceki_goruldu = simdi
                return self._hata(simdi, ip)
            if zaman_disi:
                # Dogrulanmis ama bayat/ileri istek: islem yapilmaz. Ilk kez gorulen nonce SAAT alir (saati kayik telefon
                # gercek nedeni gosterebilsin); tekrar / asiri siklik hata sayilir (_bilgi_cevabi).
                return self._bilgi_cevabi(simdi, ip, n)
            if self._pencere and bulunan[0] == ESLI and self._acilis_anahtari_mi(bulunan[1]):
                if simdi < self._acilis:
                    # PC saati acilistan sonra geri alindi/duzeltildi (or. ileri baslayip NTP ile duzeldi): sinir yeni
                    # ana iner (yeniden acilis gibi, en cok ~60 sn bekleme). Yoksa saat acilis anina yetisene dek her
                    # istek reddedilir, esitleme saatlerce durur.
                    self._acilis = int(simdi)
                if int(z) < self._acilis + ZAMAN_PAYI_SN:
                    return self._bilgi_cevabi(simdi, ip, n, ACILIS, bulunan)
            self._nonce_temizle(simdi)
            t = self._nonceler.get(n)
            if t is not None and simdi - t < NONCE_SURESI_SN:
                if tekrar is not None and bulunan[0] == ESLI and tekrar(n):
                    return TEKRAR, bulunan[0], bulunan[1], None   # ayni istegin tekrari: onbellekteki cevap
                return self._hata(simdi, ip)          # yeniden oynatma
            if len(self._nonceler) >= EN_FAZLA_NONCE:
                return RED, None, None, None
            self._nonceler[n] = simdi
            return (TAMAM,) + bulunan
