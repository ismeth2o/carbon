"""Dalga 2 entegrasyonu: P3 hedef seridi + kilit, P5 oturum sonu / 23:30 kapanis / bloklar, P6 oneri karti, P8 kamera
ozeti - ana pencereye baglantilar."""
import os
from datetime import date, datetime, timedelta, timezone

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
from PySide6.QtWidgets import QApplication, QMessageBox

from core import olay_yolu as oy
from core.clock import Clock
from database.db import Database
from database.migrations import migrate
from services.container import ServiceContainer
from services.kapanis_servisi import KapanisServisi
from ui.dialogs import kapanis_dialog, niyet_dialog, oturum_sonu
from ui.main_window import MainWindow
from ui.pages.main_page import MainPage

TZ = timezone(timedelta(hours=3))
ANA = "Ana Menü"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _temiz(monkeypatch):
    for ad in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, ad, staticmethod(lambda *a, **k: QMessageBox.Yes))
    oy.varsayilan().temizle()
    yield
    oy.varsayilan().temizle()


def _servisler(tmp_path, saat=datetime(2026, 12, 1, 10, 0, 0, tzinfo=TZ)):
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(saat)
    s = ServiceContainer(db, clock)
    kim = s.courses.create("Kimya", "#38bdf8")
    mat = s.courses.create("Matematik", "#f59e0b")
    s.breaks.add_earned(0, 900, reason="work")
    s._dersler = {"kimya": kim["id"] if isinstance(kim, dict) else kim, "mat": mat["id"] if isinstance(mat, dict) else mat}
    return s


@pytest.fixture
def pencere(tmp_path, app):
    s = _servisler(tmp_path)
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    w.show()
    yield w
    w.close()


def _ana(w):
    return w.pages[ANA]


def _oturum_ekle(s, ders_id, bas, sn, yoksay=None):
    """Bitmis oturum kaydi (net_seconds dolu)."""
    bit = bas + timedelta(seconds=sn)
    cur = s.db.conn.execute("INSERT INTO work_sessions(course_id, started_at, ended_at, net_seconds) VALUES (?,?,?,?)",
                            (ders_id, bas.isoformat(), bit.isoformat(), sn))
    sid = cur.lastrowid
    if yoksay is not None:
        s.db.conn.execute("INSERT INTO oturum_meta(session_id, yoksay) VALUES (?,?)", (sid, int(yoksay)))
    s.db.conn.commit()
    return sid


# ----------------------------------------------------------------------------- P3 hedef seridi + P6 oneri karti
def test_ust_yuva_hedef_seridi_ve_oneri_karti_sirasi(pencere):
    from ui.pages.ana.hedef_seridi import HedefSeridi
    from ui.pages.ana.oneri_karti import OneriKarti
    ana = _ana(pencere)
    assert isinstance(ana.hedef_seridi, HedefSeridi) and isinstance(ana.oneri_karti, OneriKarti)
    assert ana._ust_ogeler[:1] == [ana.hedef_seridi]                          # serit ust yuvada
    assert ana.oneri_karti not in ana._ust_ogeler                             # oneri ayri serit degil:
    assert ana._ders_alti_ogeler == [ana.oneri_karti]                          # ders secicinin altinda tek satir
    assert ana.hedef_seridi.isVisible() and ana.oneri_karti.isVisible()
    assert ana.hedef_seridi.lbl_baslik.text().startswith("Bugünkü hedef")


def test_tek_hedef_gosterimi_eski_widgetlar_gizli_ama_var(pencere):
    ana = _ana(pencere)
    for w in (ana.lbl_hedef_baslik, ana.t_val, ana.t_hint, ana.progress):
        assert w.isHidden()                       # silinmedi, gizlendi
    ana._update_summary_data()                    # eski kod yazmaya devam edebilir
    assert ana.t_hint.text().startswith(" / ")


