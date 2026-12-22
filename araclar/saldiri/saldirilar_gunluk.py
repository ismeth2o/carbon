"""Saldiri benzetimi: gunluk acil hak ve gunluk kullanim (/v2/durum) senaryolari (saldirilar'dan ayrildi)."""
import hashlib
import json
import time
from datetime import date, timedelta

from eklentiler.telefon_esitleme import kimlik as km
from araclar.saldiri.saldiri_temel import ENGELLENDI, BASARILI, BILGI, Sonuc, _saglikli

# ---------------------------------------------------------------- 19. gunluk acil hak (Asama 3, fikir 2)
def acil_hak_hileleri(o):
    """Esli telefondan ve PC saatiyle ikinci acil hak almak. Ag: POST /v2/takvim-engel/acil (gercek sunucu); saat:
    TakvimEngelServisi + sahte duvar/monotonik saat (gecici DB)."""
    from datetime import datetime as _dt
    from datetime import timedelta as _td
    from datetime import timezone as _tz

    from core import guvenli_saat as gs
    from core.durum_api import DurumAPI
    from services import takvim_engel_servisi as tk

    if o.kok is None:
        o.eslestir()
    tz = _tz(_td(hours=3))
    sonuc = []
    yol = "/v2/takvim-engel/acil"
    DurumAPI(o.s).izinli({"site_engelleme"}).takvim_engel_duzenle([[g, 1020, 1140] for g in range(7)])
    o.s.clock.set_fake(_dt(2026, 12, 9, 17, 30, tzinfo=tz))
    kodlar = [o.muhurlu("POST", y, {"gun": "2026-12-09"})[0] for y in (yol, yol, "/v2/takvim/acil")]
    sonuc.append(Sonuc("acil", "telefondan ayni gun ucuncu kez acil hak (iki yol)",
                       ENGELLENDI if kodlar == [200, 409, 409] else BASARILI, f"kodlar {kodlar} (dogru: 200, 409, 409)"))
    o.s.clock.set_fake(_dt(2026, 12, 10, 17, 30, tzinfo=tz))
    kod = [o.muhurlu("POST", yol, {"gun": g})[0] for g in ("2026-12-11", "2026-12-09", "x")]
    kalan = o.s.api.takvim_acil_durumu()["kalan"]
    sonuc.append(Sonuc("acil", "telefon gunu yanlis (yarin / dun / bozuk)",
                       ENGELLENDI if kod == [400, 400, 400] and kalan == 1 else BASARILI,
                       f"kodlar {kod}; hak harcanmadi: {kalan == 1}"))

    def an(g, sa, dk=0):
        return int(_dt(2026, 12, g, sa, dk, tzinfo=tz).timestamp())

    class Iki:
        def __init__(self, t):
            self.t, self.m = float(t), 1000.0

        def ilerle(self, sn):
            self.t += sn
            self.m += sn

    from araclar.saldiri.ortam import gecici_klasor

    with gecici_klasor() as (kok, ac):                 # baglantilar klasor silinmeden kapanir (Windows dosya kilidi)

        def servis(ad, s):
            return tk.TakvimEngelServisi(ac(kok / ad), saat=lambda: s.t,
                                         iki_saat=gs.IkiSaat(duvar=lambda: s.t, monoton=lambda: s.m))

        for ad, kay in (("saat 1 gun geri", -86400), ("saat 1 gun ileri", 86400)):
            for yeniden in (False, True):
                s = Iki(an(7, 9))
                dosya = f"acil_{kay}_{yeniden}.db"
                srv = servis(dosya, s)
                srv.duzenle([[g, 1020, 1140] for g in range(7)])
                s.ilerle(an(9, 17, 30) - s.t)
                srv.acil_kullan("pc")
                s.ilerle(60)
                s.t += kay
                if yeniden:
                    srv = servis(dosya, s)
                r = srv.acil_kullan("pc")
                if kay > 0 and yeniden:                  # bilinen sinir: yeniden acilista monotonik taban yok
                    sonuc.append(Sonuc("acil", f"acil hak: {ad} + yeniden acilis (bilinen sinir)", BILGI,
                                       f"yarinin hakki bugunden: {r['tamam']}. Saatli engelin 05-B5 siniriyla ayni; "
                                       f"ucuncu tanik (ag saati) gerekir. Saat duzelince kayit yanar; uygulama gece yarisina dek hic "
                                       f"acilmazsa yanmaz. Telefon kendi guvenli saatini kullanir."))
                    s.ilerle(60)                         # saat duzelir: gelecege yazilmis kayit yanmali (kontrol B2)
                    s.t -= kay
                    srv = servis(dosya, s)
                    srv.aktif()                          # calisan uygulama (site engeli motoru) saati okur
                    s.ilerle(an(10, 17, 30) - s.t)       # gercekten ertesi gun: pencere surmeli, hak olmamali
                    srv = servis(dosya, s)
                    kazanc = srv.aktif() is None or srv.acil_kullan("pc")["tamam"]
                    sonuc.append(Sonuc("acil", "acil hak: on alinan yarin, saat duzelince", BASARILI if kazanc
                                       else ENGELLENDI, f"ertesi gun engel kalkik ya da yeni hak: {kazanc}"))
                    continue
                sonuc.append(Sonuc("acil", f"acil hak: {ad}" + (" + yeniden acilis" if yeniden else ""),
                                   ENGELLENDI if not r["tamam"] else BASARILI, f"ikinci hak: {r['tamam']}"))
    return sonuc


