"""Sizinti senaryolari (14 Aralik; kullanici: "api falan gitmesin"). Yalniz yerel, gecici veritabani; standart kutuphane.

1. ic_hata_sizintisi: ele gecirilmis (esli) telefon her uca bozuk govde / tuhaf sorgu yollar; cevaplarda yigin izi,
   dosya yolu, veritabani hatasi, sunucu surumu var mi.
2. eslestirme_duz_metni: eslestirme cevabi (tek sifresiz cevap) ag dinleyicisine ders adi / PC adi / fazladan alan
   veriyor mu.
3. depo_sir_taramasi: depoda anahtar, token, veritabani, imza dosyasi var mi (araclar/sir_tarama.py).
"""
import json
import os

from araclar import sir_tarama
from eklentiler.telefon_esitleme import kimlik as km
from eklentiler.telefon_esitleme import kripto as kr

ENGELLENDI, BASARILI, KISMEN, BILGI = "ENGELLENDI", "BASARILI", "KISMEN", "BILGI"

GET_UCLARI = ["/v2/durum", "/v2/engel", "/v2/gecmis", "/v2/program", "/v2/takvim-engel", "/v2/durtuler"]
POST_UCLARI = ["/v2/oturumlar", "/v2/elle-engel", "/v2/program", "/v2/takvim-engel", "/v2/takvim-engel/acil",
               "/v2/takvim/acil", "/v2/durtuler", "/v2/eslestir"]
BOZUK_GOVDELER = [
    {}, {"x": 1}, [], [1, 2], "metin", 10 ** 30, None, {"oturumlar": "a"}, {"oturumlar": [{"uuid": 5}]},
    {"hafta": "2026-99-99", "kapsam": "?", "gunler": {"9": {"1": -5}}}, {"tarih": "../../etc", "bloklar": [[1]]},
    {"a" * 300: "b" * 3000}, json.loads("[" * 60 + "]" * 60), {"surumler": [{"gecerli": "x", "pencereler": "y"}]},
]
TUHAF_SORGULAR = ["?hafta=../../x", "?hafta=2026-W99", "?gun=%00", "?debug=1&trace=1", "?hafta=" + "9" * 400]

# Cevapta gorunmemesi gerekenler (kucuk harfe cevrilmis metinde aranir).
YASAK_IZLER = ["traceback", "file \"", ".py\"", ".py:", "sqlite", "operationalerror", "integrityerror", "keyerror",
               "typeerror", "valueerror", "attributeerror", "exception", "derslik", "/tmp/", "\\users\\", "python/"]


def _sonuc(alan, ad, sonuc, ayrinti="", veri=None):
    from araclar.saldiri.saldirilar import Sonuc
    return Sonuc(alan, ad, sonuc, ayrinti, veri or {})


def _izler(metin, klasor):
    m = metin.lower()
    bulunan = [z for z in YASAK_IZLER if z in m]
    if str(klasor).lower() in m:
        bulunan.append("gecici klasor yolu")
    return bulunan


