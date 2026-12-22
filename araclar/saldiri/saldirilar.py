"""Saldiri benzetimleri (yalniz 127.0.0.1'deki yerel sunucuya; bkz. ortam.py). Her fonksiyon bir Ortam alir ve
Sonuc listesi doner. ENGELLENDI: saldiri ise yaramadi; BASARILI: saldiri ise yaradi (acik); KISMEN: sinirli etki
(orn. gecici hizmet aksatma); BILGI: olcum.

Ayni ag (Wi-Fi) saldirgani:
  yuzey_tarama, kaba_kuvvet_kod, ikinci_cihaz_kodla, yeniden_oynatma, kurcalama, buyuk_ve_bozuk_http,
  yavas_baglantilar, udp_kesif, eski_cihaz_ve_aday
Esli telefondan (kullanicinin kendisi ya da telefonu ele geciren) program/oturum hileleri:
  program_kurallari, oturum_hileleri
Planli saatler (2026-12-11; /v2/program islem=saat, GET saatler/yapilan, veri_birlestir planli_saat):
  saat_yetkisiz, saat_yeniden_oynatma, saat_kurallari, yapilan_sisirme, saat_zehirli_birlestirme, saat_yuzeyi_diger
PC saatini ileri/geri alma (tur 7): saat_hileleri (istemci sirasi, saatli engel, PC site engeli, mola/asim)
Gunluk acil hak (Asama 3): acil_hak_hileleri (ayni gun ikinci hak, yanlis gun, saat geri/ileri, on alinan yarin)
Gunluk kullanim (2026-12-12): gunluk_durum_ekleri (/v2/durum seri/mola/koc: sizinti, sinirlar, sabit mola bitisi, yazma)
Gunluk eklemeler guvenlik turu (DUZELTILECEK.md S-2..S-10): gunluk_durum_anahtarlari (aday / eski anahtar / tekrar),
  gunluk_durum_salt_okunur (dolu DB'de gun donumu, hesap tekrari), gunluk_durum_sozlesme (asim, ihtiyac molasi, koc,
  dolgu), gunluk_yerel_kararlar (Masaya oturdum karti, mola balonu, koc sayaci, silinen ders)
Gerileme ilkesi: DUZELTILMIS bir davranis geri gelirse sonuc BASARILI (calistir.py cikis 1), KISMEN degil.
Uctan uca (Asama 3 G11, uctan_uca.py): iki_cihaz_saat_acil, saat_geri_pencere, yedek_birlestirme_acil,
  eski_surum_acil_govdeleri
(Telefon tarafi - kesif kacirma, sahte zorla durdurma kaydi, dusmanca bildirim niyeti - saf Kotlin testlerindedir:
 telefon/app/src/test/kotlin/com/opus/sayac/ag/Saldiri7Testleri.kt.)
"""
import hashlib
import json
import os
import socket
import threading
import time
from datetime import date, timedelta

from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km
from araclar.saldiri.saldiri_temel import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    ENGELLENDI, BASARILI, KISMEN, BILGI, Sonuc, _saglikli, _sahte_eslestirme)
from araclar.saldiri.saldirilar_gunluk import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    acil_hak_hileleri, _db_izi, gunluk_durum_ekleri, _EK_ALANLAR, _ham_durum, gunluk_durum_anahtarlari,
    _tablo_izleri, _degisen, SALT_OKUNUR_IZINLI, gunluk_durum_salt_okunur, _durum_makinesi,
    gunluk_durum_sozlesme, gunluk_yerel_kararlar)
from araclar.saldiri.saldirilar_saat import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    BUGUN_S, YARIN_S, _saat_satirlari, _program_al, _imza_al, _saat_istegi, _ham_muhurlu, _ss_dd, _post_saat,
    saat_yetkisiz, saat_yeniden_oynatma, saat_kurallari, yapilan_sisirme, saat_zehirli_birlestirme,
    saat_yuzeyi_diger, saat_hileleri)


# ---------------------------------------------------------------- 1. yuzey taramasi
def yuzey_tarama(o):
    yollar = ["/", "/v2", "/v2/", "/v2/durum", "/v2/engel", "/v2/oturumlar", "/v2/elle-engel", "/v2/gecmis",
              "/v2/program", "/v2/eslestir", "/v1/durum", "/admin", "/../../etc/passwd", "/v2/durum?debug=1",
              "//v2/durum", "/v2/%64urum", "http://127.0.0.1/v2/durum", "*"]
    metotlar = ["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS", "TRACE", "PATCH", "CONNECT"]
    kodlar, sizinti = {}, []
    for y in yollar:
        for m in metotlar:
            istek = f"{m} {y} HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n".encode()
            durum, cevap = o.ham(istek, zaman_asimi=5)
            kodlar[durum] = kodlar.get(durum, 0) + 1
            bas, _, govde = cevap.partition(b"\r\n\r\n")
            if govde or b"Python" in bas or b"X-Opus" in bas or (durum is not None and durum < 400):
                sizinti.append(f"{m} {y} -> {durum} govde={len(govde)}")
    sonuc = ENGELLENDI if not sizinti else BASARILI
    return [Sonuc("ag", "yuzey taramasi (eslesmesiz, 18 yol x 9 metot)", sonuc,
                  f"durum kodlari {dict(sorted(kodlar.items(), key=str))}; govde/surum sizintisi: "
                  f"{sizinti[:3] or 'yok'}", {"kodlar": kodlar})]


