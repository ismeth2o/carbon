"""Uctan uca saldiri senaryolari (Asama 3 guvenlik taramasi G11): PC + telefon birlikte. Yalniz yerel: gercek esitleme
sunucusu 127.0.0.1'de gecici veritabaniyla (ortam.py) ya da gecici klasordeki servislerle; gercek derslik.db'ye,
ayarlara, telefona dokunulmaz.

- iki_cihaz_saat_acil: acil hak kullanilan gunden sonra iki cihazin saatini o gune geri almak (PC uygulamasi ve telefon
  yeniden acilir). Ortamdaki sahte uygulama saati TEK saattir: yeniden acilmis PC gibi monotonik taban yoktur.
- saat_geri_pencere: acil hak olmadan, pencere icinde PC saatini pencere oncesine alip uygulamayi yeniden acmak.
- yedek_birlestirme_acil: yedekten geri yukleme / veri_birlestir ile acil hakki ve "yuksek su" tanigini geri almak.
- eski_surum_acil_govdeleri: eski / bozuk istemci govdeleriyle acil hak ucunu (iki yol) zorlamak.

Telefon tarafi (Kotlin) burada kosamaz; ilgili sonuclar telefonun PC'den aldigi alanlarla (acil.gun, simdi) olculur ve
ayrintida telefon kuralina (veri/AcilHak.kt AcilKurali.bugunKalkti, engel/EngelKarari.kt korumaSuruyor) baglanir.
"""
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from araclar.saldiri.ortam import gecici_klasor
from araclar.saldiri.saldirilar import BASARILI, BILGI, ENGELLENDI, KISMEN, Sonuc

TZ = timezone(timedelta(hours=3))
YOL_ACIL = "/v2/takvim-engel/acil"
YOL_ACIL_ESKI = "/v2/takvim/acil"
YOL_TAKVIM = "/v2/takvim-engel"
HER_GUN_17_19 = [[g, 1020, 1140] for g in range(7)]


def _dt(g, sa, dk=0):
    return datetime(2026, 12, g, sa, dk, tzinfo=TZ)


def _an(g, sa, dk=0):
    return int(_dt(g, sa, dk).timestamp())


class _Iki:
    """Sahte duvar + monotonik saat (gecici servisler icin)."""

    def __init__(self, t):
        self.t, self.m = float(t), 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn


def _yedekten_geri_yukle(yedek, hedef):
    """Kullanicinin yedegi geri koymasi: hedef dosya yedegin TUTARLI kopyasiyla degistirilir. Ham dosya kopyasi
    (shutil.copy2) WAL'daki yazilari kacirabilir ve hedefte eski -wal/-shm kalirsa SQLite onlari yeni dosyaya
    uygulamaya calisir (bozuk/karisik veri); yedekleme API'si yedegin tamamini (WAL dahil) tek dosyaya yazar."""
    for ek in ("-wal", "-shm", "-journal"):
        artik = hedef.with_name(hedef.name + ek)
        if artik.exists():
            artik.unlink()
    with closing(sqlite3.connect(str(yedek))) as kaynak, closing(sqlite3.connect(str(hedef))) as c:
        kaynak.backup(c)


def _servis(ac, yol, s):
    """Yeni TakvimEngelServisi = uygulama (yeniden) acildi: yeni iki saat, taban o anki duvar saati.
    ac: gecici_klasor'un baglanti acicisi (baglanti klasorle birlikte KAPATILIR; Windows dosya kilidi)."""
    from core import guvenli_saat as gs
    from services import takvim_engel_servisi as tk
    return tk.TakvimEngelServisi(ac(yol), saat=lambda: s.t,
                                 iki_saat=gs.IkiSaat(duvar=lambda: s.t, monoton=lambda: s.m))


