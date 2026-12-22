"""Bildirimler sayfası: varsayılan "Önemli" görünüm (kamera tek-olay bildirimleri hariç), "Tümü" sekmesi, tümünü okundu say."""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton,
    QListWidget, QListWidgetItem, QMessageBox
)
from PySide6.QtCore import Qt, QSize
from ui import mesaj_kutusu

from services.notification_service import (
    CAT_SESSION, CAT_BREAK, CAT_PENALTY, CAT_REMINDER,
    CAT_SYSTEM, CAT_CAMERA, CAT_TASK, CAT_DAILY,
)
from ui.tokens import COLORS, DURUM, RADIUS, SPACING, TYPO, kart_qss
from ui.duz_metin import duz_yap
from ui.pages.program_yardimci import AY_KISA

CATEGORY_ICONS = {
    CAT_SESSION: "\U0001F4D6",
    CAT_BREAK: "☕",
    CAT_PENALTY: "⚠️",
    CAT_REMINDER: "⏰",
    CAT_SYSTEM: "⚙️",
    CAT_CAMERA: "\U0001F4F7",
    CAT_TASK: "✅",
    CAT_DAILY: "\U0001F4CA",
}

# Kategori şeridi: durum renkleri anlam taşır (mavi yalnız birincil eylemde); gerisi sakin gri.
CATEGORY_COLORS = {
    CAT_SESSION: DURUM["calisma"],
    CAT_BREAK: DURUM["mola"],
    CAT_PENALTY: DURUM["asim"],
    CAT_TASK: DURUM["calisma"],
    CAT_REMINDER: COLORS["text_secondary"],
    CAT_SYSTEM: COLORS["text_muted"],
    CAT_CAMERA: COLORS["text_secondary"],
    CAT_DAILY: COLORS["text_secondary"],
}

FILTRELER = [
    ("onemli", "Önemli"),
    ("all", "Tümü"),
    ("unread", "Okunmamış"),
    (CAT_CAMERA, "Kamera"),
]


def _fmt_ago(iso):
    if not iso:
        return ""
    try:
        from datetime import datetime
        ts = datetime.fromisoformat(iso)
        now = datetime.now(ts.tzinfo) if ts.tzinfo else datetime.now()
        delta = (now - ts).total_seconds()
        if delta < 60:
            return "az önce"
        if delta < 3600:
            return f"{int(delta // 60)} dk önce"
        if delta < 86400:
            return f"{int(delta // 3600)} sa önce"
        if delta < 604800:
            return f"{int(delta // 86400)} gün önce"
        return f"{ts.day} {AY_KISA[ts.month - 1]} {ts.year}"
    except Exception:
        return iso[:16]


