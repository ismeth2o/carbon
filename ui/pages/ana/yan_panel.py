"""Ana Menu sag sutunu: durum kartlari (mola bakiyesi, ihtiyac molasi, ceza), mola dugmeleri, bugunun ozeti ve
ders bazli sureler. Ozet verisini okuyan (Qt'siz) fonksiyonlar da buradadir.

Kurulan ogeler sayfaya eski adlariyla baglanir (lbl_break_bal, lbl_need_break, lbl_penalty, btn_mola, btn_ihtiyac,
sum_work, sum_break, sum_deficit, course_list_container).
"""
import logging

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from core.oturum_makinesi import sure_yaz
from core.gun import mantiksal_gun_araligi, servis_bugunu, ts_mantiksal_gun
from services.hedef_servisi import yoksay_kosulu
from ui.tokens import COLORS as C, FONTS as F, SPACING as S, SIZES as Z, DURUM_MOLA_YAZI
from ui.components import SectionTitle, StatRow, TextButton, PillButton
from ui.pages.ana import yuvalar
from ui.pages.ana.ana_gorunum import hedef_goster, tarih_guncelle, tr_title
from ui.duz_metin import duz_yap

_log = logging.getLogger("derstakip.ui.pages.ana.yan_panel")

VARSAYILAN_HEDEF_DK = 240


class SummaryRow(QWidget):
    def __init__(self, title, value="0 dk", parent=None):
        super().__init__(parent)
        self.setFixedHeight(28)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        t = QLabel(title)
        t.setStyleSheet(f"font-size: {F['size_label']}px; color: {C['text_secondary']}; background: transparent;")
        self.value = QLabel(value)
        self.value.setStyleSheet(
            f"font-size: {F['size_label']}px; font-weight: {F['weight_medium']}; "
            f"color: {C['text_primary']}; background: transparent;")
        h.addWidget(t)
        h.addStretch()
        h.addWidget(self.value)


class CourseRow(QWidget):
    def __init__(self, name, time_text, active, parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        col = C["text_primary"] if active else C["text_secondary"]
        fw = F["weight_medium"] if active else F["weight_regular"]
        n = duz_yap(QLabel(name))
        v = QLabel(time_text)
        for lbl in (n, v):
            lbl.setStyleSheet(f"font-size: {F['size_label']}px; font-weight: {fw}; color: {col}; background: transparent;")
        h.addWidget(n)
        h.addStretch()
        h.addWidget(v)


def mini_satir(title, hint, val, color=None):
    row = StatRow(title, hint, val, color)
    return row, row.value, row.hint


def yan_sutun_kur(sayfa):
    w = QWidget()
    w.setFixedWidth(Z["right_col"] - 40 + S["xl"])
    v = QVBoxLayout(w)
    v.setContentsMargins(S["xl"], 0, 0, 0)
    v.setSpacing(0)

    # Durum (baslik yok: satirlar kendini anlatir; ikincil aciklamalar ipucunda)
    sayfa.lbl_break_bal = mini_satir("Mola bakiyesi", "Kazanılan mola", "0 sn")
    sayfa.lbl_need_break = mini_satir("İhtiyaç molası", "Hazır", "05:00", DURUM_MOLA_YAZI)
    sayfa.lbl_penalty = mini_satir("Ceza", "Borç yok", "0 sn")
    for item in (sayfa.lbl_break_bal, sayfa.lbl_need_break, sayfa.lbl_penalty):
        v.addWidget(item[0])

    # Mola dugmeleri
    v.addSpacing(S["sm"])
    btn_row = QHBoxLayout()
    btn_row.setSpacing(S["xs"])
    sayfa.btn_mola = PillButton("Mola kullan", "ghost")
    sayfa.btn_mola.setToolTip("Biriken mola bakiyesini kullan")
    sayfa.btn_mola.clicked.connect(sayfa._use_break)
    sayfa.btn_ihtiyac = PillButton("İhtiyaç molası", "ghost")
    sayfa.btn_ihtiyac.setToolTip("Su, tuvalet gibi kısa ihtiyaçlar; bakiyeden düşmez")
    sayfa.btn_ihtiyac.clicked.connect(sayfa._use_need_break)
    btn_row.addWidget(sayfa.btn_mola, 1)
    btn_row.addWidget(sayfa.btn_ihtiyac, 1)
    v.addLayout(btn_row)
    v.addSpacing(S["lg"])

    # Eklenti yuvasi (kayit yoksa hicbir sey eklenmez)
    if yuvalar.yuva_kur(v, yuvalar.YAN_YUVA, sayfa):
        v.addSpacing(S["md"])

    # Bugunun ozeti
    v.addWidget(SectionTitle("Bugün"))
    v.addSpacing(S["xxs"])
    sayfa.sum_work = SummaryRow("Çalışma", "0 dk")
    sayfa.sum_break = SummaryRow("Mola", "0 dk")
    sayfa.sum_deficit = SummaryRow("Hedefe kalan", "0 dk")
    for r in (sayfa.sum_work, sayfa.sum_break, sayfa.sum_deficit):
        v.addWidget(r)
    v.addSpacing(S["lg"])

    # Ders bazli sureler
    head = QHBoxLayout()
    head.addWidget(SectionTitle("Dersler"))
    head.addStretch()
    btn_clear_timer = TextButton("Sıfırla")
    btn_clear_timer.setToolTip("Süren molayı ya da aşımı kapatıp derse döner (aşım cezası yazılır). Oturum kaydını "
                               "ve süresini değiştirmez; duraklatılmış oturumu sürdürmez.")
    btn_clear_timer.clicked.connect(sayfa._reset_current_timer)
    head.addWidget(btn_clear_timer)
    v.addLayout(head)
    v.addSpacing(S["xxs"])

    list_host = QWidget()
    sayfa.course_list_container = QVBoxLayout(list_host)
    sayfa.course_list_container.setContentsMargins(0, 0, 0, 0)
    sayfa.course_list_container.setSpacing(0)
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.NoFrame)
    sc.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    sc.setWidget(list_host)
    v.addWidget(sc, 1)
    return w


