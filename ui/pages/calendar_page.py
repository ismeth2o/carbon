"""
Takvim sayfasi - macOS koyu tasarim dili
========================================
Sol: ay takvimi + aylik ozet  |  Sag: secili gunun paneli (kaydirilabilir)
Veri katmani (database/takvim_deposu.TakvimDeposu, WorkDataSource) ve is mantigi eski surumle ayni;
yalnizca gorunum ui/tokens.py + ui/components.py uzerinden yeniden yazildi.
"""
import logging
from datetime import date
from core.gun import ilerleme_yuzdesi, servis_bugunu
import calendar

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton, QGridLayout, QLineEdit, QScrollArea,
)
from PySide6.QtCore import Qt

from ui.tokens import COLORS as C, FONTS as F, SPACING as S, SIZES as Z
from ui.components import SectionTitle, TextButton
from database.takvim_deposu import TakvimDeposu
from ui.duz_metin import duz_etiket
from core.sure_bicimi import sure_dk, sure_sn
from ui.pages.takvim_bilesenleri import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    ICON_DIR, _GUNLER, _AYLAR, LocalStore, WorkDataSource, _hline, _caption, _CHECK_STYLE, _INPUT_STYLE,
    DayCell, NoteDialog, oturum_saniyesi)
from ui.pages.gun_takibi import GunTakibi
from ui.pages.takvim_notlari import TakvimNotlari

_log = logging.getLogger("derstakip.ui.pages.calendar_page")