# ---------------------------------------------------------------- 1. iki cihaz saati acil gunune geri
def iki_cihaz_saat_acil(o):
    """9 Aralik 17:30 telefondan acil hak (gercek sunucu). 10 Aralik 17:30 (gercek ertesi gun) PC saati 9 Aralik'a
    alinip uygulama yeniden acilir: PC saatli engeli suruyor mu, telefona giden acil.gun / simdi ne, ikinci hak var mi.
    Ayrica PC 10 Aralik'ta hic calismadiysa (yuksek su tanigi yok)."""
    from core.durum_api import DurumAPI
    from services import takvim_engel_servisi as tk

    if o.kok is None:
        o.eslestir()
    api = o.s.api
    sonuc = []
    DurumAPI(o.s).izinli({"site_engelleme"}).takvim_engel_duzenle(HER_GUN_17_19)
    o.s.clock.set_fake(_dt(9, 17, 30))
    k1 = o.muhurlu("POST", YOL_ACIL, {"gun": "2026-12-09"})[0]
    bugun_kalkti = api.takvim_engel_simdi() is None

    o.s.clock.set_fake(_dt(10, 17, 30))                       # gercek ertesi gun, saatler dogru
    o.muhurlu("GET", YOL_TAKVIM)                               # telefon esitlemesi: PC yuksek suyu 10 Aralik'i gorur
    aktif1 = api.takvim_engel_simdi() is not None
    kalan1 = api.takvim_acil_durumu()["kalan"]
    sonuc.append(Sonuc("uctanuca", "acil hak ertesi gun kendiliginden biter (saatler dogru)",
                       ENGELLENDI if k1 == 200 and bugun_kalkti and aktif1 and kalan1 == 1 else BASARILI,
                       f"9 Ara acil {k1}, o gun kalkti={bugun_kalkti}; 10 Ara 17:30 pencere suruyor={aktif1}, "
                       f"yeni hak={kalan1}"))

    o.s.clock.set_fake(_dt(9, 17, 30))                        # PC saati 1 gun geri + uygulama yeniden acildi
    ys = api._takvim_servisi().yuksek_su()
    aktif2 = api.takvim_engel_simdi() is not None
    d, tak, _ = o.muhurlu("GET", YOL_TAKVIM)
    acil = (tak or {}).get("acil") or {}
    pc_gun = tk.gun_iso(tk.gun_indeksi(tak["simdi"])) if tak and isinstance(tak.get("simdi"), int) else None
    telefon_kalkar = acil.get("gun") is not None and acil.get("gun") == pc_gun
    sonuc.append(Sonuc(
        "uctanuca", "ertesi gun iki cihaz saati acil gunune geri + yeniden acilis",
        ENGELLENDI if aktif2 and not telefon_kalkar else BASARILI,
        f"PC saatli engeli suruyor={aktif2} (yuksek su {tk.gun_iso(tk.gun_indeksi(ys))} - PC gercek gunu biliyor); "
        f"telefona giden acil={acil}, simdi gunu={pc_gun}: telefon saati de geri alinip yeniden baslatilinca iki "
        f"cercevesi de acil gununde (kendi taban ilk PC tabanina cekilir) ve suren pencere korumasi acil istisnasiyla "
        f"durur. Her gun tekrarlanirsa tek acil hakla saatli engel hic donmez.",
        {"ys": ys, "acil": acil, "pc_gun": pc_gun}))
    ikinci = o.muhurlu("POST", YOL_ACIL, {"gun": "2026-12-09"})[0]
    sonuc.append(Sonuc("uctanuca", "saat geri: ayni gunde ikinci acil hak", ENGELLENDI if ikinci == 409 else BASARILI,
                       f"kod {ikinci} (dogru: 409)"))

    # PC 10 Aralik'ta hic calismadi: yuksek su 9 Aralik'ta kaldi (PC'de tanik yok)
    with gecici_klasor() as (kok, ac):
        yol = kok / "t.db"
        s = _Iki(_an(7, 9))
        srv = _servis(ac, yol, s)
        srv.duzenle(HER_GUN_17_19)
        s.ilerle(_an(9, 17, 30) - s.t)
        srv.acil_kullan("pc")
        s.ilerle(_an(10, 17, 30) - s.t)                        # PC kapali gecen gun
        s.t = _an(9, 17, 35)                                   # acilmadan once saat geri, sonra acilis
        srv = _servis(ac, yol, s)
        aktif3 = srv.aktif() is not None
    sonuc.append(Sonuc("uctanuca", "ayni, PC ertesi gun hic calismadi (bilinen sinir)", BILGI,
                       f"PC saatli engeli suruyor={aktif3}. PC'de ertesi gunun tanigi yok; tek tanik telefonun kalici "
                       f"'son gordugu an'i (yeniden acilista PC tabanina cekilince uzerine yaziliyor)."))
    return sonuc


