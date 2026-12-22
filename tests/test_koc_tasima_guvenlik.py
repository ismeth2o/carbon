"""Kopyadan tasima (2026-12-03) sirasinda kapatilan Dusuk guvenlik notlari (gercek claude YOK, gercek derslik.db YOK).

1. Devam edilen sohbet: mod + kisisel izin mesajla saklanir; izin daraldiysa / Dusuk -> Yuksek ise --resume verilmez.
2. sonraki_video (YouTube'dan gelen baslik) yalniz kisisel_notlar izniyle; baglam calisma_verisi hatasinda bozulmaz.
3. session_id ve tablo adi desenleri fullmatch (sondaki satir sonu kabul edilmez).
4. ek_satir_sil kosulsuz yalniz hepsi=True ile.
5. RSS govdesi zorunlu UTF-8.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from database.db import Database
from eklentiler.koc import baglam as bag
from eklentiler.koc import claude_istemci as ci
from eklentiler.koc import gecmis as gm
from eklentiler.koc import sayfa as sy

SID = "abcd1234-0000-1111-2222-333344445555"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def baglam(tmp_path):
    from core import eklenti_yukleyici as ey
    from core import olay_yolu as oy
    from database.migrations import migrate
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    b = ey.EklentiBaglami(ey.EklentiBilgisi(kimlik="koc", yol=None), oy.OlayYolu(), None, ey.ServisKaydi(), {}, db)
    yield b
    db.close()


class Istemci:
    def __init__(self, mod="dusuk", kisisel=False):
        self._m, self.kisisel = mod, kisisel
        self.session_id = None
        self.istemler = []

    def mod(self):
        return self._m

    def mod_ayarla(self, m):
        self._m = m
        return m

    def kisisel_acik_mi(self):
        return self.kisisel

    def claude_yolu(self):
        return "C:/x/claude.exe"

    def yeni_sohbet(self):
        self.session_id = None

    def sor(self, istem, iptal=None, mesaj=None):
        self.istemler.append((istem, self.session_id))
        self.session_id = SID
        return ci.Yanit(yanit=f"yanıt: {mesaj}", session_id=SID)


def _sayfa(gecmis, istemci):
    return sy.KocSayfasi(istemci, lambda m: f"ISTEM {m}", lambda o, m: "x", gecmis=gecmis)


def _gonder(sayfa, metin):
    assert sayfa.gonder(metin)
    if sayfa._is is not None:
        sayfa._is.wait(5000)
    QApplication.processEvents()


def _notlar(sayfa):
    return [m for k, m in sayfa.balonlar if m in sy.DEVAM_NOTLARI.values()]


# ---- 1. devam edilen sohbet
def test_devam_engeli_kurali():
    assert gm.devam_engeli({"dusuk": True, "kisisel": True}, "dusuk", True) is None
    assert gm.devam_engeli({"dusuk": True, "kisisel": True}, "dusuk", False) == "kisisel"
    assert gm.devam_engeli({"dusuk": True, "kisisel": False}, "yuksek", False) == "mod"
    assert gm.devam_engeli({"dusuk": False, "kisisel": False}, "yuksek", True) is None    # genisleme serbest
    assert gm.devam_engeli({}, "dusuk", False) == "kisisel"                              # bilinmeyen: temkinli


def test_mesaja_mod_ve_kisisel_yazilir_eski_kayit_temkinli(baglam):
    g = gm.SohbetGecmisi(baglam)
    s = g.yeni("a")
    g.mesaj_ekle(s, "kullanici", "a", mod="yuksek", kisisel=False)
    g.mesaj_ekle(s, "koc", "b", SID, mod="yuksek", kisisel=False)
    assert g.mesajlar(s)[-1]["mod"] == "yuksek" and g.mesajlar(s)[-1]["kisisel"] == 0
    assert g.oturum_izni(s) == {"dusuk": False, "kisisel": False}
    g.mesaj_ekle(s, "koc", "c", SID)                                      # bilgisi olmayan tur
    assert g.oturum_izni(s) == {"dusuk": True, "kisisel": True}


def test_ayni_izinle_devam_resume_verir(app, baglam):
    g = gm.SohbetGecmisi(baglam)
    _gonder(_sayfa(g, Istemci("dusuk", True)), "merhaba")
    yeni = Istemci("dusuk", True)
    s2 = _sayfa(g, yeni)
    assert yeni.session_id == SID and _notlar(s2) == []


def test_kisisel_izin_daraldiysa_yeni_oturum_ve_not(app, baglam):
    g = gm.SohbetGecmisi(baglam)
    _gonder(_sayfa(g, Istemci("dusuk", True)), "merhaba")
    yeni = Istemci("dusuk", False)
    s2 = _sayfa(g, yeni)
    assert yeni.session_id is None and _notlar(s2) == [sy.DEVAM_NOTLARI["kisisel"]]
    _gonder(s2, "devam")
    assert yeni.istemler[0][1] is None                                    # --resume verilmedi
    assert len(g.sohbetler()) == 1                                        # yerel sohbet ayni kalir


def test_dusukten_yuksege_gecince_yeni_oturum(app, baglam):
    g = gm.SohbetGecmisi(baglam)
    _gonder(_sayfa(g, Istemci("dusuk", False)), "merhaba")
    yeni = Istemci("yuksek", False)
    s2 = _sayfa(g, yeni)
    assert yeni.session_id is None and _notlar(s2) == [sy.DEVAM_NOTLARI["mod"]]


def test_canli_sohbette_mod_degisince_resume_kesilir(app, baglam):
    ist = Istemci("dusuk", False)
    s = _sayfa(gm.SohbetGecmisi(baglam), ist)
    _gonder(s, "bir")
    assert ist.session_id == SID
    ist.mod_ayarla("yuksek")
    _gonder(s, "iki")
    assert ist.istemler[1][1] is None and sy.DEVAM_NOTLARI["mod"] in _notlar(s)
    _gonder(s, "üç")                                                      # yeni oturum Yuksek'te: devam eder
    assert ist.istemler[2][1] == SID


def test_yuksekten_dusuge_devam_serbest(app, baglam):
    g = gm.SohbetGecmisi(baglam)
    _gonder(_sayfa(g, Istemci("yuksek", False)), "merhaba")
    yeni = Istemci("dusuk", False)
    _sayfa(g, yeni)
    assert yeni.session_id == SID


# ---- 2. sonraki_video yalniz kisisel izinle
class _Api:
    def __init__(self, izin, cv=None, hata=False):
        self._izin, self._cv, self._hata = izin, cv, hata

    def ozet(self):
        return {}

    def izin_var(self, ad):
        return self._izin and ad == "kisisel_notlar"

    def calisma_verisi(self):
        if self._hata:
            raise RuntimeError("bozuk")
        return self._cv


def test_seri_koc_ozeti_sonraki_video_yalniz_kisisel(tmp_path):
    from services.seri_servisi import SeriServisi
    db = Database(str(tmp_path / "s.db"))
    try:
        s = SeriServisi(db)
        s.ekle("Program", 3, son_tamamlanan=1)
        assert "sonraki_video" not in s.koc_ozeti(kisisel=False)[0]
        assert "sonraki_video" in s.koc_ozeti(kisisel=True)[0]
    finally:
        db.close()


def test_baglam_izinsiz_seri_metnini_suzer_ve_hatada_bozulmaz():
    cv = {"seriler": [{"ders": "Mat", "sonraki_video": "BUNU YAP", "ad": "x", "link": "https://y"}]}
    izinsiz = bag.veri_blogu(_Api(False, cv))
    assert "BUNU YAP" not in izinsiz and "https://y" not in izinsiz and '"Mat"' in izinsiz
    assert "BUNU YAP" in bag.veri_blogu(_Api(True, cv))
    blok = bag.veri_blogu(_Api(True, hata=True))                          # calisma_verisi patlasa da blok olusur
    assert blok.startswith(bag.ETIKET_AC) and "calisma_verisi" not in blok


# ---- 3. fullmatch
def test_desenler_sondaki_satir_sonunu_kabul_etmez():
    from core import eklenti_yukleyici as ey
    assert gm.session_gecerli_mi(SID) and not gm.session_gecerli_mi(SID + "\n")
    assert ey._ad_dogrula("ek_koc_mesaj") == "ek_koc_mesaj"
    with pytest.raises(ValueError):
        ey._ad_dogrula("ek_koc_mesaj\n")


# ---- 4. toplu silme yalniz hepsi=True
def test_ek_satir_sil_kosulsuz_yalniz_hepsi_ile(baglam):
    g = gm.SohbetGecmisi(baglam)
    s = g.yeni("a")
    g.mesaj_ekle(s, "kullanici", "a")
    with pytest.raises(ValueError):
        baglam.ek_satir_sil(gm.MESAJ)
    with pytest.raises(ValueError):
        baglam.ek_satir_sil(gm.MESAJ, {})
    with pytest.raises(ValueError):
        baglam.ek_satir_sil(gm.MESAJ, {"sohbet_id": s}, hepsi=True)
    assert len(g.mesajlar(s)) == 1
    assert baglam.ek_satir_sil(gm.MESAJ, hepsi=True) == 1
    g.tumunu_sil()
    assert g.sohbetler() == []


# ---- 5. RSS zorunlu UTF-8
def test_rss_govdesi_zorunlu_utf8():
    from services import seri_servisi as ss
    ok = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Şerit</title>'
          '</feed>')
    assert ss.besleme_ayristir(ok.encode("utf-8"))["baslik"] == "Şerit"
    assert ss.besleme_ayristir(b"\xef\xbb\xbf" + ok.encode("utf-8"))["baslik"] == "Şerit"
    kotuler = [ok.replace("UTF-8", "UTF-16").encode("utf-16"), ok.replace("UTF-8", "ISO-8859-9").encode("utf-8"),
               ok.encode("cp1254"),
               '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE x [<!ENTITY a "b">]><x/>'.encode("utf-16-le")]
    for kotu in kotuler:
        with pytest.raises(ss.ListeHatasi):
            ss.besleme_ayristir(kotu)
