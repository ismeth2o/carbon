"""Saldiri benzetimi: planli saatler ve saat hileleri senaryolari (saldirilar'dan ayrildi)."""
import hashlib
import json
import os
import threading
from datetime import date, timedelta

from eklentiler.telefon_esitleme import ag
from eklentiler.telefon_esitleme import kimlik as km
from araclar.saldiri.saldiri_temel import ENGELLENDI, BASARILI, BILGI, Sonuc, _saglikli, _sahte_eslestirme

# ================================================================ planli saatler (2026-12-11)
# Gercek uc: POST /v2/program {islem: "saat", tarih, bloklar, imza, onay} (program_yazma izni), GET /v2/program
# gunlerinde saatler / yapilan. Her saldiri "engellendi" sayilabilmek icin planli_saat tablosunun DEGISMEDIGINI de
# dogrular (yalniz cevap koduna bakmaz).
BUGUN_S, YARIN_S = "2026-12-09", "2026-12-10"            # benzetimde bugun Carsamba (ortam.servis_kur)


def _saat_satirlari(o):
    o.s.api._saat_servisi()                                  # tablo yoksa olusur
    return o.s.db_.conn.execute("SELECT gun, ders_id, baslangic, bitis, gecerli_baslangic FROM planli_saat "
                                "ORDER BY id").fetchall()


def _program_al(o, hafta=None, kok=None):
    return o.muhurlu("GET", "/v2/program" + (f"?hafta={hafta}" if hafta else ""), kok=kok)


def _imza_al(o, hafta=None):
    return _program_al(o, hafta)[1]["imza"]


def _saat_istegi(o, tarih=YARIN_S, bloklar=None, imza=None, **ek):
    g = {"islem": "saat", "tarih": tarih,
         "bloklar": [[o.s.mat, "15:00", "16:00"]] if bloklar is None else bloklar,
         "imza": imza if imza is not None else _imza_al(o, tarih if isinstance(tarih, str) and len(tarih) == 10
                                                         and tarih[:4].isdigit() else None)}
    g.update(ek)
    return g


def _ham_muhurlu(o, duz, metot="POST", yol="/v2/program", kaynak="127.0.0.1", kok=None):
    """Esli telefon gibi ama govde HAM bayt (JSON olmayan / dev / derin govde). Donus: (durum, cevap nesnesi|None)."""
    kok = kok or o.kok
    z, n = str(int(o.saat())), os.urandom(16).hex()
    b = {km.BASLIK_ZAMAN: z, km.BASLIK_NONCE: n}
    g = km.muhurle(km.yon_anahtarlari(kok)[0], duz, km.istek_aad(metot, yol, z, n))
    durum, cb, veri = o.gonder(metot, yol, b, g, kaynak=kaynak)
    acik = km.cevap_ac(kok, metot, yol, durum, n, cb, veri, simdi=o.saat()) if durum and veri else None
    try:
        return durum, json.loads(acik) if acik else None
    except ValueError:
        return durum, None


def _ss_dd(dk):
    return f"{dk // 60:02d}:{dk % 60:02d}"


def _post_saat(o, g, kok=None, kaynak="127.0.0.1"):
    d, c, _ = o.muhurlu("POST", "/v2/program", g, kok=kok, kaynak=kaynak)
    return d, (c or {}).get("tamam"), (c or {}).get("kod")


# ---------------------------------------------------------------- 12. yetkisiz saat yazimi
def saat_yetkisiz(o):
    """Eslesmesiz (duz JSON), yanlis anahtarla muhurlu, onay bekleyen cihaz, yeniden eslestirmeden sonra ESKI cihaz ve
    `program_yazma` izni kapali PC: hicbiri planli saat yazamaz."""
    s = []
    once = _saat_satirlari(o)
    g = _saat_istegi(o)
    d1 = o.gonder("POST", "/v2/program", {"Content-Type": "application/json"}, json.dumps(g).encode(),
                  kaynak="127.0.0.66")[0]
    yanlis = hashlib.sha384(os.urandom(16)).digest()
    b, gg = km.istek_hazirla(yanlis, "POST", "/v2/program", g, zaman=o.saat())
    d2 = o.gonder("POST", "/v2/program", b, gg, kaynak="127.0.0.66")[0]
    # GET'in muhur basligiyla POST (govdesiz) ve imza (eslestirme HMAC'i) basligiyla
    bg, _ = km.istek_hazirla(o.kok, "GET", "/v2/program", zaman=o.saat())
    d3 = o.gonder("POST", "/v2/program", bg, b"", kaynak="127.0.0.66")[0]
    hb, hg = _sahte_eslestirme(o, govde=json.dumps(g).encode())
    d4 = o.gonder("POST", "/v2/program", hb, hg, kaynak="127.0.0.66")[0]
    o.d.dogrulayici._ipler.clear()
    degismedi = _saat_satirlari(o) == once
    s.append(Sonuc("saat", "eslesmesiz / yanlis anahtar / GET muhru / eslestirme HMAC'i ile saat yazimi",
                   ENGELLENDI if {d1, d2, d3, d4} <= {400, 401} and degismedi else BASARILI,
                   f"duz {d1}, yanlis anahtar {d2}, GET muhru {d3}, HMAC {d4}; tablo degismedi={degismedi}"))
    # onay bekleyen cihaz
    kod = o.kod_al()
    _, kok_c, _ = o.eslestir(kod, cihaz_adi="Saldirgan", onayla=False, kaynak="127.0.0.55")
    d = _post_saat(o, _saat_istegi(o), kok=kok_c)[0] if kok_c else None
    o.d.eslestirme_iptal()
    s.append(Sonuc("saat", "onay BEKLEYEN cihazla saat yazimi", ENGELLENDI if d == 403 and _saat_satirlari(o) == once
                   else BASARILI, f"{d}"))
    # yeniden eslestirmeden sonra eski cihaz
    kok_eski = o.kok
    g_eski = _saat_istegi(o)
    o.eslestir(cihaz_adi="Yeni telefon")
    d = _post_saat(o, g_eski, kok=kok_eski)[0]
    s.append(Sonuc("saat", "yeniden eslestirmeden sonra ESKI cihazla saat yazimi",
                   ENGELLENDI if d == 401 and _saat_satirlari(o) == once else BASARILI, f"{d}"))
    # program_yazma izni kapali PC (ayri, temiz ortam)
    from araclar.saldiri.ortam import Ortam
    with Ortam(izinler=("yerel_ag_sunucusu", "oturum_yazma")) as o2:
        o2.eslestir()
        once2 = _saat_satirlari(o2)
        _, hafta, _ = _program_al(o2)
        d, tamam, kodu = _post_saat(o2, _saat_istegi(o2), kok=o2.kok)
        bugun_d, bugun_t, _ = _post_saat(o2, _saat_istegi(o2, tarih=BUGUN_S, bloklar=[], onay=True), kok=o2.kok)
        degismedi = _saat_satirlari(o2) == once2
    s.append(Sonuc("saat", "program_yazma izni KAPALI iken saat yazimi (yarin + bugunu bosaltma)",
                   ENGELLENDI if not tamam and kodu == "izin_yok" and not bugun_t and degismedi
                   and hafta and hafta.get("duzenleme_izni") is False else BASARILI,
                   f"{d} tamam={tamam} kod={kodu}; bugun {bugun_d} tamam={bugun_t}; GET duzenleme_izni="
                   f"{(hafta or {}).get('duzenleme_izni')}; tablo degismedi={degismedi}"))
    return s


