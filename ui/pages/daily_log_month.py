"""Gunluk Kayit Defteri - "Ay bakisi" (aylik not gorunumu).

Bagimsiz modul: yalnizca services.daily_log.get_daily_notes(tarih) cagrisini kullanir
(YAZMA YOK, veritabani/servis degismez). Kaydedilmemis (ekrandaki) notlari ASLA gostermez:
veriyi dogrudan servisten okur.

Kurallar (spec):
  * Etiket: '#' + 1+ Unicode harf/rakam/_ ; karsilastirma: I->i degil, '\u0130'->i, 'I'->\u0131, sonra kucuk harf.
    Ayni notta tekrar = 1; sayi = benzersiz GUN sayisi; not metninden yuklemede ayiklanir.
  * Arama: aktif ay + sekme, canli, buyuk/kucuk harf duyarsiz, Turkce duyarli, eslesme vurgulu
    (vurgu = vurgu rengi %20), etiket filtresi ile VE.
  * Kopyala: gorunen liste -> duz metin; baslik 'Kasim 2026 \u2013 Zorlandiklarim'; en yeni ustte.
"""
import calendar
import html
import re
from datetime import date

from core.gun import servis_bugunu

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QScrollArea, QApplication
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontMetrics

from ui.duz_metin import ipucu_ayarla
from ui.pages.gunluk_ay_yardimci import (  # noqa: F401
    MONTHS, MONTHS_SHORT, WEEKDAYS, TABS, TAG_RE, TAG_YARDIM, _norm, _tags, _mix, _highlight_html, _short_date, _icon,
)
from ui.pages.gunluk_ay_bilesenleri import _FlowLayout, _Row, _Bar, _MonthGrid  # noqa: F401
from ui.pages.gunluk_ay_kurulum import AyKurulumu


