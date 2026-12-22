"""Gunluk Kayit sayfasinin arayuz kurulumu: dugmeler, ozet, oturum, gorev, not ve rapor kartlari (mixin)."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QPushButton, QScrollArea, QStackedWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from ui.pages.daily_log_month import MonthOverview, _FlowLayout
from ui.pages.gunluk_ortak import ICERIK_AZAMI, PALET, ZamanSeridi, ikon, kalin_genislik
from ui.pages.gunluk_bilesenleri import (
    C, NOTE_FIELDS, _tp, _lbl, _hairline, _dot, _kart, _OzetSeridi, _OzetHucre, _Cubuk,
)
from ui.duz_metin import ipucu_ayarla


class GunlukKurulumu:
    """DailyLogPage karisimi: yalniz kurulum; durum DailyLogPage'dedir."""

    # ------------------------------------------------------------ arayuz
    def _icon_btn(self, kind, tip, fn):
        b = QPushButton()
        b.setObjectName("dlIcon")
        b.setFixedSize(32, 32)
        b.setIcon(ikon(kind, C["text_primary"]))
        b.setIconSize(QSize(18, 18))
        ipucu_ayarla(b, tip)
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.NoFocus)        # klavyede Alt+sol/sag kisayolu var
        b.clicked.connect(fn)
        return b

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 0)
        outer.setSpacing(20)

        # ust satir: [< tarih >] ............ [Gun | Ay] [Bugun]
        day_top = _tp(QWidget())
        top = QHBoxLayout(day_top)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(4)
        self.btn_prev = self._icon_btn("left", "Önceki gün (Alt+←)", lambda: self._shift_day(-1))
        self.lbl_date = _lbl("", "dateTitle")
        self.lbl_date.setMinimumWidth(248)
        self.lbl_date.setAlignment(Qt.AlignCenter)
        self.btn_next = self._icon_btn("right", "Sonraki gün (Alt+→)", lambda: self._shift_day(1))
        top.addWidget(self.btn_prev)
        top.addWidget(self.lbl_date)
        top.addWidget(self.btn_next)
        top.addStretch()
        self.top_stack = _tp(QStackedWidget())
        self.top_stack.addWidget(day_top)
        self.top_stack.setFixedHeight(32)

        seg = QFrame()
        seg.setObjectName("dlSeg")
        sh = QHBoxLayout(seg)
        sh.setContentsMargins(2, 2, 2, 2)
        sh.setSpacing(2)
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        self.mode_day = QPushButton("Gün")
        self.mode_month = QPushButton("Ay")
        for b in (self.mode_day, self.mode_month):
            b.setObjectName("dlMode")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setCursor(Qt.PointingHandCursor)
            grp.addButton(b)
            sh.addWidget(b)
            kalin_genislik(b)
        self.mode_day.setChecked(True)
        self.mode_day.clicked.connect(lambda: self._set_mode("day"))
        self.mode_month.clicked.connect(lambda: self._set_mode("month"))

        self.btn_today = QPushButton("Bugün")
        self.btn_today.setObjectName("dlGhost")
        self.btn_today.setCursor(Qt.PointingHandCursor)
        self.btn_today.setFocusPolicy(Qt.TabFocus)
        self.btn_today.clicked.connect(self._go_today)
        self.act_stack = _tp(QStackedWidget())
        self.act_stack.addWidget(self.btn_today)

        top_w = _tp(QWidget())
        top_w.setMaximumWidth(ICERIK_AZAMI)
        tl = QHBoxLayout(top_w)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(8)
        tl.addWidget(self.top_stack, 1)
        tl.addWidget(seg)
        tl.addWidget(self.act_stack)
        top_line = QHBoxLayout()
        top_line.setContentsMargins(0, 0, 14, 0)   # kaydirma cubugu payi
        top_line.addWidget(top_w, 100)
        top_line.addStretch(1)
        outer.addLayout(top_line)

        # gun govdesi
        body = _tp(QWidget())
        bv = QVBoxLayout(body)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(12)
        bv.addWidget(self._build_summary())

        self.left_w = _tp(QWidget())
        left = QVBoxLayout(self.left_w)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(12)
        left.addWidget(self._build_sessions())
        left.addWidget(self._build_tasks())
        left.addStretch()

        self.right_w = _tp(QWidget())
        right = QVBoxLayout(self.right_w)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(12)
        right.addWidget(self._build_notes())
        right.addWidget(self._build_report())
        right.addStretch()

        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(12)
        self.grid.addWidget(self.left_w, 0, 0)
        self.grid.addWidget(self.right_w, 0, 1)
        self.grid.setColumnStretch(0, 11)
        self.grid.setColumnStretch(1, 10)
        bv.addLayout(self.grid)

        body.setMaximumWidth(ICERIK_AZAMI)
        holder = _tp(QWidget())
        wrap = QHBoxLayout(holder)
        wrap.setContentsMargins(0, 0, 4, 24)
        wrap.addWidget(body, 100)
        wrap.addStretch(1)
        wrap.setAlignment(body, Qt.AlignTop)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        scroll.viewport().setObjectName("tp")
        self.content_stack = _tp(QStackedWidget())
        self.content_stack.addWidget(scroll)
        self.month = MonthOverview(self.services, PALET)
        self.content_stack.addWidget(self.month)
        self.top_stack.addWidget(self.month.top_bar)
        self.act_stack.addWidget(self.month.btn_this)
        outer.addWidget(self.content_stack, 1)

        # klavye kisayollari (yazarken ok tuslarini bozmamak icin Alt/Ctrl)
        for seq, fn in (("Alt+Left", lambda: self._nav(-1)),
                        ("Alt+Right", lambda: self._nav(1)),
                        ("Ctrl+S", self._shortcut_save),
                        ("Ctrl+F", self._focus_search)):
            sc = QShortcut(QKeySequence(seq), self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)

    def _build_summary(self):
        self.ozet = _OzetSeridi()
        self.oz_calisma = _OzetHucre("Çalışma")
        self.oz_cubuk = _Cubuk()
        self.oz_hedef = _lbl("", "ozetEtiket")
        self.oz_calisma.v.addSpacing(4)
        self.oz_calisma.v.addWidget(self.oz_cubuk)
        self.oz_calisma.v.addSpacing(2)
        self.oz_calisma.v.addWidget(self.oz_hedef)
        self.oz_kazanilan = _OzetHucre("Mola kazanıldı")
        self.oz_kullanilan = _OzetHucre("Mola kullanıldı")
        self.oz_ceza = _OzetHucre("Ceza")
        self.oz_gorev = _OzetHucre("Görevler")
        for w in (self.oz_calisma, self.oz_kazanilan, self.oz_kullanilan, self.oz_ceza, self.oz_gorev):
            w.v.addStretch()
            self.ozet.ekle(w)
        self.ozet.yerlestir(True)
        return self.ozet

    def _build_sessions(self):
        card, v, head = _kart("Çalışma geçmişi")
        self.lbl_oturum = _lbl("", "kartYan")
        head.addWidget(self.lbl_oturum)
        self.zaman = ZamanSeridi()
        v.addWidget(self.zaman)
        self.sessions_body = QVBoxLayout()
        self.sessions_body.setSpacing(0)
        v.addLayout(self.sessions_body)
        # Derslere gore (ayirici + tek satir akis)
        self.by_course_w = _tp(QWidget())
        bcv = QVBoxLayout(self.by_course_w)
        bcv.setContentsMargins(0, 0, 0, 0)
        bcv.setSpacing(12)
        bcv.addWidget(_hairline())
        self.by_course_host = _tp(QWidget())
        self.by_course_flow = _FlowLayout(self.by_course_host, 16, 6)
        bcv.addWidget(self.by_course_host)
        v.addWidget(self.by_course_w)
        return card

    def _build_tasks(self):
        card, v, head = _kart("Görevler")
        self.lbl_gorev = _lbl("", "kartYan")
        head.addWidget(self.lbl_gorev)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.task_input = QLineEdit()
        self.task_input.setObjectName("dlInput")
        self.task_input.setPlaceholderText("Yeni görev ekle…")
        self.task_input.returnPressed.connect(self._add_task)
        self.task_course = QComboBox()
        self.task_course.setObjectName("dlCombo")
        self.task_course.setFixedWidth(132)
        self.task_course.addItem("Ders yok", None)
        self.btn_add = QPushButton("Ekle")
        self.btn_add.setObjectName("dlGhost")
        self.btn_add.setCursor(Qt.PointingHandCursor)
        self.btn_add.clicked.connect(self._add_task)
        row.addWidget(self.task_input, 1)
        row.addWidget(self.task_course)
        row.addWidget(self.btn_add)
        v.addLayout(row)
        self.tasks_body = QVBoxLayout()
        self.tasks_body.setSpacing(0)
        v.addLayout(self.tasks_body)
        return card

    def _build_notes(self):
        card, v, head = _kart("Notlar")
        self.dirty_dot = _dot(C["asim"], 6)
        self.save_state = _lbl("", "muted")
        self.btn_save = QPushButton("Kaydet")
        self.btn_save.setObjectName("dlPrimary")
        self.btn_save.setMinimumWidth(88)
        self.btn_save.setCursor(Qt.PointingHandCursor)
        self.btn_save.setToolTip("Notları kaydet (Ctrl+S)")
        self.btn_save.clicked.connect(self._save_notes)
        head.setSpacing(6)
        head.addWidget(self.dirty_dot)
        head.addWidget(self.save_state)
        head.addSpacing(6)
        head.addWidget(self.btn_save)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)
        self.note_fields = {}
        for i, (key, label) in enumerate(NOTE_FIELDS):
            cell = QVBoxLayout()
            cell.setSpacing(6)
            te = QTextEdit()
            te.setObjectName("dlText")
            te.setPlaceholderText("Not ekle…")
            te.setAcceptRichText(False)
            te.setMinimumHeight(64)
            te.setFixedHeight(104 if key == "general_note" else 88)
            te.textChanged.connect(self._mark_dirty)
            cell.addWidget(_lbl(label, "fieldLabel"))
            cell.addWidget(te)
            if key == "general_note":
                grid.addLayout(cell, i // 2, 0, 1, 2)
            else:
                grid.addLayout(cell, i // 2, i % 2)
            self.note_fields[key] = te
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        v.addLayout(grid)
        return card

    def _build_report(self):
        card, v, _head = _kart("Gün sonu raporu")
        self.report_body = QVBoxLayout()
        self.report_body.setSpacing(6)
        v.addLayout(self.report_body)
        return card
