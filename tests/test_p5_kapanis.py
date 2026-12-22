"""P5: oturum sonu penceresi, gunluk kapanis, ruh hali mesaji, mikro oturum birlestirme (tmp DB, offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta, timezone

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.kapanis_servisi import DESTEK_MESAJI, KapanisServisi, destek_mesaji
from services.oturum_meta_servisi import OturumMetaServisi
from ui.dialogs import oturum_sonu as os_mod
from ui.dialogs.kapanis_dialog import KapanisDialog, kapanis_al
from ui.dialogs.oturum_sonu import OturumSonuDialog, YanlislikDialog, oturum_sonu_al

TZ = timezone(timedelta(hours=3))
GUN = "2026-12-01"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "p5.db"))
    migrate(db)
    c = ServiceContainer(db)
    c.clock.set_fake(datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    kimya = c.courses.create("Kimya", "#35C987", work_minutes=40)
    mat = c.courses.create("Matematik", "#4DC8C0", work_minutes=25)
    meta = OturumMetaServisi(db, c.courses, c.clock)
    kap = KapanisServisi(db, c.settings, c.clock, c.courses)
    yield db, c, kimya, mat, meta, kap
    db.close()


def _oturum(db, ders_id, bas, net_sn, gun=GUN):
    b = datetime.fromisoformat(f"{gun}T{bas}")
    e = b + timedelta(seconds=net_sn)
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES(?,?,?,?)",
                    (ders_id, b.isoformat() + "+03:00", e.isoformat() + "+03:00", net_sn))
        return cur.lastrowid


# ------------------------------------------------------------------ oturum sonu servisi
def test_oturum_sonu_kaydi_ve_not(ortam):
    db, c, kimya, mat, meta, kap = ortam
    sid = _oturum(db, kimya["id"], "10:00:00", 1500)
    meta.niyet_kaydet(sid, "mol", 25)
    r = meta.oturum_sonu_kaydet(sid, odak_puani=9, sonuc="yarim", not_metni="  zorlandim  ")
    assert r["odak_puani"] == 5 and r["sonuc"] == "yarim" and r["konu"] == "mol"       # niyet bozulmadi, odak 1-5'e sinirli
    assert meta.oturum_notu(sid) == "zorlandim"
    meta.oturum_sonu_kaydet(sid, not_metni="")                                          # bos not eskisini silmez
    assert meta.oturum_notu(sid) == "zorlandim"
    meta.oturum_sonu_kaydet(sid, yoksay=True)
    assert meta.get(sid)["yoksay"] == 1 and meta.get(sid)["odak_puani"] == 5
    assert db.fetch_one("SELECT COUNT(*) AS n FROM work_sessions")["n"] == 1


# ------------------------------------------------------------------ oturum sonu penceresi
def test_dialog_tiklama_ve_kaydet(app):
    d = OturumSonuDialog("Kimya", 1500)
    d.odak_dugmeleri[4].click()
    d.sonuc_dugmeleri["takildim"].click()
    d.not_alani.setText("  integral  ")
    d.btn_kaydet.click()
    assert d.sonuc == {"odak": 4, "sonuc": "takildim", "not": "integral"}


def test_dialog_atla_ve_klavye(app):
    d = OturumSonuDialog("Kimya", 1500)
    d.show()
    QTest.keyClick(d, Qt.Key_Escape)                      # Esc = Atla
    assert d.sonuc is None and not d.isVisible()

    d = OturumSonuDialog("Kimya", 1500)
    d.show()
    QTest.keyClick(d, Qt.Key_3)                           # 3 tusu odak secer
    d.sonuc_dugmeleri["bitti"].click()
    QTest.keyClick(d, Qt.Key_Return)                      # Enter = Kaydet
    assert d.sonuc == {"odak": 3, "sonuc": "bitti", "not": ""}


def _sahte(monkeypatch, sinif, islem):
    monkeypatch.setattr(sinif, "exec", lambda self: (islem(self), 1)[1])


def test_kisa_oturum_yanlislikla_evet_yoksay(app, ortam, monkeypatch):
    db, c, kimya, mat, meta, kap = ortam
    sid = _oturum(db, kimya["id"], "10:00:00", 20)
    _sahte(monkeypatch, YanlislikDialog, lambda d: d.btn_evet.click())
    cagrildi = []
    _sahte(monkeypatch, OturumSonuDialog, lambda d: cagrildi.append(1))
    r = oturum_sonu_al(None, {"id": sid, "ders_adi": "Kimya", "net_sn": 20}, meta, c.settings)
    assert r == {"yoksay": True} and not cagrildi
    assert meta.get(sid)["yoksay"] == 1
    assert db.fetch_one("SELECT COUNT(*) AS n FROM work_sessions WHERE id=?", (sid,))["n"] == 1   # kayit silinmedi


def test_kisa_oturum_hayir_normal_akis(app, ortam, monkeypatch):
    db, c, kimya, mat, meta, kap = ortam
    sid = _oturum(db, kimya["id"], "10:00:00", 30)
    _sahte(monkeypatch, YanlislikDialog, lambda d: d.btn_hayir.click())

    def doldur(d):
        d.odak_dugmeleri[2].click()
        d.btn_kaydet.click()
    _sahte(monkeypatch, OturumSonuDialog, doldur)
    r = oturum_sonu_al(None, {"id": sid, "ders_adi": "Kimya", "net_sn": 30}, meta, c.settings)
    assert r["odak"] == 2
    m = meta.get(sid)
    assert m["odak_puani"] == 2 and m["yoksay"] == 0


def test_uzun_oturum_atla_ve_ayar_kapali(app, ortam, monkeypatch):
    db, c, kimya, mat, meta, kap = ortam
    sid = _oturum(db, kimya["id"], "10:00:00", 1200)
    _sahte(monkeypatch, YanlislikDialog, lambda d: pytest.fail("kisa degil"))
    _sahte(monkeypatch, OturumSonuDialog, lambda d: d.btn_atla.click())
    assert oturum_sonu_al(None, {"id": sid, "net_sn": 1200}, meta, c.settings) is None
    assert meta.get(sid) is None                          # atlayinca hicbir sey yazilmaz
    c.settings.set("oturum.sonu_sor", False)
    _sahte(monkeypatch, OturumSonuDialog, lambda d: pytest.fail("ayar kapali"))
    assert oturum_sonu_al(None, {"id": sid, "net_sn": 1200}, meta, c.settings) is None


# ------------------------------------------------------------------ kapanis servisi
def _gun_kur(db, c, kimya, mat, meta):
    s1 = _oturum(db, kimya["id"], "10:00:00", 1500)
    meta.niyet_kaydet(s1, "mol", 25)
    meta.oturum_sonu_kaydet(s1, odak_puani=4, sonuc="bitti")
    s2 = _oturum(db, mat["id"], "12:00:00", 1500)
    meta.niyet_kaydet(s2, "limit", 25)
    meta.oturum_sonu_kaydet(s2, sonuc="yarim")
    s3 = _oturum(db, mat["id"], "14:00:00", 1500)
    meta.niyet_kaydet(s3, "turev", 25)
    meta.oturum_sonu_kaydet(s3, sonuc="takildim")
    s4 = _oturum(db, kimya["id"], "16:00:00", 20)
    meta.niyet_kaydet(s4, "yanlis", 5)
    meta.oturum_sonu_kaydet(s4, yoksay=True)
    _oturum(db, kimya["id"], "02:00:00", 600, gun="2026-12-02")      # ertesi takvim gunu 02:00 = ayni mantiksal gun
    _oturum(db, kimya["id"], "05:00:00", 600, gun="2026-12-02")      # baska mantiksal gun


def test_gunun_konulari_ve_secenekler(ortam):
    db, c, kimya, mat, meta, kap = ortam
    _gun_kur(db, c, kimya, mat, meta)
    k = kap.gunun_konulari(GUN)
    etiketler = [o["etiket"] for o in k]
    assert "Kimya · mol" in etiketler and "Matematik · limit" in etiketler
    assert not any("yanlis" in e for e in etiketler)               # yoksayilan alinmaz
    s = kap.secenekler(GUN)
    assert s["bitti"] == ["Kimya · mol"] and s["yarim"] == ["Matematik · limit"] and s["zor"] == ["Matematik · turev"]
    assert "Matematik · limit" in kap.yarin_secenekleri(GUN)


def test_kapanis_kaydet_daily_notes_ve_general_note(ortam):
    db, c, kimya, mat, meta, kap = ortam
    c.daily_log.repo.upsert_notes(GUN, {"general_note": "benim notum", "learned": "eski satir"})
    r = kap.kapanis_kaydet(GUN, bitti=["Kimya · mol"], yarim=["Matematik · limit"], zor=["Matematik · turev"],
                           zor_metin="isaret", yarin="Kimya · asit", ruh_hali=4)
    n = c.daily_log.repo.get_notes(GUN)
    assert n["general_note"] == "benim notum"                       # ezilmedi
    assert n["learned"] == "eski satir\nKimya · mol"                # eski korunur, yeni eklenir
    assert n["incomplete"] == "Matematik · limit"
    assert n["difficulties"] == "Matematik · turev\nisaret"
    assert n["tomorrow_plan"] == "Kimya · asit"
    assert r["kotu_gun"] is False and r["destek_mesaji"] is None
    kap.kapanis_kaydet(GUN, bitti=["Kimya · mol"])                  # ayni secim tekrar: cogalmaz
    assert c.daily_log.repo.get_notes(GUN)["learned"] == "eski satir\nKimya · mol"
    assert kap.kapanis_yapildi_mi(GUN) and not kap.kapanis_yapildi_mi("2026-11-30")
    assert kap.gun_ozeti(GUN)["ruh_hali"] == 4 and kap.gun_ozeti(GUN)["kotu_gun"] == 0


def test_bos_kapanis_daily_notes_acmaz(ortam):
    db, c, kimya, mat, meta, kap = ortam
    kap.kapanis_kaydet(GUN)
    assert c.daily_log.repo.get_notes(GUN)["exists"] is False
    assert kap.kapanis_yapildi_mi(GUN)


def test_dusuk_ruh_hali_destek_ve_cekirdek(ortam):
    db, c, kimya, mat, meta, kap = ortam
    assert destek_mesaji(4) is None and destek_mesaji(None) is None
    r = kap.kapanis_kaydet(GUN, ruh_hali=2)
    assert r["kotu_gun"] and r["destek_mesaji"] == DESTEK_MESAJI and r["cekirdek_teklifi"]
    assert "30 dakika" in DESTEK_MESAJI and DESTEK_MESAJI != DESTEK_MESAJI.upper()
    assert kap.gun_ozeti(GUN)["kotu_gun"] == 1 and kap.yarin_hedef_onerisi(GUN) is None
    assert kap.yarin_cekirdek_kabul(GUN) == 30       # cekirdek hedeften (eskiden sabit 20)
    assert kap.yarin_hedef_onerisi(GUN) == 30
    kap.kapanis_kaydet(GUN)                                          # sonraki kayit ruh halini/oneriyi silmez
    assert kap.gun_ozeti(GUN)["ruh_hali"] == 2 and kap.yarin_hedef_onerisi(GUN) == 30


def test_hatirlatma_zamani(ortam):
    db, c, kimya, mat, meta, kap = ortam
    _oturum(db, kimya["id"], "10:00:00", 1500)
    t = lambda s: datetime.fromisoformat(f"2026-12-01T{s}")
    assert not kap.hatirlatma_zamani_mi(t("23:29:00"))
    assert kap.hatirlatma_zamani_mi(t("23:30:00"))
    assert kap.hatirlatma_zamani_mi(datetime.fromisoformat("2026-12-02T00:40:00"))   # gece yarisi sonrasi hala ayni gun
    assert not kap.hatirlatma_zamani_mi(datetime.fromisoformat("2026-12-02T05:00:00"))   # yeni mantiksal gun, calisma yok
    kap.hatirlatildi_isaretle(GUN)
    assert not kap.hatirlatma_zamani_mi(t("23:45:00"))                       # ayni gun tekrar yok
    kap2 = KapanisServisi(db, c.settings, c.clock, c.courses)
    c.settings.set("kapanis.son_hatirlatma", "")
    assert kap2.hatirlatma_zamani_mi(t("23:45:00"))
    kap2.kapanis_kaydet(GUN)
    assert not kap2.hatirlatma_zamani_mi(t("23:45:00"))                      # kapanis yapildi
    c.settings.set("kapanis.saat", "21:00")
    assert kap.kapanis_saati() == (21, 0)


def test_hatirlatma_calisma_yoksa_yok(ortam):
    db, c, kimya, mat, meta, kap = ortam
    assert not kap.hatirlatma_zamani_mi(datetime.fromisoformat("2026-12-01T23:50:00"))


# ------------------------------------------------------------------ bloklar
def test_bloklar_birlestirme(ortam):
    db, c, kimya, mat, meta, kap = ortam
    a = _oturum(db, kimya["id"], "10:00:00", 600)        # 10:00-10:10
    b = _oturum(db, kimya["id"], "10:11:00", 5)          # arasi 50 sn, yoksay -> birlesir
    meta.oturum_sonu_kaydet(b, yoksay=True)
    d = _oturum(db, kimya["id"], "10:11:30", 300)        # arasi ~25 sn -> birlesir
    e = _oturum(db, kimya["id"], "10:30:00", 600)        # arasi > 2 dk -> yeni blok
    f = _oturum(db, mat["id"], "10:41:00", 600)          # baska ders
    g = _oturum(db, mat["id"], "11:00:00", 8)            # yalniz yoksay: blok sayilmaz
    meta.oturum_sonu_kaydet(g, yoksay=True)
    bl = kap.bloklar(GUN)
    assert [x["oturum_idleri"] for x in bl] == [[a, b, d], [e], [f]]
    assert bl[0]["net_sn"] == 905 and bl[0]["oturum_sayisi"] == 3
    assert bl[0]["baslangic"].startswith("2026-12-01T10:00") and bl[0]["bitis"].startswith("2026-12-01T10:16")
    assert kap.bloklar("2026-11-20") == []
    assert len(kap.bloklar(GUN, ara_sn=1800)) == 2                  # esik ayarlanabilir (e ile birlesir)


# ------------------------------------------------------------------ kapanis penceresi
def test_kapanis_dialog_normal_gun(app, ortam):
    db, c, kimya, mat, meta, kap = ortam
    _gun_kur(db, c, kimya, mat, meta)
    d = KapanisDialog(kap, GUN)
    assert [b.text() for b in d.bitti_dugmeleri] == ["Kimya · mol"]
    d.bitti_dugmeleri[0].click()
    d.yarim_dugmeleri[0].click()
    d.zor_metin.setText("turev isaretleri")
    d.yarin_dugmeleri[0].click()
    d.ruh_dugmeleri[4].click()
    d.btn_kaydet.click()
    assert d.sonuc["kotu_gun"] is False and d.sonuc["cekirdek_kabul"] is False
    n = c.daily_log.repo.get_notes(GUN)
    assert n["learned"] == "Kimya · mol" and n["incomplete"] == "Matematik · limit"
    assert n["difficulties"] == "turev isaretleri" and n["tomorrow_plan"]
    assert kap.kapanis_yapildi_mi(GUN)


def test_kapanis_dialog_kotu_gun_cekirdek_kabul(app, ortam):
    db, c, kimya, mat, meta, kap = ortam
    d = KapanisDialog(kap, GUN)
    d.ruh_dugmeleri[1].click()
    d.btn_kaydet.click()
    assert d.sayfalar.currentIndex() == 1 and d.destek_etiketi.text() == DESTEK_MESAJI
    assert d.btn_cekirdek.text() == "Yarın 30 dk ile başla"
    d.btn_cekirdek.click()
    assert d.sonuc["cekirdek_kabul"] is True and kap.yarin_hedef_onerisi(GUN) == 30


def test_kapanis_dialog_atla_ve_hayir(app, ortam):
    db, c, kimya, mat, meta, kap = ortam
    d = KapanisDialog(kap, GUN)
    d.show()
    QTest.keyClick(d, Qt.Key_Escape)
    assert d.sonuc is None and not kap.kapanis_yapildi_mi(GUN)
    d = KapanisDialog(kap, GUN)
    d.ruh_dugmeleri[2].click()
    d.btn_kaydet.click()
    d.btn_hayir.click()
    assert d.sonuc["cekirdek_kabul"] is False and kap.yarin_hedef_onerisi(GUN) is None


def test_kapanis_al_giris(app, ortam, monkeypatch):
    db, c, kimya, mat, meta, kap = ortam
    monkeypatch.setattr(KapanisDialog, "exec", lambda self: (self.ruh_dugmeleri[5].click(), self.btn_kaydet.click(), 1)[2])
    r = kapanis_al(None, kap, GUN)
    assert r["kotu_gun"] is False and kap.gun_ozeti(GUN)["ruh_hali"] == 5


def test_ekran_goruntuleri(app, ortam):
    """Gorsel kontrol icin PNG uretir (yalniz QT_P5_EKRAN ortam degiskeni verilirse)."""
    hedef = os.environ.get("QT_P5_EKRAN")
    if not hedef:
        pytest.skip("ekran goruntusu istenmedi")
    from ui.theme import apply_theme
    apply_theme(app)
    db, c, kimya, mat, meta, kap = ortam
    _gun_kur(db, c, kimya, mat, meta)
    os.makedirs(hedef, exist_ok=True)
    d = OturumSonuDialog("Kimya", 1500)
    d.odak_dugmeleri[4].setChecked(True)
    d.sonuc_dugmeleri["bitti"].setChecked(True)
    d.show(); app.processEvents(); d.grab().save(os.path.join(hedef, "p5_oturum_sonu.png"))
    y = YanlislikDialog()
    y.show(); app.processEvents(); y.grab().save(os.path.join(hedef, "p5_yanlislikla.png"))
    k = KapanisDialog(kap, GUN)
    k.bitti_dugmeleri[0].setChecked(True)
    k.ruh_dugmeleri[3].setChecked(True)
    k.resize(540, 640)
    k.show(); app.processEvents(); k.grab().save(os.path.join(hedef, "p5_kapanis.png"))
    k.ruh_dugmeleri[1].click(); k.btn_kaydet.click(); app.processEvents()
    k.grab().save(os.path.join(hedef, "p5_kapanis_destek.png"))
