"""Regresyon: mola bittikten sonra 'Mola Kullan' tekrar aktif olur ve yeni mola baslar.

Kok neden: _update_buttons molada btn_mola'yi kapatiyordu; program kilidi yalniz KENDI kapattigini
geri actigi icin dugme mola bitince kapali kaliyordu.
"""
import pytest
from sayac_yardimci import tik

pytest.importorskip("PySide6")   # Qt yoksa modul atlanir (toplama hatasi degil)
import ui.pages.program_mola_kilidi as K
from tests.test_mola_iade_ek import app, ortam  # noqa: F401  (fixture)


def _bitir(page, yol):
    if yol == "devam":
        page._break_remaining = 600
        page._resume_session()
    elif yol == "durdur":
        page._break_remaining = 600
        page._stop_session()
    elif yol == "sure_doldu":
        page._break_remaining = 1
        tik(page)
        tik(page)  # asim sayiyor
        page._resume_session()
    elif yol == "sure_doldu_durdur":
        page._break_remaining = 1
        tik(page)
        page._stop_session()
    elif yol == "temizle":
        page._break_remaining = 600
        page._reset_current_timer()
    elif yol == "temizle_sure_doldu":
        page._break_remaining = 1
        tik(page)
        page._reset_current_timer()


YOLLAR = ["devam", "durdur", "sure_doldu", "sure_doldu_durdur", "temizle", "temizle_sure_doldu"]


@pytest.mark.parametrize("yol", YOLLAR)
def test_mola_bitince_dugme_acilir_ve_ikinci_mola_baslar(ortam, yol):
    s, page = ortam
    page._use_break()
    assert page._break_mode and not page.btn_mola.isEnabled()
    _bitir(page, yol)
    assert not page._break_mode and not page._need_break_mode and page._break_overdue == 0
    assert page.btn_mola.isEnabled()
    # ikinci mola gercekten baslar
    s.breaks.add_earned(0, 900, reason="work")
    bal = s.breaks.balance(0)
    assert bal > 0
    page._use_break()
    assert page._break_mode and page._break_remaining == bal
    assert not page.btn_mola.isEnabled()


def test_ihtiyac_molasi_sonrasi_normal_mola_kullanilabilir(ortam):
    s, page = ortam
    page._use_need_break()
    assert not page.btn_mola.isEnabled()
    page._resume_session()
    assert page.btn_mola.isEnabled()
    page._use_break()
    assert page._break_mode and s.breaks.balance(0) == 0


def test_ihtiyac_molasi_dolunca_dugme_acilir(ortam):
    s, page = ortam
    page._use_need_break()
    page._break_remaining = 1
    tik(page)
    assert not page._need_break_mode
    assert page.btn_mola.isEnabled()


def test_ikinci_molada_kullanilan_sure_artar(ortam):
    s, page = ortam
    page._use_break()
    page._break_remaining = 600
    page._resume_session()          # 5 dk kullanildi
    s.breaks.add_earned(0, 900, reason="work")
    page._use_break()               # 600 + 900 = 1500 dusulur
    page._break_remaining = 0
    tik(page)
    page._resume_session()
    page._update_summary_data()
    # bugun net kullanim: 300 + 1500 = 1800 sn = 30 dk
    assert page.sum_break.value.text() == "30 dk"
    from ui.pages.breaks_page import BreaksPage
    bp = BreaksPage(s)
    bp.combo.clear()
    bp.combo.addItem("Genel", 0)
    bp._refresh()
    assert bp.card_used.value_label.text() == "30 dk"


@pytest.mark.parametrize("kilitli", [False, True])
def test_program_kilidi_ile_birlikte(ortam, monkeypatch, kilitli):
    s, page = ortam
    monkeypatch.setattr(K, "kilit_durumu", lambda sayfa, ayarlar=None: (
        {"kilitli": True, "kalan_sn": 600, "uyari": False} if kilitli else None))
    page._update_buttons()
    assert page.btn_mola.isEnabled() is (not kilitli)
    if kilitli:
        return
    page._use_break()
    page._break_remaining = 600
    page._resume_session()
    assert page.btn_mola.isEnabled()
    # mola surerken kilit devreye girerse mola bitince kilit korunur
    page._use_break()
    monkeypatch.setattr(K, "kilit_durumu", lambda sayfa, ayarlar=None: {"kilitli": True, "kalan_sn": 600, "uyari": False})
    page._break_remaining = 600
    page._resume_session()
    assert not page.btn_mola.isEnabled()
    # kilit kalkinca program kodu geri acar
    monkeypatch.setattr(K, "kilit_durumu", lambda sayfa, ayarlar=None: None)
    K.mola_dugmesini_guncelle(page)
    assert page.btn_mola.isEnabled()


# ---------------------------------------------------------------- asim (sure doldu) davranisi
class _Etiket:
    def __init__(self):
        self.yazilar = []

    def setText(self, t):
        self.yazilar.append(t)


def _ceza_toplam(s):
    return s.db.conn.execute(
        "SELECT COALESCE(SUM(-amount_seconds),0), COUNT(*) FROM break_movements WHERE reason='penalty'").fetchone()


def test_asim_sifirdan_baslar_ve_ekranda_aciklama_gorunur(ortam):
    s, page = ortam
    page.lbl_course = _Etiket()
    page._use_break()
    page._break_remaining = 1
    tik(page)
    assert page._break_overdue == 0          # sureyi bitiren tick asim saymaz
    for _ in range(3):
        tik(page)
    assert page._break_overdue == 3
    assert "Mola süresi doldu" in page.lbl_course.yazilar[-1]
    assert "Devam'a bas" in page.lbl_course.yazilar[-1]
    assert page.b_resume.isEnabled() and page.b_reset.isEnabled() and not page.b_start.isEnabled()


def test_sure_dolunca_calisma_otomatik_surmez_cift_sayim_olmaz(ortam):
    s, page = ortam
    cagri = []
    s.work.resume = lambda sid: cagri.append(sid)
    page.active_session = {"id": 7, "course_id": 1}
    page._use_break()
    page._break_remaining = 1
    tik(page)
    for _ in range(100):
        tik(page)
    assert cagri == []                       # asim suresi calisma olarak SAYILMAZ
    assert page._break_overdue == 100
    page._resume_session()
    assert cagri == [7]                      # calisma ancak Devam'da surer
    assert page._break_overdue == 0 and not page._asim_suruyor()
    n = _ceza_toplam(s)
    mult = s.courses.get_settings_at(1).get("unauthorized_penalty_multiplier") or 1.0
    assert n[1] == 1 and n[0] == int(round(100 * mult))
    for _ in range(5):
        tik(page)
    assert page._break_overdue == 0          # sayac durdu


@pytest.mark.parametrize("kacis", ["temizle", "ihtiyac", "yeni_mola"])
def test_asim_kacis_yollari_ceza_alir_tek_kez(ortam, kacis):
    s, page = ortam
    page._use_break()
    page._break_remaining = 1
    tik(page)
    for _ in range(30):
        tik(page)
    s.breaks.add_earned(0, 600, reason="work")
    if kacis == "temizle":
        page._reset_current_timer()
    elif kacis == "ihtiyac":
        page._use_need_break()
        page._stop_session()
    else:
        page._use_break()
        page._stop_session()
    n = _ceza_toplam(s)
    assert n[1] == 1
    page._resume_session()
    page._stop_session()
    assert _ceza_toplam(s)[1] == 1           # cift ceza yok
    assert page.btn_mola.isEnabled()