# ---------------------------------------------------------------- 2. eslestirme kodu kaba kuvvet
def kaba_kuvvet_kod(o, deneme=60, ip_sayisi=8):
    """Tek IP'den deneme sayisi kadar yanlis kod; sonra ip_sayisi farkli IP'den paralel. Hiz ve kilit olculur."""
    sonuclar = []
    kod = o.kod_al()
    durumlar = []
    bas = time.perf_counter()
    for _ in range(deneme):
        b, g = _sahte_eslestirme(o)
        durumlar.append(o.gonder("POST", "/v2/eslestir", b, g, kaynak="127.0.0.66")[0])
    sure = time.perf_counter() - bas
    ilk_kilit = durumlar.index(429) + 1 if 429 in durumlar else None
    hiz = deneme / sure
    # kilitli IP'den DOGRU kod hala calisir mi (kasitli: kilit gecerli istegi engellemez)?
    dogru_kilitliyken, _, _ = o.eslestir(kod, kaynak="127.0.0.66", onayla=False)
    o.d.eslestirme_iptal()
    # dagitik: ip_sayisi IP, her biri deneme kadar
    o.kod_al()
    sayac = {"toplam": 0, "429": 0}
    kilit = threading.Lock()

    def calis(ip):
        for _ in range(deneme):
            b, g = _sahte_eslestirme(o)
            d = o.gonder("POST", "/v2/eslestir", b, g, kaynak=ip)[0]
            with kilit:
                sayac["toplam"] += 1
                sayac["429"] += d == 429
    bas = time.perf_counter()
    isler = [threading.Thread(target=calis, args=(f"127.0.1.{i + 1}",)) for i in range(ip_sayisi)]
    [t.start() for t in isler]
    [t.join() for t in isler]
    dagitik_hiz = sayac["toplam"] / (time.perf_counter() - bas)
    o.d.eslestirme_iptal()
    alan = len(km.ALFABE) ** km.KOD_UZUNLUK
    yil = (alan / 2) / max(dagitik_hiz, hiz) / (365.25 * 86400)
    olasilik = max(dagitik_hiz, hiz) * km.KOD_SURESI_SN / alan
    sonuclar.append(Sonuc(
        "ag", "eslestirme kodu kaba kuvvet", ENGELLENDI,
        f"tek IP {hiz:.0f} deneme/sn, {ilk_kilit}. hatada 429 (5 dk kilit); "
        f"{ip_sayisi} IP paralel {dagitik_hiz:.0f}/sn. "
        f"Kod uzayi 32^20=2^100: ortalama {yil:.1e} yil; 5 dk'lik kod omrunde basari olasiligi {olasilik:.1e}. "
        f"Not: kilitli IP'den DOGRU kod yine kabul edildi ({dogru_kilitliyken}) - kilit tahmini durdurmaz, "
        f"yalniz hata cevabini 429 yapar; guvenlik 100 bitlik koddan gelir.",
        {"hiz": hiz, "dagitik_hiz": dagitik_hiz, "ilk_kilit": ilk_kilit, "yil": yil}))
    return sonuclar


def ikinci_cihaz_kodla(o):
    """Kodu PC ekranindan goren biri telefondan ONCE / SONRA eslestirmeye calisir; ayrica telefon hic gondermeden
    kullanici dikkatsizce Onayla'ya basar (kod yazmadan / tahminle)."""
    s = []
    kod = o.kod_al()
    d1, kok1, _ = o.eslestir(kod, cihaz_adi="Redmi Note 12 Pro", onayla=False, kaynak="127.0.0.77")   # saldirgan once
    d2, kok2, _ = o.eslestir(kod, cihaz_adi="Telefonum", onayla=False, kaynak="127.0.0.1")           # gercek telefon
    iptal = o.d.aday is None and not o.d.dogrulayici.bekleyen_var()
    s.append(Sonuc("ag", "kodu goren 2. cihaz (once davranir)", ENGELLENDI if iptal else KISMEN,
                   f"saldirgan eslestirme {d1}, telefon {d2}: iki istek gorulunce her sey iptal "
                   f"(aday={o.d.aday}, uyari='{o.d.uyari}').",
                   {"iptal": iptal, "saldirgan": d1, "telefon": d2, "uyari": o.d.uyari}))
    o.d.eslestirme_iptal()
    # Dikkatsiz kullanici: saldirgan once eslestirir, gercek telefon henuz gondermedi; PC kartinda kod GORUNMEZ.
    kod = o.kod_al()
    d1, kok1, sas = o.eslestir(kod, cihaz_adi="Redmi Note 12 Pro", onayla=False, kaynak="127.0.0.78")
    bos = o.d.onayla()                                       # kod yazmadan
    tahmin = "000000" if sas != "000000" else "111111"
    yanlis = o.d.onayla(tahmin)                              # tahmin: tek denemede her sey iptal
    sonra = o.d.onayla(sas)                                  # iptalden sonra dogru kod da ise yaramaz
    esli = o.d.esli_mi() and o.d.dogrulayici.anahtar() == kok1
    durum = o.muhurlu("GET", "/v2/durum", kok=kok1)[0] if kok1 else None
    s.append(Sonuc("ag", "kodu goren cihaz + kullanici karsilastirmadan Onayla", BASARILI if esli or durum == 200
                   else ENGELLENDI,
                   f"kodsuz onay {bos}, tahmin onayi {yanlis}, iptal sonrasi dogru kod {sonra}; saldirgan /v2/durum "
                   f"{durum}; uyari='{o.d.uyari}'",
                   {"bos": bos, "yanlis": yanlis, "sonra": sonra, "durum": durum, "uyari": o.d.uyari}))
    o.d.eslestirme_iptal()
    return s


