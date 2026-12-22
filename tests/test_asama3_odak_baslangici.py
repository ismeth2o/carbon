"""Asama 3 fikir 3 (B3): engel penceresi = ders baslangici. Qt'siz: zamanlama, gece yarisi, art arda pencereler,
erteleme, ders surerken, cakisma, saat geri/ileri; "engel saati de yap" anahtarinin takvim mantigi. Qt kismi en sonda
(importorskip)."""
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from core import guvenli_saat as gs
from eklentiler.site_engeli.takvim import TakvimSunucusu
from services import odak_baslangici as ob
from services import takvim_engel_servisi as tk

TZ = timezone(timedelta(hours=3))
PZT, SAL = 0, 1


def an(gun, saat, dk=0, sn=0):
    """Aralik 2026: 14 = Pazartesi."""
    return int(datetime(2026, 12, gun, saat, dk, sn, tzinfo=TZ).timestamp())


def surum(*pencereler):
    return [(an(1, 0), tk.normallestir(pencereler))]


class Ayar(dict):
    def set(self, k, v):
        self[k] = v


class Kaynak:
    """Degistirilebilir sahte kaynaklar."""

    def __init__(self, surumler, t, bloklar=None, dersler=None, son=None):
        self.surumler, self.t, self.suruyor = surumler, t, False
        self.bloklar = bloklar or {}
        self.dersler = dersler if dersler is not None else [{"id": 1, "name": "Kimya"}, {"id": 2, "name": "Fizik"}]
        self.son = son

    def mantik(self, ayar=None):
        return ob.OdakBaslangici(ayar if ayar is not None else Ayar(), zaman=lambda: {"gec": self.t},
                                 surumler=lambda: self.surumler, ders_suruyor=lambda: self.suruyor,
                                 gun_bloklari=lambda d: self.bloklar.get(d, []), dersler=lambda: self.dersler,
                                 son_secilen=lambda: self.son)


# ------------------------------------------------------------------ zamanlama
def test_gosterim_araligi_10dk_once_ve_5dk_gec_kabul():
    s = surum((PZT, 1020, 1140))
    assert ob.gosterilecek_pencere(s, an(14, 16, 49, 59)) is None
    p = ob.gosterilecek_pencere(s, an(14, 16, 50))
    assert p["bas_an"] == an(14, 17) and p["bit_an"] == an(14, 19)
    assert ob.gosterilecek_pencere(s, an(14, 17, 4, 59))["bas_an"] == an(14, 17)
    assert ob.gosterilecek_pencere(s, an(14, 17, 5)) is None
    assert ob.gosterilecek_pencere(s, an(15, 16, 55)) is None              # Sali pencere yok
    assert ob.gosterilecek_pencere(s, an(21, 16, 55))["bas_an"] == an(21, 17)   # bir hafta sonra yine


def test_bir_kez_gosterilir_ve_metinler():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik()
    b = m.denetle()
    assert b["tur"] == ob.ILK and b["metin"] == "17:00'de odak saati başlıyor. Kimya ile 5 dk?"
    assert b["basla"] == "Başla" and b["ertele"] == "17:15'te sor" and b["ders_id"] == 1
    for t in (an(14, 16, 50, 30), an(14, 16, 59), an(14, 17, 3)):
        k.t = t
        assert m.denetle() is None


def test_uygulama_gec_acilinca_basladi_metni_ve_yeniden_acilista_tekrar_yok():
    ayar = Ayar()
    k = Kaynak(surum((PZT, 990, 1080)), an(14, 16, 32))                   # 16:30 penceresi, 16:32'de acildi
    b = k.mantik(ayar).denetle()
    assert b["metin"] == "16:30'da odak saati başladı. Kimya ile 5 dk?" and b["ertele"] == "16:45'te sor"
    assert k.mantik(ayar).denetle() is None                               # yeni nesne (yeniden acilis): ayni pencere yok