class NotificationsPage(QWidget):
    def __init__(self, services=None):
        super().__init__()
        self.services = services
        self.current_filter = "onemli"
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACING["page_margin"], SPACING["page_margin"],
                                 SPACING["page_margin"], SPACING["page_margin"])
        outer.setSpacing(SPACING["section_gap"])

        top = QHBoxLayout()
        title = QLabel("Bildirimler")
        title.setStyleSheet(f"font-size: {TYPO['size_title']}px; font-weight: 600; color: {COLORS['text_primary']};")
        top.addWidget(title)
        self.unread_lbl = QLabel("")
        self.unread_lbl.setStyleSheet(
            f"background: {COLORS['bg_selected']}; color: {COLORS['text_secondary']}; "
            f"border-radius: {RADIUS['btn_sm']}px; padding: 3px 10px; font-size: {TYPO['size_hint']}px;")
        top.addWidget(self.unread_lbl)
        top.addStretch()

        # Tek birincil düğme (mavi)
        self.btn_mark_all = QPushButton("Tümünü okundu say")
        self.btn_mark_all.setObjectName("primary")
        self.btn_mark_all.setCursor(Qt.PointingHandCursor)
        self.btn_mark_all.setStyleSheet(
            f"QPushButton {{ background: {COLORS['accent_btn']}; color: {COLORS['accent_text']}; "
            f"border: 1px solid {COLORS['accent_btn']}; border-bottom: 2px solid {COLORS['accent_golge']}; "
            f"border-radius: {RADIUS['btn']}px; padding: 8px 16px; font-size: {TYPO['size_label']}px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {COLORS['accent_btn_hover']}; }}")
        self.btn_mark_all.clicked.connect(self._mark_all_read)
        top.addWidget(self.btn_mark_all)
        outer.addLayout(top)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(SPACING["item_gap"])
        self.filter_buttons = {}
        for key, label in FILTRELER:
            btn = QPushButton(label)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setCheckable(True)
            btn.setChecked(key == self.current_filter)
            btn.setStyleSheet(
                f"QPushButton {{ background: {COLORS['fill']}; color: {COLORS['text_primary']}; "
                f"border: 1px solid {COLORS['text_secondary']}; border-radius: 15px; "
                f"padding: 6px 14px; font-size: {TYPO['size_hint']}px; font-weight: 500; }}"
                f"QPushButton:hover {{ background: {COLORS['fill_hover']}; color: {COLORS['text_primary']}; }}"
                f"QPushButton:checked {{ background: {COLORS['ink']}; color: {COLORS['ink_yazi']}; "   # Kâğıt cipi
                f"border: 1px solid {COLORS['ink']}; }}")
            btn.clicked.connect(lambda checked=False, k=key: self._set_filter(k))
            self.filter_buttons[key] = btn
            filter_row.addWidget(btn)
        filter_row.addStretch()
        outer.addLayout(filter_row)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(
            f"QListWidget {{ {kart_qss()} padding: 8px; }}")
        self.list_widget.itemClicked.connect(self._on_click)
        outer.addWidget(self.list_widget, 1)

        bottom = QHBoxLayout()
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: {TYPO['size_hint']}px;")
        bottom.addWidget(self.status_lbl)
        bottom.addStretch()

        btn_clear = QPushButton("Okunmuşları temizle")
        btn_clear.setCursor(Qt.PointingHandCursor)
        btn_clear.setStyleSheet(
            f"QPushButton {{ background: {COLORS['fill']}; color: {COLORS['text_primary']}; "
            f"border: 1px solid {COLORS['ink']}; border-radius: {RADIUS['btn']}px; "
            f"padding: 6px 14px; font-size: {TYPO['size_hint']}px; }}"
            f"QPushButton:hover {{ background: {COLORS['bg_hover']}; color: {COLORS['text_primary']}; }}")
        btn_clear.clicked.connect(self._clear_read)
        bottom.addWidget(btn_clear)
        outer.addLayout(bottom)

    def _set_filter(self, key):
        self.current_filter = key
        for k, btn in self.filter_buttons.items():
            btn.setChecked(k == key)
        self._refresh()

    def _items(self, svc):
        f = self.current_filter
        if f == "onemli":
            return svc.list_onemli()
        if f == "unread":
            return svc.list_all(unread_only=True)
        if f == "all":
            return svc.list_all()
        return svc.list_all(category=f)

    def _refresh(self):
        if not self.services or not hasattr(self.services, "notifications"):
            return
        try:
            svc = self.services.notifications
            items = self._items(svc)
            self.list_widget.clear()

            toplam_okunmamis = svc.unread_count()
            onemli_okunmamis = svc.unread_count_onemli()
            if self.current_filter == "onemli":
                self.unread_lbl.setText(f"{onemli_okunmamis} okunmamış")
            else:
                self.unread_lbl.setText(f"{toplam_okunmamis} okunmamış")

            if not items:
                self._show_empty()
                self.status_lbl.setText("Bildirim yok")
                return
            for notif in items:
                self._add_item(notif)

            gizli = toplam_okunmamis - onemli_okunmamis
            if self.current_filter == "onemli" and gizli > 0:
                self.status_lbl.setText(f"{len(items)} bildirim · {gizli} kamera olayı Tümü sekmesinde")
            else:
                self.status_lbl.setText(f"{len(items)} bildirim")
        except Exception as e:
            import traceback
            traceback.print_exc()
            mesaj_kutusu.hata(self, "Bildirimler yüklenemedi", "Bildirimler şu an yüklenemedi. Biraz sonra yeniden deneyebilirsin.")

    def _show_empty(self):
        item = QListWidgetItem(self.list_widget)
        item.setFlags(Qt.NoItemFlags)
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(20, 60, 20, 60)
        l.setAlignment(Qt.AlignCenter)
        lbl = QLabel("Şimdilik önemli bir bildirim yok" if self.current_filter == "onemli" else "Bildirim yok")
        lbl.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: {TYPO['size_body']}px; font-weight: 500;")
        lbl.setAlignment(Qt.AlignCenter)
        l.addWidget(lbl)
        item.setSizeHint(QSize(0, 160))
        self.list_widget.setItemWidget(item, w)

    def _add_item(self, notif):
        item = QListWidgetItem(self.list_widget)
        item.setData(Qt.UserRole, notif["id"])

        is_read = bool(notif["is_read"])
        category = notif["category"]
        color = CATEGORY_COLORS.get(category, COLORS["text_secondary"])
        icon = CATEGORY_ICONS.get(category, "")

        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(SPACING["sm"])

        left = QFrame()
        left.setFixedWidth(4)
        left.setStyleSheet(f"background: {color}; border-radius: 2px;")
        h.addWidget(left)

        icon_lbl = QLabel(icon)
        icon_lbl.setStyleSheet(f"font-size: 18px; color: {color};")
        icon_lbl.setFixedWidth(30)
        h.addWidget(icon_lbl)

        content = QVBoxLayout()
        content.setSpacing(3)
        title_row = QHBoxLayout()
        title = duz_yap(QLabel(notif["title"]))
        title.setStyleSheet(
            f"color: {COLORS['text_secondary'] if is_read else COLORS['text_primary']}; "
            f"font-size: {TYPO['size_label']}px; font-weight: {500 if is_read else 600};")
        title_row.addWidget(title)
        title_row.addStretch()
        time_lbl = QLabel(_fmt_ago(notif["created_at"]))
        time_lbl.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: {TYPO['size_hint']}px;")
        title_row.addWidget(time_lbl)
        content.addLayout(title_row)

        if notif.get("message"):
            msg = duz_yap(QLabel(notif["message"]))
            msg.setStyleSheet(
                f"color: {COLORS['text_muted'] if is_read else COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px;")
            msg.setWordWrap(True)
            content.addWidget(msg)
        h.addLayout(content, 1)

        btn_del = QPushButton("×")
        btn_del.setFixedSize(24, 24)
        btn_del.setCursor(Qt.PointingHandCursor)
        btn_del.setToolTip("Sil")
        btn_del.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {COLORS['text_muted']}; border: none; font-size: 16px; }}"
            f"QPushButton:hover {{ color: {COLORS['text_primary']}; }}")
        nid = notif["id"]
        btn_del.clicked.connect(lambda checked=False, i=nid: self._delete(i))
        h.addWidget(btn_del)

        item.setSizeHint(w.sizeHint())
        self.list_widget.addItem(item)
        self.list_widget.setItemWidget(item, w)

    def _on_click(self, item):
        nid = item.data(Qt.UserRole)
        if nid is None:
            return
        try:
            self.services.notifications.mark_read(nid)
            self._refresh()
        except Exception:
            pass

    def _mark_all_read(self):
        try:
            self.services.notifications.mark_all_read()
            self._refresh()
        except Exception:
            mesaj_kutusu.hata(self, "Güncellenemedi", "Bildirimler şu an okundu yapılamadı. Biraz sonra yeniden "
                                                      "deneyebilirsin.")

    def _delete(self, nid):
        try:
            self.services.notifications.delete(nid)
            self._refresh()
        except Exception:
            mesaj_kutusu.hata(self, "Silinemedi", "Bildirim şu an silinemedi. Biraz sonra yeniden deneyebilirsin.")

    def _clear_read(self):
        reply = QMessageBox.question(self, "Temizle", "Okunmuş tüm bildirimler silinsin mi?",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            try:
                self.services.notifications.delete_all_read()
                self._refresh()
            except Exception:
                mesaj_kutusu.hata(self, "Silinemedi", "Okunan bildirimler şu an silinemedi. Biraz sonra yeniden "
                                                      "deneyebilirsin.")

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh()
