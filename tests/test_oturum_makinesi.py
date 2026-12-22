"""core/oturum_makinesi birim testleri (Qt'siz): gecis tablosu, yan etkiler ve MolaAsimServisi ile uygulama.

Sahte servisler cagri kaydi tutar; DB ve Qt kullanilmaz."""
import subprocess
import sys
import pathlib

import pytest

from core import oturum_makinesi as om
from core.oturum_makinesi import OturumMakinesi
from services.mola_asim_servisi import MolaAsimServisi
from services.kamera_koprusu import KameraKoprusu

KOK = pathlib.Path(__file__).resolve().parent.parent


# ----------------------------------------------------------------------------- sahte servisler
class _Breaks:
    def __init__(self, c):
        self.c = c
        self.bakiye = 900
        self.kullanilan = 0
        self.hata = False

    def balance(self, cid):
        return self.bakiye

    def use(self, cid, sn, reason=None):
        self.c.append(("breaks", "use", sn, reason))
        self.bakiye -= sn

    def add_earned(self, cid, sn, reason=None):
        if self.hata:
            raise RuntimeError("db")
        self.c.append(("breaks", "add_earned", sn, reason))
        self.bakiye += sn

    def need_break_count_today(self):
        return self.kullanilan

    def log_need_break(self, cid, sn):
        self.kullanilan += 1
        self.c.append(("breaks", "log_need_break", cid, sn))
        return 77

    def set_need_break_used(self, rid, sn):
        self.c.append(("breaks", "set_need_break_used", rid, sn))


class _Work:
    def __init__(self, c):
        self.c = c

    def pause(self, sid):
        self.c.append(("work", "pause", sid))

    def resume(self, sid):
        self.c.append(("work", "resume", sid))

    def stop(self, sid):
        self.c.append(("work", "stop", sid))


class _Penalties:
    def __init__(self, c):
        self.c = c

    def apply_unauthorized_break(self, cid, sn, ref_event_id=None, ayar_ts=None):
        self.c.append(("penalties", "apply", cid, sn, ref_event_id))


class _Settings:
    def __init__(self, d=None):
        self.d = d or {}

    def get(self, k, v=None):
        return self.d.get(k, v)


class _Servisler:
    def __init__(self):
        self.cagrilar = []
        self.breaks = _Breaks(self.cagrilar)
        self.work = _Work(self.cagrilar)
        self.penalties = _Penalties(self.cagrilar)
        self.settings = _Settings()


class _SahteSaat:
    """Enjekte saat: t (aware datetime); ileri(sn) ile ilerler."""
    def __init__(self):
        from datetime import datetime, timedelta, timezone
        self._td = timedelta
        self.t = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone(timedelta(hours=3)))

    def __call__(self):
        return self.t

    def ileri(self, sn):
        self.t = self.t + self._td(seconds=sn)


@pytest.fixture
def ortam():
    s = _Servisler()
    m = OturumMakinesi(saat=_SahteSaat())
    arayuz = []
    servis = MolaAsimServisi(s, m, arayuz.append)
    m.durum.ders_id = 1

    def uygula(etkiler):
        servis.uygula(etkiler)
    return s, m, servis, arayuz, uygula


def _turler(etkiler):
    return [type(e).__name__ for e in etkiler]


def _arayuz_turleri(arayuz):
    return [type(e).__name__ for e in arayuz]


# ----------------------------------------------------------------------------- saf yardimcilar
def test_sure_yaz_ve_dk_sn():
    assert om.sure_yaz(0) == "0 dk" and om.sure_yaz(-5) == "0 dk"
    assert om.sure_yaz(45) == "45 sn" and om.sure_yaz(300) == "5 dk" and om.sure_yaz(303) == "5 dk 3 sn"
    assert om.sure_yaz(3720) == "1 sa 2 dk"
    assert om.dk_sn(0) == "00:00" and om.dk_sn(300) == "05:00" and om.dk_sn(61) == "01:01"


@pytest.mark.yavas
def test_modul_qt_ve_db_kullanmaz():
    kod = ("import sys; import core.oturum_makinesi, core.gun, services.mola_asim_servisi, services.kamera_koprusu; "
           "print(any(m.startswith('PySide6') for m in sys.modules), 'sqlite3' in sys.modules)")
    cikti = subprocess.run([sys.executable, "-c", kod], cwd=str(KOK), capture_output=True, text=True).stdout.strip()
    assert cikti == "False False"