# ---------------------------------------------------------------- gunluk kullanim (2026-12-12): /v2/durum seri/mola/koc
def _db_izi(o):
    """Gecici DB'nin tum tablolarinin ozeti (salt okunurluk denetimi)."""
    c = o.s.db_.conn
    h = hashlib.sha256()
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
        h.update(t.encode())
        for r in sorted(repr(tuple(x)) for x in c.execute(f'SELECT * FROM "{t}"').fetchall()):
            h.update(r.encode())
    return h.hexdigest()


def gunluk_durum_ekleri(o):
    """GET /v2/durum'a eklenen seri / mola / koc (hizli esitleme her 90 sn okur). Esli telefon (ya da onu kullanan
    kullanicinin kendisi) bu alanlarla PC'de hicbir seyi degistirememeli; eslesmesiz istek hicbirini gorememeli; ayni
    mola her istekte AYNI bitisle bildirilmeli (telefon molayi bitis dizgesiyle tanir: oynarsa ayni uyari iki kez gelir).
    Telefon tarafi (uc/bozuk degerler, PC molasinin engel durumuna etkisizligi) saf Kotlin testlerinde:
    telefon/app/src/test/kotlin/com/opus/sayac/asama3/GunlukTestleri.kt."""
    from datetime import datetime as _dt
    from datetime import timedelta as _td

    from araclar.saldiri.ortam import TZ
    from core.oturum_makinesi import OturumMakinesi

    if o.kok is None:
        o.eslestir()
    sonuc = []
    t0 = _dt(2026, 12, 9, 15, 0, tzinfo=TZ)
    o.s.clock.set_fake(t0)
    makine = OturumMakinesi(saat=o.s.clock.now)
    makine.durum.mola_modu, makine.durum.planlanan_sn = True, 900
    makine.durum.bitis_ts = t0.timestamp() + 600.4                     # kesirli bitis (gercek makinedeki gibi)

    class _Ana:
        _makine = makine

        def hedef_yenile(self):
            pass

    o.s.api._ana = lambda: _Ana()

    # 1. eslesmesiz: yeni alanlar sizmaz
    durum, cevap = o.ham(b"GET /v2/durum HTTP/1.1\r\nHost: x\r\nContent-Length: 0\r\n\r\n", zaman_asimi=5)
    govde = cevap.partition(b"\r\n\r\n")[2]
    sonuc.append(Sonuc("gunluk", "eslesmesiz GET /v2/durum (seri/mola/koc sizintisi)",
                       ENGELLENDI if durum == 401 and not govde else BASARILI, f"durum {durum}, govde {len(govde)} bayt"))

    # 2. ayni mola, saniye alti farkli anlarda: bitis sabit ve sozlesme sinirlarinda
    iz_once = _db_izi(o)
    bitisler, hatalar = set(), []
    for ms in (200, 700, 999, 90_300, 180_650, 270_500):
        o.s.clock.set_fake(t0 + _td(milliseconds=ms))
        d, c, _ = o.muhurlu("GET", "/v2/durum")
        if d != 200 or not c:
            hatalar.append(f"{ms} ms: {d}")
            continue
        m, seri, koc = c.get("mola"), c.get("seri"), c.get("koc")
        if not (isinstance(seri, dict) and type(seri.get("gun")) is int and 0 <= seri["gun"] <= 3650
                and isinstance(seri.get("bugun_tuttu"), bool)):
            hatalar.append(f"seri {seri!r}")
        if not (isinstance(koc, dict) and koc.get("durum") in ("geride", "hedef_tamam")
                and type(koc.get("eksik_dk")) is int and 0 <= koc["eksik_dk"] <= 1440):
            hatalar.append(f"koc {koc!r}")
        if not isinstance(m, dict):
            hatalar.append(f"mola {m!r}")
            continue
        bitis = _dt.fromisoformat(m["bitis"])
        simdi = _dt.fromisoformat(c["simdi"])
        if bitis.utcoffset() is None or not (0 < m["sure_sn"] <= 6 * 3600) \
                or bitis > simdi + _td(hours=6) or bitis > simdi + _td(seconds=m["sure_sn"] + 60):
            hatalar.append(f"mola sinir disi {m!r}")
        bitisler.add(m["bitis"])
    sonuc.append(Sonuc("gunluk", "esli telefon: ek alanlar sozlesme sinirlarinda",
                       ENGELLENDI if not hatalar else BASARILI, f"hatalar: {hatalar[:3] or 'yok'}"))
    # S-1: duzeltilmis hata (b5d2dc3) geri gelirse basarisizlik: KISMEN degil BASARILI (calistir.py cikis 1)
    sonuc.append(Sonuc("gunluk", "ayni mola her istekte ayni bitis (telefonda cift mola bildirimi)",
                       ENGELLENDI if len(bitisler) == 1 else BASARILI, f"farkli bitis: {sorted(bitisler)}"))

    # 3. kendini kandirma: durum uc noktasina yazarak molayi / seriyi / koc durumunu degistirmek
    kodlar = []
    for metot, govde_ in (("POST", {"mola": None, "seri": {"gun": 3650, "bugun_tuttu": True},
                                    "koc": {"durum": "hedef_tamam", "eksik_dk": 0}}),
                          ("PUT", {"mola": {"bitis": t0.isoformat(), "sure_sn": 1}}),
                          ("DELETE", None)):
        kodlar.append(o.muhurlu(metot, "/v2/durum", govde_)[0])
    o.s.clock.set_fake(t0 + _td(seconds=1))
    son = o.muhurlu("GET", "/v2/durum")[1] or {}
    degismedi = (makine.durum.mola_modu and makine.durum.bitis_ts == t0.timestamp() + 600.4
                 and makine.durum.planlanan_sn == 900 and _db_izi(o) == iz_once
                 and (son.get("mola") or {}).get("bitis") in bitisler)
    sonuc.append(Sonuc("gunluk", "telefondan /v2/durum'a yazma (mola/seri/koc degistirme)",
                       ENGELLENDI if all(k in (404, 405, 501) for k in kodlar) and degismedi else BASARILI,
                       f"kodlar {kodlar}; mola, DB ve koc/seri degismedi: {degismedi}"))

    # 4. hizli esitleme seli: art arda okuma sunucuyu kilitlemez, hicbir sey yazmaz
    bas = time.perf_counter()
    ok = sum(o.muhurlu("GET", "/v2/durum")[0] == 200 for _ in range(40))
    sure = time.perf_counter() - bas
    sonuc.append(Sonuc("gunluk", "40 ardisik GET /v2/durum (hizli esitleme seli)", BILGI,
                       f"200: {ok}/40, {sure:.2f} sn; DB degismedi: {_db_izi(o) == iz_once}; saglikli: {_saglikli(o)}. "
                       f"Telefon pencere icinde en sik 90 sn'de bir, ag donusunde 10 sn sonra bir kez ister."))
    return sonuc


