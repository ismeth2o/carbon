"""Tur 8: oturum durum makinesi + kamera davranisi (Qt'siz).

- (a) Kimse yokken ya da telefon eldeyken sure sayilmaz: iki kamera bayragi birlikte; ihtiyac molasi kisi yokken
  bitince calisma kendiliginden surmez.
- (b) Elle (ya da uyku / acilista) duraklatilan oturum kamera yuzunden kendiliginden devam etmez.
- (c) Kamera goruntu vermezse kullaniciya soylenir (services/kamera_goruntu.GoruntuBekcisi, denetci cikis kodu).
- (d) Eksik model internetten indirilmez (takipkamera/model_yukleme.py).
- Baslatma engelleri: molada / ayni ders zaten suruyor (cift tik) / silinmis ders; WorkService silinmis derse oturum
  acmaz.
Gercek derslik.db'ye dokunulmaz; DB gereken yerde tmp_path.
"""
import os
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest

from core import oturum_makinesi as om
from services import kamera_goruntu as kg

KOK = pathlib.Path(__file__).resolve().parent.parent
KAMERA = KOK / "takipkamera"
TZ = timezone(timedelta(hours=3))


class Saat:
    def __init__(self):
        self.t = datetime(2026, 12, 16, 10, tzinfo=TZ).timestamp()
        self.m = 100.0

    def ilerle(self, sn):
        self.t += sn
        self.m += sn

    def dt(self):
        return datetime.fromtimestamp(self.t, TZ)


def _makine():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    m.durum.ders_id = 1
    m.baslat({"id": 7, "course_id": 1})
    m.yenile()
    return m, s


def _duz(etkiler):
    """Grup'lari acarak duz etki listesi."""
    out = []
    for e in etkiler or ():
        if isinstance(e, om.Grup):
            out += _duz(e.etkiler)
        else:
            out.append(e)
    return out


def _resume_var(etkiler):
    return any(isinstance(e, om.WorkResume) for e in _duz(etkiler))


def _uygula_durum(etkiler, durum):
    for e in _duz(etkiler):
        if isinstance(e, om.DurumAyarla):
            for k, v in e.alanlar.items():
                setattr(durum, k, v)


# ============================================================== (b) elle duraklatma
def test_elle_duraklatilan_oturum_telefon_gidince_devam_etmez():
    m, _ = _makine()
    _uygula_durum(m.duraklat(), m.durum)
    assert m.durum.duraklatildi and m.durum.elle_duraklatti
    assert not _resume_var(m.kamera("phone_seen"))
    assert not _resume_var(m.kamera("phone_gone"))
    assert m.durum.duraklatildi


def test_elle_duraklatilan_oturum_kisi_donunce_devam_etmez():
    m, _ = _makine()
    _uygula_durum(m.duraklat(), m.durum)
    m.kamera("person_lost")
    assert not _resume_var(m.kamera("person_seen"))
    assert m.durum.duraklatildi


def test_kamera_duraklatip_sonra_elle_duraklatinca_kamera_surdurmez():
    m, _ = _makine()
    m.kamera("phone_seen")
    assert m.durum.telefon_duraklatti
    _uygula_durum(m.duraklat(), m.durum)          # kullanici da duraklatti: bayrak elle duraklatmaya devredilir
    assert not _resume_var(m.kamera("phone_gone"))
    assert m.durum.duraklatildi


def test_devam_sonrasi_kamera_normal_calisir():
    m, _ = _makine()
    _uygula_durum(m.duraklat(), m.durum)
    _uygula_durum(m.devam(), m.durum)
    assert not m.durum.duraklatildi and not m.durum.elle_duraklatti
    m.kamera("phone_seen")
    assert m.durum.duraklatildi
    assert _resume_var(m.kamera("phone_gone"))
    assert not m.durum.duraklatildi


def test_uykudan_sonra_duraklatilan_oturum_kamerayla_devam_etmez():
    m, s = _makine()
    s.ilerle(1)
    m.yenile()
    s.ilerle(600)                                  # uyku (iki yenileme arasi buyuk bosluk)
    m.yenile()
    assert m.durum.duraklatildi
    m.kamera("phone_seen")
    assert not _resume_var(m.kamera("phone_gone"))