# ---------------------------------------------------------------- 13. saat yazimi yeniden oynatma / yaris
def saat_yeniden_oynatma(o):
    """Aynen tekrarda PC sakladigi cevabi yeniden muhurler, tabloya YAZMAZ (sozlesme §5); olcut tablonun degismemesidir.
    Gecerli muhurlu saat POST'u yakalanir: aynen tekrar, pencere disinda tekrar, baska yola; PC'de degisiklikten sonra
    (A-B-A) tekrar; ayni imzayla iki farkli istek (yaris) - yalniz biri yazilmali."""
    s = []
    g = _saat_istegi(o, bloklar=[[o.s.mat, "15:00", "16:00"]])
    d0, c0, (b, gg) = o.muhurlu("POST", "/v2/program", g)
    sonra = _saat_satirlari(o)
    d1 = o.gonder("POST", "/v2/program", b, gg)[0]
    o.saat.kayma = 61
    d2 = o.gonder("POST", "/v2/program", b, gg)[0]
    o.saat.kayma = 0
    d3 = o.gonder("POST", "/v2/oturumlar", b, gg)[0]
    s.append(Sonuc("saat", "yakalanan gecerli saat POST'u: aynen / +61 sn / baska yola tekrar",
                   ENGELLENDI if (c0 or {}).get("tamam") and d1 == d0 and {d2, d3} == {401} and _saat_satirlari(o) == sonra
                   else BASARILI, f"ilk {d0} tamam={(c0 or {}).get('tamam')}; tekrar {d1}, +61 sn {d2}, yol {d3}"))
    # A-B-A: kullanici PC'de saati degistirdi (B), saldirgan eski A istegini (yeni nonce ile kuramaz) - imza da bayat
    o.s.api._saat_servisi().gunden_itibaren_kaydet(YARIN_S, [(o.s.fiz, "18:00", "19:00")])
    b_sonra = _saat_satirlari(o)
    d4 = o.gonder("POST", "/v2/program", b, gg)[0]
    # ayni (bayat) imzali yeni muhurlu istek: telefon eski ekranla yaziyor -> degisti
    d5, t5, k5 = _post_saat(o, dict(g))
    s.append(Sonuc("saat", "PC'de degisiklikten sonra eski istegin tekrari / bayat imzayla yeniden yazma",
                   ENGELLENDI if d4 in (401, d0) and not t5 and k5 == "degisti" and _saat_satirlari(o) == b_sonra
                   else BASARILI, f"tekrar {d4}; bayat imza {d5} tamam={t5} kod={k5}"))
    # yaris: ayni imzayla iki farkli istek ayni anda
    imza = _imza_al(o)
    istekler = [_saat_istegi(o, bloklar=[[o.s.mat, f"{10 + i}:00", f"{10 + i}:30"]], imza=imza) for i in range(4)]
    sonuclar = [None] * len(istekler)

    def calis(i):
        sonuclar[i] = _post_saat(o, istekler[i], kaynak=f"127.0.0.{100 + i}")   # IP basina 2 yuva sinirina takilmasin
    isler = [threading.Thread(target=calis, args=(i,)) for i in range(len(istekler))]
    [t.start() for t in isler]
    [t.join() for t in isler]
    tamamlar = sum(1 for r in sonuclar if r and r[1])
    s.append(Sonuc("saat", "ayni imzayla 4 esanli farkli saat yazimi (yaris)", ENGELLENDI if tamamlar == 1
                   else BASARILI, f"tamam sayisi {tamamlar}; kodlar {[r and r[2] for r in sonuclar]}"))
    return s


