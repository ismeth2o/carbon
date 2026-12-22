"""P4: oturum basi niyet servisi, niyet penceresi, 5. dakika sorusu."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from database.db import Database
from database.ekler.oturum_meta import SEMA
from database.migrations import migrate
from services.container import ServiceContainer
from services.oturum_meta_servisi import OturumMetaServisi
from ui.dialogs.bes_dk_sorusu import BesDkSorusu
from ui.dialogs.niyet_dialog import HAZIR_EGER_ISE, NiyetDialog, niyet_al


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ortam(tmp_path):
    db = Database(str(tmp_path / "p4.db"))
    migrate(db)
    with db.cursor() as cur:
        cur.executescript(SEMA)                      # EK_SEMALAR kaydini entegrator ekleyene kadar elle
    c = ServiceContainer(db)
    ders = c.courses.create("Kimya", "#35C987", work_minutes=40)
    servis = OturumMetaServisi(db, c.courses, c.clock)
    yield db, c, ders, servis
    db.close()


def _oturum(db, ders_id):
    with db.cursor() as cur:
        cur.execute("INSERT INTO work_sessions(course_id, started_at, net_seconds) VALUES(?,?,?)",
                    (ders_id, "2026-12-01T10:00:00", 60))
        return cur.lastrowid


# ------------------------------------------------------------------ servis
def test_tablo_ve_niyet_kaydi(ortam):
    db, c, ders, servis = ortam
    sid = _oturum(db, ders["id"])
    r = servis.niyet_kaydet(sid, "  türev  ", 25, HAZIR_EGER_ISE[0])
    assert r["konu"] == "türev" and r["hedef_dk"] == 25 and r["eger_ise"] == HAZIR_EGER_ISE[0]
    assert r["yoksay"] == 0 and r["olusturma_ts"]
    assert servis.get(sid)["konu"] == "türev"
    assert servis.get(99999) is None
    # tekrar yazmak sonuc alanlarini silmez
    servis.oturum_sonu_kaydet(sid, odak_puani=4, sonuc="bitti")
    servis.niyet_kaydet(sid, "integral", 50, None)
    r = servis.get(sid)
    assert r["konu"] == "integral" and r["odak_puani"] == 4 and r["sonuc"] == "bitti" and r["eger_ise"] is None


def test_bos_konu_none_ve_sonu_iskeleti(ortam):
    db, c, ders, servis = ortam
    sid = _oturum(db, ders["id"])
    assert servis.niyet_kaydet(sid, "", None, "")["konu"] is None
    r = servis.oturum_sonu_kaydet(sid, yoksay=True)
    assert r["yoksay"] == 1 and r["odak_puani"] is None
    s2 = _oturum(db, ders["id"])                       # niyetsiz oturum icin de kayit acilir
    assert servis.oturum_sonu_kaydet(s2, sonuc="yarım")["sonuc"] == "yarım"


def test_son_konular_yeni_basta_tekrarsiz_ders_bazli(ortam):
    db, c, ders, servis = ortam
    diger = c.courses.create("Fizik", "#4DC8C0")
    for konu in ["a", "b", "a", "c", "d", "e", "f"]:
        servis.niyet_kaydet(_oturum(db, ders["id"]), konu, 25, None)
    servis.niyet_kaydet(_oturum(db, diger["id"]), "baska", 25, None)
    servis.niyet_kaydet(_oturum(db, ders["id"]), "", 25, None)
    servis.oturum_sonu_kaydet(_oturum(db, ders["id"]), yoksay=True)
    sid_y = _oturum(db, ders["id"])
    servis.niyet_kaydet(sid_y, "yanlis", 5, None)
    servis.oturum_sonu_kaydet(sid_y, yoksay=True)
    assert servis.son_konular(ders["id"]) == ["f", "e", "d", "c", "a"]
    assert servis.son_konular(ders["id"], 2) == ["f", "e"]
    assert servis.son_konular(diger["id"]) == ["baska"]


def test_ders_varsayilan_sure(ortam):
    db, c, ders, servis = ortam
    assert servis.ders_varsayilan_sure(ders["id"]) == 40
    assert servis.ders_varsayilan_sure(12345) == 60          # ayar yoksa course_service varsayilani
    assert OturumMetaServisi(db).ders_varsayilan_sure(1) == 25   # courses yoksa yedek


# ------------------------------------------------------------------ niyet penceresi
def _ac(app, **kw):
    d = NiyetDialog("Kimya", kw.get("son", []), kw.get("dk", 40))
    d.show()
    app.processEvents()
    return d


def test_varsayilan_ders_suresi_secili_ve_etiketler(app):
    d = _ac(app, dk=40)
    assert d.windowTitle() and d.secili_sure() == 40
    assert "Ders ayarı (40 dk)" in [b.text() for b in d.sure_dugmeleri.values()]
    assert [b.text() for b in d.sure_dugmeleri.values()][:3] == ["5 dk", "25 dk", "50 dk"]
    d.close()


def test_basla_dugmesi_secimleri_dondurur(app):
    d = _ac(app, son=["integral", "limit"])
    d.konu_chipleri[0].click()
    assert d.konu.text() == "integral"
    d.sure_dugmeleri[2].click()
    d.eger_dugmeleri[1].click()
    d.btn_basla.click()
    assert d.result() == d.DialogCode.Accepted
    assert d.sonuc == {"konu": "integral", "hedef_dk": 50, "eger_ise": HAZIR_EGER_ISE[1], "hizli": False}


def test_kendi_eger_ise_hazirin_yerine_gecer(app):
    d = _ac(app)
    d.eger_dugmeleri[0].click()
    d.kendi.setText("")
    QTest.keyClicks(d.kendi, "Acikirsam su icerim")      # ASCII: offscreen'de unicode tus vurusu cokebiliyor
    assert not any(b.isChecked() for b in d.eger_dugmeleri)
    d.btn_basla.click()
    assert d.sonuc["eger_ise"] == "Acikirsam su icerim"
    d2 = _ac(app)
    d2.kendi.setText("x")
    d2.eger_dugmeleri[2].click()                       # hazir secilince kendi alan temizlenir
    assert d2.kendi.text() == "" and d2.secili_eger_ise() == HAZIR_EGER_ISE[2]
    d2.eger_dugmeleri[2].click()                       # tekrar tik: secim kalkar
    assert d2.secili_eger_ise() is None
    d.close(); d2.close()


def test_bes_dk_ile_basla_konu_bos_olabilir(app):
    d = _ac(app, dk=60)
    d.sure_dugmeleri[3].click()
    d.btn_hizli.click()
    assert d.sonuc == {"konu": "", "hedef_dk": 5, "eger_ise": None, "hizli": True}


def test_atla_none_doner(app):
    d = _ac(app)
    d.konu.setText("yazdim")
    d.btn_atla.click()
    assert d.result() == d.DialogCode.Rejected and d.sonuc is None


def test_enter_basla_esc_atla(app):
    d = _ac(app)
    d.konu.setFocus()
    QTest.keyClicks(d.konu, "turev")
    QTest.keyClick(d.konu, Qt.Key_Return)
    assert d.result() == d.DialogCode.Accepted
    assert d.sonuc["konu"] == "turev" and d.sonuc["hedef_dk"] is None and d.sonuc["hizli"] is False
    d2 = _ac(app)
    QTest.keyClick(d2, Qt.Key_Escape)
    assert d2.result() == d2.DialogCode.Rejected and d2.sonuc is None


def test_basliktaki_ders_adi_ve_buyuk_harf_yok(app):
    d = _ac(app)
    from PySide6.QtWidgets import QLabel, QPushButton
    assert d.findChild(QLabel, "niyetBaslik").text() == "Kimya"
    for w in d.findChildren(QPushButton) + d.findChildren(QLabel):
        t = w.text()
        assert not (len(t) > 3 and t.isupper()), t
    d.close()


def test_varsayilan_suresiz_hedef_dk_none(app):
    d = _ac(app)
    assert d.suresiz_mi() and d.chk_suresiz.isChecked()
    assert d.sure_grup.checkedButton() is None and not d.sure_kutu.isEnabled()
    d.btn_basla.click()
    assert d.sonuc["hedef_dk"] is None


def test_sure_secilince_suresiz_kalkar_ve_sinirlar(app):
    d = _ac(app, dk=40)
    assert d.sure_kutu.minimum() == 5 and d.sure_kutu.maximum() == 300 and d.sure_kutu.singleStep() == 5
    d.sure_dugmeleri[1].click()                       # 25 dk
    assert not d.suresiz_mi() and d.sure_kutu.value() == 25 and d.sure_kutu.isEnabled()
    d.sure_kutu.setValue(999)                         # ust sinir 300
    assert d.sure_kutu.value() == 300 and d.sure_grup.checkedButton() is None
    d.btn_basla.click()
    assert d.sonuc["hedef_dk"] == 300
    d2 = _ac(app, dk=600)                             # ders suresi 300'u asarsa kutu 300'e iner
    d2.chk_suresiz.setChecked(False)
    assert d2.sure_kutu.value() == 300
    d2.chk_suresiz.setChecked(True)
    assert d2.suresiz_mi()
    d.close(); d2.close()


# ------------------------------------------------------------------ niyet_al
class _Ayar:
    def __init__(self, deger):
        self.deger = deger

    def get(self, k, d=None):
        return self.deger if k == "oturum.niyet_sor" else d


def test_ayar_kapaliyken_acilmaz(ortam, app, monkeypatch):
    db, c, ders, servis = ortam
    acildi = []
    monkeypatch.setattr(NiyetDialog, "exec", lambda self: acildi.append(1) or 0)
    assert niyet_al(None, ders, servis, _Ayar(False)) is None
    assert acildi == []
    assert niyet_al(None, ders, servis, _Ayar(True)) is None      # acilir, kullanici hicbir sey yapmadi
    assert acildi == [1]


def test_niyet_al_varsayilan_acik_ve_servisten_besler(ortam, app, monkeypatch):
    db, c, ders, servis = ortam
    servis.niyet_kaydet(_oturum(db, ders["id"]), "organik", 25, None)
    gorulen = {}

    def sahte_exec(self):
        gorulen["konular"] = [b.text() for b in self.konu_chipleri]
        gorulen["sure"] = self.secili_sure()
        self.konu.setText("yeni")
        self.btn_hizli.click()
        return 1
    monkeypatch.setattr(NiyetDialog, "exec", sahte_exec)
    r = niyet_al(None, ders, servis, c.settings)       # ayar tanimsiz -> varsayilan True
    assert gorulen == {"konular": ["organik"], "sure": 40}
    assert r["konu"] == "yeni" and r["hedef_dk"] == 5 and r["hizli"] is True


# ------------------------------------------------------------------ 5. dakika sorusu
@pytest.mark.parametrize("dugme,beklenen", [("btn_devam", "devam"), ("btn_uzat", "uzat"), ("btn_bitir", "bitir")])
def test_bes_dk_sorusu_dugmeleri(app, dugme, beklenen):
    d = BesDkSorusu()
    d.show()
    getattr(d, dugme).click()
    assert d.sonuc == beklenen and d.result() == d.DialogCode.Accepted


def test_bes_dk_sorusu_metni_ve_kapatma(app):
    d = BesDkSorusu()
    d.show()
    from PySide6.QtWidgets import QLabel
    metinler = " ".join(l.text() for l in d.findChildren(QLabel))
    assert "Güzel başladın" in metinler and "25'e uzatalım mı" in metinler
    assert d.btn_uzat.text() == "25'e uzat"
    QTest.keyClick(d, Qt.Key_Escape)
    assert d.sonuc is None
    d2 = BesDkSorusu()
    d2.show()
    QTest.keyClick(d2, Qt.Key_Return)                  # Enter = varsayilan (25'e uzat)
    assert d2.sonuc == "uzat"