def test_acilista_duraklatilmis_oturum_kamerayla_devam_etmez():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    m.geri_yukle({"mod": om.CALISMA, "oturum_id": 7, "guncelleme_ts": s.t - 30}, {"id": 7, "course_id": 1})
    assert m.durum.duraklatildi
    m.kamera("person_lost")
    assert not _resume_var(m.kamera("person_seen"))


# ============================================================== (a) kimse yok / telefon elde
def test_telefon_gitti_ama_kisi_yoksa_sure_sayilmaz():
    m, s = _makine()
    m.kamera("phone_seen")
    m.kamera("person_lost")
    assert not _resume_var(m.kamera("phone_gone"))
    assert m.durum.duraklatildi
    g = m.durum.gecen_sn
    s.ilerle(120)
    m.yenile()
    assert m.durum.gecen_sn == g                   # kimse yokken sayac artmaz
    assert _resume_var(m.kamera("person_seen"))   # kisi donunce kamera surdurur
    assert not m.durum.duraklatildi


def test_kisi_geldi_ama_telefon_eldeyse_sure_sayilmaz():
    m, _ = _makine()
    m.kamera("person_lost")
    m.kamera("phone_seen")
    assert not _resume_var(m.kamera("person_seen"))
    assert m.durum.duraklatildi and m.durum.telefon_duraklatti
    assert _resume_var(m.kamera("phone_gone"))


def test_ihtiyac_molasi_kisi_yokken_bitince_calisma_kendiliginden_surmez():
    m, s = _makine()
    m._ihtiyac_basladi(77, 1)
    m.kamera("person_lost")                        # kisi masadan kalkti
    e = []
    for _ in range(om.IHTIYAC_SURE_SN + 5):        # uygulama acik: zamanlayici yeniler (bosluk = uyku sayilir)
        s.ilerle(1)
        e += m.yenile()
    assert not m.durum.ihtiyac_modu
    assert not _resume_var(e)
    assert m.durum.duraklatildi
    assert any(isinstance(x, om.EtiketGuncelle) and x.metin == om.KAMERA_KISI_METNI for x in _duz(e))
    g = m.durum.gecen_sn
    s.ilerle(60)
    m.yenile()
    assert m.durum.gecen_sn == g
    assert _resume_var(m.kamera("person_seen"))


def test_ihtiyac_molasi_kamera_bayragi_yokken_bitince_devam_beklenir():
    """Kamera kapali (ya da kisiyi hic kaybetmedi): varlik kaniti yok, calisma yalniz Devam'la surer."""
    m, s = _makine()
    m._ihtiyac_basladi(77, 1)
    e = []
    for _ in range(om.IHTIYAC_SURE_SN + 5):
        s.ilerle(1)
        e += m.yenile()
    assert not _resume_var(e)
    assert m.durum.duraklatildi and m.durum.elle_duraklatti
    assert not _resume_var(m.kamera("person_seen"))
    assert _resume_var(m.devam())


def test_altin_iz_kamera_sirasi_ayni():
    """p0 karakterizasyon s_kamera sirasinin bayraklari (eski davranis) korunur."""
    m, _ = _makine()
    beklenen = {"phone_seen": (True, True, False), "phone_gone": (False, False, False),
                "person_lost": (True, False, True), "person_seen": (False, False, False)}
    for tur in ("phone_seen", "phone_gone", "person_lost", "person_seen", "phone_gone", "person_seen"):
        m.kamera(tur)
        d = m.durum
        assert (d.duraklatildi, d.telefon_duraklatti, d.kisi_duraklatti) == beklenen[tur], tur


def test_oturumsuz_kamera_bayragi_baslatinca_temizlenir():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    m.kamera("person_lost")
    _uygula_durum(m.baslat({"id": 1, "course_id": 1}), m.durum)
    assert not (m.durum.kisi_duraklatti or m.durum.telefon_duraklatti or m.durum.duraklatildi)
    m.kamera("phone_seen")
    assert _resume_var(m.kamera("phone_gone"))