# Proje kokunde assets/icons/ klasoru (ui/pages/calendar_page.py -> kok = parents[2])
# ============================================================
# Ana takvim sayfasi
# ============================================================
class CalendarPage(TakvimNotlari, QWidget):
    def __init__(self, services=None):
        super().__init__()
        self.services = services
        self.work_source = self._make_source(services)
        self.store = TakvimDeposu()
        self._gun = GunTakibi(lambda: servis_bugunu(self.services))
        today = self._gun.bugun
        self._display_year = today.year
        self._display_month = today.month
        self._selected_date = today
        self._day_cells = []
        self._build_ui()
        self._render_calendar()
        self._select_date(today, switch_month=True)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(S["page_side"], S["page_top"], S["page_side"], S["page_top"])
        root.setSpacing(0)

        title = QLabel("Takvim")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        root.addSpacing(24)

        body = QHBoxLayout()
        body.setSpacing(0)
        ic = QWidget()                          # kucuk ekranda ay gorunumu pencereyi buyutmez, kayar
        ic.setLayout(self._build_left())
        self._sol_kaydirma = QScrollArea()
        self._sol_kaydirma.setWidgetResizable(True)
        self._sol_kaydirma.setFrameShape(QFrame.NoFrame)
        self._sol_kaydirma.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self._sol_kaydirma.setWidget(ic)
        body.addWidget(self._sol_kaydirma, 1)
        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setStyleSheet(f"background: {C['border']};")
        body.addWidget(sep)
        body.addWidget(self._build_right())
        root.addLayout(body, 1)

    def _build_left(self):
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, S["xxl"], 0)
        left.setSpacing(0)

        # Arac cubugu: ay gezinmesi
        bar = QHBoxLayout()
        bar.setSpacing(4)
        bar.addStretch()

        nav_style = (f"QPushButton {{ background: transparent; color: {C['text_secondary']}; border: none; "
                     f"border-radius: 8px; font-size: 18px; }} "
                     f"QPushButton:hover {{ background: {C['bg_hover']}; color: {C['text_primary']}; }}")
        self._btn_prev = QPushButton("‹")
        self._btn_next = QPushButton("›")
        for b in (self._btn_prev, self._btn_next):
            b.setFixedSize(32, 32)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(nav_style)
        self._btn_prev.clicked.connect(lambda: self._change_month(-1))
        self._btn_next.clicked.connect(lambda: self._change_month(1))
        self._month_label = QLabel("")
        self._month_label.setAlignment(Qt.AlignCenter)
        self._month_label.setMinimumWidth(130)
        self._month_label.setStyleSheet(
            f"font-size: 16px; font-weight: {F['weight_semibold']}; color: {C['text_primary']}; background: transparent;")
        self._btn_today = TextButton("Bugün")
        self._btn_today.clicked.connect(self._go_today)
        bar.addWidget(self._btn_prev)
        bar.addWidget(self._month_label)
        bar.addWidget(self._btn_next)
        bar.addSpacing(S["xs"])
        bar.addWidget(self._btn_today)
        left.addLayout(bar)
        left.addSpacing(S["md"])

        # Gun adlari
        dh = QGridLayout()
        dh.setSpacing(4)
        for i, n in enumerate(["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]):
            l = QLabel(n)
            l.setAlignment(Qt.AlignCenter)
            l.setStyleSheet(f"color: {C['text_secondary']}; font-size: {F['size_hint']}px; "
                            f"font-weight: {F['weight_medium']}; background: transparent;")
            dh.addWidget(l, 0, i)
        left.addLayout(dh)
        left.addSpacing(S["xs"])

        self._grid_days = QGridLayout()
        self._grid_days.setSpacing(4)
        left.addLayout(self._grid_days)

        left.addSpacing(S["md"])
        left.addWidget(_hline())
        left.addSpacing(S["md"])
        left.addWidget(SectionTitle("Bu ayın genel görünümü"))
        left.addSpacing(S["xs"])
        self._summary_container = QVBoxLayout()
        left.addLayout(self._summary_container)
        left.addStretch()
        return left

    def _build_right(self):
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setFixedWidth(Z["right_col"] + S["xxl"] + 8)
        sc.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(S["xxl"], 0, 8, 0)
        v.setSpacing(0)

        # --- Gun basligi ---
        self._day_header_label = QLabel("")
        self._day_header_label.setStyleSheet(
            f"font-size: 18px; font-weight: {F['weight_semibold']}; color: {C['text_primary']}; background: transparent;")
        self._day_weekday_label = _caption("")
        v.addWidget(self._day_header_label)
        v.addWidget(self._day_weekday_label)
        v.addSpacing(S["md"])

        # --- Sureler ---
        self._work_total_label = self._value_row(v, "Günlük çalışma")
        self._break_total_label = self._value_row(v, "Ceza / mola")
        self._general_total_label = self._value_row(v, "Genel çalışma")
        self._work_target_label = _caption("Hedef: 0 sa 0 dk (%0)")
        v.addSpacing(S["xxs"])
        v.addWidget(self._work_target_label)
        v.addSpacing(S["sm"])

        trio = QHBoxLayout()
        self._break_pills = {}
        for key, ttl in [("earned", "Kazanılan"), ("used", "Kullanılan"), ("needed", "İhtiyaç")]:
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(_caption(ttl))
            val = QLabel("0 dk")
            val.setStyleSheet(f"font-size: {F['size_body']}px; font-weight: {F['weight_semibold']}; "
                              f"color: {C['text_primary']}; background: transparent;")
            col.addWidget(val)
            trio.addLayout(col, 1)
            self._break_pills[key] = val
        v.addLayout(trio)
        v.addSpacing(S["sm"])
        v.addWidget(_caption("Bu bölüm kronometreden okunur; süreler buradan başlatılıp durdurulmaz.", wrap=True))
        v.addSpacing(S["md"])
        v.addWidget(_hline())
        v.addSpacing(S["md"])

        # --- Calisilan dersler ---
        v.addWidget(SectionTitle("Çalışılan dersler"))
        v.addSpacing(S["xs"])
        self._worked_container = QVBoxLayout()
        self._worked_container.setSpacing(0)
        v.addLayout(self._worked_container)
        v.addSpacing(S["md"])
        v.addWidget(_hline())
        v.addSpacing(S["md"])

        # --- Notlar ---
        nh = QHBoxLayout()
        nh.addWidget(SectionTitle("Günlük notlar"))
        nh.addStretch()
        add_note_btn = TextButton("Not ekle")
        add_note_btn.clicked.connect(self._add_note)
        nh.addWidget(add_note_btn)
        v.addLayout(nh)
        v.addSpacing(S["xxs"])
        self._notes_container = QVBoxLayout()
        self._notes_container.setSpacing(0)
        v.addLayout(self._notes_container)
        v.addSpacing(S["md"])
        v.addWidget(_hline())
        v.addSpacing(S["md"])

        # --- Yapilacaklar ---
        v.addWidget(SectionTitle("Yapılacaklar"))
        v.addSpacing(S["xs"])
        self._todo_container = QVBoxLayout()
        self._todo_container.setSpacing(0)
        v.addLayout(self._todo_container)
        v.addSpacing(S["xs"])
        tr = QHBoxLayout()
        self._todo_input = QLineEdit()
        self._todo_input.setPlaceholderText("Yeni görev")
        self._todo_input.setStyleSheet(_INPUT_STYLE)
        self._todo_input.setFixedHeight(Z["combo_height"])
        self._todo_input.returnPressed.connect(self._add_todo)
        ab = TextButton("Ekle")
        ab.clicked.connect(self._add_todo)
        tr.addWidget(self._todo_input, 1)
        tr.addWidget(ab)
        v.addLayout(tr)
        v.addStretch()

        sc.setWidget(inner)
        return sc

    def _value_row(self, parent_layout, label_text):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(label_text)
        lbl.setStyleSheet(f"font-size: {F['size_body']}px; color: {C['text_secondary']}; background: transparent;")
        val = QLabel("0 sa 0 dk")
        val.setStyleSheet(f"font-size: {F['size_body']}px; font-weight: {F['weight_semibold']}; "
                          f"color: {C['text_primary']}; background: transparent;")
        row.addWidget(lbl)
        row.addStretch()
        row.addWidget(val)
        host = QWidget()
        host.setFixedHeight(32)
        host.setLayout(row)
        parent_layout.addWidget(host)
        return val

    @staticmethod
    def _make_source(services):
        if services is None:
            return WorkDataSource()
        try:
            from services.calendar_adapter import CalendarAdapter
            return CalendarAdapter(services)
        except Exception as e:
            _log.warning("Takvim adaptoru yuklenemedi: %s", e)
            return WorkDataSource()

    def showEvent(self, event):
        super().showEvent(event)
        self.gun_degisti()                       # sayfaya her donuste guncel veriyi oku

    def gun_degisti(self):
        """Sayfa gosterilince ve acikken gun donunce: "bugun" seciliyse yeni gune gecer."""
        secili = self._gun.guncelle(self._selected_date)
        self._select_date(secili, switch_month=secili != self._selected_date)

    # ------------------------------------------------------------------
    # Takvim render
    # ------------------------------------------------------------------
    def _render_calendar(self):
        for c in self._day_cells:
            self._grid_days.removeWidget(c)
            c.deleteLater()
        self._day_cells.clear()

        self._month_label.setText(f"{_AYLAR[self._display_month]} {self._display_year}")

        fw, dim = calendar.monthrange(self._display_year, self._display_month)
        pm = self._display_month - 1; py = self._display_year
        if pm == 0: pm = 12; py -= 1
        pd = calendar.monthrange(py, pm)[1]

        self._ay_sn = 0
        cells = []
        for i in range(fw):
            cells.append((pd - fw + i + 1, pm, py, False))
        for d in range(1, dim + 1):
            cells.append((d, self._display_month, self._display_year, True))
        nm = self._display_month + 1; ny = self._display_year
        if nm == 13: nm = 1; ny += 1
        rem = (7 - len(cells) % 7) % 7
        for i in range(rem):
            cells.append((i + 1, nm, ny, False))

        today = servis_bugunu(self.services)
        for idx, (d, m, y, cur) in enumerate(cells):
            row, col = idx // 7, idx % 7
            cd = date(y, m, d)
            oturumlar = self.work_source.get_sessions_for_date(cd)
            dots = len(oturumlar)
            if cur:
                self._ay_sn += sum(map(oturum_saniyesi, oturumlar))
            cell = DayCell(cd, cur, cd == self._selected_date, cd == today, dots)
            cell.clicked.connect(self._on_day_clicked)
            self._grid_days.addWidget(cell, row, col)
            self._day_cells.append(cell)

        self._update_monthly_summary()

    def _on_day_clicked(self, cd):
        if cd.month != self._display_month or cd.year != self._display_year:
            self._display_year = cd.year
            self._display_month = cd.month
        self._select_date(cd)

    def _change_month(self, delta):
        m = self._display_month + delta
        y = self._display_year
        if m < 1: m = 12; y -= 1
        elif m > 12: m = 1; y += 1
        self._display_year = y
        self._display_month = m
        self._render_calendar()

    def _go_today(self):
        t = servis_bugunu(self.services)
        self._display_year = t.year
        self._display_month = t.month
        self._select_date(t, switch_month=True)

    def _select_date(self, sel, switch_month=False):
        if switch_month:
            self._display_year = sel.year
            self._display_month = sel.month
        self._selected_date = sel
        self._render_calendar()
        self._update_day_panel(sel)

    @staticmethod
    def _fmt(minutes):
        return sure_dk(minutes)                      # core/sure_bicimi (tek kaynak)

    def _update_day_panel(self, sel):
        self._day_header_label.setText(f"{sel.day} {_AYLAR[sel.month]} {sel.year}")
        self._day_weekday_label.setText(_GUNLER[sel.weekday()])

        work_min = self.work_source.get_daily_work_minutes(sel)
        break_min = self.work_source.get_daily_break_minutes(sel)
        general_min = self.work_source.get_daily_general_minutes(sel)
        target_min = self.work_source.get_daily_target_minutes()

        self._work_total_label.setText(self._fmt(work_min))
        self._break_total_label.setText(self._fmt(break_min))
        self._general_total_label.setText(self._fmt(general_min))

        if target_min > 0:
            pct = ilerleme_yuzdesi(work_min, target_min, tavan=None)
            self._work_target_label.setText(f"Hedef: {self._fmt(target_min)} (%{pct})")
        else:
            self._work_target_label.setText("Hedef: 0 sa 0 dk (%0)")

        b = self.work_source.get_breaks_for_date(sel)
        self._break_pills["earned"].setText(self._fmt(b.get("earned_minutes", 0)))
        self._break_pills["used"].setText(self._fmt(b.get("used_minutes", 0)))
        self._break_pills["needed"].setText(self._fmt(b.get("needed_minutes", 0)))

        self._update_worked_courses(sel)
        self._update_notes(sel)
        self._update_todos(sel)

    def _clear(self, layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget(): it.widget().deleteLater()
            elif it.layout(): self._clear(it.layout())

    def _empty(self, layout, txt):
        layout.addWidget(_caption(txt, wrap=True))

    # ---- Calisilan dersler ----
    def _update_worked_courses(self, sel):
        self._clear(self._worked_container)
        sessions = self.work_source.get_sessions_for_date(sel)
        if not sessions:
            self._empty(self._worked_container, "Bu gün için henüz çalışma kaydı bulunmuyor.")
            return

        by_course = {}
        for s in sessions:
            key = (s.get("course_name") or "Bilinmeyen", s.get("color") or C["accent"])
            by_course.setdefault(key, []).append(s)

        for (name, color), items in by_course.items():
            total = sum(map(oturum_saniyesi, items)) // 60
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 8, 0, 8)
            rl.setSpacing(S["sm"])

            dot = QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
            rl.addWidget(dot, 0, Qt.AlignTop | Qt.AlignVCenter)

            info = QVBoxLayout()
            info.setSpacing(2)
            tl = duz_etiket(name)
            tl.setStyleSheet(f"color: {C['text_primary']}; font-size: {F['size_body']}px; "
                             f"font-weight: {F['weight_medium']}; background: transparent;")
            info.addWidget(tl)
            times = []
            for it in items:
                st, en = it.get("started_at"), it.get("ended_at")
                if st and en:
                    try: times.append(f"{st.strftime('%H:%M')}–{en.strftime('%H:%M')}")
                    except Exception: pass
            if times:
                info.addWidget(_caption("  ·  ".join(times[:3]) + ("  ..." if len(times) > 3 else "")))
            rl.addLayout(info, 1)

            dur = QLabel(self._fmt(total))
            dur.setStyleSheet(f"color: {C['text_primary']}; font-size: {F['size_body']}px; "
                              f"font-weight: {F['weight_semibold']}; background: transparent;")
            rl.addWidget(dur)
            self._worked_container.addWidget(row)

    def _update_monthly_summary(self):
        self._clear(self._summary_container)
        self._empty(self._summary_container, f"Bu ay toplam {sure_sn(self._ay_sn)} çalıştın." if self._ay_sn
                    else "Bu ay için çalışma kaydı bulunmuyor.")