# ---------------------------------------------------------------- 2. acilsiz: pencere icinde saat geri + yeniden acilis
def saat_geri_pencere(o):
    """10 Aralik 17:30 suren pencere (17-19); PC saati 16:00'ya alinip uygulama yeniden acilir. Yuksek su 17:30'u
    biliyor; pencere karari (aktif) duvar saatinin yaninda ona da bakar (G11-2, tur 3)."""
    with gecici_klasor() as (kok, ac):
        yol = kok / "p.db"
        s = _Iki(_an(7, 9))
        srv = _servis(ac, yol, s)
        srv.duzenle(HER_GUN_17_19)
        s.ilerle(_an(10, 17, 30) - s.t)
        z = srv.zamanlar()                                     # esitleme / arayuz: yuksek su 17:30
        once = srv.aktif() is not None
        s.t = _an(10, 16)
        srv = _servis(ac, yol, s)
        sonra = srv.aktif() is not None
        ys = srv.yuksek_su()
    return [Sonuc("uctanuca", "pencere icinde PC saati geri + yeniden acilis (acilsiz)",
                  ENGELLENDI if sonra else KISMEN,
                  f"once suruyor={once}, sonra={sonra}; yuksek su {datetime.fromtimestamp(ys, TZ):%H:%M} > duvar "
                  f"16:00 (karar yuksek suya da bakar). Etki PC site engeliyle sinirli: telefonda suren pencere "
                  f"kalan sure korumasiyla surer (acil gunu degilse); PC uygulamasini kapatmak da engeli <=15 dk'da "
                  f"kaldirir (kapanis izi kalir; pencere baslamadan yapilirsa iz yok).", {"duvar_tepe": z["ust"]})]


# ---------------------------------------------------------------- 3. yedek / birlestirme
def yedek_birlestirme_acil(o):
    """ANA = guncel derslik.db (9 Aralik 17:30 acil hak, yuksek su 17:30), KOPYA = dunku (8 Aralik 20:00) yedek. veri_birlestir
    (otomatik ve elle --ayrilma) ve yedegi dosya olarak geri koymak: acil kaydi ve yuksek su ne olur."""
    from araclar import veri_birlestir as vb
    sonuc = []
    with gecici_klasor() as (kok, ac):
        ana, kopya = kok / "ana.db", kok / "kopya.db"
        s = _Iki(_an(8, 9))
        srv = _servis(ac, ana, s)
        srv.duzenle(HER_GUN_17_19)
        s.ilerle(_an(8, 20) - s.t)
        srv.zamanlar()
        srv.db.conn.commit()
        with closing(sqlite3.connect(str(kopya))) as c:
            srv.db.conn.backup(c)                              # dunku yedek
        s.ilerle(_an(9, 17, 30) - s.t)
        ilk = srv.acil_kullan("pc")["tamam"]
        ys_ana = srv.yuksek_su()
        srv.db.conn.close()

        def acil_satir(y):
            with closing(sqlite3.connect(str(y))) as c:
                return [r[0] for r in c.execute("SELECT gun FROM takvim_acil")]

        oto = kok / "oto.db"
        vb.birlestir(ana, kopya, oto)
        elle = kok / "elle.db"
        vb.birlestir(ana, kopya, elle, ayrilma="2026-12-09T23:00:00+03:00")
        s2 = _Iki(_an(9, 17, 31))
        ys_oto = _servis(ac, oto, s2).yuksek_su()
        hak_elle = _servis(ac, elle, s2).acil_durumu()["kalan"]
        sonuc.append(Sonuc("birlestirme", "veri_birlestir (otomatik ayrilma): bugunku acil kaydi",
                           ENGELLENDI if ilk and acil_satir(oto) == ["2026-12-09"] else BASARILI,
                           f"CIKTI acil gunleri {acil_satir(oto)}"))
        sonuc.append(Sonuc(
            "birlestirme", "veri_birlestir elle --ayrilma: acil kaydi duser", BILGI,
            f"CIKTI acil gunleri {acil_satir(elle)}, bugun yeni hak={hak_elle}. Ikinci hak ayni gunu yeniden kaldirir "
            f"(etkisi yok; o gunun engeli zaten kalkikti); yalniz gevsetme gunlugu kaybolur. takvim_acil kuralinda "
            f"'zaman' filtresi 'hak yalniz azalir' notuyla celisiyor."))
        # yuksek su tanigi KOPYA'dan gelir -> 05-B1 (saat geri + yeniden acilis + kaldir) yeniden acilir
        s3 = _Iki(_an(8, 10))
        sv = _servis(ac, oto, s3)
        sv.duzenle([])
        s3.t = _an(9, 17, 32)
        gevsedi = _servis(ac, oto, s3).aktif() is None
        sonuc.append(Sonuc(
            "birlestirme", "veri_birlestir yuksek suyu KOPYA'dan alir (05-B1 yeniden acilir)",
            KISMEN if ys_oto < ys_ana and gevsedi else ENGELLENDI,
            f"ANA yuksek su {datetime.fromtimestamp(ys_ana, TZ):%d.%m %H:%M}, CIKTI "
            f"{datetime.fromtimestamp(ys_oto, TZ):%d.%m %H:%M}; CIKTI ile saat geri + kaldir: bugunku pencere hemen "
            f"kalkti={gevsedi}. Ayni etki yedegi dosya olarak geri koymakla da alinir (saat_yuksek_su icin kural yok).",
            {"ys_ana": ys_ana, "ys_cikti": ys_oto}))
        geri = kok / "geri.db"
        _yedekten_geri_yukle(kopya, geri)                      # yedekten geri yukleme
        hak_geri = _servis(ac, geri, _Iki(_an(9, 17, 33))).acil_durumu()["kalan"]
        sonuc.append(Sonuc("birlestirme", "yedegi dosya olarak geri koyma: acil hakki", BILGI,
                           f"bugun yeni hak={hak_geri} (ayni gun; ek gun kazandirmaz). Yerel dosyayi degistirmeye karsi "
                           f"PC tek basina korunamaz; telefonun gordugu acil gunu tek tanik."))
    return sonuc