def ic_hata_sizintisi(o):
    sizinti, kodlar, deneme = [], {}, 0
    for yol in POST_UCLARI:
        for g in BOZUK_GOVDELER:
            durum, nesne, _ = o.muhurlu("POST", yol, g)
            deneme += 1
            kodlar[durum] = kodlar.get(durum, 0) + 1
            iz = _izler(json.dumps(nesne, ensure_ascii=False, default=str) if nesne is not None else "", o.klasor)
            if iz:
                sizinti.append(f"POST {yol} -> {durum} {iz[:3]}")
    for yol in GET_UCLARI:
        for q in TUHAF_SORGULAR:
            durum, nesne, _ = o.muhurlu("GET", yol + q)
            deneme += 1
            kodlar[durum] = kodlar.get(durum, 0) + 1
            iz = _izler(json.dumps(nesne, ensure_ascii=False, default=str) if nesne is not None else "", o.klasor)
            if iz:
                sizinti.append(f"GET {yol}{q[:20]} -> {durum} {iz[:3]}")
    # Gecerli cevabin basliklari: sunucu/Python surumu, makine adi yok.
    b, g = km.istek_hazirla(o.kok, "GET", "/v2/durum", None, zaman=o.saat())
    _, basliklar, _ = o.gonder("GET", "/v2/durum", b, g)
    baslik_metni = " ".join(f"{k}: {v}" for k, v in basliklar.items())
    baslik_izi = [z for z in ("Python", "BaseHTTP", "EV-PC", os.environ.get("USERNAME") or "\0")
                  if z and z in baslik_metni]
    saglikli = o.muhurlu("GET", "/v2/durum")[0] == 200
    tamam = not sizinti and not baslik_izi and saglikli and 500 not in kodlar
    return [_sonuc("sizinti", f"ic hata sizintisi (esli telefon, {deneme} bozuk istek)",
                   ENGELLENDI if tamam else BASARILI,
                   f"durum kodlari {dict(sorted(kodlar.items(), key=str))}; govdede iz: {sizinti[:3] or 'yok'}; "
                   f"baslikta iz: {baslik_izi or 'yok'}; sonra sunucu saglikli={saglikli}",
                   {"kodlar": {str(k): v for k, v in kodlar.items()}})]


def eslestirme_duz_metni(o):
    """Eslestirme cevabi muhurlu degil (yalniz imzali): ag dinleyicisi okur. Icinde yalniz protokol alanlari olmali."""
    o.d.eslestirme_iptal()
    ka = km.kod_anahtari(o.kod_al())
    with kr.EcAnahtar() as ec:
        _, a_dh = kr.dh_cift()
        nesne = {"surum": km.SURUM, "takim": km.TAKIM, "cihaz_adi": "Telefon", "A_ec": km.ec_hex(ec.acik),
                 "A_dh": km.dh_hex(a_dh)}
        b, g = km.eslestirme_istegi_hazirla(ka, nesne, zaman=o.saat())
        durum, basliklar, veri = o.gonder("POST", "/v2/eslestir", b, g)
    o.d.eslestirme_iptal()
    try:
        c = json.loads(veri) if veri else {}
    except ValueError:
        c = {"_bozuk": True}
    beklenen = {"surum", "takim", "B_ec", "B_dh"}
    metin = (veri or b"").decode("utf-8", "replace") + " ".join(f"{k}: {v}" for k, v in basliklar.items())
    fazla = sorted(set(c) - beklenen) if isinstance(c, dict) else ["liste"]
    izler = [z for z in ("Matematik", "Fizik", "EV-PC", "derslik", str(o.klasor)) if z in metin]
    tamam = durum == 200 and not fazla and not izler
    return [_sonuc("sizinti", "eslestirme cevabi (tek sifresiz cevap) dinleyiciye ne veriyor",
                   ENGELLENDI if tamam else BASARILI,
                   f"durum {durum}; alanlar {sorted(c) if isinstance(c, dict) else '?'}; fazla {fazla or 'yok'}; "
                   f"ders/PC adi/yol izi {izler or 'yok'}")]


def depo_sir_taramasi(o=None):
    bulgular = sir_tarama.depo_tara()
    hata = sorted(y for y, b in bulgular.items() if any(t == "HATA" for t, _, _ in b))
    uyari = sorted(y for y, b in bulgular.items() if any(t == "UYARI" for t, _, _ in b))
    s = [_sonuc("sizinti", "depoda anahtar/token/veritabani/imza dosyasi", ENGELLENDI if not hata else BASARILI,
                f"hata {len(hata)} dosya: {hata[:3] or 'yok'}")]
    if uyari:
        s.append(_sonuc("sizinti", "depoda kisisel kullanici klasoru yolu (sir degil)", BILGI,
                        f"{len(uyari)} dosya: {uyari}"))
    return s


HEPSI = [ic_hata_sizintisi, eslestirme_duz_metni, depo_sir_taramasi]