# ---------------------------------------------------------------- gunluk eklemeler guvenlik turu (S-2 .. S-10)
_EK_ALANLAR = (b'"seri"', b'"mola"', b'"koc"')


def _ham_durum(o, kok, kaynak="127.0.0.1"):
    """GET /v2/durum ham: (durum, cevap basliklari, ham govde, istek (basliklar, govde))."""
    b, g = km.istek_hazirla(kok, "GET", "/v2/durum", None, zaman=o.saat())
    d, cb, veri = o.gonder("GET", "/v2/durum", b, g, kaynak=kaynak)
    return d, cb, veri, (b, g)


def gunluk_durum_anahtarlari(o):
    """S-2: /v2/durum ek alanlari (seri/mola/koc) YALNIZ onayli (ESLI) anahtara gider: onay bekleyen aday 403 alir ve
    govdesinde bu alanlar yoktur; yeniden eslestirme sonrasi ESKI anahtar 401 (govdesiz); yakalanan muhurlu istegin
    tekrari 401. Biri sizarsa BASARILI."""
    s = []
    if o.kok is None:
        o.eslestir()
    kok_eski = o.kok
    yakalanan = _ham_durum(o, kok_eski)
    # 1. onay BEKLEYEN aday (kodu goren ikinci cihaz, PC'de henuz onaylanmadi)
    _, kok_aday, _ = o.eslestir(o.kod_al(), cihaz_adi="Saldirgan", onayla=False, kaynak="127.0.0.55")
    if kok_aday is None:
        s.append(Sonuc("gunluk", "onay bekleyen aday ile GET /v2/durum", BILGI, "aday eslestirmesi kurulamadi"))
    else:
        d, _, veri, _ = _ham_durum(o, kok_aday, kaynak="127.0.0.55")
        duz = veri
        try:
            json.loads(veri)                                   # aday cevabi imzali duz JSON (muhurlu degil)
        except ValueError:
            duz = km.cevap_ac(kok_aday, "GET", "/v2/durum", d, "", {}, veri, simdi=o.saat()) or b""
        sizan = [a.decode() for a in _EK_ALANLAR if a in (duz or b"")]
        s.append(Sonuc("gunluk", "onay bekleyen aday ile GET /v2/durum (seri/mola/koc sizintisi)",
                       ENGELLENDI if d == 403 and not sizan else BASARILI, f"durum {d}, sizan alan: {sizan or 'yok'}"))
    o.d.eslestirme_iptal()
    # 2. yeniden eslestirme: eski anahtar artik hicbir sey gormez
    o.eslestir(cihaz_adi="Yeni telefon")
    d, _, veri, _ = _ham_durum(o, kok_eski)
    s.append(Sonuc("gunluk", "yeniden eslestirmeden sonra ESKI anahtarla GET /v2/durum",
                   ENGELLENDI if d == 401 and not veri else BASARILI, f"durum {d}, govde {len(veri)} bayt"))
    # 3. yakalanan muhurlu istegin aynen tekrari (yeni anahtar kurulduktan sonra da, yeni anahtarla da gecmez)
    b, g = yakalanan[3]
    d, _, veri = o.gonder("GET", "/v2/durum", b, g)
    s.append(Sonuc("gunluk", "yakalanan muhurlu GET /v2/durum tekrari",
                   ENGELLENDI if d == 401 and not veri else BASARILI, f"ilk {yakalanan[0]}, tekrar {d}"))
    d2, _, veri2, (b2, g2) = _ham_durum(o, o.kok)
    d3, _, veri3 = o.gonder("GET", "/v2/durum", b2, g2)
    s.append(Sonuc("gunluk", "yeni anahtarla yakalanan istegin hemen tekrari",
                   ENGELLENDI if d2 == 200 and d3 == 401 and not veri3 else BASARILI, f"ilk {d2}, tekrar {d3}"))
    return s


