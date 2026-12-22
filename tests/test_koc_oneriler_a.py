"""Koc onerileri Paket A: hedef onerisi, ihmal edilen ders, yarim oturum, soru/dogru, deneme neti (gecici DB)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication

from database.db import Database
from database.migrations import migrate
from services.calisma_verisi_servisi import CalismaVerisiServisi, net_hesapla
from services.container import ServiceContainer

TZ = timezone(timedelta(hours=3))
BUGUN = date(2026, 12, 1)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "a.db"))
    migrate(db)
    c = ServiceContainer(db)
    c.clock.set_fake(datetime(2026, 12, 1, 12, 0, tzinfo=TZ))
    mat = c.courses.create("Matematik", "#35C987", work_minutes=40)
    kim = c.courses.create("Kimya", "#4DC8C0", work_minutes=20)
    cv = CalismaVerisiServisi.servislerden(c)
    yield db, c, mat, kim, cv
    db.close()


def _oturum(db, ders_id, gun, dk, saat="15:00:00"):
    b = datetime.fromisoformat(f"{gun.isoformat()}T{saat}")
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders_id, b.isoformat() + "+03:00", (b + timedelta(minutes=dk)).isoformat() + "+03:00", dk * 60))
        return cur.lastrowid


def test_onerilen_hedef_son_7_gun_ortalamasi(ortam):
    db, c, mat, kim, cv = ortam
    assert cv.onerilen_hedef(BUGUN) is None                       # veri yok: oneri yok
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), 100)
    _oturum(db, mat["id"], BUGUN - timedelta(days=3), 140)
    _oturum(db, mat["id"], BUGUN - timedelta(days=9), 500)        # pencere disi
    _oturum(db, mat["id"], BUGUN, 300)                            # bugun sayilmaz
    o = cv.onerilen_hedef(BUGUN)
    assert o["onerilen_dk"] == 120 and o["aktif_gun"] == 2 and "ortalaması 120 dk" in o["gerekce"]


def test_oneri_kabul_elle_hedef_ve_gizleme(ortam):
    db, c, mat, kim, cv = ortam
    for i in (1, 2):
        _oturum(db, mat["id"], BUGUN - timedelta(days=i), 90)
    assert cv.oneri_gosterilsin_mi(90, BUGUN) is None             # mevcut hedefe cok yakin
    assert cv.oneri_gosterilsin_mi(200, BUGUN)["onerilen_dk"] == 90
    bugunku = cv.hedef.etkin_hedef(BUGUN)
    assert bugunku > 90
    # oneri bugunun hedefinden dusuk: gevsetme -> bugunku hedef degismez, elle 90 sonraki gun baslangicinda gecerli
    assert cv.oneriyi_kabul_et(gun=BUGUN) == bugunku
    assert c.settings.get("hedef.mod") != "elle" and cv.hedef.elle_hedef_bekleyen()["dk"] == 90
    assert cv.oneri_gosterilsin_mi(200, BUGUN) is None            # bugun gizlendi


def test_oneri_bugunku_hedeften_yuksekse_hemen_gecerli(ortam):
    db, c, mat, kim, cv = ortam
    for i in (1, 2):
        _oturum(db, mat["id"], BUGUN - timedelta(days=i), 400)
    assert cv.hedef.etkin_hedef(BUGUN) < 400
    assert cv.oneriyi_kabul_et(gun=BUGUN) == 400
    assert c.settings.get("hedef.mod") == "elle" and c.settings.get("hedef.elle_dk") == 400
    assert cv.hedef.elle_hedef_bekleyen() is None


def test_ihmal_edilen_ders_ve_esik(ortam):
    db, c, mat, kim, cv = ortam
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), 30)
    _oturum(db, kim["id"], BUGUN - timedelta(days=4), 30)
    liste = cv.ihmal_edilenler(BUGUN)
    assert [x["ad"] for x in liste] == ["Kimya"] and liste[0]["gun"] == 4
    o = cv.ihmal_onerisi(BUGUN)
    assert o["sure_dk"] == 20 and "4 gündür" in o["metin"]
    c.settings.set("hatirlatma.ihmal_gun", 5)
    assert cv.ihmal_edilenler(BUGUN) == []
    assert cv.ihmal_onerisi(BUGUN, haric=[kim["id"]]) is None


def test_soru_dogru_dogrulama_ve_performans(ortam):
    db, c, mat, kim, cv = ortam
    sid = _oturum(db, mat["id"], BUGUN, 60)
    with pytest.raises(ValueError):
        cv.oturum_sonu_ek_kaydet(sid, soru=10, dogru=11)
    with pytest.raises(ValueError):
        cv.oturum_sonu_ek_kaydet(sid, yarim_neden="bilinmeyen")
    assert cv.oturum_ek(sid) is None                              # gecersizse hicbir sey yazilmaz
    cv.oturum_sonu_ek_kaydet(sid, yarim_neden="yoruldum", soru=30, dogru=24)
    p = cv.ders_performansi(30, BUGUN)
    assert p == [{"ders_id": mat["id"], "ad": "Matematik", "oturum": 1, "soru": 30, "dogru": 24,
                  "dogruluk_yuzde": 80, "dk": 60, "saatte_soru": 30.0}]
    assert cv.yarim_mi(10 * 60, 25) and not cv.yarim_mi(25 * 60, 25) and not cv.yarim_mi(60, None)


def test_deneme_net_ve_dogrulama(ortam):
    db, c, mat, kim, cv = ortam
    assert net_hesapla(30, 8) == 28.0
    with pytest.raises(ValueError):
        cv.deneme_ekle("2026-11-30", "TYT", {"Türkçe": (35, 10)})   # 45 > 40
    with pytest.raises(ValueError):
        cv.deneme_ekle("2026-11-30", "TYT", {"Fizik": (5, 1)})      # TYT'de yok
    d = cv.deneme_ekle("2026-11-30", "TYT", {"Türkçe": (30, 8), "Temel Matematik": (20, 4)}, ad="Deneme 1")
    assert d["toplam_net"] == 47.0 and d["dersler"][0]["ders"] == "Türkçe"
    cv.profil_kaydet(ayt_alani="sayisal")
    cv.deneme_ekle("2026-12-01", "TYT", {"Türkçe": (32, 4)})
    oz = cv.deneme_ozeti(5)
    assert oz["net_degisimi"]["TYT"] == round(31.0 - 47.0, 2) and "ad" not in oz["son_denemeler"][1]
    assert cv.deneme_ozeti(5, adlarla=True)["son_denemeler"][1]["ad"] == "Deneme 1"
    assert [a for a, _ in cv.deneme_dersleri("AYT")] == ["Matematik", "Fizik", "Kimya", "Biyoloji"]
    cv.deneme_sil(d["id"])
    assert len(cv.denemeler()) == 1


def test_durum_api_calisma_verisi_ve_ozet_anahtarlari_degismedi(ortam):
    from core.durum_api import ANAHTARLAR, DurumAPI
    db, c, mat, kim, cv = ortam
    cv.deneme_ekle("2026-11-30", "TYT", {"Türkçe": (30, 8)}, ad="Gizli ad")
    api = DurumAPI(c).izinli(["ag_erisimi"])
    v = api.calisma_verisi()
    assert v["denemeler"]["son_denemeler"][0]["toplam_net"] == 28.0
    assert "ad" not in v["denemeler"]["son_denemeler"][0]                 # serbest metin izinsiz gitmez
    assert DurumAPI(c).izinli(["kisisel_notlar"]).calisma_verisi()["denemeler"]["son_denemeler"][0]["ad"] == "Gizli ad"
    assert tuple(api.ozet()) == ANAHTARLAR
    from eklentiler.koc import baglam
    assert '"calisma_verisi"' in baglam.veri_blogu(api)


def test_gecmis_gun_hedefi_ozette(ortam):
    from core.durum_api import DurumAPI
    from eklentiler.koc.beyin_koprusu import ozet_markdown
    db, c, mat, kim, cv = ortam
    dun = BUGUN - timedelta(days=1)
    db.conn.executescript("CREATE TABLE IF NOT EXISTS hedef_gecmisi(tarih TEXT PRIMARY KEY, etkin_dk INTEGER NOT NULL, "
                          "plan_dk INTEGER NOT NULL DEFAULT 0, kucultuldu_dk INTEGER NULL) WITHOUT ROWID;")
    db.conn.execute("INSERT INTO hedef_gecmisi(tarih, etkin_dk, plan_dk) VALUES(?,?,?)", (dun.isoformat(), 150, 300))
    db.conn.commit()
    _oturum(db, mat["id"], dun, 160)
    v = DurumAPI(c).izinli([]).gun_ozeti_detay(dun)
    assert v["gun_hedefi_dk"] == 150
    md = ozet_markdown(v)
    assert "Günün hedefi 150 dk." in md and "gün hedefi tuttu" in md


def test_oturum_sonu_diyalogu_yarim_ve_soru(app, ortam, monkeypatch):
    from ui.dialogs import oturum_sonu as os_
    db, c, mat, kim, cv = ortam
    sid = _oturum(db, mat["id"], BUGUN, 10)

    def doldur(self):
        assert self.yarim and self.btn_devam is not None
        self.soru_alani.setValue(12)
        self.dogru_alani.setValue(9)
        self.neden_dugmeleri["dikkat"].setChecked(True)
        self.btn_devam.click()
        return 1
    monkeypatch.setattr(os_.OturumSonuDialog, "exec", doldur)
    s = os_.oturum_sonu_al(None, {"id": sid, "ders_adi": "Matematik", "net_sn": 600, "hedef_dk": 25},
                           c.oturum_meta, c.settings, ek_servis=cv)
    assert s["devam"] is True and s["neden"] == "dikkat"
    e = cv.oturum_ek(sid)
    assert (e["soru"], e["dogru"], e["yarim_neden"]) == (12, 9, "dikkat")


def test_oturum_sonu_hedefe_ulasan_yarim_degil(app):
    from ui.dialogs.oturum_sonu import OturumSonuDialog
    d = OturumSonuDialog("Mat", 1800, yarim=False)
    assert d.btn_devam is None and d.neden_dugmeleri == {}
    d.soru_alani.setValue(0)
    assert d.soru_dogru() == (None, None)


def test_deneme_dialogu_kaydeder(app, ortam):
    from ui.dialogs.deneme_dialog import DenemeDialog
    db, c, mat, kim, cv = ortam
    d = DenemeDialog(cv, bugun=BUGUN)
    d.alanlar["Türkçe"][0].setValue(30)
    d.alanlar["Türkçe"][1].setValue(8)
    assert "28,00" in d.lbl_net.text()
    assert d.kaydet() and d.kayit["toplam_net"] == 28.0


def test_oneri_karti_ihmal_hatirlatmasi(app, ortam):
    from services.denge_servisi import DengeServisi
    from ui.pages.ana.oneri_karti import OneriKarti
    db, c, mat, kim, cv = ortam
    _oturum(db, mat["id"], BUGUN - timedelta(days=1), 30)
    _oturum(db, kim["id"], BUGUN - timedelta(days=5), 30)
    k = OneriKarti(DengeServisi.servislerden(c), calisma=cv)
    assert k.oneri()["ad"] == "Kimya" and k.oneri()["sure_dk"] == 20 and k.oneri()["ihmal"]
    assert "5 gündür" in k.btn_baslat.toolTip()