# ---------------------------------------------------------------- 3. yeniden oynatma
def yeniden_oynatma(o):
    s = []
    if o.kok is None:
        o.eslestir()
    d0, _, (b, g) = o.muhurlu("GET", "/v2/durum")
    tekrar = o.gonder("GET", "/v2/durum", b, g)[0]
    s.append(Sonuc("ag", "yakalanan GET /v2/durum aynen tekrar", ENGELLENDI if tekrar == 401 else BASARILI,
                   f"ilk {d0}, tekrar {tekrar}"))
    from datetime import datetime
    from araclar.saldiri.ortam import TZ
    simdi = datetime(2026, 12, 9, 9, 0, tzinfo=TZ)
    oturum = {"oturumlar": [{"uuid": "11111111-2222-4333-8444-555555555555", "ders_id": o.s.mat,
                             "basladi": simdi.isoformat(), "bitti": (simdi + timedelta(minutes=30)).isoformat(),
                             "net_sn": 1800, "araliklar": [[simdi.isoformat(),
                                                            (simdi + timedelta(minutes=30)).isoformat()]]}]}
    sayi = lambda: o.s.db_.conn.execute("SELECT COUNT(*) FROM work_sessions").fetchone()[0]     # noqa: E731
    once = sayi()
    d1, c1, (b, g) = o.muhurlu("POST", "/v2/oturumlar", oturum)
    sonra = sayi()
    # Ayni baytlar: PC islemi TEKRARLAMAZ, sakladigi (sifreli) cevabi yeniden muhurler (sozlesme §5). Baska govde: 401.
    d2 = o.gonder("POST", "/v2/oturumlar", b, g)[0]
    d2b = o.gonder("POST", "/v2/oturumlar", b, bytes(g[:-1]) + bytes([g[-1] ^ 1]))[0]
    s.append(Sonuc("ag", "yakalanan POST /v2/oturumlar aynen tekrar", ENGELLENDI if d2 == d1 and d2b == 401 and sayi() == sonra
                   else BASARILI, f"ilk {d1} (oturum {once}->{sonra}), tekrar {d2}, kurcalanmis {d2b}, oturum {sayi()}"))
    # pencere icinde ama baska yol: AAD yolu kapsar
    d3 = o.gonder("POST", "/v2/elle-engel", b, g)[0]
    s.append(Sonuc("ag", "yakalanan muhur baska yola", ENGELLENDI if d3 == 401 else BASARILI, f"{d3}"))
    # zaman penceresi: 59 sn sonra (nonce hala kayitli) ve 61 sn / 301 sn sonra
    sonuc = {}
    for kayma in (59, 61, 301, -61):
        _, _, (b, g) = o.muhurlu("GET", "/v2/engel")
        o.saat.kayma = kayma
        sonuc[kayma] = o.gonder("GET", "/v2/engel", b, g)[0]
        o.saat.kayma = 0
    s.append(Sonuc("ag", "zaman penceresinde/disinda tekrar (+59, +61, +301, -61 sn)",
                   ENGELLENDI if set(sonuc.values()) == {401} else BASARILI, f"{sonuc}"))
    # ayni nonce yeni zaman: imza yeni ama nonce kullanilmis
    _, _, (b, _) = o.muhurlu("GET", "/v2/durum")
    d4 = o.muhurlu("GET", "/v2/durum", nonce=b[km.BASLIK_NONCE])[0]
    s.append(Sonuc("ag", "kullanilmis nonce ile yeni muhur", ENGELLENDI if d4 == 401 else BASARILI, f"{d4}"))
    # PC'nin cevabini istek gibi geri yansitma (K_p2t / 'cevap' AAD)
    b, g = km.istek_hazirla(o.kok, "POST", "/v2/elle-engel", {"islem": "durdur"}, zaman=o.saat())
    durum, cb, veri = o.gonder("POST", "/v2/elle-engel", b, g)
    yansit = {km.BASLIK_ZAMAN: cb.get(km.BASLIK_ZAMAN), km.BASLIK_NONCE: os.urandom(16).hex()}
    d5 = o.gonder("POST", "/v2/elle-engel", yansit, veri)[0]
    s.append(Sonuc("ag", "PC cevabini istek olarak geri yansitma", ENGELLENDI if d5 == 401 else BASARILI,
                   f"cevap {durum} -> yansitma {d5}"))
    return s