def test_gece_yarisi_penceresi():
    k = Kaynak(surum((SAL, 0, 60)), an(14, 23, 50))
    b = k.mantik().denetle()
    assert b["bas_an"] == an(15, 0) and b["metin"].startswith("00:00'da odak saati başlıyor")
    assert b["ertele"] == "00:15'te sor"
    k2 = Kaynak(surum((PZT, 1380, 1440), (SAL, 0, 60)), an(14, 23, 50))  # 23:00-24:00 + 00:00-01:00: ayri gunler
    m = k2.mantik()
    assert m.denetle()["bas_an"] == an(15, 0)


def test_art_arda_pencereler_ayri_ayri_birlesik_tek():
    k = Kaynak(surum((PZT, 1020, 1050), (PZT, 1065, 1110)), an(14, 16, 50))
    m = k.mantik()
    assert m.denetle()["bas_an"] == an(14, 17)
    k.t = an(14, 17, 0)
    assert m.denetle() is None
    k.t = an(14, 17, 34, 59)
    assert m.denetle() is None
    k.t = an(14, 17, 35)                                                  # 1. pencere icinde, 2. pencereye 10 dk
    assert m.denetle()["bas_an"] == an(14, 17, 45)
    k2 = Kaynak(surum((PZT, 1020, 1080), (PZT, 1080, 1140)), an(14, 17, 50))   # uc uca = tek pencere 17-19
    assert k2.mantik().denetle() is None


def test_acil_hakla_durdurulan_gunde_hatirlatma_yok():
    """Kontrol B3: B2 ozetindeki acil_gunleri (o gun engel kalkmis) -> "odak saati başlıyor" ne ilk ne erteleme."""
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    acil = []
    m = ob.OdakBaslangici(Ayar(), zaman=lambda: {"gec": k.t}, surumler=lambda: k.surumler,
                          ders_suruyor=lambda: False, acil_gunleri=lambda: acil)
    b = m.denetle()
    assert b["tur"] == ob.ILK
    m.ertele(b)
    acil.append(tk.gun_indeksi(an(14, 12)))
    k.t = an(14, 17, 15)
    assert m.denetle() is None                                          # ertelenen soru da sorulmaz
    k.t = an(21, 16, 50)
    assert m.denetle()["bas_an"] == an(21, 17)                          # ertesi hafta (acil degil) yine gelir
    bozuk = ob.OdakBaslangici(Ayar(), zaman=lambda: {"gec": an(21, 16, 50)}, surumler=lambda: k.surumler,
                              ders_suruyor=lambda: False, acil_gunleri=lambda: 1 / 0)
    assert bozuk.denetle()["bas_an"] == an(21, 17)                      # kaynak hatasi: hatirlatma yine calisir


def test_erteleme_bir_kez_ve_ikinci_soru_ertelenemez():
    ayar = Ayar()
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik(ayar)
    b = m.denetle()
    assert m.ertele(b) == "Tamam, 17:15'te yeniden soracağım."
    k.t = an(14, 17, 14, 59)
    assert m.denetle() is None
    k.t = an(14, 17, 15)
    e = m.denetle()
    assert e["tur"] == ob.ERTELEME and e["metin"] == "Odak saati sürüyor. Kimya ile 5 dk?" and e["ertele"] is None
    assert m.ertele(e) == ""
    k.t = an(14, 17, 16)
    assert m.denetle() is None and ayar[ob.AYAR]["ertelenen"] is None


def test_ders_baslayinca_erteleme_sormaz():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik()
    m.ertele(m.denetle())
    m.ders_basladi()
    k.t = an(14, 17, 20)
    assert m.denetle() is None


def test_ders_surerken_gosterilmez_bitince_gosterilir():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik()
    k.suruyor = True
    assert m.denetle() is None
    k.suruyor = False
    k.t = an(14, 16, 55)
    assert m.denetle()["tur"] == ob.ILK