# ----------------------------------------------------------------------------- veri (Qt'siz)
def bugun_kodu(services=None):
    """Mantiksal bugun (general.day_start_hour). services verilmezse varsayilan 04:00 kullanilir."""
    return servis_bugunu(services).isoformat()


def ders_sureleri_oku(db, gun, settings=None):
    """{ders_id: net saniye} - 'gun' MANTIKSAL gunune dusen (baslangica gore) oturumlar. Hata olursa bos/yarim sozluk."""
    sureler = {}
    try:
        cursor = db.conn.cursor()
        katil, kosul = yoksay_kosulu(db.conn)          # yoksay=1 oturumlar sayilmaz (hedef/seri ile tutarli)
        cursor.execute(f"SELECT w.course_id, w.net_seconds, w.started_at FROM work_sessions w{katil} "
                       f"WHERE w.net_seconds IS NOT NULL{kosul}")
        for r in cursor.fetchall():
            cid, nsec, sat = r[0], r[1], r[2]
            if sat and ts_mantiksal_gun(sat, settings) == gun:
                sureler[cid] = sureler.get(cid, 0) + (nsec or 0)
    except Exception:
        pass
    return sureler


def bugun_ozeti_oku(db, gun, settings=None):
    """(calisma_sn, mola_sn). Mola = kullanilan mola (services/mola_siniflama: ceza haric, erken bitirilen molanin
    iadesi dusulmus; Gunluk sayfasi ve Takvimle ayni)."""
    total_work_sec = 0
    break_sec = 0
    bas_iso, bit_iso = mantiksal_gun_araligi(gun, settings)
    try:
        cursor = db.conn.cursor()
        katil, kosul = yoksay_kosulu(db.conn)
        cursor.execute(f"SELECT w.net_seconds, w.started_at FROM work_sessions w{katil} "
                       f"WHERE w.net_seconds IS NOT NULL{kosul}")
        for r in cursor.fetchall():
            nsec, sat = r[0], r[1]
            if sat and ts_mantiksal_gun(sat, settings) == gun:
                total_work_sec += (nsec or 0)
        from services.mola_siniflama import aralik_ozeti
        break_sec = aralik_ozeti(db.conn, bas_iso, bit_iso).kullanilan   # Gunluk ve Takvim ile ayni siniflama
    except Exception as e:
        _log.warning("[Summary] error: %s", e)
    return total_work_sec, break_sec


def gorunecek_dersler(courses, sureler, plan_idleri=()):
    """Ana sayfa ders listesi: yalniz bugunun programindaki dersler + bugun suresi > 0 olanlar (birlesim).

    Sira: once program sirasi (gun boyu sabit kalir, satirlar calistikca yer degistirmez), sonra programda olmayip
    calisilan dersler ders listesi sirasiyla. Arsivlenmis/silinmis (courses'ta olmayan) dersler gosterilmez.
    """
    by_id = {c['id']: c for c in courses}
    sira = [cid for cid in dict.fromkeys(plan_idleri) if cid in by_id]
    gorulen = set(sira)
    for c in courses:
        if c['id'] not in gorulen and sureler.get(c['id'], 0) > 0:
            sira.append(c['id'])
            gorulen.add(c['id'])
    return [by_id[cid] for cid in sira]


def bugun_plan_idleri(sayfa, gun):
    """Program sayfasinin bugunku plani (ders id'leri, program sirasi). Gun iptalse / servis yok / hata -> []."""
    if not (sayfa.services and getattr(sayfa.services, "db", None)):
        return []
    try:
        from ui.pages.program_mola_kilidi import _servis
        prg = _servis(sayfa)
        if prg.iptal_mi(gun):
            return []
        return list(prg.etkin_plan(gun))
    except Exception as e:
        _log.debug("bugunku program okunamadi: %s", e)
        return []