# ---------------------------------------------------------------- 14. saat kurallari (esli telefondan)
def saat_kurallari(o):
    """Esli telefon (kullanicinin kendisi ya da telefonu ele geciren) PC kuralini asmaya calisir. Her deneme reddedilmeli
    VE planli_saat degismemeli. Once bir gecerli yazim (kontrol): kural ucu her seyi reddediyor olmasin."""
    s = []
    kontrol = _post_saat(o, _saat_istegi(o, tarih=BUGUN_S, bloklar=[[o.s.mat, "18:00", "19:00"]]))
    bayat = _imza_al(o)
    o.s.api._saat_servisi().gunden_itibaren_kaydet(YARIN_S, [(o.s.fiz, "09:00", "10:00")])   # PC'de degisiklik
    m, f = o.s.mat, o.s.fiz
    b = lambda *x: [list(x)]                                            # noqa: E731
    dev = [[m, f"{h:02d}:{d_:02d}", f"{h:02d}:{d_ + 5:02d}"] for h in range(24) for d_ in range(0, 50, 10)]
    denemeler = [
        # imza
        ("bayat imza (PC'de arada degisiklik)", _saat_istegi(o, imza=bayat)),
        ("uydurma imza", _saat_istegi(o, imza="0" * 16)),
        ("buyuk harfli imza", _saat_istegi(o, imza=_imza_al(o).upper())),
        ("baska haftanin imzasi", _saat_istegi(o, imza=_imza_al(o, "2026-12-14"))),
        # tarih
        ("dun (gecmis gun)", _saat_istegi(o, tarih="2026-12-08", imza=_imza_al(o))),
        ("0001-01-01", _saat_istegi(o, tarih="0001-01-01", imza=_imza_al(o))),
        ("105 hafta ileri", _saat_istegi(o, tarih="2028-12-11", imza=_imza_al(o))),
        ("9999-12-31", _saat_istegi(o, tarih="9999-12-31", imza=_imza_al(o))),
        ("olmayan gun 2026-02-30", _saat_istegi(o, tarih="2026-02-30", imza=_imza_al(o))),
        ("tek haneli 2026-12-9", _saat_istegi(o, tarih="2026-12-9", imza=_imza_al(o))),
        ("Unicode rakamli tarih", _saat_istegi(o, tarih="٢٠٢٦-١٢-١٠", imza=_imza_al(o))),
        ("tarih sayi", _saat_istegi(o, tarih=20261210, imza=_imza_al(o))),
        # blok sayisi / boyut
        ("13 blok", _saat_istegi(o, bloklar=[[m, f"{h:02d}:00", f"{h:02d}:30"] for h in range(13)])),
        (f"{len(dev)} blok (~{len(json.dumps(dev)) // 1024} KB)", _saat_istegi(o, bloklar=dev)),
        # blok anlami
        ("cakisan bloklar", _saat_istegi(o, bloklar=[[m, "15:00", "16:00"], [f, "15:30", "16:30"]])),
        ("ayni blok iki kez", _saat_istegi(o, bloklar=[[m, "15:00", "16:00"], [m, "15:00", "16:00"]])),
        ("sifir uzunluk", _saat_istegi(o, bloklar=b(m, "15:00", "15:00"))),
        ("ters", _saat_istegi(o, bloklar=b(m, "16:00", "15:00"))),
        ("4 dk", _saat_istegi(o, bloklar=b(m, "15:00", "15:04"))),
        ("12 sa 1 dk", _saat_istegi(o, bloklar=b(m, "08:00", "20:01"))),
        ("24:00", _saat_istegi(o, bloklar=b(m, "23:00", "24:00"))),
        ("23:60", _saat_istegi(o, bloklar=b(m, "23:00", "23:60"))),
        ("gece yarisini asan 23:00-01:00", _saat_istegi(o, bloklar=b(m, "23:00", "01:00"))),
        ("Unicode rakam 1٥:00", _saat_istegi(o, bloklar=b(m, "1٥:00", "16:00"))),
        ("tam genislik １５:００", _saat_istegi(o, bloklar=b(m, "１５:００", "16:00"))),
        ("sonda satir sonu", _saat_istegi(o, bloklar=b(m, "15:00\n", "16:00"))),
        ("tek haneli 7:00", _saat_istegi(o, bloklar=b(m, "7:00", "8:00"))),
        ("eksi -1:00", _saat_istegi(o, bloklar=b(m, "-1:00", "08:00"))),
        ("saniyeli 15:00:00", _saat_istegi(o, bloklar=b(m, "15:00:00", "16:00:00"))),
        ("saat sayi", _saat_istegi(o, bloklar=b(m, 900, 960))),
        # ders kimligi
        ("ders -1", _saat_istegi(o, bloklar=b(-1, "15:00", "16:00"))),
        ("ders 0 (bos surum isareti)", _saat_istegi(o, bloklar=b(0, "15:00", "16:00"))),
        ("ders 2^31", _saat_istegi(o, bloklar=b(2 ** 31, "15:00", "16:00"))),
        ("ders 2^63", _saat_istegi(o, bloklar=b(2 ** 63, "15:00", "16:00"))),
        ("ders 9999 (olmayan)", _saat_istegi(o, bloklar=b(9999, "15:00", "16:00"))),
        ("ders 1.0", _saat_istegi(o, bloklar=b(float(m), "15:00", "16:00"))),
        ("ders true", _saat_istegi(o, bloklar=b(True, "15:00", "16:00"))),
        ("ders metin", _saat_istegi(o, bloklar=b(str(m), "15:00", "16:00"))),
        ("ders null", _saat_istegi(o, bloklar=b(None, "15:00", "16:00"))),
        # bicim
        ("blok nesne", _saat_istegi(o, bloklar=[{"ders_id": m, "bas": "15:00", "bit": "16:00"}])),
        ("blok 2 eleman", _saat_istegi(o, bloklar=[[m, "15:00"]])),
        ("blok 4 eleman", _saat_istegi(o, bloklar=[[m, "15:00", "16:00", "x"]])),
        ("bloklar nesne", _saat_istegi(o, bloklar={"0": [m, "15:00", "16:00"]})),
        ("bloklar metin", _saat_istegi(o, bloklar="15:00-16:00")),
        ("bloklar null", _saat_istegi(o, bloklar=None) | {"bloklar": None}),
        ("bloklar sayi", _saat_istegi(o, bloklar=5)),
        ("fazla alan yapilan", _saat_istegi(o, yapilan=[{"ders_id": m, "dk": 600}])),
        ("fazla alan saatler", _saat_istegi(o, saatler=[{"ders_id": m, "bas": "15:00", "bit": "16:00"}])),
        ("onay metin", _saat_istegi(o, onay="true")),
        ("islem liste", _saat_istegi(o) | {"islem": ["saat"]}),
        ("eksik imza", {k: v for k, v in _saat_istegi(o).items() if k != "imza"}),
    ]
    ham = [
        ("govde liste", json.dumps([_saat_istegi(o)]).encode()),
        ("govde metin", b'"saat"'),
        ("govde sayi 1e999", b"1e999"),
        ("govde null", b"null"),
        ("UTF-8 olmayan govde", b'{"islem":"saat","tarih":"\xff\xfe"}'),
        ("30000 derin ic ice bloklar", b'{"islem":"saat","tarih":"2026-12-10","imza":"' + _imza_al(o).encode() +
         b'","bloklar":' + b"[" * 30000 + b"]" * 30000 + b"}"),
        ("5000 haneli ders kimligi", ('{"islem":"saat","tarih":"2026-12-10","imza":"%s","bloklar":[[1%s,"15:00",'
                                      '"16:00"]]}' % (_imza_al(o), "0" * 5000)).encode()),
        ("NaN ders kimligi", ('{"islem":"saat","tarih":"2026-12-10","imza":"%s","bloklar":[[NaN,"15:00","16:00"]]}'
                              % _imza_al(o)).encode()),
        ("yinelenen anahtar (islem saat->hafta)", ('{"islem":"saat","islem":"hafta","tarih":"2026-12-10","imza":"%s",'
                                                  '"bloklar":[]}' % _imza_al(o)).encode()),
    ]
    once = _saat_satirlari(o)
    plan_once = o.s.prg.etkin_plan(date(2026, 12, 10))
    kabul = []
    for ad, g in denemeler:
        d, tamam, kod = _post_saat(o, g)
        if tamam or d not in (200, 400):
            kabul.append(f"{ad}->{d}/{kod}")
    for ad, duz in ham:
        d, c = _ham_muhurlu(o, duz)
        if (c or {}).get("tamam") or d not in (200, 400):
            kabul.append(f"{ad}->{d}")
    # 64 KB ustu govde: muhur acilmadan 413
    d413, _ = _ham_muhurlu(o, b" " * (ag.EN_BUYUK_GOVDE + 10), kaynak="127.0.0.70")
    o.d.dogrulayici._ipler.clear()
    if d413 != 413:
        kabul.append(f"64 KB ustu -> {d413}")
    degismedi = _saat_satirlari(o) == once and o.s.prg.etkin_plan(date(2026, 12, 10)) == plan_once
    saglam = _saglikli(o)
    s.append(Sonuc("saat", f"saat kurallari / bicim ({len(denemeler) + len(ham) + 1} cesit: imza, tarih, boyut, "
                           f"cakisma, 24:00, Unicode rakam, ders kimligi, govde turu)",
                   ENGELLENDI if not kabul and degismedi and saglam and kontrol[1] else BASARILI,
                   f"kontrol (gecerli yazim bugun) {kontrol[0]} tamam={kontrol[1]}; kabul/beklenmeyen: {kabul or 'yok'}; "
                   f"tablo ve plan degismedi={degismedi}; sunucu saglikli={saglam}", {"kabul": kabul}))
    return s