def test_tek_basina_mainpage_eski_duzende(tmp_path, app):
    s = _servisler(tmp_path)
    page = MainPage(s)
    page.timer.stop()
    assert page.hedef_seridi is None and page.oneri_karti is None and page._ust_ogeler == []
    assert not page.t_val.isHidden() and not page.progress.isHidden()


def test_hedef_seridi_kilitle_ayni_hedef_servisi(pencere):
    ana = _ana(pencere)
    from ui.pages.program_mola_kilidi import _servis
    assert ana.hedef_seridi.servis is _servis(ana).hedef


def test_oneri_karti_baslat_dersi_secer_ve_niyeti_sureyle_baslatir(pencere, monkeypatch):
    ana = _ana(pencere)
    s = pencere.services
    cagrilar = []

    def kanca(parent, ders, servis, settings, sure_dk=None):
        cagrilar.append((ders["id"], sure_dk))
        return {"konu": "mol", "hedef_dk": sure_dk, "eger_ise": None, "hizli": False}
    monkeypatch.setattr(niyet_dialog, "niyet_al", kanca)
    hedef_ders = s._dersler["mat"]
    ana.current_course_id = s._dersler["kimya"]
    ana.oneri_karti._oneri = {"ders_id": hedef_ders, "ad": "Matematik", "sure_dk": 20, "gerekce": "x", "renk": None}
    ana.oneri_karti.btn_baslat.click()
    assert cagrilar == [(hedef_ders, 20)]
    assert ana.active_session and ana.active_session["course_id"] == hedef_ders
    assert ana.course_combo.currentData() == hedef_ders
    assert s.oturum_meta.get(ana.active_session["id"])["hedef_dk"] == 20
    assert ana._oneri_sure_dk is None             # bir sonraki normal Baslat'a sizmaz


def test_oneri_sureli_niyet_penceresi_oneri_secenegini_secer(app):
    dlg = niyet_dialog.NiyetDialog("Kimya", [], 20, None, "Öneri")
    assert dlg.secili_sure() == 20
    assert any(b.text() == "Öneri (20 dk)" for b in dlg.sure_dugmeleri.values())


def test_normal_baslat_sure_gecirmez(pencere, monkeypatch):
    cagrilar = []
    monkeypatch.setattr(niyet_dialog, "niyet_al", lambda p, d, sv, st: cagrilar.append(d) or None)
    _ana(pencere)._start_session()
    assert len(cagrilar) == 1 and _ana(pencere).active_session


def test_oneri_baslat_molada_hicbir_sey_yapmaz(pencere, monkeypatch):
    ana = _ana(pencere)
    ana._start_session()
    ana._use_break()
    assert ana._break_mode
    sid = ana.active_session["id"]
    ana.oneri_ile_baslat(pencere.services._dersler["mat"], 20)
    assert ana.active_session["id"] == sid and ana._break_mode


# ----------------------------------------------------------------------------- P5 oturum sonu
def test_durdur_sonrasi_oturum_sonu_cagrilir(pencere, monkeypatch):
    ana = _ana(pencere)
    gelen = []

    def sahte(parent, oturum, servis, settings):
        kayit = pencere.services.db.fetch_one("SELECT ended_at, net_seconds FROM work_sessions WHERE id=?",
                                              (oturum["id"],))
        gelen.append((oturum, servis, settings, kayit["ended_at"] is not None))
        return None
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", sahte)
    yenilenen = []
    monkeypatch.setattr(ana.oneri_karti, "yenile", lambda *a: yenilenen.append("kart"))
    ana._start_session()
    sid = ana.active_session["id"]
    pencere.services.clock.advance(120)            # net sure servis saatinden hesaplanir
    ana._stop_session()
    assert len(gelen) == 1
    oturum, servis, settings, kayit_kapali = gelen[0]
    assert oturum["id"] == sid and oturum["ders_adi"] == "Kimya" and oturum["net_sn"] >= 119
    assert servis is pencere.services.oturum_meta and settings is pencere.services.settings
    assert kayit_kapali                             # oturum kaydi bittikten SONRA
    assert yenilenen == ["kart"]