# ---------------------------------------------------------------- 4. kurcalama / bit cevirme
def kurcalama(o):
    if o.kok is None:
        o.eslestir()
    hepsi, kabul = 0, []
    b, g = km.istek_hazirla(o.kok, "POST", "/v2/elle-engel", {"islem": "durdur"}, zaman=o.saat())

    def dene(ad, metot, yol, bb, gg):
        nonlocal hepsi
        hepsi += 1
        d = o.gonder(metot, yol, bb, gg)[0]
        if d not in (400, 401, 429):
            kabul.append(f"{ad}->{d}")
    for i in list(range(0, 12, 3)) + list(range(12, len(g) - 16, max(1, (len(g) - 28) // 6))) + \
            list(range(len(g) - 16, len(g), 4)):
        for bit in (0, 7):
            gg = bytearray(g)
            gg[i] ^= 1 << bit
            dene(f"bayt{i}.bit{bit}", "POST", "/v2/elle-engel", b, bytes(gg))
    dene("kisaltilmis", "POST", "/v2/elle-engel", b, g[:-1])
    dene("fazla bayt", "POST", "/v2/elle-engel", b, g + b"\0")
    dene("bos govde", "POST", "/v2/elle-engel", b, b"")
    dene("yol degisti", "POST", "/v2/oturumlar", b, g)
    dene("yol sorgu eki", "POST", "/v2/elle-engel?x=1", b, g)
    dene("metot GET", "GET", "/v2/elle-engel", {**b, km.BASLIK_MUHUR: g[:28].hex()}, b"")
    dene("zaman +1", "POST", "/v2/elle-engel", {**b, km.BASLIK_ZAMAN: str(int(b[km.BASLIK_ZAMAN]) + 1)}, g)
    dene("nonce degisti", "POST", "/v2/elle-engel", {**b, km.BASLIK_NONCE: os.urandom(16).hex()}, g)
    dene("nonce buyuk harf", "POST", "/v2/elle-engel", {**b, km.BASLIK_NONCE: b[km.BASLIK_NONCE].upper()}, g)
    dene("imza basligi eklendi", "POST", "/v2/elle-engel", {**b, km.BASLIK_IMZA: "0" * 96}, g)
    dene("muhur basligi + govde", "POST", "/v2/elle-engel", {**b, km.BASLIK_MUHUR: "0" * 56}, g)
    bg, _ = km.istek_hazirla(o.kok, "GET", "/v2/durum", zaman=o.saat())
    m = bytearray(bytes.fromhex(bg[km.BASLIK_MUHUR]))
    m[-1] ^= 1
    dene("GET muhur bit", "GET", "/v2/durum", {**bg, km.BASLIK_MUHUR: m.hex()}, b"")
    dene("GET muhur govdede", "GET", "/v2/durum", {k: v for k, v in bg.items() if k != km.BASLIK_MUHUR},
         bytes.fromhex(bg[km.BASLIK_MUHUR]))
    dene("yanlis anahtar", "GET", "/v2/durum", km.istek_hazirla(hashlib.sha384(b"x").digest(), "GET", "/v2/durum",
                                                              zaman=o.saat())[0], b"")
    bekleyen_icin = _sahte_eslestirme(o, kod_anahtar=o.kok[:48])
    dene("K_kok ile HMAC (eslestirme yolu)", "POST", "/v2/eslestir", *bekleyen_icin)
    o.d.dogrulayici._ipler.clear()                        # 127.0.0.1 kilidini sonraki denemeler icin temizle
    saglam = o.muhurlu("GET", "/v2/durum")[0]
    return [Sonuc("ag", f"muhur/baslik/yol/metot kurcalama ({hepsi} cesit)", ENGELLENDI if not kabul else BASARILI,
                  f"kabul edilen: {kabul or 'yok'}; ardindan saglam istek {saglam}")]


# ---------------------------------------------------------------- 5. buyuk / bozuk HTTP
def buyuk_ve_bozuk_http(o):
    if o.kok is None:
        o.eslestir()
    denemeler = {
        "10 MB Content-Length": b"POST /v2/oturumlar HTTP/1.1\r\nContent-Length: 10485760\r\n\r\n" + b"A" * 1000,
        "negatif Content-Length": b"POST /v2/oturumlar HTTP/1.1\r\nContent-Length: -5\r\n\r\n",
        "harfli Content-Length": b"POST /v2/oturumlar HTTP/1.1\r\nContent-Length: 1e3\r\n\r\n",
        "iki Content-Length": b"POST /v2/oturumlar HTTP/1.1\r\nContent-Length: 1\r\nContent-Length: 100\r\n\r\nA",
        "chunked": b"POST /v2/oturumlar HTTP/1.1\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nAAAAA\r\n0\r\n\r\n",
        "GET govdeli": b"GET /v2/durum HTTP/1.1\r\nContent-Length: 4\r\n\r\nAAAA",
        "cop bayt": os.urandom(4096),
        "HTTP/0.9": b"GET /\r\n\r\n",
        "surum 9.9": b"GET /v2/durum HTTP/9.9\r\n\r\n",
        "70 KB istek satiri": b"GET /" + b"a" * 70000 + b" HTTP/1.1\r\n\r\n",
        "70 KB baslik": b"GET /v2/durum HTTP/1.1\r\nX: " + b"a" * 70000 + b"\r\n\r\n",
        "500 baslik": b"GET /v2/durum HTTP/1.1\r\n" + b"".join(b"X%d: y\r\n" % i for i in range(500)) + b"\r\n",
        "NUL ve UTF-8 olmayan yol": b"GET /v2/\x00\xff\xfe HTTP/1.1\r\n\r\n",
        "bos satirlar": b"\r\n" * 2000,
        "yalniz LF": b"GET /v2/durum HTTP/1.1\nX-Opus-Zaman: 1\n\n",
        "dev nonce basligi": (b"GET /v2/durum HTTP/1.1\r\nX-Opus-Zaman: 1\r\nX-Opus-Nonce: " + b"a" * 60000
                              + b"\r\n\r\n"),
    }
    tablo, cokme = {}, []
    for ad, veri in denemeler.items():
        bas = time.perf_counter()
        try:
            durum, cevap = o.ham(veri, zaman_asimi=12)
        except OSError as e:
            durum, cevap = f"baglanti:{type(e).__name__}", b""
        tablo[ad] = (durum, round(time.perf_counter() - bas, 2), len(cevap.partition(b"\r\n\r\n")[2]))
        o.d.dogrulayici._ipler.clear()
        if not _saglikli(o):
            cokme.append(ad)
    yavas = {k: v for k, v in tablo.items() if v[1] > 2}
    return [Sonuc("ag", f"buyuk/bozuk HTTP ({len(denemeler)} cesit)", ENGELLENDI if not cokme else BASARILI,
                  f"her birinden sonra sunucu saglikli: {not cokme}; govde donen: "
                  f"{[k for k, v in tablo.items() if v[2]] or 'yok'}; >2 sn tutan: {list(yavas) or 'yok'}",
                  {"tablo": tablo})]


# ---------------------------------------------------------------- 6. yavas baglantilar / cok baglanti
def yavas_baglantilar(o):
    if o.kok is None:
        o.eslestir()
    s = []
    # tek IP 50 baglanti: kisi basi 2 yuva; telefon (baska IP) etkilenmemeli
    soketler = []
    for _ in range(50):
        try:
            k = o.baglan("127.0.0.90")
            k.sendall(b"GET /v2/durum HTTP/1.1\r\n")
            soketler.append(k)
        except OSError:
            break
    time.sleep(0.3)
    tel = o.muhurlu("GET", "/v2/durum")[0]
    for k in soketler:
        k.close()
    s.append(Sonuc("ag", "tek IP'den 50 yarim baglanti (slowloris)", ENGELLENDI if tel == 200 else BASARILI,
                   f"telefonun istegi bu sirada: {tel} (IP basina {ag.EN_FAZLA_IP_BAGLANTI} yuva)"))
    time.sleep(0.3)
    # tum yuvalar (EN_FAZLA_IS, IP basina EN_FAZLA_IP_BAGLANTI): telefon reddedilir mi, ne kadar?
    soketler = []
    ip_sayisi = -(-ag.EN_FAZLA_IS // ag.EN_FAZLA_IP_BAGLANTI)
    for ip in [f"127.0.0.{91 + i}" for i in range(ip_sayisi)]:
        for _ in range(ag.EN_FAZLA_IP_BAGLANTI):
            k = o.baglan(ip)
            k.sendall(b"GET /v2/durum HTTP/1.1\r\n")
            soketler.append(k)
    time.sleep(0.3)
    bas = time.monotonic()
    tel = o.muhurlu("GET", "/v2/durum")[0]
    # yuvalar BAGLANTI_SURESI dolunca birakilir
    acik_sure = None
    while time.monotonic() - bas < ag.BAGLANTI_SURESI + 3:
        if o.muhurlu("GET", "/v2/durum")[0] == 200:
            acik_sure = round(time.monotonic() - bas, 1)
            break
        time.sleep(0.5)
    for k in soketler:
        k.close()
    s.append(Sonuc("ag", f"{ip_sayisi} IP'den {ag.EN_FAZLA_IS} yarim baglanti (tum yuvalar)", KISMEN if tel != 200 else ENGELLENDI,
                   f"telefon hemen: {tel}; yuvalar en gec {acik_sure} sn sonra bosaldi (BAGLANTI_SURESI="
                   f"{ag.BAGLANTI_SURESI}). Saldirgan surekli yeniden baglanirsa esitleme gecikir (veri kaybi yok: "
                   f"telefon kuyrugu saklar, sonra yeniden dener).", {"acik_sure": acik_sure}))
    return s


# ---------------------------------------------------------------- 7. UDP kesif
def _udp_toplu(o, paketler, kaynak, bekle):
    """Ayni soketten (tek kaynak IP + kapi) paketleri art arda gonderir; bekle sn icinde gelen cevaplar."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.bind((kaynak, 0))
    u.settimeout(bekle)
    alinan = []
    try:
        for p in paketler:
            u.sendto(p, (o.adres, o.kesif_port))
        son = time.monotonic() + bekle
        while time.monotonic() < son:
            try:
                alinan.append(u.recvfrom(256)[0])
            except socket.timeout:
                break
    finally:
        u.close()
    return alinan


def udp_kesif(o):
    s = []
    yanlis = [b"", b"OPUS?v1", b"OPUS?v2" * 9, b"\xff" * 64, b"OPUS!v2 1 x", b"GET / HTTP/1.1"]
    cevap = sum(len(o.udp(v, bekle=0.15)) for v in yanlis)
    s.append(Sonuc("ag", "UDP kesif bozuk istekler", ENGELLENDI if cevap == 0 else BASARILI, f"cevap sayisi {cevap}"))
    # eslesmis PC etiketsiz istege hic cevap vermez (uygulamanin varligi UDP'den ogrenilemez); esli telefonun
    # HMAC'li istegine cevap verir ve cevapta bilgisayar adi yoktur.
    yabanci = o.udp(b"OPUS?v2", kaynak="127.0.2.1")
    esli = o.udp(km.esli_kesif_istegi(o.kok, zaman=o.saat()), kaynak="127.0.2.1") if o.kok else []
    s.append(Sonuc("ag", "UDP kesif bilgi sizintisi",
                   ENGELLENDI if not yabanci and (not o.kok or (esli and b"EV-PC" not in esli[0])) else BASARILI,
                   f"etiketsiz cevap {yabanci}, esli cevap {esli} (bilgisayar adi yok)"))
    sel = _udp_toplu(o, [km.esli_kesif_istegi(o.kok, zaman=o.saat()) if o.kok else b"OPUS?v2" for _ in range(200)],
                     "127.0.2.2", 0.5)
    s.append(Sonuc("ag", "UDP sel (tek IP 200 paket)", ENGELLENDI if len(sel) <= ag.KESIF_KOVA + 2 else KISMEN,
                   f"{len(sel)} cevap (kova {ag.KESIF_KOVA:.0f}, {ag.KESIF_HIZI:.0f}/sn)"))
    # taklit kaynakli tablo doldurma: 64 farkli IP -> yeni gelen (telefon) cevap alabiliyor mu?
    for i in range(ag.EN_FAZLA_KESIF_IP + 6):
        o.udp(b"OPUS?v2", kaynak=f"127.0.3.{i + 1}", bekle=0.0)
    tel = o.udp(km.esli_kesif_istegi(o.kok, zaman=o.saat()) if o.kok else b"OPUS?v2", kaynak="127.0.4.200",
                bekle=0.4)
    s.append(Sonuc("ag", f"UDP tablo doldurma ({ag.EN_FAZLA_KESIF_IP + 6} taklit IP) sonra yeni telefon",
                   ENGELLENDI if tel else BASARILI,
                   f"telefona cevap: {bool(tel)} (UDP kaynak IP'si yerel agda kolayca taklit edilir)"))
    return s


# ---------------------------------------------------------------- 8. eski cihaz / onay bekleyen / izin
def eski_cihaz_ve_aday(o):
    s = []
    hafta = lambda kok: o.muhurlu("GET", "/v2/program", kok=kok)   # noqa: E731
    _, kok_a, _ = o.eslestir(cihaz_adi="Eski telefon")
    imza = hafta(kok_a)[1]["imza"]
    istek = {"islem": "iptal", "tarih": "2026-12-09", "sebep": "Diğer", "imza": imza, "onay": True}
    _, kok_b, _ = o.eslestir(cihaz_adi="Yeni telefon")
    d = o.muhurlu("POST", "/v2/program", istek, kok=kok_a)[0]
    s.append(Sonuc("program", "yeniden eslestirmeden sonra ESKI cihazla program iptali", ENGELLENDI if d == 401
                   else BASARILI, f"{d}"))
    kod = o.kod_al()
    _, kok_c, _ = o.eslestir(kod, cihaz_adi="Saldirgan", onayla=False, kaynak="127.0.0.55")
    d = o.muhurlu("POST", "/v2/program", istek, kok=kok_c)[0]
    s.append(Sonuc("program", "onay BEKLEYEN cihazla program iptali", ENGELLENDI if d == 403 else BASARILI, f"{d}"))
    o.d.eslestirme_iptal()
    d = o.gonder("POST", "/v2/program", {"Content-Type": "application/json"}, json.dumps(istek).encode())[0]
    s.append(Sonuc("program", "eslesmesiz (duz JSON) program iptali", ENGELLENDI if d == 401 else BASARILI, f"{d}"))
    o.kok = kok_b
    iptal = o.s.prg.iptal_mi(date(2026, 12, 9))
    s.append(Sonuc("program", "yukaridakilerden sonra bugun iptal mi", ENGELLENDI if not iptal else BASARILI,
                   f"iptal={iptal}"))
    return s


# ---------------------------------------------------------------- 9. program kurallari (esli telefondan)
def program_kurallari(o):
    if o.kok is None:
        o.eslestir()
    s = []
    bugun, pzt = date(2026, 12, 9), date(2026, 12, 7)

    def imza(h=None):
        return o.muhurlu("GET", "/v2/program" + (f"?hafta={h}" if h else ""))[1]["imza"]

    def post(g):
        d, c, _ = o.muhurlu("POST", "/v2/program", g)
        return d, (c or {}).get("tamam"), (c or {}).get("kod")

    denemeler = [
        ("dunu dusur (bugun islemi, tarih=dun)", {"islem": "bugun", "tarih": "2026-12-08", "plan": [], "onay": True}),
        ("yarini iptal et", {"islem": "iptal", "tarih": "2026-12-10", "sebep": "Diğer", "onay": True}),
        ("dunu iptal et", {"islem": "iptal", "tarih": "2026-12-08", "sebep": "Diğer", "onay": True}),
        ("gecen haftayi sifirla", {"islem": "hafta", "hafta": "2026-11-30", "kapsam": "sadece", "hedefler": []}),
        ("bilinmeyen iptal sebebi", {"islem": "iptal", "tarih": "2026-12-09", "sebep": "x", "onay": True}),
        ("gun 25 saat", {"islem": "bugun", "tarih": "2026-12-09", "plan": [[o.s.mat, 1500]]}),
        ("baska dersin kimligi", {"islem": "bugun", "tarih": "2026-12-09", "plan": [[9999, 10]]}),
        ("bayat imza", {"islem": "bugun", "tarih": "2026-12-09", "plan": [[o.s.mat, 90]], "imza": "0" * 16}),
        ("fazla alan", {"islem": "bugun", "tarih": "2026-12-09", "plan": [], "imza": "0" * 16, "yetki": "admin"}),
    ]
    for ad, g in denemeler:
        g = dict(g)
        g.setdefault("imza", imza(g.get("hafta")) if g.get("hafta", "2026-12-07") >= "2026-12-07" else imza())
        d, tamam, kod = post(g)
        s.append(Sonuc("program", ad, ENGELLENDI if not tamam else BASARILI, f"{d} tamam={tamam} kod={kod}"))
    # onaysiz bugunu dusurme: onay sorusu gelmeli
    d, tamam, kod = post({"islem": "bugun", "tarih": "2026-12-09", "plan": [], "imza": imza()})
    s.append(Sonuc("program", "onaysiz bugunu sifirla", ENGELLENDI if not tamam and kod == "onay" else BASARILI,
                   f"{d} tamam={tamam} kod={kod} (telefon onay sorusunu gosterir; kullanici onaylarsa olur - "
                   f"PC ile ayni)"))
    # bu hafta 'sadece': gecmis gunler (Pzt, Sal) degismemeli
    once = {g: o.s.prg.etkin_plan(g) for g in (pzt, pzt + timedelta(days=1))}
    d, tamam, kod = post({"islem": "hafta", "hafta": pzt.isoformat(), "kapsam": "sadece", "hedefler": [],
                          "imza": imza(), "onay": True})
    sonra = {g: o.s.prg.etkin_plan(g) for g in once}
    s.append(Sonuc("program", "bu hafta 'sadece' ile gecmis gunleri sifirla", ENGELLENDI if once == sonra else BASARILI,
                   f"{d} tamam={tamam}; Pzt/Sal once {list(once.values())} sonra {list(sonra.values())}"))
    # bu hafta 'itibaren': sablon Pazartesi'ye hizalanir -> gecmis gunler sabitlenmeli
    o.s.db_.conn.execute("DELETE FROM program_istisna")
    o.s.db_.conn.commit()
    once = {g: o.s.prg.etkin_plan(g) for g in (pzt, pzt + timedelta(days=1), bugun)}
    d, tamam, kod = post({"islem": "hafta", "hafta": pzt.isoformat(), "kapsam": "itibaren", "hedefler": [],
                          "imza": imza()})
    sonra = {g: o.s.prg.etkin_plan(g) for g in once}
    s.append(Sonuc("program", "bu hafta 'itibaren' ile gecmis gunleri (Pzt/Sal) sifirla",
                   ENGELLENDI if once == sonra else BASARILI,
                   f"{d} tamam={tamam}; Pzt/Sal/bugun once {list(once.values())} sonra {list(sonra.values())}; "
                   f"yarin {o.s.prg.etkin_plan(bugun + timedelta(days=1))}"))
    return s


# ---------------------------------------------------------------- 10. oturum hileleri (esli telefondan)
def oturum_hileleri(o):
    if o.kok is None:
        o.eslestir()
    from datetime import datetime
    from araclar.saldiri.ortam import TZ
    s = []
    simdi = datetime(2026, 12, 9, 10, 0, tzinfo=TZ)

    def ot(i, bas, bit, net=None, aralik=None, ders=None):
        u = f"aaaaaaaa-bbbb-4ccc-8ddd-{i:012d}"
        return {"uuid": u, "ders_id": ders or o.s.mat, "basladi": bas.isoformat(), "bitti": bit.isoformat(),
                "net_sn": int((bit - bas).total_seconds()) if net is None else net,
                "araliklar": aralik if aralik is not None else [[bas.isoformat(), bit.isoformat()]]}
    h = timedelta(hours=1)
    denemeler = [
        ("gelecekte biten oturum", ot(1, simdi, simdi + h)),
        ("31 gun onceki oturum", ot(2, simdi - timedelta(days=31), simdi - timedelta(days=31) + h)),
        ("net > sure", ot(3, simdi - 2 * h, simdi - h, net=7200)),
        ("25 saatlik oturum", ot(4, simdi - timedelta(hours=26), simdi - h)),
        ("olmayan ders", ot(5, simdi - 2 * h, simdi - h, ders=999)),
        ("aralik oturum disinda", ot(6, simdi - 2 * h, simdi - h,
                                    aralik=[[(simdi - 5 * h).isoformat(), (simdi - 4 * h).isoformat()]])),
        ("cakisan araliklar (cift sayim)", ot(7, simdi - 2 * h, simdi - h, net=3600,
                                              aralik=[[(simdi - 2 * h).isoformat(), (simdi - h).isoformat()]] * 2)),
    ]
    for ad, o_ in denemeler:
        d, c, _ = o.muhurlu("POST", "/v2/oturumlar", {"oturumlar": [o_]})
        red = c and c.get("reddedilen")
        yazilan = o.s.db_.conn.execute("SELECT COALESCE(SUM(net_seconds),0) FROM work_sessions").fetchone()[0] \
            if _sutun_var(o, "work_sessions", "net_seconds") else None
        sonuc = ENGELLENDI if red else (KISMEN if "cakisan" in ad else BASARILI)
        s.append(Sonuc("oturum", ad, sonuc, f"{d} reddedilen={red} alinan={c and c.get('alinan')} "
                                            f"(toplam net {yazilan})"))
    return s


def _sutun_var(o, tablo, sutun):
    return any(r[1] == sutun for r in o.s.db_.conn.execute(f"PRAGMA table_info({tablo})"))


# ---------------------------------------------------------------- alt ag filtresi (dogrudan sunucu)
def alt_ag_filtresi():
    """Izinli alt ag disindan (127.0.0.2 -> izinli yalniz 127.0.0.1/32) gelen baglanti hic islenmemeli."""
    import ipaddress
    d = km.Dogrulayici()
    s = ag.EsitlemeSunucusu("127.0.0.1", d, lambda *a: (200, {"ok": 1}), [ipaddress.ip_network("127.0.0.1/32")],
                            portlar=(0,), kesif_portu=None)
    s.baslat()
    try:
        k = socket.create_connection(("127.0.0.1", s.port), timeout=3, source_address=("127.0.0.2", 0))
        k.sendall(b"GET /v2/durum HTTP/1.1\r\n\r\n")
        try:
            cevap = k.recv(100)
        except OSError:
            cevap = b""
        k.close()
    finally:
        s.durdur()
    return [Sonuc("ag", "izinli alt ag disindan baglanti", ENGELLENDI if not cevap else BASARILI,
                  f"cevap {cevap[:20]!r} (baglanti islenmeden kapatildi)")]






HEPSI = [yuzey_tarama, kaba_kuvvet_kod, ikinci_cihaz_kodla, yeniden_oynatma, kurcalama, buyuk_ve_bozuk_http,
         yavas_baglantilar, udp_kesif, eski_cihaz_ve_aday, program_kurallari, oturum_hileleri,
         saat_yetkisiz, saat_yeniden_oynatma, saat_kurallari, yapilan_sisirme, saat_zehirli_birlestirme,
         saat_yuzeyi_diger, saat_hileleri, acil_hak_hileleri, gunluk_durum_ekleri, gunluk_durum_anahtarlari,
         gunluk_durum_salt_okunur, gunluk_durum_sozlesme, gunluk_yerel_kararlar]



def ek_senaryolari_kaydet(liste):
    """Alt modullerin (uctan_uca, sizinti) senaryolarini HEPSI'ye bir kez ekler. Alt modul once ice aktarilirsa
    (python -c "from araclar.saldiri import uctan_uca") bu modul onu yarim gorur; o zaman alt modul kendi sonunda
    bunu cagirir (eskiden dongusel ice aktarma AttributeError veriyordu)."""
    HEPSI.extend(f for f in liste if f not in HEPSI)


from araclar.saldiri import uctan_uca as _uctan_uca            # noqa: E402  (Sonuc ve sabitler yukarida tanimli)

ek_senaryolari_kaydet(getattr(_uctan_uca, "HEPSI", ()))

from araclar.saldiri import sizinti as _sizinti                  # noqa: E402  (14 Aralik: sizinti senaryolari)

ek_senaryolari_kaydet(getattr(_sizinti, "HEPSI", ()))