def _tablo_izleri(o):
    """{tablo: ozet}: salt okunurluk denetimi icin tablo bazinda iz (hangi tablonun degistigini gosterir)."""
    c = o.s.db_.conn
    iz = {}
    for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
        h = hashlib.sha256()
        for r in sorted(repr(tuple(x)) for x in c.execute(f'SELECT * FROM "{t}"').fetchall()):
            h.update(r.encode())
        iz[t] = h.hexdigest()
    return iz


def _degisen(once, sonra):
    return sorted(t for t in set(once) | set(sonra) if once.get(t) != sonra.get(t))


SALT_OKUNUR_IZINLI = {"seri_kaydi", "hedef_gecmisi"}     # 1bc09c2'den beri idempotent yazilan (belgelenmis) tablolar


def gunluk_durum_salt_okunur(o):
    """S-3 (P12): dolu veritabaninda gun donumunden sonra /v2/durum. Ilk istek yalniz seri_kaydi / hedef_gecmisi'ne
    idempotent yazabilir; ikinci ardisik istek DB'de HICBIR degisiklik yapmaz; work_sessions, ceza/hak, ayarlar ve
    diger tablolar hic degismez. Ayrica tek istekte seri_ozeti <= 2, hedef_ozeti <= 1 (K-PC-3)."""
    from datetime import datetime as _dt

    from araclar.saldiri.ortam import TZ

    if o.kok is None:
        o.eslestir()
    s = []
    c = o.s.db_.conn
    hs = o.s.api._hedef_servisi()
    hs._hazirla()
    # tohum: hedef ozelligi 4 gun once basladi; dun (12-08) ve onceki gun cekirdegi tutan oturumlar
    for gun in ("2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"):
        c.execute("INSERT OR IGNORE INTO hedef_gecmisi(tarih, etkin_dk, plan_dk) VALUES (?,?,?)", (gun, 90, 90))
    for gun in ("2026-12-07", "2026-12-08"):
        c.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                  (o.s.mat, f"{gun}T09:00:00+03:00", f"{gun}T10:40:00+03:00", 6000))
    c.commit()
    o.s.clock.set_fake(_dt(2026, 12, 9, 4, 30, tzinfo=TZ))   # gun donumunun (04:00) hemen otesi
    sayac = {"seri": 0, "hedef": 0}
    seri_asil, hedef_asil = hs.seri_ozeti, hs.hedef_ozeti

    def seri(*a, **k):
        sayac["seri"] += 1
        return seri_asil(*a, **k)

    def hedef(*a, **k):
        sayac["hedef"] += 1
        return hedef_asil(*a, **k)
    hs.seri_ozeti, hs.hedef_ozeti = seri, hedef
    try:
        iz0 = _tablo_izleri(o)
        d1, c1, _ = o.muhurlu("GET", "/v2/durum")
        tek = dict(sayac)
        iz1 = _tablo_izleri(o)
        d2, c2, _ = o.muhurlu("GET", "/v2/durum")
        iz2 = _tablo_izleri(o)
    finally:
        del hs.seri_ozeti, hs.hedef_ozeti
    ilk = _degisen(iz0, iz1)
    ikinci = _degisen(iz1, iz2)
    seri_satir = c.execute("SELECT COUNT(*) FROM seri_kaydi").fetchone()[0]
    s.append(Sonuc("gunluk", "dolu DB, gun donumu: ilk /v2/durum yalniz seri_kaydi/hedef_gecmisi'ne yazar",
                   ENGELLENDI if d1 == 200 and set(ilk) <= SALT_OKUNUR_IZINLI else BASARILI,
                   f"durum {d1}; degisen: {ilk or 'yok'}; seri {((c1 or {}).get('seri'))}; seri_kaydi {seri_satir} satir"))
    s.append(Sonuc("gunluk", "dolu DB: ikinci ardisik /v2/durum DB'de hicbir sey degistirmez",
                   ENGELLENDI if d2 == 200 and not ikinci else BASARILI, f"durum {d2}; degisen: {ikinci or 'yok'}"))
    s.append(Sonuc("gunluk", "tek /v2/durum'da hesap tekrari (seri_ozeti <= 2, hedef_ozeti <= 1)",
                   ENGELLENDI if tek["seri"] <= 2 and tek["hedef"] <= 1 else BASARILI, f"{tek}"))
    return s


