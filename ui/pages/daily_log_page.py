"""Gunluk Kayit Defteri sayfasi (Gun gorunumu + Ay bakisi).

Renkler yalniz ui/tokens.py (gunluk_ortak.PALET). Servis cagrilari:
  services.daily_log: get_daily_summary / get_daily_work_sessions / get_daily_tasks /
                      get_daily_notes / get_daily_report / delete_work_session /
                      toggle_task / add_task / save_daily_notes
  services.courses:   list_active() / get(id)
Koc'un "Gunluge ekle" ile yazdigi metin genel not alanina eklenir; burada normal not olarak gorunur,
duzenlenip silinebilir (sayfa her gorununce notlar servisten yeniden okunur, kaydedilmemis degisiklik yoksa).
"""
import logging
import html
from datetime import timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QMessageBox, QVBoxLayout, QWidget
from ui import mesaj_kutusu

from core.gun import gun_baslangic_saati, servis_bugunu
from ui.pages.gunluk_bilesenleri import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    C, COLORS, IKI_SUTUN_ESIGI, PAGE_QSS, TR_DAYS, TR_MONTHS, STATUS_TR, NOTE_FIELDS, _fmt, AYRAC,
    notlari_birlestir, _tp, _lbl, _hairline, _dot, _clear, _kart, _ClickRow, _SessionRow, _TaskRow, _OzetSeridi,
    _OzetHucre, _Cubuk)
from ui.pages.gun_takibi import GunTakibi
from ui.pages.gunluk_sayfa_kurulum import GunlukKurulumu
from ui.pages.gunluk_sayfa_listeler import GunlukListeler

_log = logging.getLogger("derstakip.ui.pages.daily_log_page")


