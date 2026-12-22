"""Koc onerileri Paket B: seri takibi + YouTube oynatma listesi RSS (ag YOK: sahte getir)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from database.db import Database
from database.migrations import migrate
from services import seri_servisi as ss
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
LISTE = "PLabcdefghij123"
BESLEME = f"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns="http://www.w3.org/2005/Atom">
 <title>Türev kampı</title>
 <entry><yt:videoId>BBBBBBBBBBB</yt:videoId><title>Gün 2</title></entry>
 <entry><yt:videoId>AAAAAAAAAAA</yt:videoId><title>Gün 1</title></entry>
</feed>""".encode("utf-8")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "b.db"))
    migrate(db)
    c = ServiceContainer(db)
    c.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    mat = c.courses.create("Matematik", "#35C987", work_minutes=40)
    yield db, c, mat, ss.SeriServisi.servislerden(c)
    db.close()


def test_liste_kimligi_yalniz_youtube():
    assert ss.liste_kimligi(f"https://www.youtube.com/playlist?list={LISTE}") == LISTE
    assert ss.liste_kimligi(f"https://youtube.com/watch?v=AAAAAAAAAAA&list={LISTE}") == LISTE
    for kotu in (f"https://evil.com/playlist?list={LISTE}", f"https://u:p@www.youtube.com/playlist?list={LISTE}",
                 f"ftp://www.youtube.com/playlist?list={LISTE}", "https://www.youtube.com/playlist?list=x'; --",
                 "https://www.youtube.com.evil.com/playlist?list=" + LISTE):
        assert ss.liste_kimligi(kotu) is None
    assert ss.besleme_adresi(LISTE) == f"https://www.youtube.com/feeds/videos.xml?playlist_id={LISTE}"


def test_besleme_ayristir_ve_entity_reddi():
    v = ss.besleme_ayristir(BESLEME)
    assert v["baslik"] == "Türev kampı" and [x["baslik"] for x in v["videolar"]] == ["Gün 1", "Gün 2"]
    for kotu in (b'<!DOCTYPE x [<!ENTITY a "b">]><feed/>', b"<feed><!ENTITY x></feed>"):
        with pytest.raises(ss.ListeHatasi):
            ss.besleme_ayristir(kotu)


def test_listeyi_cek_istek_adresi_ve_hata():
    gorulen = []

    def getir(url):
        gorulen.append(url)
        return BESLEME
    r = ss.listeyi_cek(f"https://www.youtube.com/playlist?list={LISTE}&x=<script>", getir=getir)
    assert r["durum"] == "tamam" and r["sayi"] == 2
    assert gorulen == [f"https://www.youtube.com/feeds/videos.xml?playlist_id={LISTE}"]   # kimlikten kurulur

    def bozuk(url):
        raise OSError("ag yok")
    assert ss.listeyi_cek(f"https://www.youtube.com/playlist?list={LISTE}", getir=bozuk)["durum"] == "hata"
    assert ss.listeyi_cek("https://example.com/x", getir=getir)["durum"] == "hata"


def test_varsayilan_getir_yabanci_adresi_reddeder():
    for url in ("http://www.youtube.com/feeds/videos.xml", "https://example.com/feeds"):
        with pytest.raises(ss.ListeHatasi):
            ss.varsayilan_getir(url)


def test_seri_ekle_tamamla_ilerleme(ortam):
    db, c, mat, s = ortam
    with pytest.raises(ValueError):
        s.ekle("", 10)
    with pytest.raises(ValueError):
        s.ekle("X", 5, son_tamamlanan=6)
    with pytest.raises(ValueError):
        s.ekle("X", 5, link="javascript:alert(1)")
    seri = s.ekle("Türev kampı", 2, ders_id=mat["id"], birim="video",
                  videolar=ss.besleme_ayristir(BESLEME)["videolar"])
    assert seri["sonraki"] == "Gün 1" and s.soru_metni(seri) == "Türev kampı: Video 1 bitti mi?"
    seri = s.tamamla(seri["id"])
    assert seri["son_tamamlanan"] == 1 and seri["sonraki"] == "Gün 2"
    seri = s.tamamla(seri["id"])
    seri = s.tamamla(seri["id"])
    assert seri["son_tamamlanan"] == 2 and seri["bitti"]               # toplami asmaz
    assert s.ilerleme_metni(seri) == "Türev kampı: Video 2/2"
    s.arsivle(seri["id"])
    assert s.seriler() == [] and s.seri(seri["id"]) is not None          # kayit silinmez


def test_koc_verisinde_seri_ad_yalniz_izinle(ortam):
    from core.durum_api import DurumAPI
    db, c, mat, s = ortam
    s.ekle("Gizli program", 20, ders_id=mat["id"], son_tamamlanan=13, link="https://www.youtube.com/x")
    v = DurumAPI(c).izinli([]).calisma_verisi()["seriler"]
    assert v == [{"ders": "Matematik", "birim": "gun", "tamamlanan": 13, "toplam": 20, "baslangic": None}]
    v2 = DurumAPI(c).izinli(["kisisel_notlar"]).calisma_verisi()["seriler"][0]
    assert v2["ad"] == "Gizli program" and v2["link"] == "https://www.youtube.com/x"


def test_seri_dialogu_listeden_doldurur(app, ortam):
    from ui.seri_ayarlari import SeriBolumu, SeriDialog
    db, c, mat, s = ortam
    d = SeriDialog(s, [(mat["id"], "Matematik")], getir=lambda url: BESLEME)
    d.link.setText(f"https://www.youtube.com/playlist?list={LISTE}")
    assert d.listeden_doldur()["durum"] == "tamam"
    assert d.toplam.value() == 2 and d.ad.text() == "Türev kampı" and d.birim.currentData() == "video"
    assert d.kaydet() and d.kayit["sonraki"] == "Gün 1"
    b = SeriBolumu(c)
    assert b.liste.count() == 1 and "Video 0/2" in b.liste.item(0).text()


def test_oturum_sonunda_seri_sorusu(app, ortam, monkeypatch):
    from ui.pages import main_page
    db, c, mat, s = ortam
    seri = s.ekle("Program", 20, ders_id=mat["id"], son_tamamlanan=13)
    sorulan = []
    monkeypatch.setattr(main_page, "seri_sorusu", lambda p, m: sorulan.append(m) or True)
    sayfa = main_page.MainPage.__new__(main_page.MainPage)
    sayfa.services = c
    sayfa._seri_sor(mat["id"])
    assert sorulan == ["Program: Gün 14 bitti mi?"] and s.seri(seri["id"])["son_tamamlanan"] == 14
