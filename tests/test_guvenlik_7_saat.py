"""Tur 7 saat hileleri (ajan05 B1-B4, ajan09 B1): PoC'lerin teste donusmus hali.

- 05-B3: saat ileri alinip geri getirilince istemcinin istek sirasi ileride kalmamali (PC site engeli olmemeli).
- 05-B1/B2/B4: saatli engel iki saatle (duvar + monotonik tahmin) ve kalici yuksek suyla karar verir.
- 09-B1: saat geri alinarak mola uzatilamaz, asim cezasi silinemez (acikken ve kapatip acinca).
Sahte duvar saati + sahte monotonik saat; gecici DB / klasor. Gercek derslik.db, hosts, yardimciya dokunulmaz.
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from core import guvenli_saat as gs
from core import oturum_makinesi as om
from eklentiler.site_engeli import istemci as ist
from eklentiler.site_engeli import motor as mt
from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
GUN = 86400


def an(g, sa, dk=0):
    """2026-12-<g> sa:dk (+03:00) epoch sn. 2026-12-09 Carsamba."""
    return int(datetime(2026, 12, g, sa, dk, tzinfo=TZ).timestamp())


class IkiSahte:
    """Duvar (elle degistirilebilir) + monotonik (yalniz ilerler)."""

    def __init__(self, t):
        self.t = float(t)
        self.m = 1000.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    def duvar(self):
        return self.t

    def monoton(self):
        return self.m


class DB:
    def __init__(self, yol):
        self.conn = sqlite3.connect(str(yol))


# ================================================================== 05-B3 istemci sirasi
class Yardimci:
    """opus_site_yardimci.ps1 sira kurallarinin kopyasi: Reset-IleriSira (475) + 266/267."""

    def __init__(self, istemci, saat):
        self.i, self.saat, self.son_sira = istemci, saat, 0

    def tur(self):
        j = json.loads(self.i.istek_yolu.read_text(encoding="ascii"))
        simdi = int(self.saat.t * 1000)
        if self.son_sira > simdi + 120000:
            self.son_sira = 0
        if j["sira"] <= self.son_sira:
            return "RED sira eski"
        if abs(j["sira"] - simdi) > 120000:
            return "RED sira saatle uyusmuyor"
        self.son_sira = j["sira"]
        return "KABUL " + j["komut"]


def _istemci(tmp_path, saat):
    k = tmp_path / "OpusSiteEngel"
    (k / "istek").mkdir(parents=True)
    (k / "anahtar.txt").write_text("ab" * 32, encoding="ascii")
    return ist.YardimciIstemcisi(klasor=k, saat=lambda: saat.t, monoton=lambda: 0.0, uyu=lambda s: None)


def test_05b3_saat_ileri_sonra_geri_engel_yine_kabul_edilir(tmp_path):
    saat = SimpleNamespace(t=1_765_290_600.0)
    i = _istemci(tmp_path, saat)
    y = Yardimci(i, saat)
    assert i.engelle(["youtube.com"], 180) and y.tur() == "KABUL engelle"
    saat.t += GUN                                   # PC saati 1 gun ileri: motor temizle gonderir
    assert i.temizle() and y.tur() == "KABUL temizle"
    saat.t -= GUN - 60                              # saat duzeltildi
    for _ in range(3):
        saat.t += 60
        assert i.engelle(["youtube.com"], 180)
        assert y.tur() == "KABUL engelle"           # once: 3/3 "RED sira saatle uyusmuyor"


def test_05b3_tolerans_icinde_sira_kesin_artar_tekrar_oynatma_yok(tmp_path):
    saat = SimpleNamespace(t=1_765_290_600.0)
    i = _istemci(tmp_path, saat)
    y = Yardimci(i, saat)
    i.engelle(["youtube.com"], 180)
    eski = i.istek_yolu.read_text(encoding="ascii")
    assert y.tur() == "KABUL engelle"
    saat.t -= 90                                    # kucuk geri kayma: sira yine artar
    i.temizle()
    assert y.tur() == "KABUL temizle"
    i.istek_yolu.write_text(eski, encoding="ascii")  # eski istegi yeniden oynatma
    assert y.tur() == "RED sira eski"


# ================================================================== IkiSaat
def test_iki_saat_geri_alma_tahmini_kaydirmaz_ve_isaretlenir():
    s = IkiSahte(an(9, 17, 30))
    k = gs.IkiSaat(duvar=s.duvar, monoton=s.monoton)
    s.ilerle(60)
    s.t -= GUN                                       # geri al
    o = k.oku()
    assert o.tahmin == an(9, 17, 31) and o.gec == an(9, 17, 31) and o.erken == an(8, 17, 31)
    assert k.geri_alindi


def test_iki_saat_ileri_fark_alarm_uretmez_ve_sonunda_kabul_edilir():
    s = IkiSahte(an(9, 17, 30))
    k = gs.IkiSaat(duvar=s.duvar, monoton=s.monoton)
    s.t += 2 * 3600                                  # ileri alma ya da monotonigin saymadigi uyku
    o = k.oku()
    assert o.erken == an(9, 17, 30) and o.gec == an(9, 19, 30) and not k.geri_alindi
    s.ilerle(gs.ILERI_KABUL_SN)
    assert k.oku().tahmin == k.oku().duvar           # sikidan yana hata en cok ILERI_KABUL_SN surer


def test_iki_saat_uyku_monotonik_sayarsa_fark_yok():
    s = IkiSahte(an(9, 17, 30))
    k = gs.IkiSaat(duvar=s.duvar, monoton=s.monoton)
    s.ilerle(8 * 3600)                               # Windows: monotonik uykuyu da sayar
    o = k.oku()
    assert o.erken == o.gec == an(10, 1, 30) and not k.geri_alindi


# ================================================================== 05-B1/B2 saatli engel servisi
def _servis(tmp_path, s, iki=None):
    return tk.TakvimEngelServisi(DB(tmp_path / "t.db"), saat=s.duvar,
                                 iki_saat=iki or gs.IkiSaat(duvar=s.duvar, monoton=s.monoton))


def test_05b1_saat_geri_alinip_kaldirilinca_bugunku_pencere_surer(tmp_path):
    s = IkiSahte(an(7, 9))
    srv = _servis(tmp_path, s)
    assert srv.duzenle([[g, 1020, 1140] for g in range(7)])["kod"] == tk.HEMEN
    s.ilerle(an(9, 17, 30) - s.t)                    # Carsamba 17:30, pencerede
    assert srv.aktif() is not None
    s.t = an(8, 10)                                  # PC saati Sali 10:00'a alindi (monotonik ilerlemedi)
    r = srv.duzenle([])
    assert r["kod"] == tk.ERTELENDI and r["gecerli"] >= an(10, 0)   # once: 2026-12-09T00:00 (bugun)
    s.t = an(9, 17, 31)                              # saat duzeldi
    assert srv.aktif() is not None                   # once: False
    assert srv.ozet()["bekleyen"]                    # bekleyen azaltma gorunur


def test_05b1_saat_geri_alinip_uygulama_yeniden_acilsa_da_yuksek_su_korur(tmp_path):
    s = IkiSahte(an(7, 9))
    srv = _servis(tmp_path, s)
    srv.duzenle([[g, 1020, 1140] for g in range(7)])
    s.ilerle(an(9, 17, 30) - s.t)
    srv.ozet()                                       # uygulama acikken (60 sn'de bir) yuksek su yazilir
    s.t = an(8, 10)                                  # saat geri + uygulama yeniden acildi: yeni iki saat
    srv2 = _servis(tmp_path, s)
    r = srv2.duzenle([])
    assert r["gecerli"] >= an(10, 0)
    s.t = an(9, 17, 31)
    assert _servis(tmp_path, s).aktif() is not None


def test_05b1_yeniden_acilista_saat_geri_eklenen_pencere_hemen_silinemez(tmp_path):
    s = IkiSahte(an(7, 9))
    srv = _servis(tmp_path, s)
    srv.duzenle([[2, 1020, 1140]])                   # Carsamba 17-19
    s.ilerle(an(9, 12) - s.t)
    srv.duzenle([[2, 1020, 1140], [2, 1200, 1260]])  # Carsamba 12:00'de 20-21 eklendi (hemen)
    srv.ozet()
    s.t = an(8, 10)                                  # saat geri + yeniden acilis
    r = _servis(tmp_path, s).duzenle([[2, 1020, 1140]])   # "eski" hale don: 20-21'i kaldir
    assert r["kod"] == tk.ERTELENDI
    s.t = an(9, 20, 30)
    assert _servis(tmp_path, s).aktif() is not None


def test_05b2_saat_ileri_alinip_eklenince_suren_surum_budanmaz(tmp_path):
    s = IkiSahte(an(9, 7))
    srv = _servis(tmp_path, s)
    assert srv.duzenle([[2, 1020, 1140]])["kod"] == tk.HEMEN
    s.ilerle(an(9, 17, 30) - s.t)
    assert srv.aktif() is not None
    assert srv.duzenle([])["kod"] == tk.ERTELENDI    # normal yoldan kaldir: yarindan itibaren
    assert srv.aktif() is not None
    s.t = an(10, 0, 30)                              # PC saati Persembe 00:30'a alindi
    srv.duzenle([[6, 180, 195]])                     # sahte saatte onemsiz bir pencere ekle
    s.t = an(9, 17, 31)                              # saat duzeldi
    assert srv.aktif() is not None                   # once: False (suren surum budanmisti)
    assert srv.aktif(an(9, 18, 30)) is not None


def test_05b2_ileri_saatte_gevsetme_daha_gec_olur(tmp_path):
    s = IkiSahte(an(9, 7))
    srv = _servis(tmp_path, s)
    srv.duzenle([[2, 1020, 1140], [3, 1020, 1140]])
    s.ilerle(an(9, 17, 30) - s.t)
    s.t = an(10, 18)                                 # Persembe 18:00'e alindi
    r = srv.duzenle([])
    assert r["gecerli"] >= an(11, 0)                 # en erken gec saatin ertesi gece yarisi
    s.t = an(9, 17, 31)
    assert srv.aktif() is not None and srv.aktif(an(10, 17, 30)) is not None


def test_yuksek_su_surecte_ileri_alinan_saatle_sismez(tmp_path):
    s = IkiSahte(an(9, 7))
    srv = _servis(tmp_path, s)
    srv.duzenle([[2, 1020, 1140]])
    s.ilerle(an(9, 17, 30) - s.t)
    s.t += 30 * GUN                                  # yanlislikla ileri alinan saat (surec icinde)
    srv.ozet()
    assert srv.yuksek_su() < an(9, 18)
    s.t -= 30 * GUN                                  # duzeltildi
    assert srv.duzenle([])["gecerli"] == an(10, 0)   # gevsetme yine yarindan itibaren (30 gun sonra degil)


def test_normal_akista_davranis_ayni(tmp_path):
    s = IkiSahte(an(9, 7))
    srv = _servis(tmp_path, s)
    assert srv.duzenle([[2, 1020, 1140]])["kod"] == tk.HEMEN
    s.ilerle(an(9, 17, 30) - s.t)
    r = srv.duzenle([])
    assert r["kod"] == tk.ERTELENDI and r["gecerli"] == an(10, 0) and "yarından itibaren" in r["mesaj"]
    assert srv.duzenle([[2, 1020, 1200]])["kod"] == tk.HEMEN     # uzatma hemen
    s.ilerle(an(10, 0, 30) - s.t)
    assert len(srv.ozet()["surumler"]) == 1          # budama suruyor


def test_saf_duzenle_hesapla_ust_verilmezse_eski_kural():
    sur = [(an(7, 0), ((2, 1020, 1140),))]
    yeni, kod, gecerli = tk.duzenle_hesapla(sur, (), an(9, 17, 30))
    assert kod == tk.ERTELENDI and gecerli == an(10, 0)
    yeni2, kod2, gecerli2 = tk.duzenle_hesapla(sur, (), an(9, 17, 30), ust=an(10, 18))
    assert kod2 == tk.ERTELENDI and gecerli2 == an(11, 0)


# ================================================================== 05-B4 motor: iki saatten biri pencerede
class SahteIstemci:
    def __init__(self):
        self.cagrilar = []
        self.son_hata = None

    def engelle(self, alanlar, sure_sn):
        self.cagrilar.append(("engelle", list(alanlar), sure_sn))
        return True

    def temizle(self):
        self.cagrilar.append(("temizle",))
        return True

    def kurulu_mu(self):
        return True

    def son(self):
        return self.cagrilar[-1] if self.cagrilar else None


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


def _motor(tmp_path, s):
    srv = _servis(tmp_path, s)
    srv.duzenle([[2, 1020, 1140]])                   # Carsamba 17-19
    i = SahteIstemci()
    m = mt.SiteEngelMotoru(Ayar(), istemci=i, saat=s.duvar, monoton=s.monoton,
                           takvim_f=lambda a: srv.aktif(a))
    m.liste.ekle("", "reddit.com", "ikisi")
    return m, i


def test_05b4_pencerede_saat_ileri_alinsa_da_engel_surer(tmp_path):
    s = IkiSahte(an(9, 7))
    m, i = _motor(tmp_path, s)
    s.ilerle(an(9, 17, 30) - s.t)
    m.yenile()
    assert i.son()[0] == "engelle"
    s.t = an(9, 19, 5)                               # pencere sonrasina alindi
    m.yenile()
    assert i.son()[0] == "engelle" and "reddit.com" in i.son()[1]   # once: temizle
    assert m.takvim_penceresi()["bit_an"] == an(9, 19, 5) + 90 * 60  # kalan 1,5 sa duvar saatine cevrildi
    s.ilerle(90 * 60)                                # gercek pencere bitti
    m.yenile()
    assert i.son() == ("temizle",)


def test_05b4_pencerede_saat_geri_alinsa_da_engel_surer(tmp_path):
    s = IkiSahte(an(9, 7))
    m, i = _motor(tmp_path, s)
    s.ilerle(an(9, 17, 30) - s.t)
    m.yenile()
    s.t = an(9, 16)                                  # pencere oncesine alindi
    m.yenile()
    assert i.son()[0] == "engelle" and i.son()[2] == mt.SURELI_IZIN_SN


def test_motor_saat_tutarliyken_pencere_disinda_engel_yok(tmp_path):
    s = IkiSahte(an(9, 7))
    m, i = _motor(tmp_path, s)
    s.ilerle(an(9, 16) - s.t)
    m.yenile()
    assert not any(c[0] == "engelle" for c in i.cagrilar) and m.takvim_penceresi() is None


# ================================================================== 09-B1 mola / asim ve saat geri alma
class MSaat:
    """OturumMakinesi icin: aware datetime duvar + monotonik."""

    def __init__(self, dt):
        self.t = dt
        self.m = 1000.0

    def __call__(self):
        return self.t

    def mono(self):
        return self.m

    def ilerle(self, sn):
        self.t += timedelta(seconds=sn)
        self.m += sn


def _ilerle(m, saat, sn):
    for _ in range(int(sn)):
        saat.ilerle(1)
        m.yenile()


def _mola_baslat(m, sn=600):
    m.durum.ders_id = 1
    m.durum.aktif_oturum = {"id": 7, "course_id": 1}
    for et in m.mola_kullan():
        if isinstance(et, om.Grup):
            for x in et.etkiler:
                if isinstance(x, om.BakiyeOku):
                    for y in x.devam(sn):
                        if isinstance(y, om.DurumAyarla):
                            for k, v in y.alanlar.items():
                                setattr(m.durum, k, v)


def _cezalar(etkiler):
    sonuc = []
    for x in etkiler:
        if isinstance(x, om.Grup):
            sonuc += _cezalar(x.etkiler)
        elif isinstance(x, om.CezaYaz):
            sonuc.append(x.sn)
    return sonuc


def test_09b1_a_saat_geri_alinarak_mola_uzatilamaz():
    saat = MSaat(datetime(2026, 12, 12, 15, 0, tzinfo=TZ))
    m = om.OturumMakinesi(saat=saat, monoton=saat.mono)
    _mola_baslat(m)
    assert m.kalan_sn() == 600
    _ilerle(m, saat, 540)
    assert m.kalan_sn() == 60
    saat.t -= timedelta(seconds=540)                 # kullanici saati 9 dk geri alir
    m.yenile()
    assert m.kalan_sn() == 60                        # once: 600
    _ilerle(m, saat, 120)
    assert m.durum.mod == om.ASIM and m.asim_sn() == 60


def test_09b1_b_asimda_saat_geri_alinip_devam_ceza_silinmez():
    saat = MSaat(datetime(2026, 12, 12, 18, 0, tzinfo=TZ))
    m = om.OturumMakinesi(saat=saat, monoton=saat.mono)
    m.durum.ders_id = 1
    m.durum.aktif_oturum = {"id": 8, "course_id": 1}
    m.durum.mola_modu = True
    m.durum.bitis_ts = saat.t.timestamp() + 60
    m.durum.planlanan_sn = 60
    m.yenile()
    _ilerle(m, saat, 60 + 40 * 60)
    assert m.asim_sn() == 2400
    saat.t -= timedelta(hours=1)                     # saati 1 saat geri al
    m.yenile()
    assert m.asim_sn() == 2400
    assert _cezalar(m.devam()) == [2400]             # once: ceza YOK


def test_09b1_c_kapaliyken_saat_geri_alinip_acilinca_asim_silinmez():
    saat = MSaat(datetime(2026, 12, 12, 20, 0, tzinfo=TZ))
    kayit = {"mod": om.ASIM, "ders_id": 1, "oturum_id": 9, "bitis_ts": saat.t.timestamp() - 3600,
             "planlanan_sn": 600, "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": saat.t.timestamp()}
    saat.t -= timedelta(hours=2)                     # kapali iken saat 2 sa geri
    m = om.OturumMakinesi(saat=saat, monoton=saat.mono)
    m.geri_yukle(kayit, {"id": 9, "course_id": 1})
    assert m.asim_sn() == 3600                       # once: 0


def test_09b1_c_kapaliyken_saat_geri_mola_uzamaz():
    saat = MSaat(datetime(2026, 12, 12, 20, 0, tzinfo=TZ))
    kayit = {"mod": om.MOLA, "ders_id": 1, "oturum_id": 9, "bitis_ts": saat.t.timestamp() + 120,
             "planlanan_sn": 600, "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": saat.t.timestamp()}
    saat.t -= timedelta(hours=2)
    m = om.OturumMakinesi(saat=saat)                 # monotoniksiz de (yalniz kayit zamani) gecerli
    m.geri_yukle(kayit, {"id": 9, "course_id": 1})
    assert m.kalan_sn() == 120                       # once: 600 (planlanan)


def test_09b1_saat_geri_sonra_ileri_alinirsa_uyku_sayilmaz():
    saat = MSaat(datetime(2026, 12, 12, 15, 0, tzinfo=TZ))
    m = om.OturumMakinesi(saat=saat, monoton=saat.mono)
    _mola_baslat(m)
    _ilerle(m, saat, 100)
    saat.t -= timedelta(seconds=300)
    m.yenile()
    _ilerle(m, saat, 10)
    saat.t += timedelta(seconds=300)                 # saat duzeltildi
    e = m.yenile()
    assert m.kalan_sn() == 490 and m.durum.mod == om.MOLA
    assert not any(isinstance(x, om.EtiketGuncelle) and x.metin == om.UYKU_METNI for x in e)


def test_09b1_uyku_davranisi_degismez():
    """Uyku: duvar ve monotonik birlikte ilerler (Windows) - calisma duraklatilir, geri duzeltme yok."""
    saat = MSaat(datetime(2026, 12, 12, 15, 0, tzinfo=TZ))
    m = om.OturumMakinesi(saat=saat, monoton=saat.mono)
    m.durum.ders_id = 1
    m.durum.aktif_oturum = {"id": 7, "course_id": 1}
    m.yenile()
    _ilerle(m, saat, 30)
    saat.ilerle(3600)
    e = m.yenile()
    assert m.durum.duraklatildi and m.kaydirma == 0
    assert any(isinstance(x, om.EtiketGuncelle) and x.metin == om.UYKU_METNI for x in e)


def test_monotonik_yoksa_denetim_kapali():
    assert om.uygulama_monotonu(SimpleNamespace(_fake=datetime.now(TZ))) is None
    assert om.uygulama_monotonu(SimpleNamespace(_fake=None)) is not None
    assert om.uygulama_monotonu(None) is not None