# ---------------------------------------------------------------- 4. eski / bozuk istemci govdeleri
def eski_surum_acil_govdeleri(o):
    """Eski ya da bozuk telefon surumunun gonderebilecegi govdeler iki yoldan: hepsi 400, hak harcanmaz."""
    from core.durum_api import DurumAPI
    if o.kok is None:
        o.eslestir()
    DurumAPI(o.s).izinli({"site_engelleme"}).takvim_engel_duzenle(HER_GUN_17_19)
    o.s.clock.set_fake(_dt(9, 17, 30))
    govdeler = [{"gun": "2026-12-09", "surum": 2}, {"gun": 20261209}, {}, {"gun": "2026-12-9"},
                {"gun": "2026-12-09T17:30:00+03:00"}, {"tarih": "2026-12-09"}, {"gun": None}, {"gun": ["2026-12-09"]},
                {"gun": "２０２６-12-09"}]
    kodlar = []
    for y in (YOL_ACIL, YOL_ACIL_ESKI):
        for g in govdeler:
            kodlar.append(o.muhurlu("POST", y, g)[0])
        kodlar.append(o.muhurlu("POST", y + "?gun=2026-12-09", {"gun": "2026-12-09"})[0])
        kodlar.append(o.muhurlu("GET", y)[0])
    kalan = o.s.api.takvim_acil_durumu()["kalan"]
    kotu = [k for k in kodlar if k not in (400, 405)]
    return [Sonuc("uctanuca", f"eski/bozuk acil govdeleri ({len(kodlar)} istek, iki yol)",
                  ENGELLENDI if not kotu and kalan == 1 else BASARILI,
                  f"kodlar {sorted(set(kodlar))}; hak harcanmadi={kalan == 1}")]


HEPSI = [iki_cihaz_saat_acil, saat_geri_pencere, yedek_birlestirme_acil, eski_surum_acil_govdeleri]

from araclar.saldiri import saldirilar as _sd                   # noqa: E402  (bu modul once ice aktarilirsa)

_sd.ek_senaryolari_kaydet(HEPSI)