# ============================================================== baslatma engelleri
def test_baslatma_engeli():
    s = Saat()
    m = om.OturumMakinesi(saat=s.dt, monoton=lambda: s.m)
    assert m.baslatma_engeli(1, True) is None
    assert m.baslatma_engeli(1, False) == "ders_yok"
    m.baslat({"id": 7, "course_id": 1})
    assert m.baslatma_engeli(1, True) == "ayni_ders"          # cift tik yeni oturum acmaz
    assert m.baslatma_engeli(2, True) is None                 # baska derse gecis
    m.durum.mola_modu = True
    assert m.baslatma_engeli(2, True) == "molada"
    m.durum.mola_modu = False
    m.durum.asim_aktif = True
    assert m.baslatma_engeli(2, True) == "molada"


def test_silinmis_derse_oturum_acilmaz(tmp_path):
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    db = Database(str(tmp_path / "t.db"))
    migrate(db)
    s = ServiceContainer(db)
    c = s.courses.create("Mat", "#3366ff")
    cid = c["id"] if isinstance(c, dict) else c
    s.courses.delete(cid)
    with pytest.raises(ValueError):
        s.work.start(cid)
    assert s.work.get_active() is None
    db.close()


# ============================================================== (c) goruntu yok -> mesaj
class Mono:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_bekci_calisiyor_ama_kare_yoksa_bir_kez_uyarir():
    t = Mono()
    b = kg.GoruntuBekcisi(saat=t)
    assert b.denetle(0, kg.BASLIYOR) is None
    t.t = 5
    assert b.denetle(0, kg.CALISIYOR) is None
    t.t = 5 + kg.CALISIYOR_ILK_KARE_SN
    assert b.denetle(0, kg.CALISIYOR) == "goruntu_yok"
    t.t += 1
    assert b.denetle(0, kg.CALISIYOR) is None                 # tekrar tekrar uyarmaz
    t.t += 1
    assert b.denetle(1, kg.CALISIYOR) == "duzeldi"


def test_bekci_modeller_cok_uzun_yuklenirse_de_uyarir():
    t = Mono()
    b = kg.GoruntuBekcisi(saat=t)
    t.t = kg.ILK_KARE_SN - 1
    assert b.denetle(0, kg.BASLIYOR) is None
    t.t = kg.ILK_KARE_SN
    assert b.denetle(0, kg.BASLIYOR) == "goruntu_yok"


def test_bekci_kareler_kesilince_uyarir_normal_akista_sessiz():
    t = Mono()
    b = kg.GoruntuBekcisi(saat=t)
    for i in range(1, 50):
        t.t = i * 0.1
        assert b.denetle(i, kg.CALISIYOR) is None
    t.t += kg.KESINTI_SN
    assert b.denetle(49, kg.CALISIYOR) == "kesildi"
    assert kg.METINLER["kesildi"]


def test_bitis_metinleri():
    assert kg.bitis_metni(4) == kg.METINLER["kod_goruntu_yok"]
    assert kg.bitis_metni(0) == kg.METINLER["kendiliginden"]
    assert kg.bitis_metni(3) is None


def test_kare_okuyucu_son_sira():
    sys.path.insert(0, str(KAMERA))
    try:
        np = pytest.importorskip("numpy")
        import kare_paylasim as kp
        o = kp.KareOkuyucu()
        try:
            assert o.son_sira() == 0
            y = kp.KareYazici(o.ad)
            y.yaz(np.zeros((4, 4, 3), dtype=np.uint8))
            assert o.son_sira() == 1
            y.kapat()
        finally:
            o.kapat()
    finally:
        sys.path.remove(str(KAMERA))


# ============================================================== (d) model indirilmez
@pytest.fixture
def my(monkeypatch):
    monkeypatch.syspath_prepend(str(KAMERA))
    sys.modules.pop("model_yukleme", None)
    import model_yukleme
    yield model_yukleme
    sys.modules.pop("model_yukleme", None)


def test_eksik_model_yukleyiciye_hic_verilmez(my, tmp_path, capsys):
    cagrilar = []
    assert my.yolo_yukle("yolo11x.pt", yukleyici=cagrilar.append, klasorler=[str(tmp_path)]) is None
    assert cagrilar == []
    assert "indirilmez" in capsys.readouterr().out
    assert my.yolo_yukle(str(tmp_path / "yok.pt"), yukleyici=cagrilar.append) is None
    assert my.yolo_yukle("https://ornek.invalid/yolo11x.pt", yukleyici=cagrilar.append) is None
    assert cagrilar == []


