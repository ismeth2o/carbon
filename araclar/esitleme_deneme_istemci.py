"""Telefon esitleme v2: deneme istemcisi (Python standart kutuphanesi + projenin kripto modulu; Windows CNG).

Android kodcusu icin BASVURU uygulamasidir: telefon tam olarak bunu yapar. Bicimlerin ve formullerin tek kaynagi:
docs/sozlesme-esitleme.md; test vektorleri
tests/vektorler/kripto_v2.json (Android de ayni dosyayi kullanir). Kripto temelleri (HKDF-SHA384, P-384 ECDH,
MODP-3072, AES-256-GCM) eklentiler/telefon_esitleme/kripto.py'den; protokol adimlari asagida acikca yazilidir.

Kullanim (kod ve anahtar komut satirina YAZILMAZ: kod sorulur ya da OPUS_KOD ortam degiskeninden okunur; K_kok
--anahtar-dosyasi'na yazilir/oradan okunur ya da OPUS_ANAHTAR ortam degiskeninden okunur):
  python araclar/esitleme_deneme_istemci.py --kesif
  python araclar/esitleme_deneme_istemci.py --adres 192.168.1.5:47815 --eslestir --cihaz "Deneme" --anahtar-dosyasi k.txt
      (6 haneli kodu gosterir; PC kartindaki kodla ayniysa PC'de "Onayla"ya basilana dek bekler)
  python araclar/esitleme_deneme_istemci.py --adres ... --anahtar-dosyasi k.txt
  python araclar/esitleme_deneme_istemci.py --adres ... --anahtar-dosyasi k.txt --oturum DERS_ID BASLADI BITTI NET_SN
  python araclar/esitleme_deneme_istemci.py --adres ... --anahtar-dosyasi k.txt --elle baslat 25   (ya da: durdur)
  python araclar/esitleme_deneme_istemci.py --adres ... --anahtar-dosyasi k.txt --gecmis [--bas 2026-12-01] [--adet 120]
      (GET /v2/gecmis; govde zlib(JSON), en cok 4 MiB acilir; --tum-sayfalar ile `sonraki` bitene dek ceker)
"""
import argparse
import getpass
import json
import os
import socket
import sys
import time
import zlib
import urllib.error
import urllib.request
import uuid as uuid_mod
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eklentiler.telefon_esitleme import kimlik as km                      # noqa: E402

KESIF_PORTU = 47815
ESLESTIR_YOLU = "/v2/eslestir"
ESLESME_YOKLAMA_YOLU = "/v2/durum?eslesme=1"           # denetleyici.ESLESME_YOKLAMA_YOLU (Qt'siz kopya)
GECMIS_YOLU = "/v2/gecmis"
GECMIS_ACMA_SINIRI = 4 * 1024 * 1024     # telefon da ayni siniri uygular: asan -> hata, veri kullanilmaz
ALFABE = km.ALFABE


class ImzaHatasi(Exception):
    """Cevap dogrulanamadi (muhur/imza/zaman/nonce): cevap KULLANILMAZ."""


def kod_normalle(metin):
    k = km.kod_normalle(metin)
    if k is None:
        raise ValueError("kod 20 karakter olmalı (ABCD-EFGH-JKLM-NPQR-STUV)")
    return k


def kod_anahtari(kod):
    """HKDF-SHA384(ikm=normal kod, salt=b"opus-v2-kod", info=b"", L=48). Yalniz POST /v2/eslestir icin."""
    return km.kod_anahtari(kod_normalle(kod))


def _gonder(adres, metot, yol, basliklar, govde, zaman_asimi):
    req = urllib.request.Request(f"http://{adres}{yol}", data=govde if metot == "POST" else None,
                                 headers=basliklar, method=metot)
    try:
        with urllib.request.urlopen(req, timeout=zaman_asimi) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def istek(adres, kok, metot, yol, nesne=None, zaman_asimi=10, ham=False):
    """Eslesmis (ya da onay bekleyen) istemci: AES-256-GCM muhurlu istek; cevap muhrunu acar. Donus (durum, nesne|None).
    401/413/429/400 bos govde: bilerek sifresizdir -> (durum, None); telefon yalniz bekler/yeniden dener.
    Diger dogrulanamayan cevap ImzaHatasi. Her deneme yeni zaman/nonce/GCM nonce'u kullanir (istek_hazirla).
    ham=True: 200 cevabin duz govdesi JSON'a cevrilmeden (bayt) doner (orn. /v2/gecmis zlib'i)."""
    basliklar, govde = km.istek_hazirla(kok, metot, yol, nesne)
    basliklar[km.BASLIK_ADRES] = "1"                     # cevap baglandigimiz ip:port'a bagli olmali (aktarici yok)
    durum, cb, veri = _gonder(adres, metot, yol, basliklar, govde, zaman_asimi)
    if durum in (400, 401, 413, 429) and not veri:
        return durum, None
    duz = km.cevap_ac(kok, metot, yol, durum, basliklar[km.BASLIK_NONCE], cb, veri, adres=adres)
    if duz is None:
        raise ImzaHatasi("cevap doğrulanamadı")
    if ham and durum == 200:
        return durum, duz
    return durum, (json.loads(duz.decode("utf-8")) if duz else None)