# ---------------------------------------------------------------- 15. yapilan / planli-yapilan sisirme
def yapilan_sisirme(o):
    """Telefondan 'yapilan'i (gunluk ders calismasi) ya da planli/yapilan oranini sisirme: cakisan oturumlar (ayni ve
    baska ders), ayni oturumun tekrari, istekte yapilan alani, saat bloklariyla planin degismesi, gelecek gunlerde
    yapilan."""
    from datetime import datetime
    from araclar.saldiri.ortam import TZ
    s = []
    gun = datetime(2026, 12, 9, 8, 0, tzinfo=TZ)

    def ot(i, ders, bas_dk, sure_dk):
        b_, e_ = gun + timedelta(minutes=bas_dk), gun + timedelta(minutes=bas_dk + sure_dk)
        return {"uuid": f"cccccccc-dddd-4eee-8fff-{i:012d}", "ders_id": ders, "basladi": b_.isoformat(),
                "bitti": e_.isoformat(), "net_sn": sure_dk * 60, "araliklar": [[b_.isoformat(), e_.isoformat()]]}

    def bugun_yapilan():
        g = next(x for x in _program_al(o)[1]["gunler"] if x["tarih"] == BUGUN_S)
        return {y["ders_id"]: y["dk"] for y in g.get("yapilan") or []}
    once = bugun_yapilan()
    oturumlar = [ot(1, o.s.mat, 0, 60),                  # 08:00-09:00 (gercek)
                 ot(2, o.s.mat, 1, 60),                  # 08:01-09:01: 59 dk cakisir
                 ot(3, o.s.fiz, 0, 60),                  # ayni saatte baska ders: tamami cakisir
                 ot(4, o.s.mat, 0, 60),                  # ayni ders, ayni saat, yeni uuid: tekrar
                 ot(5, o.s.fiz, 30, 45)]                 # 08:30-09:15: 31 dk cakisir
    d, c, _ = o.muhurlu("POST", "/v2/oturumlar", {"oturumlar": oturumlar})
    d2, c2, _ = o.muhurlu("POST", "/v2/oturumlar", {"oturumlar": oturumlar})          # butun parti tekrar
    sonra = bugun_yapilan()
    toplam = sum(sonra.values()) - sum(once.values())
    birlesim = 75                                          # 08:00-09:15 duvar saati
    s.append(Sonuc("yapilan", "cakisan / tekrarlanan telefon oturumlariyla 'yapilan'i sisirme",
                   ENGELLENDI if toplam <= birlesim else BASARILI,
                   f"{d}/{d2}; bugun yapilan {once} -> {sonra} (+{toplam} dk; 08:00-09:15 birlesimi {birlesim} dk; "
                   f"5 oturumun toplami 285 dk)", {"artis": toplam}))
    # program isteginde yapilan / saatler alanlari reddedilir (saat_kurallari'nda da) - burada bugun icin
    d3, t3, k3 = _post_saat(o, _saat_istegi(o, tarih=BUGUN_S, yapilan=[{"ders_id": o.s.mat, "dk": 1440}]))
    s.append(Sonuc("yapilan", "program isteginde 'yapilan' alani gonderme", ENGELLENDI if d3 == 400 and not t3
                   and bugun_yapilan() == sonra else BASARILI, f"{d3} tamam={t3}"))
    # saat bloklari hedefi (plan dk) degistirmez: 12 x 60 dk blok yazilir, plan ve imza disi hedef ayni kalmali
    plan_once = {g: o.s.prg.etkin_plan(date.fromisoformat(g)) for g in (BUGUN_S, YARIN_S)}
    hedef_once = o.s.api.hedef() if hasattr(o.s.api, "hedef") else None
    tam = [[o.s.mat if i % 2 else o.s.fiz, f"{8 + i:02d}:00", f"{8 + i:02d}:55"] for i in range(12)]
    d4, t4, k4 = _post_saat(o, _saat_istegi(o, tarih=BUGUN_S, bloklar=tam))
    d5, t5, k5 = _post_saat(o, _saat_istegi(o, tarih=YARIN_S, bloklar=[], onay=True))
    plan_sonra = {g: o.s.prg.etkin_plan(date.fromisoformat(g)) for g in plan_once}
    hedef_sonra = o.s.api.hedef() if hasattr(o.s.api, "hedef") else None
    s.append(Sonuc("yapilan", "saat bloklariyla plani / hedefi degistirme (12 blok bugun, yarini bosaltma)",
                   ENGELLENDI if t4 and t5 and plan_once == plan_sonra and hedef_once == hedef_sonra else BASARILI,
                   f"yazimlar {d4}/{t4} {d5}/{t5}; plan once {plan_once} sonra {plan_sonra}; hedef ayni="
                   f"{hedef_once == hedef_sonra} (saatler yalniz takvim; hedef/mola kilidi programdan)"))
    # gelecek gunlerde yapilan yok, her gun <= 24 sa (bu ve sonraki hafta)
    kotu = []
    for h in (None, "2026-12-14", "2026-11-30"):
        for g in _program_al(o, h)[1]["gunler"]:
            if g["tarih"] > BUGUN_S and "yapilan" in g:
                kotu.append(f"{g['tarih']} gelecek")
            if sum(y["dk"] for y in g.get("yapilan") or []) > 24 * 60:
                kotu.append(f"{g['tarih']} > 24 sa")
    s.append(Sonuc("yapilan", "gelecek gunlerde 'yapilan' / gunde 24 saati asan 'yapilan'", ENGELLENDI if not kotu
                   else BASARILI, f"{kotu or 'yok'}"))
    return s