def test_molada_durdur_oturumu_bitirir_oturum_sonu_sorar(pencere, monkeypatch):
    """Mola surerken Durdur oturumu bitirir (calisma kendiliginden surmez) ve oturum sonu sorulur; derse
    donmenin yolu Devam'dir."""
    ana = _ana(pencere)
    gelen = []
    monkeypatch.setattr(oturum_sonu, "oturum_sonu_al", lambda *a, **k: gelen.append(a))
    ana._start_session()
    sid = ana.active_session["id"]
    pencere.services.clock.advance(600)
    ana._use_break()
    assert ana._break_mode
    ana._stop_session()
    assert not ana.active_session and len(gelen) == 1
    assert pencere.services.work.sessions.get(sid)["ended_at"] is not None


def test_kisa_oturum_yanlislikla_yoksay_yazar(pencere, monkeypatch):
    ana = _ana(pencere)
    monkeypatch.setattr(oturum_sonu.YanlislikDialog, "exec", lambda self: (self._evet(), 1)[1])
    ana._start_session()
    sid = ana.active_session["id"]
    ana._stop_session()
    assert pencere.services.oturum_meta.get(sid)["yoksay"] == 1


def test_oturum_sonu_ayari_kapaliysa_pencere_yok(pencere, monkeypatch):
    acilan = []
    monkeypatch.setattr(oturum_sonu.OturumSonuDialog, "exec", lambda self: acilan.append(1) or 0)
    monkeypatch.setattr(oturum_sonu.YanlislikDialog, "exec", lambda self: acilan.append(1) or 0)
    pencere.services.settings.set("oturum.sonu_sor", False)
    ana = _ana(pencere)
    ana._start_session()
    ana._stop_session()
    assert acilan == []


# ----------------------------------------------------------------------------- P5 23:30 kapanis
def _kapanis_ortami(tmp_path, app, saat):
    s = _servisler(tmp_path, saat)
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 1800)
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    return w


def test_kapanis_hatirlatmasi_2330_sonrasi_bir_kez(tmp_path, app, monkeypatch):
    w = _kapanis_ortami(tmp_path, app, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    acilan = []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda parent, servis, gun=None: acilan.append(servis) or None)
    w.kapanis_kontrol()
    w.kapanis_kontrol()
    assert len(acilan) == 1 and isinstance(acilan[0], KapanisServisi)
    assert w._kapanis_zamani.interval() == 60000 and w._kapanis_zamani.isActive()
    w.close()


def test_kapanis_2330_oncesi_acilmaz(tmp_path, app, monkeypatch):
    w = _kapanis_ortami(tmp_path, app, datetime(2026, 12, 1, 22, 0, tzinfo=TZ))
    acilan = []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda *a, **k: acilan.append(1))
    w.kapanis_kontrol()
    assert acilan == []
    w.close()


def test_kapanis_oturum_surerken_ertelenir(tmp_path, app, monkeypatch):
    w = _kapanis_ortami(tmp_path, app, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    acilan = []
    monkeypatch.setattr(kapanis_dialog, "kapanis_al", lambda *a, **k: acilan.append(1))
    w.pages[ANA]._start_session()
    w.kapanis_kontrol()
    assert acilan == []
    w.pages[ANA]._stop_session()
    w.kapanis_kontrol()
    assert acilan == [1]
    w.close()


# ----------------------------------------------------------------------------- P3 <- P5: yarin 20 dk
def test_kapanista_yarin_20_dk_ertesi_gun_hedefi_kucultur(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 10, 0, tzinfo=TZ))
    s.settings.set("hedef.cekirdek_dk", 15)
    from services.program_servisi import ProgramServisi
    hs = ProgramServisi.servislerden(s).hedef
    once = hs.hesapla(date(2026, 12, 2))["etkin_dk"]
    assert once > 20
    KapanisServisi.servislerden(s).yarin_cekirdek_kabul("2026-12-01", 20)
    assert hs.etkin_hedef() == 20
    ozet = hs.hedef_ozeti()
    assert ozet["hedef_dk"] == 20 and ozet["kucultuldu_dk"] == 20