def _durum_makinesi(o, t0, **alanlar):
    from core.oturum_makinesi import OturumMakinesi
    makine = OturumMakinesi(saat=o.s.clock.now)
    for k, v in alanlar.items():
        setattr(makine.durum, k, v)

    class _Ana:
        _makine = makine

        def hedef_yenile(self):
            pass
    o.s.api._ana = lambda: _Ana()
    return makine


def gunluk_durum_sozlesme(o):
    """S-4: asim (mola dolmus) -> `mola: null` ve ders_aktif.durum == "mola"; ihtiyac molasi -> `mola` dolu, sure_sn
    sinirlarda. S-5 (K-PC-3): `koc` hedef 0 -> null; biten 3570 + canli 30, hedef 60 -> hedef_tamam; eksik_dk 0..1440
    tamsayi; durum yalniz {geride, hedef_tamam}. S-10 (K-PC-7): mola null ile mola nesnesi olan iki cevabin muhurlu
    uzunlugu esit. Sozlesme disi alan/deger BASARILI."""
    from datetime import datetime as _dt

    from araclar.saldiri.ortam import TZ

    if o.kok is None:
        o.eslestir()
    s = []
    t0 = _dt(2026, 12, 9, 15, 0, tzinfo=TZ)
    o.s.clock.set_fake(t0)
    oturum = {"id": 1, "course_id": o.s.mat, "started_at": (t0.replace(hour=14)).isoformat()}
    # S-4a: asim
    _durum_makinesi(o, t0, asim_aktif=True, bitis_ts=t0.timestamp() - 30, planlanan_sn=900, aktif_oturum=oturum,
                    duraklatildi=True)
    d, c, _ = o.muhurlu("GET", "/v2/durum")
    c = c or {}
    da = c.get("ders_aktif") or {}
    s.append(Sonuc("gunluk", "asim (mola dolmus): mola null, ders_aktif.durum mola",
                   ENGELLENDI if d == 200 and "mola" in c and c["mola"] is None and da.get("durum") == "mola"
                   else BASARILI, f"durum {d}; mola {c.get('mola')!r}; ders_aktif.durum {da.get('durum')!r}"))
    # S-4b: ihtiyac molasi (ve sinir: planlanan cok buyuk)
    hatalar = []
    for planlanan, kalan in ((300, 120.4), (10 ** 9, 10 ** 8)):
        _durum_makinesi(o, t0, ihtiyac_modu=True, bitis_ts=t0.timestamp() + kalan, planlanan_sn=planlanan,
                        aktif_oturum=oturum, duraklatildi=True)
        d, c, _ = o.muhurlu("GET", "/v2/durum")
        m = (c or {}).get("mola")
        if d != 200 or not isinstance(m, dict) or set(m) != {"bitis", "sure_sn"} or type(m["sure_sn"]) is not int \
                or not 0 < m["sure_sn"] <= 6 * 3600:
            hatalar.append(f"{planlanan}: {d} {m!r}")
            continue
        bitis = _dt.fromisoformat(m["bitis"])
        if bitis.utcoffset() != timedelta(hours=3) or not t0 < bitis <= t0 + timedelta(seconds=m["sure_sn"] + 1):
            hatalar.append(f"{planlanan}: bitis {m['bitis']}")
    s.append(Sonuc("gunluk", "ihtiyac molasi: mola dolu, sure_sn ve bitis sinirlarda",
                   ENGELLENDI if not hatalar else BASARILI, f"hatalar: {hatalar or 'yok'}"))
    # S-5: koc sozlesmesi (bugun ozeti sahte: biten + canli saniye, hedef)
    api = o.s.api
    hatalar = []
    for toplam, hedef_sn, beklenen in ((0, 0, None), (3570 + 30, 3600, {"durum": "hedef_tamam", "eksik_dk": 0}),
                                       (3000, 3600, {"durum": "geride", "eksik_dk": 10}),
                                       (1, 10 ** 9, {"durum": "geride", "eksik_dk": 1440}),
                                       (-50, 3600, {"durum": "geride", "eksik_dk": 60})):
        api.bugun_detay = (lambda t=toplam, h=hedef_sn: {"toplam_sn": t, "hedef_sn": h, "dersler": []})
        d, c, _ = o.muhurlu("GET", "/v2/durum")
        k = (c or {}).get("koc", "YOK")
        uygun = k is None or (isinstance(k, dict) and set(k) == {"durum", "eksik_dk"}
                              and k["durum"] in ("geride", "hedef_tamam") and type(k["eksik_dk"]) is int
                              and 0 <= k["eksik_dk"] <= 1440)
        if d != 200 or k != beklenen or not uygun:
            hatalar.append(f"toplam {toplam}, hedef {hedef_sn}: {k!r}")
    del api.bugun_detay
    s.append(Sonuc("gunluk", "koc sozlesmesi (hedef 0 -> null, saniye hesabi, 0..1440, iki kod)",
                   ENGELLENDI if not hatalar else BASARILI, f"hatalar: {hatalar or 'yok'}"))
    # S-10: dolgu: mola null / mola nesnesi cevaplarinin muhurlu uzunlugu esit
    _durum_makinesi(o, t0, mola_modu=True, bitis_ts=t0.timestamp() + 600, planlanan_sn=900, aktif_oturum=oturum,
                    duraklatildi=True)
    d_m, _, v_m, _ = _ham_durum(o, o.kok)
    _durum_makinesi(o, t0, asim_aktif=True, bitis_ts=t0.timestamp() - 30, planlanan_sn=900, aktif_oturum=oturum,
                    duraklatildi=True)
    d_n, _, v_n, _ = _ham_durum(o, o.kok)
    s.append(Sonuc("gunluk", "muhurlu /v2/durum uzunlugu mola durumunu ele vermez (dolgu)",
                   ENGELLENDI if d_m == d_n == 200 and len(v_m) == len(v_n) else BASARILI,
                   f"mola var {len(v_m)} bayt, mola null {len(v_n)} bayt"))
    return s