def gecmis_ac(govde, sinir=GECMIS_ACMA_SINIRI):
    """GET /v2/gecmis duz govdesi: zlib (RFC 1950) -> UTF-8 JSON. Acilan boyut sinir'i asarsa ya da bozuksa
    ValueError (veri kullanilmaz)."""
    d = zlib.decompressobj()
    try:
        duz = d.decompress(govde, sinir + 1)
    except zlib.error as e:
        raise ValueError(f"geçmiş gövdesi açılamadı: {e}") from None
    if len(duz) > sinir or d.unconsumed_tail:
        raise ValueError("geçmiş gövdesi açma sınırını aşıyor")
    if not d.eof:
        raise ValueError("geçmiş gövdesi eksik")
    return json.loads(duz.decode("utf-8"))


def gecmis(adres, kok, bas=None, adet=None, tum=False):
    """GET /v2/gecmis?bas=&adet= ; tum=True ise `sonraki` null olana dek sayfa sayfa ceker. Donus: (durum, nesne);
    tum=True'da nesne tek sayfa bicimindedir (gunler birlesik, sonraki null)."""
    birlesik = None
    while True:
        sorgu = "&".join(f"{k}={v}" for k, v in (("bas", bas), ("adet", adet)) if v is not None)
        yol = GECMIS_YOLU + (f"?{sorgu}" if sorgu else "")
        durum, govde = istek(adres, kok, "GET", yol, ham=True)
        if durum != 200:
            return durum, govde
        sayfa = gecmis_ac(govde)
        if birlesik is None:
            birlesik = sayfa
        else:
            birlesik["gunler"] += sayfa["gunler"]
            birlesik["sonraki"] = sayfa["sonraki"]
        if not tum or sayfa.get("sonraki") is None:
            return durum, birlesik
        bas = sayfa["sonraki"]


# ---------------------------------------------------------------- eslestirme (v2: iki adimli taahhut-acma)
def eslestir(adres, kod, cihaz_adi, bekle_sn=300, aralik=2.0, yazdir=print):
    """Iki adimli eslestirme (taahhut, acma) + 6 haneli kod + PC'de onay yoklamasi + teyit istegi (telefonla ayni akis;
    docs/sozlesme-esitleme.md). Donus: K_kok (48 bayt). Hata: RuntimeError/ImzaHatasi."""
    if not km.cihaz_adi_gecerli(cihaz_adi):
        raise ValueError("cihaz adı 1-40 yazdırılabilir karakter, başta/sonda boşluksuz olmalı")
    ist = km.IstemciEslestirmesi(kod_anahtari(kod), cihaz_adi)
    gonder = lambda b, g: _gonder(adres, "POST", ESLESTIR_YOLU, b, g, 30)   # noqa: E731
    try:
        for adim in (ist.taahhut_gonder, ist.ac_gonder):
            durum, c = adim(gonder)
            if durum in (401, 429) and c is None:
                raise RuntimeError(f"eşleştirme reddedildi: {durum} (kod yanlış/süresi doldu ya da çok deneme)")
            if c is None:
                raise ImzaHatasi("eşleştirme cevabı doğrulanamadı")
            if durum != 200 or c.get("surum") != km.SURUM or c.get("takim") != km.TAKIM:
                raise RuntimeError(f"eşleştirme reddedildi: {durum} {c}")
        kok, sas = ist.turet()
    finally:
        ist.kapat()
    yazdir(f"Doğrulama kodu: {sas[:3]} {sas[3:]} — bu kodu PC kartına yazıp 'Onayla'ya bas...")
    son = time.monotonic() + bekle_sn
    while time.monotonic() < son:
        durum, _c = istek(adres, kok, "GET", ESLESME_YOKLAMA_YOLU)
        if durum == 200:
            istek(adres, kok, "GET", "/v2/durum")                     # teyit: anahtar kaydedildi
            return kok
        if durum != 403:
            raise RuntimeError(f"eşleşme onaylanmadı: {durum}")
        time.sleep(aralik)
    raise RuntimeError("onay zaman aşımı")