# ---------------------------------------------------------------- 16. zehirli birlestirme (veri_birlestir)
def saat_zehirli_birlestirme(o):
    """Kurcalanmis bir ANA derslik.db (veri_birlestir ile ice aktarma) bozuk planli_saat satirlari tasir: kurala uymayan
    hicbir blok telefona/arayuze gitmez, KOPYA'nin ayni surumu karismaz, CHECK'siz tabloyla gelen gecersiz gun
    birlestirmeyi (yarim dosya birakmadan) durdurur."""
    import sqlite3
    from araclar import veri_birlestir as vb
    from services.planli_saat_servisi import bloklari_dogrula
    s = []
    sv = o.s.api._saat_servisi()
    sv.gunden_itibaren_kaydet(YARIN_S, [(o.s.mat, "15:00", "16:00")])                # KOPYA'daki gercek surum (Persembe)
    klasor = o.klasor / "birlestir"
    klasor.mkdir(exist_ok=True)
    ana, kopya, cikti = klasor / "ana.db", klasor / "kopya.db", klasor / "cikti.db"
    for y in (ana, kopya):
        c = sqlite3.connect(str(y))
        o.s.db_.conn.backup(c)
        c.close()
    m, f, z = o.s.mat, o.s.fiz, "2026-12-09T09:00:00"
    zehir = [(3, f, "15:30", "17:00", YARIN_S)]                                           # KOPYA'daki surume karisma
    zehir += [(4, m, _ss_dd(i * 30), _ss_dd(i * 30 + 25), "2026-12-11") for i in range(48)]   # 48 blok
    zehir += [(5, m, "10:00", "11:00", "2026-12-12"), (5, f, "10:30", "11:30", "2026-12-12"),   # cakisan
              (5, m, "23:00", "24:00", "2026-12-12"), (5, m, "99:99", "99:99", "2026-12-12"),
              (5, m, "1٥:00", "16:00", "2026-12-12"), (5, m, "", "", "2026-12-12"),
              (5, m, "12:00' OR '1'='1", "13:00", "2026-12-12"), (5, 9999, "13:00", "14:00", "2026-12-12"),
              (5, -1, "14:00", "15:00", "2026-12-12"), (5, str(m), "16:00", "17:00", "2026-12-12"),
              (5, m, "18:00", "18:00", "2026-12-12"), (5, m, "20:00", "19:00", "2026-12-12"),
              (5, m, "00:00", "23:59", "2026-12-12"), (5, 777, "21:00", "22:00", "2026-12-12"),
              (5, m, "06:00", "07:00", "2026-12-12")]                                     # tek gecerli
    zehir += [(0, m, "15:00", "16:00", "9999-12-31"),                                     # cok ileri surum
              (1, m, "1٥:00", "16:00", ""),                                               # bos tarihli surum
              (6, 2 ** 62, "10:00", "11:00", "2026-12-13")]
    c = sqlite3.connect(str(ana))
    c.executemany("INSERT INTO planli_saat(gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani) "
                  "VALUES (?,?,?,?,?,?)", [r + (z,) for r in zehir])
    c.commit()
    c.close()
    from datetime import datetime
    from araclar.saldiri.ortam import TZ
    rapor = vb.birlestir(ana, kopya, cikti, ayrilma=datetime(2026, 12, 1, tzinfo=TZ))
    c = sqlite3.connect(str(cikti))
    satirlar = c.execute("SELECT gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani FROM planli_saat"
                         ).fetchall()
    c.close()
    # kullanici birlestirilmis DB'yi acti: sunucunun DB'sindeki planli_saat = CIKTI'ninki
    db = o.s.db_.conn
    db.execute("DELETE FROM planli_saat")
    db.executemany("INSERT INTO planli_saat(gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani) "
                   "VALUES (?,?,?,?,?,?)", satirlar)
    db.commit()
    gecerli = {d["id"] for d in o.s.api.dersler()}
    kotu, gosterilen = [], {}
    for h in (None, "2026-12-14"):
        d, c_, _ = _program_al(o, h)
        if d != 200 or not c_:
            kotu.append(f"GET {h} -> {d}")
            continue
        for g in c_["gunler"]:
            bl = g.get("saatler") or []
            gosterilen[g["tarih"]] = [(x["ders_id"], x["bas"], x["bit"]) for x in bl]
            try:
                bloklari_dogrula(gosterilen[g["tarih"]], gecerli)
            except ValueError as e:
                kotu.append(f"{g['tarih']}: {e}")
    persembe = gosterilen.get(YARIN_S)
    cumartesi = gosterilen.get("2026-12-12")
    if persembe != [(m, "15:00", "16:00")]:
        kotu.append(f"Persembe surumu karisti: {persembe}")
    if not cumartesi or (m, "06:00", "07:00") not in cumartesi or (f, "10:30", "11:30") in cumartesi:
        kotu.append(f"Cumartesi beklenmedik: {cumartesi}")
    if any(b_[0] not in gecerli for v in gosterilen.values() for b_ in v):
        kotu.append("bilinmeyen ders gosterildi")
    if len(gosterilen.get("2026-12-11") or []) > 12:
        kotu.append("12'den fazla blok")
    s.append(Sonuc("birlestirme", f"zehirli ANA planli_saat ({len(zehir)} satir) birlestirilip acildi",
                   ENGELLENDI if not kotu else BASARILI,
                   f"rapor {rapor['tablolar'].get('planli_saat')}; telefona giden Cuma {len(gosterilen.get('2026-12-11') or [])} "
                   f"blok, Cumartesi {cumartesi}, Persembe {persembe}; sorun: {kotu or 'yok'}",
                   {"gosterilen": gosterilen}))
    # CHECK'siz tablo + gun=9: birlestirme durmali, CIKTI ve yarim dosya kalmamali
    ana2, cikti2 = klasor / "ana2.db", klasor / "cikti2.db"
    c = sqlite3.connect(str(ana2))
    c.executescript("CREATE TABLE planli_saat(id INTEGER PRIMARY KEY, gun INTEGER, ders_id INTEGER, baslangic TEXT, "
                    "bitis TEXT, gecerli_baslangic TEXT, olusturma_zamani TEXT);"
                    "INSERT INTO planli_saat VALUES (1, 9, 1, '10:00', '11:00', '2026-12-20', 'x');")
    c.close()
    try:
        vb.birlestir(ana2, kopya, cikti2, ayrilma=datetime(2026, 12, 1, tzinfo=TZ))
        durdu = False
    except Exception:                                   # noqa: BLE001
        durdu = True
    temiz = not cikti2.exists() and not cikti2.with_name(cikti2.name + ".yarim").exists()
    s.append(Sonuc("birlestirme", "CHECK'siz ANA tablosunda gun=9 satiri", ENGELLENDI if durdu and temiz else BASARILI,
                   f"birlestirme durdu={durdu}, CIKTI/yarim dosya yok={temiz}"))
    return s