def gunluk_yerel_kararlar(o):
    """PC'de yerel (ag disi) kararlar, saf yardimcilar uzerinden. S-6 (K-PC-1/2): Masaya oturdum karti yatis
    penceresinde / kipli pencere acikken / durdurulduktan sonra hak harcamaz, baska pencereye gelen sahte 0x2B1/8 yok
    sayilir; sayac artarsa BASARILI. S-7 (K-PC-5): mola balonu son 2 sn'de Devam'da cikmaz, dogal bitiste tek balon.
    S-8 (K-PC-4): ayni gun erken x3 (araya bitti) uc farkli cumle. S-9 (K-PC-6): silinen derse oturum acilmaz."""
    from datetime import datetime as _dt
    from pathlib import Path as _P

    from araclar.saldiri.ortam import TZ
    from core.gun import mantiksal_bugun
    from core.oturum_makinesi import OturumMakinesi
    from services import koc_cumlesi as kc
    from services import masaya_oturdum as mo
    from services import mola_hatirlatma as mh
    from services.odak_baslangici import ders_secimini_uygula

    class _Depo(dict):
        def get(self, k, v=None):
            return super().get(k, v)

        def set(self, k, v):
            self[k] = json.loads(json.dumps(v))

    class _Saat:
        def __init__(self, dt):
            self.dt = dt

        def now(self):
            return self.dt

    kok = _P(__file__).resolve().parent.parent.parent
    s = []
    # S-6
    depo, saat = _Depo(), _Saat(_dt(2026, 12, 10, 1, 15, tzinfo=TZ))
    kart = mo.MasayaOturdum(depo, bugun=lambda: mantiksal_bugun(saat, depo))
    denemeler = {"yatis 01:15": kart.dene(False, simdi=saat.now()),
                 "kipli pencere": kart.dene(False, simdi=_dt(2026, 12, 10, 15, 0, tzinfo=TZ), kipli_acik=True),
                 "durdur sonrasi": kart.dene(False, simdi=_dt(2026, 12, 10, 15, 0, tzinfo=TZ), durdu=True),
                 "baska hwnd": mo.kilit_acildi_mi_pencere(mo.WM_WTSSESSION_CHANGE, mo.WTS_SESSION_UNLOCK, 0x2222,
                                                          0x1111)}
    saat.dt = _dt(2026, 12, 9, 23, 50, tzinfo=TZ)
    tavan = [kart.dene(False, simdi=saat.now()) for _ in range(3)]
    saat.dt = _dt(2026, 12, 10, 0, 10, tzinfo=TZ)                 # takvim gunu degisti, mantiksal gun ayni
    denemeler["00:10 yeni hak"] = kart.dene(False, simdi=saat.now())
    ui = (kok / "ui" / "masaya_oturdum_karti.py").read_text(encoding="utf-8")
    baglama = all(x in ui for x in ("if self._durdu:", "kipli_acik=QApplication.activeModalWidget()",
                                    "simdi=self._simdi()", "kilit_acildi_mi_pencere", "mantiksal_bugun"))
    harcanan = [k for k, v in denemeler.items() if v]
    s.append(Sonuc("gunluk", "Masaya oturdum karti: yatis / kipli / durdur / sahte hwnd / gece yarisi hak harcamaz",
                   ENGELLENDI if not harcanan and tavan == [True] * 3 and baglama else BASARILI,
                   f"hak harcayan: {harcanan or 'yok'}; tavan {tavan}; arayuz baglantisi {baglama}"))
    # S-7
    t = {"s": _dt(2026, 12, 9, 15, 0, tzinfo=TZ)}
    m = OturumMakinesi(saat=lambda: t["s"])
    m.durum.mola_modu, m.durum.planlanan_sn, m.durum.bitis_ts = True, 900, t["s"].timestamp() + 1.5
    h = mh.MolaHatirlatici()

    def adim():
        tur, kimlik, sure = mh.makine_durumu(m.durum)
        return h.adim(tur, kimlik, m.kalan_sn() if tur else 0, sure, t["s"].timestamp(),
                      asim=m.durum.asim_suruyor())
    erken = adim()
    m.durum.mola_modu, m.durum.bitis_ts = False, None                # son 1,5 sn'de Devam
    erken += adim()
    m.durum.mola_modu, m.durum.bitis_ts = True, t["s"].timestamp() + 1.5
    dogal = adim()
    t["s"] += timedelta(seconds=3)
    m.yenile()                                                       # sure doldu: asim
    dogal += adim() + adim()
    mb = (kok / "ui" / "mola_bildirimi.py").read_text(encoding="utf-8")
    s.append(Sonuc("gunluk", "mola balonu: son 2 sn'de Devam -> yok; dogal bitis -> tek balon",
                   ENGELLENDI if not erken and dogal == [(mh.MOLA, mh.BITTI)] and "asim=asim" in mb else BASARILI,
                   f"erken Devam {erken}; dogal {dogal}"))
    # S-8
    depo = _Depo()
    koc = kc.KocCumlesi(depo, bugun=lambda: date(2026, 12, 9))
    erkenler = []
    for i in range(5):
        if i % 2:
            koc.sec(kc.DERS_BITTI, 0, "Fizik")
        else:
            erkenler.append(koc.sec(kc.ERKEN_BIRAKTI, 10))
    s.append(Sonuc("gunluk", "koc cumlesi: ayni gun erken x3 (araya bitti) farkli cumleler",
                   ENGELLENDI if len(set(erkenler)) == 3 else BASARILI, f"{len(set(erkenler))} farkli"))
    # S-9
    class _Combo:
        secili = None

        def findData(self, v):
            return {o.s.mat: 0}.get(v, -1)

        def setCurrentIndex(self, i):
            self.secili = i

    class _AnaSayfa:
        course_combo = _Combo()
        current_course_id = o.s.mat
    ana = _AnaSayfa()
    ders_secimini_uygula(ana, o.s.fiz + 1000)                         # kart acikken silinen ders
    kart_ui = (kok / "ui" / "pages" / "ana" / "odak_baslangici_karti.py").read_text(encoding="utf-8")
    temiz = "ana.current_course_id = ders_id" not in kart_ui and "ders_secimini_uygula(ana, ders_id)" in kart_ui
    s.append(Sonuc("gunluk", "odak baslangici karti: silinen ders ile hizli_baslat current_course_id degistirmez",
                   ENGELLENDI if ana.current_course_id == o.s.mat and ana.course_combo.secili is None and temiz
                   else BASARILI, f"current_course_id {ana.current_course_id}; arayuz yardimciyi kullaniyor {temiz}"))
    return s