# ----------------------------------------------------------------------------- modlar ve dugmeler
@pytest.mark.parametrize("alanlar, mod", [
    ({}, om.BOS),
    ({"aktif_oturum": {"id": 1}}, om.CALISMA),
    ({"aktif_oturum": {"id": 1}, "duraklatildi": True}, om.DURAKLAMA),
    ({"mola_modu": True, "bitis_ts": 10.0}, om.MOLA),
    ({"ihtiyac_modu": True, "bitis_ts": 10.0}, om.IHTIYAC),
    ({"asim_aktif": True}, om.ASIM),
    ({"ihtiyac_modu": True, "asim_aktif": True}, om.IHTIYAC),
])
def test_mod_hesabi(alanlar, mod):
    d = om.OturumDurumu(**alanlar)
    assert d.mod == mod


@pytest.mark.parametrize("alanlar, beklenen", [
    ({}, dict(baslat=True, duraklat=False, devam=False, durdur=False, ihtiyac=True, molada=False)),
    ({"aktif_oturum": {"id": 1}}, dict(baslat=True, duraklat=True, devam=False, durdur=True, ihtiyac=True, molada=False)),
    ({"aktif_oturum": {"id": 1}, "duraklatildi": True},
     dict(baslat=True, duraklat=False, devam=True, durdur=True, ihtiyac=True, molada=False)),
    ({"mola_modu": True}, dict(baslat=False, duraklat=False, devam=True, durdur=True, ihtiyac=False, molada=True)),
    ({"ihtiyac_modu": True}, dict(baslat=False, duraklat=False, devam=True, durdur=True, ihtiyac=True, molada=True)),
    ({"asim_aktif": True}, dict(baslat=False, duraklat=False, devam=True, durdur=True, ihtiyac=True, molada=False)),
])
def test_dugme_tablosu(alanlar, beklenen):
    assert om.OturumDurumu(**alanlar).dugmeler() == beklenen


# ----------------------------------------------------------------------------- oturum
def test_baslat_duraklat_devam_durdur(ortam):
    s, m, servis, arayuz, uygula = ortam
    uygula(m.baslat({"id": 5, "course_id": 1}))
    assert m.durum.mod == om.CALISMA and m.durum.gecen_sn == 0
    assert _arayuz_turleri(arayuz) == ["CalisiyorEtiketi", "DugmeleriGuncelle", "Sinyal"]
    uygula(m.tik(3))
    assert m.durum.gecen_sn == 3
    uygula(m.duraklat())
    assert m.durum.mod == om.DURAKLAMA and ("work", "pause", 5) in s.cagrilar
    uygula(m.tik())
    assert m.durum.gecen_sn == 3                     # duraklamada sayilmaz
    uygula(m.devam())
    assert m.durum.mod == om.CALISMA and s.cagrilar[-1] == ("work", "resume", 5)
    arayuz.clear()
    uygula(m.durdur())
    assert m.durum.mod == om.BOS and ("work", "stop", 5) in s.cagrilar
    assert arayuz[-1] == om.Sinyal("oturum_bitti", {"id": 5, "course_id": 1})