def test_erteleme_pencere_bittiyse_dusurulur():
    ayar = Ayar()
    k = Kaynak(surum((PZT, 1020, 1035)), an(14, 16, 50))                  # 17:00-17:15
    m = k.mantik(ayar)
    m.ertele(m.denetle())
    k.t = an(14, 17, 20)
    assert m.denetle() is None and ayar[ob.AYAR]["ertelenen"] is None


def test_kaldirilan_pencere_icin_erteleme_sormaz():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik()
    m.ertele(m.denetle())
    k.surumler = surum((SAL, 1020, 1140))
    k.t = an(14, 17, 15)
    assert m.denetle() is None


def test_saat_geri_ileri_ayni_pencere_iki_kez_yok():
    ayar = Ayar()
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50))
    m = k.mantik(ayar)
    assert m.denetle()["bas_an"] == an(14, 17)
    k.t = an(14, 16, 45)                                                  # geri (yeniden acilista duvar saati)
    assert m.denetle() is None
    k.t = an(14, 16, 52)
    assert m.denetle() is None
    k.t = an(21, 16, 55)                                                  # bir hafta ileri: o haftanin penceresi yeni
    assert m.denetle()["bas_an"] == an(21, 17)
    k.t = an(14, 16, 56)                                                  # yeniden geri: bugunku zaten gosterildi
    assert m.denetle() is None


def test_eski_erteleme_saat_geri_alininca_temizlenir():
    d = ob.Durum([an(14, 17)], an(14, 17)).budanmis(an(13, 16, 50))       # bir gun geri: soru anlamsiz
    assert d.ertelenen is None and d.gosterilen == [an(14, 17)]
    assert ob.Durum([an(1, 17)], None).budanmis(an(14, 17)).gosterilen == []   # 8 gunden eski atilir


def test_iki_saat_geri_alinsa_da_hatirlatma_gercek_zamanda():
    """Gercek servisle: surec icinde duvar saati 1 saat geri alinirsa `gec` (monotonik tahmin) gercek zamani izler."""
    duvar, mono = [float(an(14, 16, 40))], [1000.0]
    saat = gs.IkiSaat(duvar=lambda: duvar[0], monoton=lambda: mono[0])
    srv = tk.TakvimEngelServisi(_DB(), saat=lambda: duvar[0], iki_saat=saat)
    assert srv.duzenle([[PZT, 1020, 1140]])["kod"] == tk.HEMEN
    m = ob.OdakBaslangici(Ayar(), zaman=srv.zamanlar, surumler=srv.surumler, ders_suruyor=lambda: False)
    duvar[0] -= 3600                                                      # 15:40 gosteriyor
    assert m.denetle() is None
    mono[0] += 600                                                        # gercekte 16:50 (duvar 15:50)
    duvar[0] += 600
    assert m.denetle()["bas_an"] == an(14, 17)


def test_ileri_alinan_saat_ve_bozuk_kaynak():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 17, 30))                  # pencere icinde, 5 dk'dan sonra
    assert k.mantik().denetle() is None
    m = ob.OdakBaslangici(Ayar(), zaman=lambda: 1 / 0, surumler=lambda: [], ders_suruyor=lambda: False)
    assert m.denetle() is None                                            # hata sessiz


def test_durum_bozuk_ayar():
    d = ob.Durum.coz({"gosterilen": [1, "x", True, 2.5, 3], "ertelenen": "y"})
    assert d.gosterilen == [1, 3] and d.ertelenen is None
    assert ob.Durum.coz("bozuk").ham() == {"gosterilen": [], "ertelenen": None}