def kesfet(zaman_asimi=2.0, hedef="255.255.255.255", port=KESIF_PORTU, kok=None):
    """UDP yayin ile PC'leri bulur: [(ip, port, etiket)]. PC etiketsiz istege yalniz eslestirme kodu acikken cevap
    verir; kok (eslesme anahtari) verilirse HMAC'li esli kesif istegi gider (docs/sozlesme-esitleme.md §7)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(zaman_asimi)
    bulunan = []
    try:
        s.sendto(km.esli_kesif_istegi(kok) if kok else b"OPUS?v2", (hedef, port))
        while True:
            try:
                veri, (ip, _p) = s.recvfrom(256)
            except socket.timeout:
                break
            parca = veri.decode("utf-8", "replace").split(" ", 2)
            if len(parca) == 3 and parca[0] == "OPUS!v2" and parca[1].isdigit():
                bulunan.append((ip, int(parca[1]), parca[2]))
    finally:
        s.close()
    return bulunan


def oturum(ders_id, basladi, bitti, net_sn, kimlik=None, araliklar=None):
    """araliklar: [[b, e], ...] calisma araliklari (duraklamalar haric; toplami net_sn). Verilmezse tek aralik
    [basladi, basladi + net_sn] (duraklamasiz oturum)."""
    if araliklar is None:
        from datetime import datetime, timedelta
        b = datetime.fromisoformat(basladi)
        araliklar = [[basladi, (b + timedelta(seconds=int(net_sn))).isoformat()]]
    return {"uuid": kimlik or str(uuid_mod.uuid4()), "ders_id": int(ders_id), "basladi": basladi, "bitti": bitti,
            "net_sn": int(net_sn), "araliklar": [list(a) for a in araliklar]}


def _yaz(baslik, durum, nesne):
    print(f"--- {baslik}: {durum}")
    print(json.dumps(nesne, ensure_ascii=False, indent=2))


def _anahtar_oku(dosya):
    metin = os.environ.get("OPUS_ANAHTAR") or (open(dosya, encoding="ascii").read().strip() if dosya else "")
    try:
        k = bytes.fromhex(metin)
    except ValueError:
        k = b""
    if len(k) != km.ANAHTAR_BAYT:
        raise SystemExit("anahtar yok: önce --eslestir (ya da OPUS_ANAHTAR)")
    return k


def main(argv=None):
    p = argparse.ArgumentParser(description="Carbon telefon eşitleme deneme istemcisi")
    p.add_argument("--kesif", action="store_true", help="UDP yayınla PC'leri bul")
    p.add_argument("--adres", help="IP:port (ör. 192.168.1.5:47815)")
    p.add_argument("--eslestir", action="store_true", help="kodla eşleş (kod sorulur ya da OPUS_KOD)")
    p.add_argument("--cihaz", default="Deneme istemcisi", help="PC'de gösterilecek ad")
    p.add_argument("--anahtar-dosyasi", help="kalıcı anahtarın yazılacağı/okunacağı dosya (gizli tut)")
    p.add_argument("--oturum", nargs=4, metavar=("DERS_ID", "BASLADI", "BITTI", "NET_SN"))
    p.add_argument("--elle", nargs="+", metavar="ISLEM")
    p.add_argument("--gecmis", action="store_true", help="GET /v2/gecmis (ders geçmişi)")
    p.add_argument("--bas", help="geçmiş: başlangıç günü YYYY-MM-DD (yoksa en eski)")
    p.add_argument("--adet", type=int, help="geçmiş: sayfa başına gün 1..120 (varsayılan 120)")
    p.add_argument("--tum-sayfalar", action="store_true", help="geçmiş: tüm sayfaları çek")
    a = p.parse_args(argv)
    if a.kesif:
        for ip, port, ad in kesfet():
            print(f"{ip}:{port}  {ad}")
        return 0
    if not a.adres:
        p.error("--adres gerekli")
    if a.eslestir:
        kod = os.environ.get("OPUS_KOD") or getpass.getpass("Eşleştirme kodu: ")
        anahtar = eslestir(a.adres, kod, a.cihaz)
        if a.anahtar_dosyasi:
            fd = os.open(a.anahtar_dosyasi, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as f:
                f.write(anahtar.hex())
        print("eşleşti")
    else:
        anahtar = _anahtar_oku(a.anahtar_dosyasi)
    _yaz("GET /v2/durum", *istek(a.adres, anahtar, "GET", "/v2/durum"))
    _yaz("GET /v2/engel", *istek(a.adres, anahtar, "GET", "/v2/engel"))
    if a.oturum:
        _yaz("POST /v2/oturumlar", *istek(a.adres, anahtar, "POST", "/v2/oturumlar",
                                          {"oturumlar": [oturum(*a.oturum)]}))
    if a.elle:
        govde = {"islem": a.elle[0]}
        if a.elle[0] == "baslat":
            govde["sure_dk"] = int(a.elle[1]) if len(a.elle) > 1 else None
        _yaz("POST /v2/elle-engel", *istek(a.adres, anahtar, "POST", "/v2/elle-engel", govde))
    if a.gecmis:
        _yaz("GET /v2/gecmis", *gecmis(a.adres, anahtar, a.bas, a.adet, a.tum_sayfalar))
    return 0


if __name__ == "__main__":
    sys.exit(main())