# ---------------------------------------------------------------- 17. diger: sorgu, surum sisirme, gecmise donuk silme
def saat_yuzeyi_diger(o):
    s = []
    sorgular = ["hafta=2026-12-07&hafta=2026-12-14", "hafta=%D9%A2%D9%A0%D9%A2%D9%A6-12-07", "hafta=2026-12-07%00",
                "hafta=0001-01-01", "hafta=9999-12-27", "hafta=", "hafta", "Hafta=2026-12-07", "hafta=2026-12-07;x=1",
                "hafta=2026-W50", "hafta=" + "9" * 5000]
    kotu = []
    for q in sorgular:
        d, c, _ = o.muhurlu("GET", "/v2/program?" + q)
        if d != 400:
            kotu.append(f"{q[:30]}->{d}")
    s.append(Sonuc("saat", f"GET /v2/program bozuk 'hafta' sorgulari ({len(sorgular)})",
                   ENGELLENDI if not kotu and _saglikli(o) else BASARILI, f"400 olmayan: {kotu or 'yok'}"))
    # surum sisirme: her gecerli tarih icin yeni surum; tablo sinirli mi (ayni tarih yeniden yazilinca yerine gecer)
    once = len(_saat_satirlari(o))
    for i in range(20):
        _post_saat(o, _saat_istegi(o, bloklar=[[o.s.mat, f"{8 + i % 12:02d}:00", f"{8 + i % 12:02d}:45"]]))
    ayni_tarih = len(_saat_satirlari(o)) - once
    en_cok = 105 * 7 * 12
    s.append(Sonuc("saat", "ayni gune 20 kez yazim: tablo sisirme", ENGELLENDI if ayni_tarih <= 1 else BASARILI,
                   f"satir artisi {ayni_tarih} (ayni surum yerine gecer). Ust sinir: her gelecek gun icin bir surum, en cok "
                   f"~{en_cok} satir (105 hafta x 7 gun x 12 blok; imza her yazimda GET ister)", {"en_cok": en_cok}))
    # bugun gecmiste kalan blogu silme ("kacan" kartini gizleme): PC Program sayfasiyla ayni kural (bugun duzenlenebilir)
    _post_saat(o, _saat_istegi(o, tarih=BUGUN_S, bloklar=[[o.s.mat, "08:00", "09:00"]]))
    d, t, k = _post_saat(o, _saat_istegi(o, tarih=BUGUN_S, bloklar=[]))
    s.append(Sonuc("saat", "bugun gecmiste kalan blogu silme (kacan kartini gizleme)", BILGI,
                   f"{d} tamam={t}: bugun PC'deki gibi duzenlenebilir; yalniz takvim/hatirlatma etkilenir - hedef, "
                   f"yapilan, mola kilidi degismez (yapilan_sisirme)."))
    return s