# ------------------------------------------------------------------ ders secimi + cakisma
def test_ders_secimi():
    dersler = [{"id": 1, "name": "Kimya"}, {"id": 2, "name": "Fizik"}, {"id": 3, "name": "Biyoloji"}]
    bl = [{"ders_id": 2, "baslangic": "16:30", "bitis": "17:30"}, {"ders_id": 3, "baslangic": "17:30", "bitis": "18:00"}]
    assert ob.ders_sec(bl, 1020, 1140, 1, dersler) == (2, "Fizik")        # pencere basinda suren blok
    assert ob.ders_sec(bl[1:], 1020, 1140, 1, dersler) == (3, "Biyoloji") # pencere icinde baslayan
    assert ob.ders_sec(bl[1:], 1020, 1050, 1, dersler) == (1, "Kimya")    # blok pencere disinda: son secilen
    assert ob.ders_sec([], 1020, 1140, 99, dersler) == (1, "Kimya")       # son secilen etkin degil: ilk ders
    assert ob.ders_sec([{"ders_id": 9, "baslangic": "17:00", "bitis": "18:00"}], 1020, 1140, 2, dersler) == (2, "Fizik")
    assert ob.ders_sec([{"bozuk": 1}], 1020, 1140, None, []) is None


def test_planli_blogun_dersi_bildirimde():
    k = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50), son=1,
               bloklar={date(2026, 12, 14): [{"ders_id": 2, "baslangic": "17:00", "bitis": "18:00"}]})
    b = k.mantik().denetle()
    assert b["ders_id"] == 2 and "Fizik ile 5 dk?" in b["metin"]
    k2 = Kaynak(surum((PZT, 1020, 1140)), an(14, 16, 50), dersler=[])
    assert k2.mantik().denetle()["metin"] == "17:00'de odak saati başlıyor. 5 dk ile başlayalım mı?"


def test_cakisma_ayni_dakika_tek_bildirim():
    assert ob.tek_bildirim_mi(an(14, 16, 50), an(14, 16, 50, 40))
    assert not ob.tek_bildirim_mi(an(14, 16, 50), an(14, 16, 51))
    assert ob.cakisma_karari(an(14, 16, 50, 10), [an(14, 16, 50), an(14, 16, 55)]) == [an(14, 16, 50)]


# ------------------------------------------------------------------ "engel saati de yap" anahtari
class _DB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")


class _Api:
    def __init__(self, srv, izin=True):
        self.srv, self.izin = srv, izin

    def takvim_engel_ozeti(self):
        return self.srv.ozet()

    def takvim_engel_duzenle(self, pencereler, taban_imza=None):
        return self.srv.duzenle(pencereler, gevsetme_izni=self.izin, taban_imza=taban_imza)


class _Motor:
    def __init__(self):
        self.n = 0

    def takvim_degisti(self):
        self.n += 1


@pytest.fixture
def ortam():
    t = [an(14, 10)]
    srv = tk.TakvimEngelServisi(_DB(), saat=lambda: t[0])
    motor = _Motor()
    sunucu = TakvimSunucusu(_Api(srv), motor)
    yield srv, sunucu, motor, t
    srv.db.conn.close()


def test_pencere_cikar_ve_yeni_takvim():
    t = ((PZT, 960, 1140),)
    assert ob.pencere_cikar(t, (PZT, 1020, 1080)) == ((PZT, 960, 1020), (PZT, 1080, 1140))
    assert ob.pencere_cikar(t, (PZT, 970, 1140)) == ()                    # 10 dk kalan parca da cikar (en az 15)
    assert ob.pencere_cikar(t, (SAL, 960, 1140)) == t
    assert ob.yeni_takvim(t, ekle=[(PZT, 1020, 1080)]) is None            # zaten kapsiyor
    assert ob.yeni_takvim((), ekle=[(PZT, 1020, 1030)]) is None           # 15 dk'dan kisa eklenmez
    assert ob.yeni_takvim(t, cikar=[(PZT, 960, 1140)], ekle=[(PZT, 1080, 1140)]) == [[PZT, 1080, 1140]]
    assert ob.blok_penceresi(date(2026, 12, 15), "17:00", "18:30") == (SAL, 1020, 1110)


