"""Ana sayfanin ders secimi ve ders listesi: calisan ders, listeyi / acilir kutuyu tazeleme (mixin)."""
import logging

from PySide6.QtWidgets import QStackedWidget

from core import oturum_makinesi as om
from ui.pages.ana import yan_panel
from ui.pages.ana.ana_gorunum import tr_title

_log = logging.getLogger("derstakip.ui.pages.main_page")


class DersAkisi:
    """MainPage karisimi: ders secimi ve listesi; durum MainPage'dedir."""

    # ============================================================ DERS SECIMI
    def _ders_ayarla(self, ders_id):
        """current_course_id yazimi: bosta dogrudan; oturum/mola/asim surerken yalniz bekleyen secim olur."""
        d = self._makine.durum
        if d.mod != om.BOS and ders_id != d.ders_id:
            self._bekleyen_ders_id = ders_id
            return
        self._bekleyen_ders_id = None
        d.ders_id = ders_id

    def _hedef_ders(self):
        """Baslat'a basilinca acilacak oturumun dersi: suren oturum varken bekleyen secim, yoksa secili ders."""
        bekleyen = getattr(self, "_bekleyen_ders_id", None)
        if self._makine.durum.mod != om.BOS and bekleyen:
            return bekleyen
        return self.current_course_id

    def _bekleyen_derse_don(self):
        """Oturum/mola bitip bosa donulunce oturum sirasinda kutuda secilen ders gecerli ders olur."""
        bekleyen = getattr(self, "_bekleyen_ders_id", None)
        if bekleyen is None or self._makine.durum.mod != om.BOS:
            return
        self._bekleyen_ders_id = None
        if bekleyen == self._makine.durum.ders_id:
            return
        self._makine.durum.ders_id = bekleyen
        self._update_break_display(bekleyen)
        self.lbl_course.setText(self._idle_subtitle())
        try:
            from ui.pages.ana.ana_gorunum import _ders_rengi
            self.circular_timer.set_ders_rengi(_ders_rengi(self))
        except Exception:
            _log.debug("halka rengi tazelenemedi", exc_info=True)

    def calisan_ders_adi(self):
        """Mini pencere vb. icin: suren oturumun (yoksa secili dersin) gorunen adi. Yarim saniyede bir sorulur:
        ad ders kutusundan okunur (kutu ders listesi her yenilendiginde gunceldir); suren ders kutuda yoksa
        (oturum sirasinda pasife alindi) veritabanina ders basina bir kez gidilir, ders listesi yenilenince
        onbellek bosalir."""
        if self._makine.durum.mod != om.BOS and self.services:
            cid = self.current_course_id
            i = self.course_combo.findData(cid)
            if i >= 0:
                return self.course_combo.itemText(i)
            onbellek = getattr(self, "_ders_adi_onbellegi", None)
            if onbellek is not None and onbellek[0] == cid:
                return onbellek[1]
            try:
                c = self.services.courses.get(cid)
                if c:
                    self._ders_adi_onbellegi = (cid, tr_title(c["name"]))
                    return self._ders_adi_onbellegi[1]
            except Exception:
                _log.debug("ders adi okunamadi", exc_info=True)
        return self.course_combo.currentText()

    # ============================================================ VERI / OZET
    def _load_initial_data(self):
        self._refresh_courses()
        if not self.services:
            return
        # Kapanip acilinca kaldigi yerden: aktif_durum + acik work_sessions kaydi (core/oturum_makinesi.geri_yukle)
        active = self.services.work.get_active()
        self._uygula(self._makine.geri_yukle(self._servis.aktif_durum_oku(), active,
                                             self._servis.kapali_asim_ust_sinir_sn()))
        self._servis.kalici_senkron(zorla=True)
        idx = self.course_combo.findData(self.current_course_id)
        if idx >= 0:
            self.course_combo.blockSignals(True)
            self.course_combo.setCurrentIndex(idx)
            self.course_combo.blockSignals(False)

    def _refresh_courses(self):
        if not self.services:
            return
        self._ders_adi_onbellegi = None            # ad degismis olabilir (calisan_ders_adi)
        current_id = self.course_combo.currentData()
        self.course_combo.blockSignals(True)
        self.course_combo.clear()
        courses = self.services.courses.list_active()
        for c in courses:
            self.course_combo.addItem(tr_title(c['name']), c['id'])
        if current_id:
            idx = self.course_combo.findData(current_id)
            if idx >= 0:
                self.course_combo.setCurrentIndex(idx)
        elif courses:
            self.current_course_id = courses[0]['id']
            self._update_break_display(self.current_course_id)
        aktif_idler = {c['id'] for c in courses}
        if (self.current_course_id and self.current_course_id not in aktif_idler and not self.active_session
                and self._makine.durum.mod == om.BOS):
            # Secili ders silindi / pasife alindi: kutuda gorunen derse gecilir (silinmis derste oturum acilmasin)
            self.current_course_id = self.course_combo.currentData() if courses else None
            if self.current_course_id:
                self._update_break_display(self.current_course_id)
            self.lbl_course.setText(self._idle_subtitle())
        self.course_combo.blockSignals(False)
        self._update_course_breakdown_list(courses)
        self._update_summary_data()

    def _update_course_breakdown_list(self, courses):
        yan_panel.ders_listesi_guncelle(self, courses)

    def ders_listesi_yenile(self):
        """Yan paneldeki ders listesini yeniden cizer (Program degisikligi / gun degisimi sonrasi)."""
        if self.services:
            try:
                yan_panel.ders_listesi_guncelle(self, self.services.courses.list_active())
            except Exception as e:
                _log.warning(f"[Ders listesi] yenilenemedi: {e}")

    def _yigina_baglan(self):
        yigin = self.parentWidget()
        if not isinstance(yigin, QStackedWidget) or getattr(self, "_bagli_yigin", None) is yigin:
            return
        self._bagli_yigin = yigin
        yigin.currentChanged.connect(self._yigin_sayfasi_degisti)

    def _yigin_sayfasi_degisti(self, _indeks):
        yigin = getattr(self, "_bagli_yigin", None)
        if yigin is not None and yigin.currentWidget() is self:
            self.ders_listesi_yenile()
            self._ders_kutusu_tazele()

    def _ders_kutusu_tazele(self):
        """Ana sayfaya donunce ders kutusu da tazelenir: Dersler'de silinen / eklenen ders hemen yansir (silinmis
        ders secili kalip baslatilmasin)."""
        if not self.services:
            return
        try:
            self._refresh_courses()
        except Exception as e:
            _log.warning(f"[Ders kutusu] yenilenemedi: {e}")

    def _on_course_changed(self, idx):
        cid = self.course_combo.itemData(idx)
        if not cid:
            return
        if self._makine.durum.mod != om.BOS:
            # Oturum/mola/asim suruyor: calisan dersin kayitlari degismez; secim Baslat'a ya da oturum sonuna kalir
            self._bekleyen_ders_id = None if cid == self.current_course_id else cid
            return
        self.current_course_id = cid
        self._update_break_display(cid)
        if not self.active_session:
            self.lbl_course.setText(self._idle_subtitle())