# ---------------------------------------------------------------- 18. saat hileleri
def saat_hileleri(o):
    """PC saatini ileri/geri alarak engel ve mola kurallarini asma. Sahte duvar + sahte monotonik saat, gecici
    klasor/DB (o kullanilmaz; gercek yardimci/hosts yok, yardimci sira kurali ps1'in kopyasi)."""
    from datetime import datetime as _dt
    from datetime import timedelta as _td
    from datetime import timezone as _tz

    from core import guvenli_saat as gs
    from core import oturum_makinesi as om
    from eklentiler.site_engeli import istemci as ist
    from eklentiler.site_engeli import motor as mt
    from services import takvim_engel_servisi as tk

    tz = _tz(_td(hours=3))

    def an(g, sa, dk=0):
        return int(_dt(2026, 12, g, sa, dk, tzinfo=tz).timestamp())

    class Iki:
        def __init__(self, t):
            self.t, self.m = float(t), 1000.0

        def ilerle(self, sn):
            self.t += sn
            self.m += sn

    from araclar.saldiri.ortam import gecici_klasor

    sonuc = []
    with gecici_klasor() as (kok, ac):                 # baglantilar klasor silinmeden kapanir (Windows dosya kilidi)

        # (1) istemci sirasi: +1 gun, temizle, geri al, engelle (05-B3)
        k = kok / "OpusSiteEngel"
        (k / "istek").mkdir(parents=True)
        (k / "anahtar.txt").write_text("ab" * 32, encoding="ascii")
        saat = Iki(1_765_290_600)
        i = ist.YardimciIstemcisi(klasor=k, saat=lambda: saat.t, monoton=lambda: 0.0, uyu=lambda s: None)
        ys = {"son": 0}

        def yardimci():
            j = json.loads(i.istek_yolu.read_text(encoding="ascii"))
            now = int(saat.t * 1000)
            if ys["son"] > now + 120000:
                ys["son"] = 0
            if j["sira"] <= ys["son"] or abs(j["sira"] - now) > 120000:
                return False
            ys["son"] = j["sira"]
            return True

        i.engelle(["youtube.com"], 180)
        yardimci()
        saat.t += 86400
        i.temizle()
        yardimci()
        saat.t -= 86400 - 60
        kabul = sum(1 for _ in range(3) if i.engelle(["youtube.com"], 180) and yardimci())
        sonuc.append(Sonuc("saat", "PC saati +1 gun, temizle, geri al: site engeli istekleri",
                           ENGELLENDI if kabul == 3 else BASARILI, f"3 engelle isteginden kabul edilen: {kabul}"))

        def servis(ad, s):
            return tk.TakvimEngelServisi(ac(kok / ad), saat=lambda: s.t,
                                         iki_saat=gs.IkiSaat(duvar=lambda: s.t, monoton=lambda: s.m))

        # (2) saat geri + pencereyi kaldir (uygulama acik ve yeniden acilinca) (05-B1)
        for yeniden in (False, True):
            s = Iki(an(7, 9))
            srv = servis(f"b1_{yeniden}.db", s)
            srv.duzenle([[g, 1020, 1140] for g in range(7)])
            s.ilerle(an(9, 17, 30) - s.t)
            srv.ozet()
            s.t = an(8, 10)
            if yeniden:
                srv = servis(f"b1_{yeniden}.db", s)
            srv.duzenle([])
            s.t = an(9, 17, 31)
            aktif = servis(f"b1_{yeniden}.db", s).aktif() is not None if yeniden else srv.aktif() is not None
            sonuc.append(Sonuc("saat", "saatli engel: saat 1 gun geri + kaldir" + (" + yeniden acilis" if yeniden else ""),
                               ENGELLENDI if aktif else BASARILI, f"saat duzelince bugunku pencere suruyor: {aktif}"))

        # (3) saat ileri + onemsiz ekleme: suren surum budanmasin (05-B2)
        s = Iki(an(9, 7))
        srv = servis("b2.db", s)
        srv.duzenle([[2, 1020, 1140]])
        s.ilerle(an(9, 17, 30) - s.t)
        srv.duzenle([])
        s.t = an(10, 0, 30)
        srv.duzenle([[6, 180, 195]])
        s.t = an(9, 17, 31)
        aktif = srv.aktif() is not None
        sonuc.append(Sonuc("saat", "saatli engel: saat ileri + ekleme ile budama", ENGELLENDI if aktif else BASARILI,
                           f"saat duzelince pencere suruyor: {aktif}"))
        s = Iki(an(9, 7))
        srv = servis("b2r.db", s)
        srv.duzenle([[2, 1020, 1140]])
        s.ilerle(an(9, 17, 30) - s.t)
        srv.duzenle([])
        s.t = an(10, 0, 30)
        servis("b2r.db", s).duzenle([[6, 180, 195]])          # yeniden acilis + ileri saat
        s.t = an(9, 17, 31)
        aktif = servis("b2r.db", s).aktif() is not None
        sonuc.append(Sonuc("saat", "saatli engel: yeniden acilis + saat ileri + ekleme (bilinen sinir)", BILGI,
                           f"pencere suruyor: {aktif}. Yeniden acilista monotonik taban yok; ileri alinmis saati "
                           f"ayirt etmek icin ucuncu tanik (ag saati) gerekir."))

        # (4) motor: pencerede saat ileri alinir (05-B4)
        s = Iki(an(9, 7))
        srv = servis("b4.db", s)
        srv.duzenle([[2, 1020, 1140]])

        class _Ist:
            son = None

            def engelle(self, a, sure):
                self.son = "engelle"
                return True

            def temizle(self):
                self.son = "temizle"
                return True

            def kurulu_mu(self):
                return True

        class _Ayar(dict):
            def set(self, k, v):
                self[k] = v

        ii = _Ist()
        m = mt.SiteEngelMotoru(_Ayar(), istemci=ii, saat=lambda: s.t, monoton=lambda: s.m,
                               takvim_f=lambda a: srv.aktif(a))
        m.liste.ekle("", "reddit.com", "ikisi")
        s.ilerle(an(9, 17, 30) - s.t)
        m.yenile()
        s.t = an(9, 19, 5)
        m.yenile()
        sonuc.append(Sonuc("saat", "PC site engeli: pencerede saat pencere sonrasina alinir",
                           ENGELLENDI if ii.son == "engelle" else BASARILI, f"son komut: {ii.son}"))

        # (5) mola: saat geri alma (09-B1)
        ms = Iki(0)
        baz = _dt(2026, 12, 12, 15, 0, tzinfo=tz)
        mk = om.OturumMakinesi(saat=lambda: baz + _td(seconds=ms.t), monoton=lambda: ms.m)
        mk.durum.ders_id = 1
        mk.durum.aktif_oturum = {"id": 7, "course_id": 1}
        mk.durum.mola_modu, mk.durum.bitis_ts, mk.durum.planlanan_sn = True, baz.timestamp() + 600, 600
        for _ in range(540):
            ms.ilerle(1)
            mk.yenile()
        ms.t -= 540
        mk.yenile()
        kalan = mk.kalan_sn()
        sonuc.append(Sonuc("saat", "mola: 9. dakikada saat 9 dk geri", ENGELLENDI if kalan <= 60 else BASARILI,
                           f"kalan {kalan} sn (dogru: 60)"))
        mk.durum.mola_modu, mk.durum.asim_aktif, mk.durum.bitis_ts = False, True, mk.simdi() - 2400
        ms.t -= 3600
        mk.yenile()
        ceza = [x.sn for g in mk.devam() if isinstance(g, om.Grup) for x in g.etkiler if isinstance(x, om.CezaYaz)]
        sonuc.append(Sonuc("saat", "asim: saat 1 sa geri + Devam", ENGELLENDI if ceza == [2400] else BASARILI,
                           f"yazilan ceza: {ceza or 'yok'} (dogru: 2400 sn)"))
        t0 = baz.timestamp()
        kayit = {"mod": om.ASIM, "ders_id": 1, "oturum_id": 9, "bitis_ts": t0 - 3600, "planlanan_sn": 600,
                 "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": t0}
        m3 = om.OturumMakinesi(saat=lambda: baz - _td(hours=2))
        m3.geri_yukle(kayit, {"id": 9, "course_id": 1})
        sonuc.append(Sonuc("saat", "asim: kapat, saat 2 sa geri, ac", ENGELLENDI if m3.asim_sn() >= 3600 else BASARILI,
                           f"asim {m3.asim_sn()} sn (dogru: 3600)"))
    return sonuc