def _bos_satir():
    lbl = QLabel("Bugün henüz ders yok")
    lbl.setFixedHeight(26)
    lbl.setStyleSheet(f"font-size: {F['size_label']}px; color: {C['text_secondary']}; background: transparent;")
    return lbl


# ----------------------------------------------------------------------------- guncelleme
def ders_listesi_guncelle(sayfa, courses):
    """Yalniz bugun calisilan ve bugunun programindaki dersler (ders secimi/baslatma ust kutudan, tum derslerle)."""
    while sayfa.course_list_container.count() > 0:
        item = sayfa.course_list_container.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
    sureler, plan = {}, []
    if sayfa.services and sayfa.services.db:
        gun = bugun_kodu(sayfa.services)
        sureler = ders_sureleri_oku(sayfa.services.db, gun, getattr(sayfa.services, "settings", None))
        plan = bugun_plan_idleri(sayfa, gun)
    dersler = gorunecek_dersler(courses, sureler, plan)
    for c in dersler:
        sec = sureler.get(c['id'], 0)
        sayfa.course_list_container.addWidget(CourseRow(tr_title(c['name']), sure_yaz(sec), sec > 0))
    if not dersler:
        sayfa.course_list_container.addWidget(_bos_satir())
    sayfa.course_list_container.addStretch()


def _gun_hedef_ozeti(sayfa):
    """HedefServisi.hedef_ozeti() | None (servis yok / hata / hedef 0 -> eski work.daily_goal_minutes yolu)."""
    if not (sayfa.services and getattr(sayfa.services, "db", None)):
        return None
    try:
        from ui.pages.program_mola_kilidi import _servis
        hs = _servis(sayfa).hedef
        o = hs.hedef_ozeti() if hs is not None else None
        return o if o and int(o.get("hedef_dk") or 0) > 0 else None
    except Exception as e:
        _log.debug("gun hedefi okunamadi: %s", e)
        return None


def ozet_guncelle(sayfa):
    total_work_sec, break_sec = 0, 0
    if sayfa.services and sayfa.services.db:
        total_work_sec, break_sec = bugun_ozeti_oku(sayfa.services.db, bugun_kodu(sayfa.services), getattr(sayfa.services, "settings", None))

    goal_minutes = VARSAYILAN_HEDEF_DK
    if sayfa.services and hasattr(sayfa.services, 'settings'):
        try:
            goal_minutes = int(sayfa.services.settings.get('work.daily_goal_minutes', VARSAYILAN_HEDEF_DK))
        except Exception:
            pass
    goal_sec = goal_minutes * 60
    work_str = sure_yaz(total_work_sec)
    deficit_sec = max(0, goal_sec - total_work_sec)
    gun_hedefi = _gun_hedef_ozeti(sayfa)
    if gun_hedefi is not None:        # "Hedef acigi": gunun ETKIN hedefi (canli sure dahil), work.daily_goal_minutes degil
        deficit_sec = max(0, int(gun_hedefi["hedef_dk"]) * 60 - int(gun_hedefi["yapilan_dk"]) * 60)

    sayfa.sum_work.value.setText(work_str)
    sayfa.sum_break.value.setText(sure_yaz(break_sec))
    sayfa.sum_deficit.value.setText(sure_yaz(deficit_sec))

    pct = int(min(100, (total_work_sec / goal_sec) * 100)) if goal_sec > 0 else 0
    hedef_goster(sayfa, work_str, sure_yaz(goal_sec), pct)
    tarih_guncelle(sayfa)
    if not sayfa.active_session:
        sayfa.circular_timer.set_progress(0)


def bakiye_guncelle(sayfa, cid):
    if not cid or not sayfa.services:
        return
    try:
        bal = sayfa.services.breaks.balance(0)  # Genel havuz
        _log.debug("balance(global) = %s sn", bal)
        if bal < 0:
            mins, secs = divmod(int(abs(bal)), 60)
            if mins > 0:
                txt = f"{mins} dk {secs} sn" if secs > 0 else f"{mins} dk"
            else:
                txt = f"{secs} sn"
            sayfa.lbl_break_bal[0].set_value("0 sn")
            sayfa.lbl_penalty[0].set_value(txt, C["danger"])
            sayfa.lbl_penalty[2].setText("Borç var")
        else:
            sayfa.lbl_break_bal[0].set_value(sure_yaz(bal))
            sayfa.lbl_penalty[0].set_value("0 sn")
            sayfa.lbl_penalty[2].setText("Borç yok")
    except Exception as e:
        _log.warning(f"[break display] {e}")
