"""Takvim sayfasinin secili gun paneli: notlar ve yapilacaklar."""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QCheckBox, QDialog, QMessageBox
from PySide6.QtCore import Qt
from ui.tokens import COLORS as C, FONTS as F
from ui.components import TextButton
from ui import mesaj_kutusu
from ui.duz_metin import duz_etiket
from ui.pages.takvim_bilesenleri import _hline, _caption, _CHECK_STYLE, NoteDialog


class TakvimNotlari:
    # ---- Notlar ----
    def _update_notes(self, sel):
        self._clear(self._notes_container)
        notes = self.store.get_notes(sel)
        if not notes:
            self._empty(self._notes_container, "Bu gün için henüz not eklenmemiş.")
            return
        type_labels = {"daily": "Günlük", "course": "Ders", "review": "Değerlendirme"}
        for n in notes:
            card = QWidget()
            cl = QVBoxLayout(card)
            cl.setContentsMargins(0, 10, 0, 10)
            cl.setSpacing(3)

            head = QHBoxLayout()
            tag_text = type_labels.get(n.get("note_type"), "Not")
            if n.get("course"):
                tag_text += f"  ·  {n['course']}"
            head.addWidget(_caption(tag_text))
            head.addStretch()
            eb = TextButton("Düzenle")
            eb.clicked.connect(lambda ch=False, note=n: self._edit_note(note))
            db = TextButton("Sil")
            db.clicked.connect(lambda ch=False, note=n: self._delete_note(note))
            head.addWidget(eb)
            head.addWidget(db)
            cl.addLayout(head)

            if n.get("title"):
                tl = duz_etiket(n["title"])
                tl.setStyleSheet(f"color: {C['text_primary']}; font-size: {F['size_body']}px; "
                                 f"font-weight: {F['weight_semibold']}; background: transparent;")
                cl.addWidget(tl)
            body = duz_etiket(n.get("content") or "")
            body.setStyleSheet(f"color: {C['text_secondary']}; font-size: {F['size_label']}px; background: transparent;")
            body.setWordWrap(True)
            cl.addWidget(body)
            self._notes_container.addWidget(card)
            self._notes_container.addWidget(_hline())

    # ---- Yapilacaklar ----
    def _update_todos(self, sel):
        self._clear(self._todo_container)
        todos = self.store.get_todos(sel)
        if not todos:
            self._empty(self._todo_container, "Bu gün için yapılacak bir görev yok.")
            return
        for t in todos:
            row = QWidget()
            row.setFixedHeight(36)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 0, 0, 0)
            cb = QCheckBox(t["title"].replace("&", "&&"))    # tek "&" kisayol sayilip gizlenirdi
            cb.setChecked(bool(t["completed"]))
            cb.setStyleSheet(_CHECK_STYLE)
            cb.setCursor(Qt.PointingHandCursor)
            cb.stateChanged.connect(lambda st, tid=t["id"]: self._toggle_todo(tid, st))
            db = TextButton("Sil")
            db.clicked.connect(lambda ch=False, tid=t["id"]: self._delete_todo(tid))
            rl.addWidget(cb)
            rl.addStretch()
            rl.addWidget(db)
            self._todo_container.addWidget(row)

    def _yaz(self, islem):
        """Takvim dosyasina yazar; yazilamazsa (or. kilitli) sakin bir mesaj gosterir. True = yazildi."""
        try:
            islem()
            return True
        except Exception:                                       # noqa: BLE001 - ayrinti kayda gider
            mesaj_kutusu.hata(self, "Kaydedilemedi",
                              "Takvim dosyası şu an kullanılamıyor. Biraz sonra yeniden deneyebilirsin.")
            return False

    def _add_todo(self):
        title = self._todo_input.text().strip()
        if not title: return
        if not self._yaz(lambda: self.store.add_todo(self._selected_date, title)):
            return                                              # yazdigi metin kutuda kalir
        self._todo_input.clear()
        self._update_todos(self._selected_date)

    def _toggle_todo(self, tid, state):
        if not self._yaz(lambda: self.store.toggle_todo(tid, bool(state))):
            self._update_todos(self._selected_date)             # isaret gercek duruma doner

    def _delete_todo(self, tid):
        if self._yaz(lambda: self.store.delete_todo(tid)):
            self._update_todos(self._selected_date)

    # ---- Not islemleri ----
    def _add_note(self):
        self._notu_kaydet(NoteDialog(self, self._selected_date), lambda r: self.store.add_note(
            self._selected_date, r["title"], r["content"], r["note_type"], r["course"]))

    def _notu_kaydet(self, dlg, yaz):
        """Kayit basarisizsa pencere ayni metinle yeniden acilir: yazilan not kaybolmaz."""
        while dlg.exec() == QDialog.Accepted:
            if self._yaz(lambda: yaz(dlg.result_data)):
                self._update_notes(self._selected_date)
                return

    def _edit_note(self, n):
        self._notu_kaydet(NoteDialog(self, self._selected_date, note=n), lambda r: self.store.update_note(
            n["id"], r["title"], r["content"], r["note_type"], r["course"]))

    def _delete_note(self, n):
        if QMessageBox.question(self, "Notu sil", "Bu not silinsin mi?") == QMessageBox.Yes:
            if self._yaz(lambda: self.store.delete_note(n["id"])):
                self._update_notes(self._selected_date)
