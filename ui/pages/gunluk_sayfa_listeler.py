"""Gunluk Kayit sayfasinin listeleri: gun ozeti, ders dagilimi, oturumlar ve gorevler (mixin)."""
import logging
import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QWidget
from ui import mesaj_kutusu

from ui.pages.gunluk_bilesenleri import C, _fmt, _tp, _lbl, _hairline, _dot, _clear, _SessionRow, _TaskRow

_log = logging.getLogger("derstakip.ui.pages.daily_log_page")


class GunlukListeler:
    """DailyLogPage karisimi: ozet / oturum / gorev listeleri; durum DailyLogPage'dedir."""

    def _hint(self, text):
        lbl = _lbl(text, "muted", wrap=True)
        lbl.setContentsMargins(0, 4, 0, 4)
        return lbl

    # ---- ozet
    def _render_summary(self, s):
        mut, sec = C["text_muted"], C["text_secondary"]
        if not s:
            for w in (self.oz_calisma, self.oz_kazanilan, self.oz_kullanilan, self.oz_ceza, self.oz_gorev):
                w.ayarla("—", mut)
            self.oz_cubuk.ayarla(0)
            self.oz_hedef.setText("Veri yüklenemedi.")
            return
        total, pct = s["total_work_seconds"], s["goal_pct"]
        self.oz_calisma.ayarla(_fmt(total), None if total else mut)
        self.oz_cubuk.ayarla(pct / 100.0)
        self.oz_hedef.setText(f"Hedef {_fmt(s['goal_seconds'])} · %{pct}")
        earned, used, pen = s["break_earned_seconds"], s["break_used_seconds"], s["penalty_seconds"]
        self.oz_kazanilan.ayarla(_fmt(earned), C["mola_yazi"] if earned else mut)
        self.oz_kullanilan.ayarla(_fmt(used), None if used else mut)
        self.oz_ceza.ayarla(_fmt(pen), C["asim_yazi"] if pen else mut)
        done, tot = s["tasks_done"], s["tasks_total"]
        self.oz_gorev.ayarla(f"{done}<span style=\"font-size:14px; font-weight:400; color:{sec};\"> / {tot}</span>",
                             None if tot else mut)

    def _render_by_course(self, rows):
        _clear(self.by_course_flow)
        self.by_course_w.setVisible(bool(rows))
        for c in rows:
            item = _tp(QWidget())
            h = QHBoxLayout(item)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            h.addWidget(_dot(c.get("course_color") or C["text_muted"]))
            lbl = _lbl(f"{html.escape(str(c['course_name']))} <b style=\"color:{C['text_primary']}; font-weight:600;\">"
                       f"{_fmt(c['seconds'])}</b>", "muted")
            lbl.setTextFormat(Qt.RichText)
            h.addWidget(lbl)
            self.by_course_flow.addWidget(item)

    # ---- calisma gecmisi
    def _render_sessions(self, sessions):
        _clear(self.sessions_body)
        self.lbl_oturum.setText(f"{len(sessions)} oturum" if sessions else "")
        self.zaman.set_data(sessions, self._gun_basi())
        if not sessions:
            self.sessions_body.addWidget(self._hint("Bu gün için çalışma kaydı yok."))
            return
        for i, sess in enumerate(sessions):
            if i:
                self.sessions_body.addWidget(_hairline())
            sid = sess["session_id"]
            row = _SessionRow(sess, lambda checked=False, s=sid, sl=sess["work_seconds"],
                              st=sess["start_time"], et=sess["end_time"]: self._delete_session(s, sl, st, et))
            self.sessions_body.addWidget(row)

    def _delete_session(self, session_id, secs, start_t, end_t):
        if not mesaj_kutusu.soru(
            self,
            "Oturumu Sil",
            f"Bu oturum silinecek:\n\n"
            f"Saat: {start_t} - {end_t}\n"
            f"Süre: {_fmt(secs)}\n\n"
            f"Bu oturumdan kazandığın mola geri alınır; cezalar değişmez.\n\n"
            f"Emin misin?",
        ):
            return
        try:
            ok = self.services.daily_log.delete_work_session(session_id)
            if ok:
                self._refresh_all(reload_notes=False)
            else:
                mesaj_kutusu.uyari(self, "Oturum silinemedi", "Oturum şu an silinemedi. Biraz sonra yeniden deneyebilirsin.")
        except Exception as e:
            mesaj_kutusu.hata(self, "Oturum silinemedi", "Oturum şu an silinemedi. Biraz sonra yeniden deneyebilirsin.")

    # ---- gorevler
    def _reload_task_courses(self):
        try:
            courses = self.services.courses.list_active()
        except Exception:
            courses = []
        current = self.task_course.currentData()
        self.task_course.blockSignals(True)
        self.task_course.clear()
        self.task_course.addItem("Ders yok", None)
        for c in courses:
            self.task_course.addItem(c["name"], c["id"])
        idx = self.task_course.findData(current)
        if idx >= 0:
            self.task_course.setCurrentIndex(idx)
        self.task_course.blockSignals(False)

    def _render_tasks(self, tasks):
        _clear(self.tasks_body)
        done = sum(1 for t in tasks if t["is_completed"])
        self.lbl_gorev.setText(f"{done} / {len(tasks)}" if tasks else "")
        if not tasks:
            self.tasks_body.addWidget(self._hint("Görev yok. Yukarıdan ekleyebilirsin."))
            return
        for i, t in enumerate(tasks):
            course_name = ""
            if t["subject_id"]:
                try:
                    c = self.services.courses.get(t["subject_id"])
                    if c:
                        course_name = c["name"]
                except Exception:
                    pass
            if i:
                self.tasks_body.addWidget(_hairline())
            row = _TaskRow(t["title"], course_name, bool(t["is_completed"]))
            row.clicked.connect(lambda tid=t["id"]: self._on_task_clicked(tid))
            self.tasks_body.addWidget(row)

    def _on_task_clicked(self, task_id):
        if task_id is None:
            return
        try:
            self.services.daily_log.toggle_task(task_id)
            self._refresh_all(reload_notes=False)
        except Exception as e:
            mesaj_kutusu.hata(self, "Görev güncellenemedi", "Görev şu an güncellenemedi. Biraz sonra yeniden deneyebilirsin.")

    def _add_task(self):
        if not self.services:
            return
        title = self.task_input.text().strip()
        if not title:
            return
        subject_id = self.task_course.currentData()
        try:
            self.services.daily_log.add_task(self.current_date.isoformat(), title, subject_id)
            self.task_input.clear()
            self._refresh_all(reload_notes=False)
        except Exception as e:
            mesaj_kutusu.hata(self, "Görev eklenemedi", "Görev şu an eklenemedi. Yazdığın metin kutuda duruyor; biraz sonra yeniden deneyebilirsin.")