def test_anahtar_acinca_hemen_kapatinca_yarin(ortam):
    srv, sunucu, motor, t = ortam
    p = ob.blok_penceresi(date(2026, 12, 14), "17:00", "18:00")
    assert ob.anahtar_durumu(sunucu.ozet(), p) == {"acik": False, "bekleyen": False, "uygun": True}
    tamam, mesaj = ob.anahtarlari_uygula(sunucu, ekle=[p])
    assert tamam and mesaj == tk.M_HEMEN and motor.n == 1
    assert srv.aktif(an(14, 17, 30)) is not None
    assert ob.anahtar_durumu(sunucu.ozet(), p)["acik"]
    assert ob.anahtarlari_uygula(sunucu, ekle=[p]) == (True, "")          # ayni: yazilmaz
    t[0] = an(14, 17, 30)
    tamam, mesaj = ob.anahtarlari_uygula(sunucu, cikar=[p])
    assert tamam and "yarından itibaren" in mesaj
    assert srv.aktif(an(14, 17, 45)) is not None                          # bugun suruyor
    assert srv.aktif(an(21, 17, 30)) is None                              # gelecek hafta yok
    d = ob.anahtar_durumu(sunucu.ozet(), p)
    assert d["bekleyen"] and not d["acik"]
    tamam, mesaj = ob.anahtarlari_uygula(sunucu, ekle=[p])                # yeniden acmak = vazgecmek (hemen)
    assert tamam and mesaj == tk.M_HEMEN and not sunucu.ozet()["bekleyen"]


def test_anahtar_genis_pencere_kapsiyorsa_acik_ve_kapatma_bolmeli(ortam):
    srv, sunucu, motor, t = ortam
    srv.duzenle([[PZT, 960, 1200]])
    p = (PZT, 1020, 1080)
    assert ob.anahtar_durumu(sunucu.ozet(), p)["acik"]
    ob.anahtarlari_uygula(sunucu, cikar=[p])
    assert ob.istenen_takvim(sunucu.ozet()) == ((PZT, 960, 1020), (PZT, 1080, 1200))


def test_anahtar_izinsiz_gevsetme_ve_kural(ortam):
    srv, _, motor, _ = ortam
    sunucu = TakvimSunucusu(_Api(srv, izin=False), motor)
    p = (PZT, 1020, 1080)
    assert ob.anahtarlari_uygula(sunucu, ekle=[p])[0]                     # ekleme izinsiz de olur
    tamam, mesaj = ob.anahtarlari_uygula(sunucu, cikar=[p])
    assert not tamam and srv.istenen() == ((PZT, 1020, 1080),)
    cok = [(PZT, 60 * h, 60 * h + 30) for h in range(7)]                  # gunde 6 araliktan fazlasi kural
    tamam, mesaj = ob.anahtarlari_uygula(sunucu, ekle=cok)
    assert not tamam and "en çok 6" in mesaj


def test_amber_metni_ve_kisa_blok():
    assert ob.amber_metni(an(14, 17)) == "Yarın 00:00'da geçerli"
    assert ob.amber_metni(an(14, 23, 30)) == "Öbür gün 00:00'da geçerli"
    assert not ob.anahtar_durumu(None, (PZT, 1020, 1030))["uygun"]


def test_takvim_sunucusu_bul():
    class Servisler(dict):
        def al(self, ad, v=None):
            return self.get(ad, v)

    class Y:
        def __init__(self, s):
            self.servisler = Servisler(s)

    class Motor:
        pass
    assert ob.takvim_sunucusu_bul(Y({})) is None                          # eklenti yok: anahtar gizli
    m = Motor()
    m.sunucu = type("S", (), {"takvim": None})()
    assert ob.takvim_sunucusu_bul(Y({"site_engeli": m})) is None
    m.sunucu.takvim = TakvimSunucusu(None, None)                          # api yok: kullanilamaz
    assert ob.takvim_sunucusu_bul(Y({"site_engeli": m})) is None
    ts = TakvimSunucusu(_Api(None), None)
    m.sunucu.takvim = ts
    assert ob.takvim_sunucusu_bul(Y({"site_engeli": m})) is ts