# --- sayfa -----------------------------------------------------------------------
class DailyLogPage(GunlukKurulumu, GunlukListeler, QWidget):
    def __init__(self, services=None):
        super().__init__()
        self.services = services
        self._gun = GunTakibi(lambda: servis_bugunu(self.services))
        self.current_date = self._gun.bugun
        self._dirty = False
        self._two_col = True
        self._mode = "day"
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PAGE_QSS)
        self._build_ui()
        self._refresh_all()

    # ------------------------------------------------------------ yerlesim
    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 980 px pencere kirilimi: sol menu (220) dusulunce sayfa genisligi 760
        two = self.width() >= IKI_SUTUN_ESIGI
        self.ozet.yerlestir(two)
        if two != self._two_col:
            self._two_col = two
            self.grid.removeWidget(self.left_w)
            self.grid.removeWidget(self.right_w)
            if two:
                self.grid.addWidget(self.left_w, 0, 0)
                self.grid.addWidget(self.right_w, 0, 1)
                self.grid.setColumnStretch(1, 10)
            else:
                self.grid.addWidget(self.left_w, 0, 0)
                self.grid.addWidget(self.right_w, 1, 0)
                self.grid.setColumnStretch(1, 0)

    def showEvent(self, event):
        super().showEvent(event)
        self.gun_degisti()

    def gun_degisti(self):
        """Sayfa gosterilince ve acikken gun donunce: "bugun"deyse yeni gune gecer (kaydedilmemis not kendi gununde kalir)."""
        self.current_date = self._gun.guncelle(self.current_date, tut=self._dirty)
        if self._mode == "month":
            self.month.reload()
            return
        # Yazilmis ama kaydedilmemis notlar varken sayfaya donuldugunde ezilmesin.
        self._refresh_all(reload_notes=not self._dirty)

    # ------------------------------------------------------------ mod
    def _set_mode(self, mode):
        self.mode_day.setChecked(mode == "day")
        self.mode_month.setChecked(mode == "month")
        if mode == self._mode:
            return
        self._mode = mode
        idx = 1 if mode == "month" else 0
        self.top_stack.setCurrentIndex(idx)
        self.act_stack.setCurrentIndex(idx)
        self.content_stack.setCurrentIndex(idx)
        if mode == "month":
            self.month.secili = self.current_date
            self.month.reload()      # yalnizca KAYITLI veri; ekrandaki duzenlemeler gosterilmez
        else:
            # Gun modundaki widget'lar korunur; kaydedilmemis notlar ezilmez.
            self._refresh_all(reload_notes=not self._dirty)

    def _nav(self, delta):
        if self._mode == "month":
            self.month.shift_month(delta)
        else:
            self._shift_day(delta)

    def _shortcut_save(self):
        if self._mode == "day":
            self._save_notes()

    def _focus_search(self):
        if self._mode == "month":
            self.month.focus_search()

    # ------------------------------------------------------------ gezinme
    def _confirm_discard(self):
        """Kaydedilmemis not varsa sor. True = devam edilebilir."""
        if not self._dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Kaydedilmemiş notlar")
        box.setText("Bu günün notlarında kaydedilmemiş değişiklikler var.")
        b_save = box.addButton("Kaydet", QMessageBox.AcceptRole)
        b_drop = box.addButton("Kaydetme", QMessageBox.DestructiveRole)
        box.addButton("İptal", QMessageBox.RejectRole)
        box.setDefaultButton(b_save)
        box.exec()
        clicked = box.clickedButton()
        if clicked is b_save:
            return self._save_notes()
        return clicked is b_drop

    def _shift_day(self, delta):
        if not self._confirm_discard():
            return
        self.current_date += timedelta(days=delta)
        self._refresh_all()

    def _go_today(self):
        if self.current_date == servis_bugunu(self.services) or not self._confirm_discard():
            return
        self.current_date = servis_bugunu(self.services)
        self._refresh_all()

    # ------------------------------------------------------------ veri
    def _gun_basi(self):
        return gun_baslangic_saati(getattr(self.services, "settings", None))

    def _refresh_all(self, reload_notes=True):
        if not self.services:
            return
        svc = getattr(self.services, "daily_log", None)
        if not svc:
            mesaj_kutusu.uyari(self, "Günlük açılamadı", "Günlük şu an açılamadı. Uygulamayı yeniden başlatmayı deneyebilirsin.")
            return

        ds = self.current_date.isoformat()
        d = self.current_date
        self.lbl_date.setText(f"{d.day} {TR_MONTHS[d.month - 1]} {d.year} · {TR_DAYS[d.weekday()]}")
        self.btn_today.setEnabled(d != servis_bugunu(self.services))

        try:
            summary = svc.get_daily_summary(ds)
        except Exception as e:
            summary = None
            _log.warning(f"[DailyLog] summary error: {e}")
        self._render_summary(summary)

        try:
            sessions = svc.get_daily_work_sessions(ds)
        except Exception as e:
            sessions = []
            _log.warning(f"[DailyLog] sessions error: {e}")
        self._render_sessions(sessions)
        self._render_by_course((summary or {}).get("by_course") or [])

        self._reload_task_courses()
        try:
            tasks = svc.get_daily_tasks(ds)
        except Exception as e:
            tasks = []
            _log.warning(f"[DailyLog] tasks error: {e}")
        self._render_tasks(tasks)

        if reload_notes:
            try:
                notes = svc.get_daily_notes(ds)
            except Exception as e:
                notes = {}
                _log.warning(f"[DailyLog] notes error: {e}")
            self._render_notes(notes)

        try:
            report = svc.get_daily_report(ds)
        except Exception:
            _log.exception("Gunluk rapor olusturulamadi")
            report = {"lines": ["Rapor şu an oluşturulamadı; kayıtların yerinde duruyor."]}
        self._render_report(report)

    # ---- notlar
    def _set_dirty(self, dirty, text=None):
        self._dirty = dirty
        if dirty:
            text = "Kaydedilmemiş değişiklik"
        self.dirty_dot.setVisible(dirty)
        self.save_state.setText(text or "")

    def _mark_dirty(self):
        if not self._dirty:
            self._set_dirty(True)

    def _render_notes(self, notes):
        # Ekrana yuklenen hal: kaydederken veritabanindaki notun o arada degisip degismedigini anlamak icin
        self._yuklenen = {key: str((notes or {}).get(key) or "") for key in self.note_fields}
        for key, te in self.note_fields.items():
            te.blockSignals(True)
            te.setPlainText(self._yuklenen[key])
            te.blockSignals(False)
        self._set_dirty(False)

    def kapanista_kaydet(self):
        """Uygulama / Windows kapanirken kaydedilmemis not sessizce yazilir: soru ya da hata kutusu kapanisi bekletmesin."""
        return self._save_notes(sessiz=True) if self._dirty else True

    def _save_notes(self, sessiz=False):
        """True = kaydedildi. Sayfa acikken baska yerden (Koc "Gunluge ekle") eklenen metin ezilmez."""
        if not self.services:
            return False
        ds = self.current_date.isoformat()
        data = {key: te.toPlainText() for key, te in self.note_fields.items()}
        try:
            guncel = self.services.daily_log.get_daily_notes(ds) or {}
        except Exception:
            _log.exception("Notlarin guncel hali okunamadi")
            # Guncel hal okunamadiysa kaydetme: baska yerden eklenmis not ezilebilir. Duzenleme ekranda kalir.
            self._set_dirty(True)
            self.save_state.setText("Kaydedilemedi, tekrar dene")
            return False
        data, korundu = notlari_birlestir(getattr(self, "_yuklenen", {}), guncel, data)
        try:
            self.services.daily_log.save_daily_notes(ds, data)
        except Exception:
            if sessiz:
                _log.exception("Kapanista notlar kaydedilemedi")
                return False
            mesaj_kutusu.hata(self, "Notlar kaydedilemedi", "Notlar şu an kaydedilemedi. Yazdıkların ekranda duruyor; biraz sonra yeniden deneyebilirsin.")
            return False
        if korundu:
            # imlec ve kaydirma yerinde kalsin (metin sona eklendigi icin konum gecerli kalir)
            konum = {k: (te.textCursor().position(), te.verticalScrollBar().value())
                     for k, te in self.note_fields.items()}
            self._render_notes(data)
            for k, te in self.note_fields.items():
                pos, kay = konum[k]
                imlec = te.textCursor()
                imlec.setPosition(min(pos, len(te.toPlainText())))
                te.setTextCursor(imlec)
                te.verticalScrollBar().setValue(kay)
            self._set_dirty(False, "Kaydedildi · yeni eklenen not korundu")
        else:
            self._yuklenen = dict(data)
            self._set_dirty(False, "Kaydedildi")
        return True

    # ---- rapor
    def _render_report(self, report):
        _clear(self.report_body)
        lines = (report or {}).get("lines", [])
        if not lines:
            self.report_body.addWidget(self._hint("Rapor için yeterli veri yok."))
            return
        for line in lines:
            holder = _tp(QWidget())
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            # 4 px nokta, metnin ilk satirinin ortasinda
            nokta_kap = QVBoxLayout()
            nokta_kap.setContentsMargins(0, 8, 0, 0)
            nokta_kap.addWidget(_dot(C["text_secondary"], 4))
            nokta_kap.addStretch()
            row.addLayout(nokta_kap)
            row.addWidget(_lbl(line, "govde", wrap=True), 1)
            self.report_body.addWidget(holder)