def test_yarin_onerisi_cekirdegin_altina_inmez_ve_onceki_gune_uygulanmaz(tmp_path, app):
    s = _servisler(tmp_path, datetime(2026, 12, 2, 10, 0, tzinfo=TZ))
    from services.program_servisi import ProgramServisi
    hs = ProgramServisi.servislerden(s).hedef
    KapanisServisi.servislerden(s).yarin_cekirdek_kabul("2026-12-01", 20)
    assert hs.etkin_hedef() == 30                          # cekirdek 30 dk: hedefi_kucult kurali
    KapanisServisi.servislerden(s).yarin_cekirdek_kabul("2026-11-29", 20)   # baska gunun onerisi bugune uygulanmaz
    r = s.db.conn.execute("SELECT kucultuldu_dk FROM hedef_gecmisi WHERE tarih='2026-11-30'").fetchone()
    assert r is None


def test_kapanis_kartinda_yarin_20_dk_kabulu_uctan_uca(tmp_path, app, monkeypatch):
    s = _servisler(tmp_path, datetime(2026, 12, 1, 23, 40, tzinfo=TZ))
    s.settings.set("hedef.cekirdek_dk", 15)
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 1, 15, 0, tzinfo=TZ), 1800)
    w = MainWindow(s)
    w.pages[ANA].timer.stop()
    monkeypatch.setattr(kapanis_dialog.KapanisDialog, "exec", lambda self: (
        self.ruh_dugmeleri[1].click(), self.btn_kaydet.click(), self.btn_cekirdek.click(), 1)[3])
    sonuc = w.kapanis_kontrol()
    assert sonuc and sonuc["cekirdek_kabul"]
    s.clock.set_fake(datetime(2026, 12, 2, 9, 0, tzinfo=TZ))
    ozet = w.pages[ANA].hedef_yenile()
    # teklif artik cekirdek hedeften uretilir (8b): cekirdek 15 -> "Yarın 15 dk"; eskiden sabit 20 idi
    assert ozet["tarih"] == "2026-12-02" and ozet["hedef_dk"] == 15
    assert w.pages[ANA].hedef_seridi.lbl_baslik.text() == "Bugünkü hedef: 15 dk"
    w.close()


# ----------------------------------------------------------------------------- kilit/serit yenileme
def test_seviye_degisince_kilit_ve_serit_yenilenir(pencere, monkeypatch):
    import ui.pages.program_mola_kilidi as K
    ana = _ana(pencere)
    cagri = []
    monkeypatch.setattr(K, "mola_dugmesini_guncelle", lambda sayfa, ayarlar=None: cagri.append(("kilit", sayfa)))
    monkeypatch.setattr(ana, "hedef_yenile", lambda: cagri.append(("serit", ana)))
    oy.yayinla(oy.SEVIYE_DEGISTI, {"onceki": "orta", "yeni": "siki"})
    assert ("kilit", ana) in cagri and ("serit", ana) in cagri


def test_seviye_penceresi_seviye_degisti_yayinlar(app, monkeypatch):
    import ui.pages.program_dialoglari as D

    class _Dlg:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return D.QDialog.Accepted

        def secilen(self):
            return "siki"

    class _Ayar(dict):
        def value(self, k, v=None):
            return self.get(k, v)

        def setValue(self, k, v):
            self[k] = v

    class _Sayfa:
        _ayarlar = _Ayar({"program/zorlama_seviyesi": "orta"})

        def zorlama_seviyesi(self):
            return self._ayarlar.value("program/zorlama_seviyesi", "orta")

        def yenile(self):
            pass
    monkeypatch.setattr(D, "SecenekDialog", _Dlg)
    gelen = []
    oy.abone_ol(oy.SEVIYE_DEGISTI, gelen.append)
    D.seviye_degistir_ac(_Sayfa())
    assert [(g["onceki"], g["yeni"]) for g in gelen] == [("orta", "siki")]


