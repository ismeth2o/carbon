"""Ana pencerenin odak modu ve mini pencere tarafi."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from ui.pages.ana.ana_gorunum import odak_modu_uygula
from ui.mini_pencere import MiniPencere
from ui.kenar_sayfalari import ANA_SAYFA
from ui.pencere_kapanis import _ayar_acik


class PencereOdagi:
    def _makine_modu(self):
        try:
            return self.pages[ANA_SAYFA]._makine.durum.mod
        except Exception:
            return "BOS"

    # ------------------------------------------------------------ ODAK MODU
    def _odak_kur(self):
        """Oturum baslayinca kenar cubugu + yan panel solar; Esc / oturum bitisi / mola ile cikilir."""
        ana = self.pages[ANA_SAYFA]
        ana.sinyaller.oturum_basladi.connect(lambda _o: self._oturum_basladi())
        ana.sinyaller.oturum_bitti.connect(lambda _o: self._oturum_bitti())
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self._esc_odak_cik)
        # Oturum boyunca calisir: mola/ihtiyac basinda odaktan cikar, calismaya donulunce (Devam / ihtiyac molasi
        # bitti) geri girer. Kullanici Esc ile ciktiysa o oturumda kendiliginden geri girilmez.
        self._odak_zamani = QTimer(self)
        self._odak_zamani.setInterval(500)
        self._odak_zamani.timeout.connect(self._odak_kontrol)
        self._odak_molada_cikti = False
        ana.sinyaller.mod_degisti.connect(lambda _m: self._odak_kontrol())   # gecikmesiz tepki

    def _oturum_basladi(self):
        self._odak_molada_cikti = False
        self._odak_zamani.start()
        self.odak_gir()
        # Yeni oturum yeni hak: 60 sn'lik denetim arada BOS gormese de (oturum dakika icinde bitip yeniden
        # baslasa da) hatirlatma hakki oturum basinda yenilenir.
        self._yatis_gosterildi = False
        self.yatis_kontrol()

    def _oturum_bitti(self):
        self._odak_molada_cikti = False
        self._odak_zamani.stop()
        self.odak_cik()

    def _esc_odak_cik(self):
        kose = getattr(self, "koc_kosesi", None)
        if kose is not None and kose.esc():          # once acik Koç paneli kapanir
            return
        self._odak_molada_cikti = False
        self.odak_cik()

    def odak_gir(self, animasyon=True):
        if self.odak_aktif or not _ayar_acik(self.services, "general.odak_modu", True):
            return
        self.odak_aktif = True
        self._odak_animler = self._odak_uygula(True, animasyon)
        self._odak_zamani.start()

    def odak_cik(self, animasyon=True):
        if not self.odak_aktif:
            return
        self.odak_aktif = False
        self._odak_animler = self._odak_uygula(False, animasyon)

    def _odak_uygula(self, aktif, animasyon):
        from PySide6.QtCore import QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect
        # kenar menu (ui/kenar_menu, sabit genislik): solup gizlenir
        w = self.sidebar
        eski = getattr(w, "_odak_anim", None)
        if eski is not None:
            eski.stop()
        anims = []
        if animasyon:
            fx = QGraphicsOpacityEffect(w)
            w.setGraphicsEffect(fx)
            w.setVisible(True)
            a = QPropertyAnimation(fx, b"opacity", w)
            a.setDuration(180)
            a.setStartValue(1.0 if aktif else 0.0)
            a.setEndValue(0.0 if aktif else 1.0)

            def bitti():
                w.setVisible(not aktif)
                w.setGraphicsEffect(None)
            a.finished.connect(bitti)
            w._odak_anim = a
            a.start()
            anims.append(a)
        else:
            w.setGraphicsEffect(None)
            w.setVisible(not aktif)
        anims += odak_modu_uygula(self.pages[ANA_SAYFA], aktif, animasyon)
        self.koc_kosesi.gizle("odak", aktif)         # odakta yuzen Koç dugmesi de cekilir
        return anims

    def _odak_kontrol(self):
        try:
            mod = self.pages[ANA_SAYFA]._makine.durum.mod
        except Exception:
            return
        if mod == "BOS":
            self._oturum_bitti()
        elif mod in ("MOLA", "IHTIYAC"):
            if self.odak_aktif:
                self._odak_molada_cikti = True
                self.odak_cik()
        elif mod == "CALISMA" and self._odak_molada_cikti and not self.odak_aktif:
            self._odak_molada_cikti = False         # moladan calismaya donuldu: odak geri
            self.odak_gir()

    # ------------------------------------------------------------ MINI PENCERE
    def _mini_guncelle(self):
        if _ayar_acik(self.services, "general.mini_pencere", False):
            if self.mini is None:
                self.mini = MiniPencere(self.pages[ANA_SAYFA])
            self.mini.show()
        elif self.mini is not None:
            self.mini.hide()
