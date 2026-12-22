"""Ay bakisinin arayuz kurulumu (stil, ust cubuk, govde). MonthOverview'un karisimi (mixin)."""
from core.gun import servis_bugunu

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QFrame, QPushButton, QLineEdit, QScrollArea,
)
from PySide6.QtCore import Qt, QSize

from ui.pages.gunluk_ortak import AILE, ICERIK_AZAMI, kalin_genislik
from ui.duz_metin import ipucu_ayarla
from ui.tokens import kart_qss
from ui.pages.gunluk_ay_yardimci import TABS, TAG_YARDIM, _icon
from ui.pages.gunluk_ay_bilesenleri import _MonthGrid


class AyKurulumu:
    """MonthOverview karisimi: yalniz kurulum; durum ve sinyaller MonthOverview'dedir."""

    # ------------------------------------------------------------ stil
    def _qss(self):
        c = self.c
        pri, sec, mut = c["text_primary"], c["text_secondary"], c["text_muted"]
        foc, bor = c["focus"], c["border"]
        return f"""
QWidget#moTp, QWidget#moTopBar {{ background: transparent; }}
QWidget#moTp QLabel, QWidget#moTopBar QLabel, QFrame#moCard QLabel {{ font-family: {AILE}; }}
QFrame#moCard {{ {kart_qss()} }}
QLabel#moTitle {{ background: transparent; color: {pri}; font-size: 20px; font-weight: 600; }}
QLabel#moCardTitle {{ background: transparent; color: {pri}; font-size: 14px; font-weight: 600; }}
QLabel#moHelper, QLabel#moMeta, QLabel#moDate {{ background: transparent; color: {sec}; font-size: 12px; }}
QLabel#moBody {{ background: transparent; color: {pri}; font-size: 13px; }}
QLabel#moTagName {{ background: transparent; color: {pri}; font-size: 13px; }}
QLabel#moTagCount {{ background: transparent; color: {sec}; font-size: 12px; }}
QLabel#moEmptyTitle {{ background: transparent; color: {pri}; font-size: 14px; font-weight: 600; }}
QLabel#moInfo {{ background: transparent; }}

QPushButton#moNav {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0; }}
QPushButton#moNav:hover {{ background: {c['fill_hover']}; }}
QPushButton#moNav:focus {{ border: 1px solid {foc}; }}

QPushButton#moGhost {{
    background: {c['fill']}; color: {pri}; border: 1px solid {c['ink']}; border-radius: 12px;
    padding: 0 14px; min-height: 30px; max-height: 30px; font-size: 13px; font-weight: 600;
}}
QPushButton#moGhost:hover {{ background: {c['fill_hover']}; }}
QPushButton#moGhost:pressed {{ background: {c['fill_pressed']}; }}
QPushButton#moGhost:focus {{ border: 1px solid {foc}; }}
QPushButton#moGhost:disabled {{ background: {c['disabled_bg']}; color: {c['disabled_text']}; border-color: {c['border_strong']}; }}

QFrame#moSeg {{ background: {c['bg_sidebar']}; border: 1px solid {c['ink']}; border-radius: 15px; }}
QPushButton#moTab {{
    background: transparent; color: {pri}; border: 1px solid transparent; border-radius: 13px;
    padding: 0 12px; min-height: 26px; max-height: 26px; font-size: 13px; font-weight: 400;
}}
QPushButton#moTab:hover {{ color: {pri}; }}
QPushButton#moTab:checked {{ background: {c['ink']}; color: {c['ink_yazi']}; font-weight: 600; }}
QPushButton#moTab:focus {{ border: 1px solid {foc}; }}

QPushButton#moChip {{
    background: {c['fill']}; color: {pri}; border: 1px solid {sec}; border-radius: 10px;
    padding: 0 8px; min-height: 20px; max-height: 20px; font-size: 12px;
}}
QPushButton#moChip:hover {{ background: {c['fill_hover']}; color: {pri}; }}
QPushButton#moChip:focus {{ border: 1px solid {foc}; }}
QPushButton#moChip[sel="true"] {{ background: {c['ink']}; color: {c['ink_yazi']}; border-color: {c['ink']}; }}

QLineEdit#moSearch {{
    background: {c['bg_input']}; color: {pri}; border: 1px solid {c['border_strong']}; border-radius: 8px;
    padding: 0 10px; min-height: 30px; max-height: 30px; font-size: 13px;
    selection-background-color: {c['accent_btn']}; selection-color: {c['accent_text']};
}}
QLineEdit#moSearch:focus {{ border: 1px solid {foc}; }}

QWidget#moTagRow {{ background: transparent; border: 1px solid transparent; border-radius: 6px; }}
QWidget#moTagRow:hover {{ background: {c['bg_hover']}; }}
QWidget#moTagRow:focus {{ border: 1px solid {foc}; }}
QWidget#moTagRow[sel="true"] {{ background: {c['bg_selected']}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['border_strong']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {mut}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 1px; }}
QScrollBar::handle:horizontal {{ background: {c['border_strong']}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

    # ------------------------------------------------------------ kurulum
    def _lbl(self, text, name, wrap=False):
        l = QLabel(text)
        l.setTextFormat(Qt.PlainText)    # not / ders metni HTML olarak yorumlanmaz; zengin metin isteyen acikca acar
        l.setObjectName(name)
        l.setWordWrap(wrap)
        return l

    def _btn(self, text, name):
        b = QPushButton(text)
        b.setObjectName(name)
        b.setFocusPolicy(Qt.TabFocus)          # odak halkasi yalnizca klavyede (focus-visible)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _tp(self, w):
        w.setObjectName("moTp")
        return w

    def _nav_btn(self, kind, tip, fn):
        b = self._btn("", "moNav")
        b.setFixedSize(32, 32)
        b.setIcon(_icon(kind, self.c["text_primary"]))
        b.setIconSize(QSize(18, 18))
        ipucu_ayarla(b, tip)
        b.setFocusPolicy(Qt.NoFocus)        # klavyede Alt+sol/sag kisayolu var
        b.clicked.connect(fn)
        return b

    def _build_top_bar(self, qss):
        """Ust cubuk: < Aralik 2026 >. "Bu ay" dugmesi (self.btn_this) sayfanin sag tarafina yerlestirilir."""
        self.top_bar = QWidget()
        self.top_bar.setObjectName("moTopBar")
        self.top_bar.setStyleSheet(qss)
        h = QHBoxLayout(self.top_bar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        self.btn_prev = self._nav_btn("left", "\u00d6nceki ay (Alt+\u2190)", lambda: self.shift_month(-1))
        self.lbl_title = self._lbl("", "moTitle")
        self.lbl_title.setAlignment(Qt.AlignCenter)
        self.lbl_title.setMinimumWidth(248)
        self.btn_next = self._nav_btn("right", "Sonraki ay (Alt+\u2192)", lambda: self.shift_month(1))
        h.addWidget(self.btn_prev)
        h.addWidget(self.lbl_title)
        h.addWidget(self.btn_next)
        h.addStretch()

        self.btn_this = self._btn("Bu ay", "moGhost")
        self.btn_this.setStyleSheet(qss)
        self.btn_this.clicked.connect(self.go_this_month)

    def _card(self):
        f = QFrame()
        f.setObjectName("moCard")
        lay = QVBoxLayout(f)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        return f, lay

    def _build_body(self):
        # sol kart: sekmeler + arama + liste
        self.left_card, lv = self._card()

        tabs_host = self._tp(QWidget())
        tw = QHBoxLayout(tabs_host)
        tw.setContentsMargins(0, 0, 0, 0)
        seg = QFrame()
        seg.setObjectName("moSeg")
        th = QHBoxLayout(seg)
        th.setContentsMargins(2, 2, 2, 2)
        th.setSpacing(2)
        tw.addWidget(seg)
        tw.addStretch()
        self._tab_btns = {}
        for key, label in TABS:
            b = self._btn(label, "moTab")
            b.setCheckable(True)
            b.setChecked(key == self._tab)
            b.clicked.connect(lambda _=False, k=key: self._set_tab(k))
            th.addWidget(b)
            kalin_genislik(b)
            self._tab_btns[key] = b
        self.tabs_scroll = QScrollArea()
        self.tabs_scroll.setWidgetResizable(True)
        self.tabs_scroll.setFrameShape(QFrame.NoFrame)
        self.tabs_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabs_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tabs_scroll.setFixedHeight(42)
        self.tabs_scroll.viewport().setObjectName("moTp")
        self.tabs_scroll.setWidget(tabs_host)
        lv.addWidget(self.tabs_scroll)

        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("moSearch")
        self.search.setPlaceholderText("Bu ay\u0131n notlar\u0131nda ara\u2026")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(_icon("search", self.c["text_secondary"]), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(lambda _t: self._render())
        self.btn_copy = self._btn("Listeyi kopyala", "moGhost")
        self.btn_copy.setIcon(_icon("copy", self.c["text_primary"], 16))
        self.btn_copy.setIconSize(QSize(16, 16))
        self.btn_copy.clicked.connect(self._copy)
        srow.addWidget(self.search, 1)
        srow.addWidget(self.btn_copy)
        lv.addLayout(srow)

        meta = QHBoxLayout()
        meta.setSpacing(8)
        self.lbl_count = self._lbl("", "moMeta")
        self.btn_tagclear = self._btn("", "moChip")
        self.btn_tagclear.setIcon(_icon("x", self.c["text_secondary"], 12, 2.0))
        self.btn_tagclear.setIconSize(QSize(12, 12))
        self.btn_tagclear.setLayoutDirection(Qt.RightToLeft)
        self.btn_tagclear.clicked.connect(lambda: self._toggle_tag(self._tag))
        self.btn_tagclear.setVisible(False)
        meta.addWidget(self.lbl_count)
        meta.addWidget(self.btn_tagclear)
        meta.addStretch()
        lv.addLayout(meta)

        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(0)
        lv.addLayout(self.list_box)
        lv.addStretch()

        # sag sutun: takvim + sik gecen konular
        self.right_col = self._tp(QWidget())
        rv = QVBoxLayout(self.right_col)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(12)
        self.right_col.setFixedWidth(300)

        cal_card, cv = self._card()
        head = QHBoxLayout()
        head.addWidget(self._lbl("Not yaz\u0131lan g\u00fcnler", "moCardTitle"))
        head.addStretch()
        self.lbl_cal_tab = self._lbl("", "moHelper")
        head.addWidget(self.lbl_cal_tab)
        cv.addLayout(head)
        self.grid_cal = _MonthGrid(self.c)
        self.grid_cal.bugun = servis_bugunu(self.services)
        cv.addWidget(self.grid_cal)
        rv.addWidget(cal_card)

        tag_card, tv = self._card()
        th2 = QHBoxLayout()
        th2.setSpacing(6)
        th2.addWidget(self._lbl("S\u0131k ge\u00e7en konular", "moCardTitle"))
        self.tags_info = self._lbl("", "moInfo")
        self.tags_info.setPixmap(_icon("info", self.c["text_secondary"], 16).pixmap(QSize(16, 16)))
        self.tags_info.setToolTip(TAG_YARDIM)
        th2.addWidget(self.tags_info)
        th2.addStretch()
        tv.addLayout(th2)
        self.tags_box = QVBoxLayout()
        self.tags_box.setSpacing(2)
        tv.addLayout(self.tags_box)
        rv.addWidget(tag_card)
        rv.addStretch()

        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(12)
        self.grid.addWidget(self.left_card, 0, 0)
        self.grid.addWidget(self.right_col, 0, 1)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 0)
        self.grid.setAlignment(self.left_card, Qt.AlignTop)

        content = self._tp(QWidget())
        content.setMaximumWidth(ICERIK_AZAMI)
        content.setLayout(self.grid)
        holder = self._tp(QWidget())
        wrap = QHBoxLayout(holder)
        wrap.setContentsMargins(0, 0, 4, 24)
        wrap.addWidget(content, 100)
        wrap.addStretch(1)
        wrap.setAlignment(content, Qt.AlignTop)
        self.setWidget(holder)