def test_hedef_kuculunce_kilit_yenilenir_ve_olay_gider(pencere, monkeypatch):
    import ui.pages.main_page as MP
    ana = _ana(pencere)
    cagri = []
    monkeypatch.setattr(MP, "_program_mola_dugmesi", lambda sayfa: cagri.append(sayfa))
    gelen = []
    oy.abone_ol(oy.HEDEF_GUNCELLENDI, gelen.append)
    hedef = ana.hedef_seridi.ozet["hedef_dk"]
    assert hedef > 40
    ana.hedef_seridi.hedefi_kucult(40)
    assert cagri == [ana]
    assert gelen and gelen[-1]["neden"] == "kucultuldu" and gelen[-1]["hedef_dk"] == 40


def test_periyodik_denetim_seridi_tazeler(pencere):
    ana = _ana(pencere)
    s = pencere.services
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 1, 8, 0, tzinfo=TZ), 1500)
    pencere._periyodik_denetim()
    assert ana.hedef_seridi.ozet["yapilan_dk"] == 25
    assert pencere._hedef_zamani.interval() == 10000


# ----------------------------------------------------------------------------- P8 kamera ozeti
def test_kamera_ozeti_oturuma_bagli(pencere):
    s = pencere.services
    assert getattr(s.notifications, "_ozet_bagli", False)
    ana = _ana(pencere)
    ana._start_session()
    s.notifications.kamera_olayi_say("phone_seen")
    s.notifications.kamera_olayi_say("phone_seen")
    ana._stop_session()
    ozetler = [n for n in s.notifications.list_all() if n["notif_type"] == "camera_ozet"]
    assert len(ozetler) == 1 and "2 telefon" in ozetler[0]["message"]


# ----------------------------------------------------------------------------- P5 bloklar -> istatistik
def test_istatistik_blok_sayisi_ve_medyan_yoksay_haric(tmp_path, app):
    s = _servisler(tmp_path)
    k, m = s._dersler["kimya"], s._dersler["mat"]
    g = datetime(2026, 12, 1, 9, 0, tzinfo=TZ)
    _oturum_ekle(s, k, g, 600)                                         # blok 1 ...
    _oturum_ekle(s, k, g + timedelta(seconds=660), 900)                # ... ara 60 sn: ayni blok (1500 sn)
    _oturum_ekle(s, m, g + timedelta(hours=1), 30, yoksay=1)           # yalniz yoksay: sayilmaz
    _oturum_ekle(s, m, g + timedelta(hours=2), 1200)                   # blok 2
    ozet = s.stats.get_summary("2026-12-01", "2026-12-01")
    assert ozet["blok_sayisi"] == 2 and ozet["medyan_blok_saniye"] == (1500 + 1200) // 2
    assert ozet["total_seconds"] == 600 + 900 + 1200                     # yoksay toplamda da yok
    b = s.stats.get_block_stats("2026-12-01", "2026-12-01")
    assert sorted(b["blok_sureleri"]) == [1200, 1500] and b["ham_oturum_sayisi"] == 3


def test_istatistik_sayfasi_blok_metni(tmp_path, app):
    from ui.pages.stats_page import StatsPage
    s = _servisler(tmp_path)
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 1, 9, 0, tzinfo=TZ), 1500)
    p = StatsPage(s)
    p._set_range("today")
    p._refresh()
    assert "1 blok, medyan 25 dk" in p.card_total["sub"].text()