# ------------------------------------------------------------------ Qt (PySide6 yoksa atlanir)
@pytest.fixture
def qapp():
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_qt_kart_goster_gizle(qapp):
    from ui.pages.ana.odak_baslangici_karti import OdakBaslangiciKarti
    k = OdakBaslangiciKarti()
    b = ob.bildirim_metni(ob.ILK, an(14, 17), an(14, 16, 50), "Kimya")
    k.goster(dict(b, bas_an=an(14, 17), ders_id=1))
    assert k.acik() and not k.ic.isHidden() and k.btn_ertele.text() == "17:15'te sor"
    basildi = []
    k.basla_istendi.connect(lambda: basildi.append(1))
    k.btn_basla.click()
    assert basildi == [1]
    k.goster(dict(ob.bildirim_metni(ob.ERTELEME, an(14, 17), an(14, 17, 15), "Kimya"), bas_an=an(14, 17)))
    assert k.btn_ertele.isHidden()
    k.gizle()
    assert not k.acik() and k.ic.isHidden()


def test_qt_saat_penceresinde_anahtar(qapp, ortam):
    from ui.pages.program_engel_saati import EngelSaatleri
    from ui.pages.program_saatleri import SaatDuzenleDialog
    srv, sunucu, motor, t = ortam
    srv.duzenle([[PZT, 1020, 1080]])
    tarih = date(2026, 12, 14)
    engel = EngelSaatleri.kur(tarih, sunucu)
    dersler = [{"id": 1, "name": "Kimya"}]
    bloklar = [{"ders_id": 1, "baslangic": "17:00", "bitis": "18:00"}, {"ders_id": 1, "baslangic": "19:00", "bitis": "20:00"}]
    dlg = SaatDuzenleDialog(None, dersler, bloklar, "Pazartesi saatleri", "", engel=engel)
    a, b = dlg._satirlar
    assert a["engel"]["cb"].isChecked() and not b["engel"]["cb"].isChecked()
    a["engel"]["cb"].setChecked(False)
    assert a["engel"]["amber"].text() == "Yarın 00:00'da geçerli"
    b["engel"]["cb"].setChecked(True)
    assert engel.degisiklikler(dlg._satirlar) == ([(PZT, 1140, 1200)], [(PZT, 1020, 1080)])
    tamam, _ = engel.uygula(dlg._satirlar)
    assert tamam and srv.aktif(an(14, 19, 30)) is not None


def test_qt_hizli_baslat_niyet_kurallari(qapp):
    from types import SimpleNamespace
    from ui.pages.ana.odak_baslangici_karti import hizli_baslat

    class Durum:
        def __init__(self):
            self.mod, self.baslat = "BOS", True

        def dugmeler(self):
            return {"baslat": self.baslat}

    class Combo:
        def __init__(self):
            self.secili = None

        def findData(self, v):
            return {1: 0, 2: 1}.get(v, -1)

        def setCurrentIndex(self, i):
            self.secili = i

    class Ana:
        def __init__(self, ayar):
            self.services = SimpleNamespace(settings=ayar)
            self._makine = SimpleNamespace(durum=Durum())
            self.course_combo = Combo()
            self.current_course_id = None
            self.gorulen = []

        def _start_session(self):
            self.gorulen.append(getattr(self, "_hazir_niyet", None))
            self._makine.durum.mod = "CALISMA"

    a = Ana(Ayar())
    assert hizli_baslat(a, 2) and a.current_course_id == 2 and a.course_combo.secili == 1
    assert a.gorulen == [{"konu": "", "hedef_dk": 5, "eger_ise": None, "hizli": True}] and a._hazir_niyet is None
    assert not hizli_baslat(a, 1) and len(a.gorulen) == 1                 # oturum suruyor: hicbir sey yapilmaz
    b = Ana(Ayar({"oturum.niyet_sor": False}))
    assert hizli_baslat(b, 1) and b.gorulen == [None]                     # niyet sorusu kapali: duz baslat
    c = Ana(Ayar())
    c._makine.durum.baslat = False                                        # mola/asim: Başlat kapali
    assert not hizli_baslat(c, 1) and c.gorulen == []