# --- ana gorunum --------------------------------------------------------------------
class MonthOverview(AyKurulumu, QScrollArea):
    """G\u00f6vde (kaydirilabilir). Ust cubuk: self.top_bar (sayfa yerlestirir)."""

    def __init__(self, services, colors):
        super().__init__()
        self.services = services
        self.c = colors
        today = servis_bugunu(services)
        self.year, self.month_no = today.year, today.month
        self._tab = "difficulties"
        self._tag = None
        self.secili = None          # Gun gorunumunde acik olan tarih (takvimde secili gosterilir)
        self._cache = {}
        self._visible = []
        self._two = True
        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.timeout.connect(lambda: self.btn_copy.setText("Listeyi kopyala"))

        qss = self._qss()
        self.setStyleSheet(qss)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setObjectName("moTp")
        self._build_top_bar(qss)
        self._build_body()
        self._render()

    # ------------------------------------------------------------ disariya acik
    def reload(self):
        """Servisten taze veri (Ay moduna girerken / sayfa gorununce)."""
        self._cache.clear()
        self._render()

    def shift_month(self, delta):
        m = self.month_no - 1 + delta
        self.year += m // 12
        self.month_no = m % 12 + 1
        self._tag = None
        self._render()

    def go_this_month(self):
        today = servis_bugunu(self.services)
        if (self.year, self.month_no) != (today.year, today.month):
            self.year, self.month_no = today.year, today.month
            self._tag = None
            self._render()

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    # ------------------------------------------------------------ yerlesim
    def resizeEvent(self, event):
        super().resizeEvent(event)
        two = self.viewport().width() >= 700      # sag sutun 300 px + sol kart en az ~390 px
        if two != self._two:
            self._two = two
            self.grid.removeWidget(self.left_card)
            self.grid.removeWidget(self.right_col)
            self.grid.addWidget(self.left_card, 0, 0)
            if two:
                self.grid.addWidget(self.right_col, 0, 1)
                self.right_col.setFixedWidth(300)
            else:
                self.grid.addWidget(self.right_col, 1, 0)
                self.right_col.setMinimumWidth(0)
                self.right_col.setMaximumWidth(16777215)
            self.grid.setAlignment(self.left_card, Qt.AlignTop)

    # ------------------------------------------------------------ veri
    def _month_data(self):
        key = (self.year, self.month_no)
        if key not in self._cache:
            data = {}
            svc = getattr(self.services, "daily_log", None) if self.services else None
            if svc:
                for d in range(1, calendar.monthrange(*key)[1] + 1):
                    dt = date(key[0], key[1], d)
                    try:
                        notes = svc.get_daily_notes(dt.isoformat()) or {}
                    except Exception:
                        notes = {}
                    data[dt] = {k: str(notes.get(k) or "") for k, _ in TABS}
            self._cache[key] = data
        return self._cache[key]

    def _tab_label(self):
        return dict(TABS)[self._tab]

    def _tab_notes(self):
        data = self._month_data()
        out = []
        for d in sorted(data, reverse=True):          # en yeni ustte
            t = data[d].get(self._tab, "").strip()
            if t:
                out.append((d, t))
        return out

    # ------------------------------------------------------------ eylemler
    def _set_tab(self, key):
        self._tab = key
        self._tag = None
        for k, b in self._tab_btns.items():
            b.setChecked(k == key)
        self._render()

    def _toggle_tag(self, tag):
        self._tag = None if (tag is None or tag == self._tag) else tag
        self._render()

    def _copy(self):
        if not self._visible:
            return
        lines = [f"{MONTHS[self.month_no - 1]} {self.year} \u2013 {self._tab_label()}"]
        for d, t in self._visible:
            flat = re.sub(r"\s*[\r\n]+\s*", " ", t.strip())
            lines.append(f"{_short_date(d)}: {flat}")
        QApplication.clipboard().setText("\n".join(lines))
        self.btn_copy.setText("Kopyaland\u0131")
        self._copy_timer.start(1500)

    # ------------------------------------------------------------ cizim
    def _clear(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                self._clear(item.layout())

    def _hairline(self):
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {self.c['border']}; border: none;")
        return line

    def _render(self):
        c = self.c
        notes = self._tab_notes()
        note_tags = {d: _tags(t) for d, t in notes}
        days_by_tag = {}
        for d, tg in note_tags.items():
            for x in tg:
                days_by_tag.setdefault(x, set()).add(d)
        if self._tag and self._tag not in days_by_tag:
            self._tag = None

        q = _norm(self.search.text().strip())
        vis = [(d, t) for d, t in notes
               if (not self._tag or self._tag in note_tags[d]) and (not q or q in _norm(t))]
        self._visible = vis

        # ust cubuk
        self.lbl_title.setText(f"{MONTHS[self.month_no - 1]} {self.year}")
        today = servis_bugunu(self.services)
        self.grid_cal.bugun = today
        self.grid_cal.secili = self.secili
        self.btn_this.setEnabled((self.year, self.month_no) != (today.year, today.month))

        # takvim
        self.grid_cal.set_data(self.year, self.month_no, {d.day for d, _ in notes})
        self.lbl_cal_tab.setText(self._tab_label())

        # sayac + etiket filtresi
        self.lbl_count.setText(f"{len(vis)} not \u00b7 {len({d for d, _ in vis})} g\u00fcn")
        self.btn_tagclear.setVisible(bool(self._tag))
        if self._tag:
            self.btn_tagclear.setText(f"#{self._tag}")
            self.btn_tagclear.setToolTip("Etiket filtresini kald\u0131r")
        self.btn_copy.setEnabled(bool(vis))

        # liste
        self._clear(self.list_box)
        if not notes:
            self.list_box.addWidget(self._empty("Bu ay i\u00e7in not yok",
                                                "G\u00fcn g\u00f6r\u00fcn\u00fcm\u00fcnde not yazd\u0131\u011f\u0131nda burada listelenir."))
        elif not vis:
            self.list_box.addWidget(self._empty("E\u015fle\u015fen not yok",
                                                "Aramay\u0131 de\u011fi\u015ftir ya da etiket filtresini kald\u0131r."))
        else:
            hl = _mix(c["asim"], c["bg_sidebar"], 0.22)
            for i, (d, t) in enumerate(vis):
                if i:
                    self.list_box.addWidget(self._hairline())
                self.list_box.addWidget(self._note_item(d, t, note_tags[d], q, hl))

        # sik gecen konular
        self._clear(self.tags_box)
        ranked = sorted(((len(v), k) for k, v in days_by_tag.items()), key=lambda x: (-x[0], x[1]))[:8]
        if not ranked:
            self.tags_box.addWidget(self._lbl("Bu ay bu ba\u015fl\u0131kta etiket yok.", "moMeta"))
        top = ranked[0][0] if ranked else 1
        for cnt, tag in ranked:
            self.tags_box.addWidget(self._tag_row(tag, cnt, cnt / float(top)))

    def _empty(self, title, helper):
        w = self._tp(QWidget())
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 28, 0, 28)
        v.setSpacing(4)
        t = self._lbl(title, "moEmptyTitle")
        t.setAlignment(Qt.AlignCenter)
        h = self._lbl(helper, "moHelper", wrap=True)
        h.setAlignment(Qt.AlignCenter)
        v.addWidget(t)
        v.addWidget(h)
        return w

    def _note_item(self, d, text, tags, q, hl_color):
        w = self._tp(QWidget())
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 10, 0, 10)
        v.setSpacing(2)
        v.addWidget(self._lbl(f"{_short_date(d)} {WEEKDAYS[d.weekday()]}", "moDate"))
        body = self._lbl("", "moBody", wrap=True)
        body.setTextFormat(Qt.RichText)
        body.setText(_highlight_html(text, q, hl_color))
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(body)
        if tags:
            chips = self._tp(QWidget())
            flow = _FlowLayout(chips, 6, 6)
            for tg in tags:
                b = self._btn(f"#{tg}", "moChip")
                b.setProperty("sel", "true" if tg == self._tag else "false")
                b.setToolTip("Bu etikete g\u00f6re filtrele")
                b.clicked.connect(lambda _=False, t=tg: self._toggle_tag(t))
                flow.addWidget(b)
            v.addSpacing(4)
            v.addWidget(chips)
        return w

    def _tag_row(self, tag, count, ratio):
        row = _Row()
        row.setObjectName("moTagRow")
        row.setProperty("sel", "true" if tag == self._tag else "false")
        row.setToolTip("Bu etikete g\u00f6re filtrele")
        h = QHBoxLayout(row)
        row.setMinimumHeight(28)
        h.setContentsMargins(6, 2, 6, 2)
        h.setSpacing(10)
        name = self._lbl("", "moTagName")
        name.setFixedWidth(84)
        full = f"#{tag}"
        name.setText(QFontMetrics(name.font()).elidedText(full, Qt.ElideRight, 84))
        ipucu_ayarla(name, full)
        h.addWidget(name)
        h.addWidget(_Bar(ratio, self.c), 1)
        cnt = self._lbl(str(count), "moTagCount")
        cnt.setFixedWidth(20)
        cnt.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(cnt)
        row.clicked.connect(lambda t=tag: self._toggle_tag(t))
        return row