def test_istatistik_gun_gezgini_gecmis_gunu_gosterir(tmp_path, app):
    from datetime import date
    from ui.pages.stats_page import StatsPage, gun_etiketi, gun_gezgini_basligi
    s = _servisler(tmp_path, saat=datetime(2026, 12, 3, 10, 0, 0, tzinfo=TZ))
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 1, 9, 0, tzinfo=TZ), 1500)
    p = StatsPage(s)
    p._set_range("today")
    assert p._get_date_range() == ("2026-12-03", "2026-12-03")
    assert not p.gun_gezgini.isHidden() and p.lbl_alt_baslik.isHidden()
    assert not p.btn_gun_ileri.isEnabled()                              # bugunden ileri gidilmez
    p._gun_kaydir(-1)
    assert p._get_date_range() == ("2026-12-02", "2026-12-02")
    assert p.btn_gun_tarih.text() == "2 Aral\u0131k 2026 \u00b7 D\u00fcn"
    assert p._donem_adi == "D\u00fcn"                                   # grafik alt basligi "Bugun" demez
    assert p.btn_gun_ileri.isEnabled()                                  # gecmisten bugune donulebilir
    p.gun_sec(date(2026, 12, 1))
    assert p._get_date_range() == ("2026-12-01", "2026-12-01")
    assert p._donem_adi == "Sal\u0131"                                  # 1 Aralik 2026 Sali
    assert p.card_total["value"].text() == "25 dk"
    assert "1 blok" in p.card_total["sub"].text()
    p.gun_sec(date(2026, 12, 9))                                        # ileri tarih = bugun
    assert p._get_date_range() == ("2026-12-03", "2026-12-03")
    p.gun_sec(date(2026, 12, 1))
    p._set_range("7d")                                                  # baska donem secimi gunu sifirlar
    assert p._secili_gun is None and p.gun_gezgini.isHidden() and not p.lbl_alt_baslik.isHidden()
    assert gun_gezgini_basligi(date(2026, 11, 30), date(2026, 12, 3)) == "30 Kas\u0131m 2026 \u00b7 Pazartesi"
    assert gun_gezgini_basligi(date(2026, 11, 26), date(2026, 12, 3)) == "26 Kas\u0131m 2026"
    assert gun_etiketi(date(2026, 11, 26), date(2026, 12, 3)) == "26 Kas 2026"


def test_istatistik_acikken_yeni_oturum_gelince_kendiliginden_tazelenir(tmp_path, app):
    from datetime import date
    from ui.pages.stats_page import StatsPage
    s = _servisler(tmp_path, saat=datetime(2026, 12, 3, 10, 0, 0, tzinfo=TZ))
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 3, 8, 0, tzinfo=TZ), 1500)
    p = StatsPage(s)
    p._set_range("today")
    p.show()
    app.processEvents()
    assert p._tazeleme_zamanlayici.isActive() and p.card_total["value"].text() == "25 dk"
    p._degistiyse_tazele()                                              # degisiklik yok: ayni kalir
    assert p.card_total["value"].text() == "25 dk"
    _oturum_ekle(s, s._dersler["kimya"], datetime(2026, 12, 3, 9, 0, tzinfo=TZ), 1200)   # or. telefondan geldi
    p._degistiyse_tazele()
    assert p.card_total["value"].text() == "45 dk"
    p.gun_sec(date(2026, 12, 1))
    p.hide()                                                            # sayfadan cikis: secili gun sifirlanir
    assert p._secili_gun is None and not p._tazeleme_zamanlayici.isActive()


# ----------------------------------------------------------------------------- sema + conftest
def test_gun_ozeti_ek_semada_ve_migrate_kurar(tmp_path):
    from database.ekler import EK_SEMALAR
    from database.ekler.gun_ozeti import SEMA
    assert SEMA in EK_SEMALAR
    db = Database(str(tmp_path / "x.db"))
    migrate(db)
    adlar = {r[0] for r in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"gun_ozeti", "oturum_notu"} <= adlar
    db.close()


def test_conftest_dialoglari_kapatir(app):
    from ui.dialogs.kapanis_dialog import KapanisDialog
    from ui.dialogs.oturum_sonu import OturumSonuDialog, YanlislikDialog
    assert OturumSonuDialog().exec() == 0 and YanlislikDialog().exec() == 0
    assert KapanisDialog.exec(object()) == 0


def test_varsayilan_ayarlar(tmp_path):
    s = _servisler(tmp_path)
    assert s.settings.get("oturum.sonu_sor") is True
    assert s.settings.get("kapanis.saat") == "23:30" and s.settings.get("kapanis.hatirlat") is True