def test_yerel_model_mutlak_yolla_yuklenir(my, tmp_path):
    (tmp_path / "ozel_model.pt").write_bytes(b"x")              # bilinen listede yok: ozeti denetlenmez, yuklenir
    cagrilar = []
    my.yolo_yukle("ozel_model.pt", yukleyici=lambda y: cagrilar.append(y) or "model", klasorler=[str(tmp_path)])
    assert cagrilar == [str(tmp_path / "ozel_model.pt")]


def test_ultralytics_cevrimdisi_ortamla_yuklenir(my, tmp_path, monkeypatch):
    for ad in my.CEVRIMDISI_ORTAM:
        monkeypatch.delenv(ad, raising=False)
    (tmp_path / "m.pt").write_bytes(b"x")
    monkeypatch.setitem(sys.modules, "ultralytics", None)      # kurulu degil gibi: ImportError
    assert my.yolo_yukle(str(tmp_path / "m.pt")) is None
    assert os.environ["YOLO_OFFLINE"] == "True" and os.environ["YOLO_AUTOINSTALL"] == "False"


# ============================================================== dersler sayfasi: suren oturumun dersi silinmez
def test_suren_oturumun_dersi_kullanimda_sayilir(tmp_path):
    from database.db import Database
    from database.ekler.aktif_durum import AktifDurumDeposu
    from database.migrations import migrate
    from services.container import ServiceContainer
    from services.course_service import ders_kullanimda
    db = Database(str(tmp_path / "k.db"))
    migrate(db)
    s = ServiceContainer(db)
    ids = []
    for ad in ("Mat", "Fiz"):
        c = s.courses.create(ad, "#3366ff")
        ids.append(c["id"] if isinstance(c, dict) else c)
    mat, fiz = ids
    assert not ders_kullanimda(s, mat)
    o = s.work.start(mat)
    assert ders_kullanimda(s, mat) and not ders_kullanimda(s, fiz)
    s.work.stop(o["id"])
    assert not ders_kullanimda(s, mat)
    AktifDurumDeposu(db).yaz({"mod": om.MOLA, "ders_id": fiz, "oturum_id": None, "bitis_ts": 1.0,
                              "planlanan_sn": 60, "ihtiyac_kaydi": None, "bekleyen_iade": 0, "guncelleme_ts": 1.0})
    assert ders_kullanimda(s, fiz)                    # dersi olan mola/asim suruyor
    db.close()


# ============================================================== Gemini incelemesi (20 Aralik) dogrulanan kucuk hatalar
def test_uykudan_sonra_durum_degisimi_de_oturumu_surdurmez():
    m, s = _makine()
    s.ilerle(1)
    m.yenile()
    s.ilerle(600)                                  # uyku
    m.yenile()
    assert m.durum.duraklatildi and m.durum.elle_duraklatti
    assert not _resume_var(m.kamera("person_seen"))


def test_mola_halkasi_planlanan_sureye_gore():
    m, _ = _makine()
    m.durum.planlanan_sn = 900                     # 15 dk mola: yarisinda halka %50 (eskiden %100'de takiliydi)
    assert m._mola_yuzdesi(450) == 50
    assert m._mola_yuzdesi(900) == 100
    m.durum.planlanan_sn = 0                       # planlanan yoksa eski 5 dk payi
    assert m._mola_yuzdesi(150) == 50
    assert m._mola_yuzdesi(-5) == 0


def test_ayni_bildirim_5_sn_sonra_yeniden_olusur(tmp_path):
    from core.clock import Clock
    from database.db import Database
    from database.migrations import migrate
    from services.container import ServiceContainer
    from datetime import datetime, timedelta, timezone
    db = Database(str(tmp_path / "b.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(datetime(2026, 12, 1, 10, 0, tzinfo=timezone(timedelta(hours=3))))
    s = ServiceContainer(db, clock)
    assert s.notifications.create("odak", "reminder", "Odak", "x", ref_id=7) is not None
    assert s.notifications.create("odak", "reminder", "Odak", "x", ref_id=7) is None      # 5 sn icinde: tekrar yok
    clock.advance(60)
    assert s.notifications.create("odak", "reminder", "Odak", "x", ref_id=7) is not None  # eskiden gun boyu yutuluyordu