def test_servis_hatasinda_durum_degismez_ve_mesaj(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    s.work.pause = lambda sid: (_ for _ in ()).throw(RuntimeError("x"))
    uygula(m.duraklat())
    assert m.durum.duraklatildi is False
    assert arayuz[-1] == om.Mesaj("uyari", "Uyarı", "Duraklatılamadı:\nx")


def test_servis_yokken_olaylar_bos(ortam):
    m = OturumMakinesi(servis_var=lambda: False)
    m.durum.ders_id = 1
    m.durum.aktif_oturum = {"id": 1}
    assert m.devam() == [] and m.duraklat() == [] and m.durdur() == []
    assert m.mola_kullan() == [om.Mesaj("uyari", "Uyarı", "Önce ders seçin.")]
    m.durum.duraklatildi = False
    assert m.tik() == [] and m.durum.gecen_sn == 0  # servis yoksa ders sayilmaz


# ----------------------------------------------------------------------------- mola, asim, iade
def test_mola_asim_devam_tek_ceza(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    uygula(m.mola_kullan())
    assert m.durum.mod == om.MOLA and m.kalan_sn() == 900 and m.durum.duraklatildi
    assert ("breaks", "use", 900, "planned_break") in s.cagrilar and ("work", "pause", 5) in s.cagrilar
    m.kalan_ayarla(1)
    uygula(m.tik())                                   # sure doldu: asim 0'dan baslar, bu tik saymaz
    assert m.durum.mod == om.ASIM and m.asim_sn() == 0 and m.durum.asim_aktif
    uygula(m.tik(4))
    assert m.asim_sn() == 4
    assert ("work", "resume", 5) not in s.cagrilar   # asimda calisma kendiliginden surmez
    uygula(m.devam())
    cezalar = [c for c in s.cagrilar if c[0] == "penalties"]
    assert len(cezalar) == 1 and cezalar[0][3] == 4 and str(cezalar[0][4]).startswith("asim:1:")   # asim kimligi
    assert m.durum.mod == om.CALISMA and m.asim_sn() == 0
    uygula(m.durdur())
    assert len([c for c in s.cagrilar if c[0] == "penalties"]) == 1


@pytest.mark.parametrize("olay", ["devam", "durdur", "sifirla"])
def test_erken_bitirilen_molada_iade(ortam, olay):
    s, m, servis, arayuz, uygula = ortam
    uygula(m.mola_kullan())
    m.kalan_ayarla(600)
    uygula(getattr(m, olay)())
    assert ("breaks", "add_earned", 600, "break_refund") in s.cagrilar
    assert m.durum.bekleyen_iade == 0 and m.kalan_sn() == 0 and m.durum.mod == om.BOS


def test_iade_yazilamazsa_bekler_sonra_bir_kez_yazilir(ortam):
    s, m, servis, arayuz, uygula = ortam
    uygula(m.mola_kullan())
    m.kalan_ayarla(600)
    s.breaks.hata = True
    uygula(m.devam())
    assert m.durum.bekleyen_iade == 600 and not m.durum.mola_modu
    s.breaks.hata = False
    for _ in range(3):
        uygula(m.iade())
        uygula(m.durdur())
    assert [c for c in s.cagrilar if c[1] == "add_earned"] == [("breaks", "add_earned", 600, "break_refund")]


def test_bakiye_yokken_mola_reddi_ve_asim_cezasi(ortam):
    s, m, servis, arayuz, uygula = ortam
    s.breaks.bakiye = 0
    m.asim_ayarla(5)
    uygula(m.mola_kullan())
    assert not m.durum.mola_modu and m.asim_sn() == 0
    assert len([c for c in s.cagrilar if c[0] == "penalties"]) == 1
    assert arayuz[-1] == om.Mesaj("uyari", "Uyarı", "Mola bakiyeniz yok (0 sn).")
    assert any(isinstance(e, om.EtiketGuncelle) and "ceza yazıldı" in e.metin for e in arayuz)


def test_mola_ve_ihtiyac_cakismaz(ortam):
    s, m, servis, arayuz, uygula = ortam
    uygula(m.mola_kullan())
    assert m.ihtiyac_kullan() == [om.Mesaj("bilgi", "Mola sürüyor",
                                           "Mola sürüyor; ihtiyaç molası mola bitince kullanılabilir.")]
    assert m.mola_kullan() == []


# ----------------------------------------------------------------------------- ihtiyac molasi
def test_ihtiyac_molasi_hak_ve_bitis(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.IHTIYAC and m.kalan_sn() == 300 and m.durum.ihtiyac_kaydi == 77
    assert om.EtiketGuncelle("IHTIYAC MOLASI (5 dk) · kalan hak: 1") in arayuz
    assert m.ihtiyac_kullan() == []                  # molada tekrar basma hak harcamaz
    m.kalan_ayarla(1)
    uygula(m.tik())
    # Bitince calisma kendiliginden surmez (yokluk calisma sayilmasin): Devam beklenir, ceza yok
    assert m.durum.mod == om.DURAKLAMA and m.durum.ihtiyac_kaydi is None and m.durum.elle_duraklatti
    assert ("work", "resume", 5) not in s.cagrilar
    assert om.EtiketGuncelle(om.IHTIYAC_BITTI_METNI) in arayuz
    uygula(m.devam())
    assert m.durum.mod == om.CALISMA and s.cagrilar[-1] == ("work", "resume", 5)
    assert not any(c[0] == "penalties" for c in s.cagrilar)


def test_ihtiyac_molasi_gunluk_hak_doldu(ortam):
    s, m, servis, arayuz, uygula = ortam
    s.breaks.kullanilan = 2
    uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.BOS
    assert arayuz[-1].baslik == "Uyarı" and "Bugünkü 2 ihtiyaç molası hakkın doldu." in arayuz[-1].metin
    s.settings.d["break.need_break_daily_quota"] = 3
    uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.IHTIYAC


def test_ihtiyac_erken_bitince_gercek_sure_yazilir(ortam):
    s, m, servis, arayuz, uygula = ortam
    uygula(m.ihtiyac_kullan())
    m.kalan_ayarla(120)
    uygula(m.durdur())
    assert ("breaks", "set_need_break_used", 77, 180) in s.cagrilar
    assert not any(c[1] == "add_earned" for c in s.cagrilar)   # ihtiyac molasi iade edilmez


def test_ihtiyac_kaydi_yazilamazsa_baslamaz(ortam):
    s, m, servis, arayuz, uygula = ortam
    s.breaks.log_need_break = lambda *a: (_ for _ in ()).throw(RuntimeError("db"))
    uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.BOS and m.durum.bitis_ts is None
    assert arayuz[-1] == om.Mesaj("kritik", "Hata", "İhtiyaç molası başlatılamadı:\ndb")


def test_asimdayken_ihtiyac_molasi_ceza_yazar(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.asim_ayarla(7)
    uygula(m.ihtiyac_kullan())
    assert m.durum.mod == om.IHTIYAC
    assert [c[3] for c in s.cagrilar if c[0] == "penalties"] == [7]


# ----------------------------------------------------------------------------- kamera ve durum dinleyicisi
def test_kamera_telefon_ve_kisi(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.durum.aktif_oturum = {"id": 5, "course_id": 1}
    k = KameraKoprusu(s, m, uygula)
    k.olay_isle("phone_seen")
    assert m.durum.duraklatildi and m.durum.telefon_duraklatti and ("work", "pause", 5) in s.cagrilar
    k.olay_isle("person_seen")                       # kisi bayragi yokken etkisiz
    assert m.durum.duraklatildi
    k.olay_isle("phone_gone")
    assert not m.durum.duraklatildi and s.cagrilar[-1] == ("work", "resume", 5)
    k.olay_isle("person_lost")
    assert m.durum.kisi_duraklatti
    m.durum.asim_aktif = True
    k.olay_isle("person_seen")
    assert m.durum.duraklatildi and not m.durum.kisi_duraklatti   # asimda surdurmez
    assert s.cagrilar[-1] == ("work", "pause", 5)


def test_kamera_olaylari_db_yoksa_sessiz(ortam):
    s, m, servis, arayuz, uygula = ortam
    s.db = None
    KameraKoprusu(s, m, uygula).olaylari_isle()      # hata vermez


# ----------------------------------------------------------------------------- sifirla
def test_sifirla_asim_cezasindan_kacilamaz(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.asim_ayarla(30)
    m.durum.gecen_sn = 99
    uygula(m.sifirla())
    assert [c[3] for c in s.cagrilar if c[0] == "penalties"] == [30]
    assert m.durum.mod == om.BOS and m.durum.gecen_sn == 0


def test_gun_sifirlandi(ortam):
    s, m, servis, arayuz, uygula = ortam
    m.durum.aktif_oturum = {"id": 5}
    uygula(m.gun_sifirlandi())
    assert m.durum.aktif_oturum is None
    assert om.EtiketGuncelle("Başlamaya hazır") in arayuz
    assert arayuz[-1] == om.Mesaj("bilgi", "Başarılı", "Bugünkü veriler sıfırlandı.")


def test_grup_hata_durumu_ve_log(ortam, caplog):
    s, m, servis, arayuz, uygula = ortam
    s.work.resume = lambda sid: (_ for _ in ()).throw(RuntimeError("yok"))
    with caplog.at_level("WARNING", logger="derstakip.oturum"):
        uygula([om.Grup([om.WorkResume(1), om.EtiketGuncelle("ulasilmaz")], log="[x]",
                        hata_durumu={"planlanan_sn": 9})])
    assert m.durum.planlanan_sn == 9 and arayuz == []
    assert "[x] yok" in caplog.text                     # hata gunluge (kayitlar/carbon.log) yazilir
