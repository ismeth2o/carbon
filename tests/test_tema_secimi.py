"""Tema secimi (Aydinlik / Karanlik): palet secim mantigi ui/tokens.py'de, Qt olmadan da calisir.

Gercek kullanici verisine yazilmaz: depo olarak sahte nesne ya da gecici ini dosyasi kullanilir.
"""
import os
import re

import pytest

from ui import tokens

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class SahteDepo:
    """QSettings benzeri: value(anahtar, varsayilan) / setValue / sync."""

    def __init__(self, veri=None):
        self.veri = dict(veri or {})
        self.sync_sayisi = 0

    def value(self, anahtar, varsayilan=None):
        return self.veri.get(anahtar, varsayilan)

    def setValue(self, anahtar, deger):
        self.veri[anahtar] = deger

    def sync(self):
        self.sync_sayisi += 1


class BozukDepo:
    def value(self, *_a, **_k):
        raise RuntimeError("okunamadi")


def _parlaklik(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _kontrast(a, b):
    x, y = _parlaklik(a), _parlaklik(b)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


# ----------------------------------------------------------------------------- secim mantigi
def test_tema_normalle():
    assert tokens.tema_normalle("koyu") == "koyu" and tokens.tema_normalle(" KOYU ") == "koyu"
    assert tokens.tema_normalle("acik") == "acik"
    for kotu in (None, "", "dark", "light", 3, "gece"):
        assert tokens.tema_normalle(kotu) == "acik"                    # bilinmeyen -> aydinlik (varsayilan)


def test_kayitli_tema_depodan_okunur():
    assert tokens.kayitli_tema(SahteDepo({"gorunum/tema": "koyu"})) == "koyu"
    assert tokens.kayitli_tema(SahteDepo({"gorunum/tema": "acik"})) == "acik"
    assert tokens.kayitli_tema(SahteDepo()) == "acik"                    # hic secilmemis
    assert tokens.kayitli_tema(SahteDepo({"gorunum/tema": "mor"})) == "acik"
    assert tokens.kayitli_tema(BozukDepo()) == "acik"                    # okunamazsa uygulama yine acilir


def test_tema_kaydet_yalniz_gorunum_anahtarina_yazar():
    depo = SahteDepo({"program/zorlama_seviyesi": "siki"})
    assert tokens.tema_kaydet("koyu", depo) == "koyu"
    assert depo.veri == {"program/zorlama_seviyesi": "siki", "gorunum/tema": "koyu"} and depo.sync_sayisi == 1
    assert tokens.tema_kaydet("bilinmeyen", depo) == "acik" and depo.veri["gorunum/tema"] == "acik"


def test_baslangic_temasi_ortam_degiskeni_kayitli_secimi_ezer():
    koyu = SahteDepo({"gorunum/tema": "koyu"})
    assert tokens.baslangic_temasi(ortam={}, depo=koyu) == "koyu"
    assert tokens.baslangic_temasi(ortam={"OPUS_TEMA": "acik"}, depo=koyu) == "acik"
    assert tokens.baslangic_temasi(ortam={"OPUS_TEMA": "koyu"}, depo=SahteDepo()) == "koyu"
    assert tokens.baslangic_temasi(ortam={"OPUS_TEMA": "saçma"}, depo=koyu) == "koyu"   # gecersiz ortam degeri yok sayilir


def test_testler_aydinlik_temayla_calisir():
    assert os.environ.get("OPUS_TEMA") == "acik"
    assert tokens.TEMA == "acik" and tokens.KOYU is False
    assert tokens.COLORS == tokens.palet("acik")["COLORS"]


# ----------------------------------------------------------------------------- paletler
def test_karanlik_palet_degerleri():
    p = tokens.palet("koyu")
    c = p["COLORS"]
    assert (c["bg_window"], c["bg_sidebar"], c["fill"], c["bg_selected"], c["border"]) == \
        ("#15171D", "#21242C", "#2A2D36", "#333743", "#383C48")
    assert (c["text_primary"], c["text_secondary"], c["text_muted"]) == ("#EFECE4", "#A6AAB6", "#7A7F8C")
    assert (c["accent_btn"], c["accent_golge"], c["kenar_golge"], c["danger"]) == ("#4A63E0", "#16226A", "#0B0C10", "#FF6B5E")
    assert (c["serit_ok"], c["serit"], c["menu_secili"], c["amber_zemin"]) == ("#1C3B2E", "#2A2D36", "#1F4A37", "#4A3B1F")
    assert c["dolgu_yazi"] == "#1D2230" == tokens.palet("acik")["COLORS"]["dolgu_yazi"]   # parlak dolgu ustu: iki temada koyu
    assert p["DURUM_YAZI"] == {"calisma": "#5FD9A0", "mola": "#6FD6CF", "asim": "#F5B84A"}
    assert p["ISI_RAMPASI"] == ["#2A2D36", "#2F3F7E", "#3A52AE", "#4562D2", "#7C95FF"]


def test_aydinlik_palet_kagit_degerlerini_korur():
    c = tokens.palet("acik")["COLORS"]
    assert (c["bg_window"], c["bg_sidebar"], c["text_primary"], c["accent_btn"]) == ("#E6E1D6", "#FBF9F4", "#1D2230", "#2B45C9")
    assert c["ink_yazi"] == c["accent_text"] and c["accent_yazi"] == c["accent"] and c["iz"] == c["kenar_golge"]


def test_paletler_ayni_anahtarlar_ve_gecerli_hex():
    a, k = tokens.palet("acik"), tokens.palet("koyu")
    assert set(a["COLORS"]) == set(k["COLORS"]) and set(a["DURUM_YAZI"]) == set(k["DURUM_YAZI"])
    for p in (a, k):
        assert all(HEX.match(v) for v in p["COLORS"].values())
        assert all(HEX.match(v) for v in p["DURUM_YAZI"].values()) and len(p["ISI_RAMPASI"]) == 5
    a["COLORS"]["bg_window"] = "#000000"                                  # palet() kopya dondurur
    assert tokens.palet("acik")["COLORS"]["bg_window"] == "#E6E1D6"


@pytest.mark.parametrize("tema", ["acik", "koyu"])
def test_yazi_okunur_kontrastta(tema):
    p = tokens.palet(tema)
    c = p["COLORS"]
    for zemin in ("bg_window", "bg_sidebar", "fill"):
        assert _kontrast(c["text_primary"], c[zemin]) >= 7, zemin
        assert _kontrast(c["text_secondary"], c[zemin]) >= 4.5, zemin
        assert _kontrast(c["accent_yazi"], c[zemin]) >= 4.5, zemin
    for ad, renk in p["DURUM_YAZI"].items():                               # durum yazisi: kâğıt (kart) uzerinde
        assert _kontrast(renk, c["bg_sidebar"]) >= 4.5, ad
    assert _kontrast(c["ink_yazi"], c["ink"]) >= 7                         # secili cip / segment
    assert _kontrast(c["accent_text"], c["accent_btn"]) >= 4.5             # birincil dugme
    assert _kontrast(c["dolgu_yazi"], tokens.DURUM_CALISMA) >= 4.5         # yesil dolgu ustu


# ----------------------------------------------------------------------------- Ayarlar sayfasi (Qt gerekli)
def test_ayarlar_tema_secici_gecici_depoya_yazar(tmp_path):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    from ui.pages.settings_page import SettingsPage

    QApplication.instance() or QApplication([])
    db = Database(str(tmp_path / "tema.db"))
    migrate(db)
    try:
        depo = QSettings(str(tmp_path / "arayuz.ini"), QSettings.IniFormat)
        s = SettingsPage(ServiceContainer(db), arayuz_deposu=depo)
        assert [b.text() for b in s.tema_dugmeleri.values()] == ["Aydınlık", "Karanlık"]
        assert s.secili_tema() == "acik" and s.tema_notu.isHidden()
        assert s.kategori_sayfalari["genel"].isAncestorOf(s.tema_secici)
        s.tema_dugmeleri["koyu"].click()
        assert depo.value("gorunum/tema") == "koyu" and s.secili_tema() == "koyu"
        assert not s.tema_notu.isHidden() and "yeniden açınca" in s.tema_notu.text()
        assert s.degisiklik_sayisi() == 0                                   # Kaydet beklemez
        s.tema_dugmeleri["acik"].click()
        assert depo.value("gorunum/tema") == "acik" and s.tema_notu.isHidden()   # etkin tema zaten aydinlik
        depo.setValue("gorunum/tema", "koyu")
        yeni = SettingsPage(ServiceContainer(db), arayuz_deposu=depo)
        assert yeni.secili_tema() == "koyu" and not yeni.tema_notu.isHidden()
    finally:
        db.close()
