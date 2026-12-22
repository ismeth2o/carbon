"""Oyun engelleyici Qt katmani: 3 sn'lik tarama zamanlayicisi, geri sayimli uyari penceresi, Ayarlar bolumu.

Gorunum sade tutuldu (renk/bosluk ui/tokens'tan; uyari rengi amber, kirmizi yok). Ayrintili tasarim tasarimciya birakildi.
"""
import logging

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ui.tokens import COLORS, DURUM_ASIM, DURUM_ASIM_YAZI, RADIUS, SPACING, TYPO
from ui import mesaj_kutusu
from ui.duz_metin import duz_yap

from . import motor as mt

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")

TARAMA_MS = 3000
DESTEK_METNI = "Önce hedefini bitirelim, sonra rahatça oynarsın."


def _adlar_metni(adlar):
    if not adlar:
        return "Oyun programı"
    if len(adlar) == 1:
        return adlar[0]
    return ", ".join(adlar[:-1]) + " ve " + adlar[-1]


class UyariPenceresi(QDialog):
    """Her zaman ustte, tek pencere. Geri sayim bitince sure_doldu(); acil izin dugmesi izin_istendi()."""

    def __init__(self, motor, sure_doldu, izin_istendi, parent=None):
        super().__init__(parent)
        self.motor = motor
        self._sure_doldu = sure_doldu
        self._izin_istendi = izin_istendi
        self.setObjectName("oyunEngelUyari")
        self.setWindowTitle("Önce hedefin")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setModal(False)
        self.setMinimumWidth(420)
        self.setStyleSheet(
            f"QDialog#oyunEngelUyari {{ background: {COLORS['bg_sidebar']}; }}"
            f"QDialog#oyunEngelUyari QLabel, QDialog#oyunEngelUyari QPushButton {{ font-family: {TYPO['family']}; }}"
            f"QLabel {{ color: {COLORS['text_primary']}; background: transparent; "
            f"font-size: {TYPO['size_body']}px; }}"
            f"QLabel#ikincil {{ color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; }}"
            f"QLabel#baslik {{ font-size: {TYPO['size_subtitle']}px; font-weight: 600; }}"
            f"QLabel#sayac {{ color: {DURUM_ASIM_YAZI}; font-size: 28px; font-weight: 300; "
            f"font-family: {TYPO['family_mono']}; }}"
            f"QPushButton {{ color: {COLORS['text_primary']}; background: {COLORS['fill']}; "
            f"border: 1px solid {DURUM_ASIM}; border-radius: {RADIUS['sm']}px; padding: 8px 14px; }}"
            f"QPushButton:disabled {{ color: {COLORS['disabled_text']}; border-color: {COLORS['border_strong']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(SPACING["lg"], SPACING["lg"], SPACING["lg"], SPACING["lg"])
        v.setSpacing(SPACING["sm"])
        serit = QWidget()
        serit.setFixedHeight(3)
        serit.setStyleSheet(f"background: {DURUM_ASIM}; border-radius: 1px;")
        self.lbl_baslik = QLabel("Biraz bekleyelim")
        self.lbl_baslik.setObjectName("baslik")
        self.lbl_metin = duz_yap(QLabel())
        self.lbl_metin.setWordWrap(True)
        self.lbl_sayac = QLabel()
        self.lbl_sayac.setObjectName("sayac")
        self.lbl_destek = QLabel(DESTEK_METNI)
        self.lbl_destek.setObjectName("ikincil")
        self.lbl_destek.setWordWrap(True)
        self.btn_izin = QPushButton()
        self.btn_izin.clicked.connect(self._izin)
        self.lbl_hak = QLabel()
        self.lbl_hak.setObjectName("ikincil")
        alt = QHBoxLayout()
        alt.addWidget(self.lbl_hak, 1)
        alt.addWidget(self.btn_izin)
        for w in (serit, self.lbl_baslik, self.lbl_metin, self.lbl_sayac, self.lbl_destek):
            v.addWidget(w)
        v.addLayout(alt)
        self.kalan = motor.sayi("uyari_sn")
        self._zaman = QTimer(self)
        self._zaman.setInterval(1000)
        self._zaman.timeout.connect(self.saniye_gecti)
        self.guncelle()

    def baslat(self):
        self._zaman.start()
        self.show()
        self.raise_()
        self.activateWindow()

    def guncelle(self):
        adlar = self.motor.bekleyen_adlar()
        kalan_dk = self.motor.kalan_dk
        hedef = (f"Bugünkü hedefine {kalan_dk} dk kaldı. " if kalan_dk else "Bugünkü hedefin henüz bitmedi. ")
        self.lbl_metin.setText(f"{hedef}{_adlar_metni(adlar)} {self.motor.sayi('uyari_sn')} sn içinde kapatılacak.")
        self.lbl_sayac.setText(f"{max(0, self.kalan)} sn")
        dk = self.motor.sayi("izin_dk")
        hak = self.motor.izin_kalan_hak()
        self.btn_izin.setText(f"Acil izin kullan ({dk} dk)")
        self.btn_izin.setEnabled(hak > 0)
        self.lbl_hak.setText(f"{hak} acil izin hakkın var." if hak > 0 else
                             "Acil izin hakkını kullandın; kullandıktan 24 saat sonra yenilenir.")

    def saniye_gecti(self):
        try:
            self.kalan -= 1
            self.lbl_sayac.setText(f"{max(0, self.kalan)} sn")
            if self.kalan <= 0:
                self._zaman.stop()
                self._sure_doldu()
        except Exception as e:                       # noqa: BLE001
            _log.exception("geri sayım hatası: %s", e)

    def _izin(self):
        try:
            self._izin_istendi()
        except Exception as e:                       # noqa: BLE001
            _log.exception("acil izin hatası: %s", e)

    def reject(self):                                # Esc pencereyi kapatip engeli atlatmasin
        pass

    def kapat(self):
        self._zaman.stop()
        self.hide()
        self.deleteLater()


class EngelDenetleyici(QObject):
    """Engel gerekliyken 3 sn'de bir tarar; gerekli degilken zamanlayici DURUR (surec listesine bakilmaz)."""

    def __init__(self, motor, parent=None):
        super().__init__(parent)
        self.motor = motor
        self.pencere = None
        self.son_sonuclar = []
        self.timer = QTimer(self)
        self.timer.setInterval(TARAMA_MS)
        self.timer.timeout.connect(self.tik)
        self.dinleyiciler = []                       # ayar bolumu tazelemesi icin

    def durumu_uygula(self):
        try:
            if self.motor.gerekli:
                if not self.timer.isActive():
                    self.timer.start()
            else:
                self.timer.stop()
                self._pencereyi_kapat()
            self._bildir()
        except Exception as e:                       # noqa: BLE001
            _log.exception("durum uygulanamadı: %s", e)

    def yeniden_degerlendir(self, seviye=None):
        try:
            self.motor.degerlendir(seviye)
        except Exception as e:                       # noqa: BLE001
            _log.exception("değerlendirme hatası: %s", e)
        self.durumu_uygula()

    def gun_tamamlandi(self, yuk=None):
        try:
            self.motor.gun_tamamlandi(yuk)
        except Exception as e:                       # noqa: BLE001
            _log.exception("gun_tamamlandi işlenemedi: %s", e)
        self.durumu_uygula()

    def tik(self):
        try:
            if not self.motor.gerekli:
                self.durumu_uygula()
                return
            if not self.motor.engel_aktif():         # acil izin suruyor: tarama yok
                self._pencereyi_kapat()
                return
            self.motor.tara()
            if self.motor.bekleyen:
                self._pencereyi_goster()
            else:
                self._pencereyi_kapat()
        except Exception as e:                       # noqa: BLE001
            _log.exception("tarama hatası: %s", e)

    def _pencereyi_goster(self):
        if self.pencere is None:
            self.motor.degerlendir()                 # kalan dk guncel olsun; hedef bu arada bittiyse vazgec
            if not self.motor.engel_aktif():
                self.durumu_uygula()
                return
            self.pencere = UyariPenceresi(self.motor, self.sure_doldu, self.acil_izin)
            self.pencere.baslat()
        else:
            self.pencere.guncelle()

    def _pencereyi_kapat(self):
        if self.pencere is not None:
            p, self.pencere = self.pencere, None
            p.kapat()

    def sure_doldu(self):
        try:
            self.son_sonuclar = self.motor.bekleyenleri_kapat()
        except Exception as e:                       # noqa: BLE001
            _log.exception("kapatma hatası: %s", e)
        self._pencereyi_kapat()
        self._kapatilamiyor_bildir()
        self._bildir()

    def bilgi_goster(self, metin):
        """Kullaniciya tek seferlik, engellemeyen bilgi kutusu (testler bu metodu degistirebilir)."""
        kutu = QMessageBox(QMessageBox.Information, "Oyun engelleyici", metin, QMessageBox.Ok)
        kutu.setTextFormat(Qt.PlainText)        # program adi gibi kullanici metni HTML yorumlanmaz
        kutu.setAttribute(Qt.WA_DeleteOnClose, True)
        kutu.setModal(False)
        kutu.show()
        self._bilgi_kutusu = kutu

    def _kapatilamiyor_bildir(self):
        """3 kez erisim reddi alan program icin BIR KEZ bilgi verir (pencere/kayit tekrarlanmaz)."""
        try:
            for ad in self.motor.bilgi_al():
                self.bilgi_goster(f"{ad} kapatılamıyor (Windows bu programı kapatmama izin vermiyor). "
                                  "Bu pencere açık kaldığı sürece tekrar uyarmayacağım.")
        except Exception as e:                       # noqa: BLE001
            _log.exception("bilgi gösterilemedi: %s", e)

    def acil_izin(self):
        if self.motor.acil_izin_kullan():
            self._pencereyi_kapat()
        elif self.pencere is not None:
            self.pencere.guncelle()
        self._bildir()

    def _bildir(self):
        for fn in list(self.dinleyiciler):
            try:
                fn()
            except RuntimeError:                     # silinmis widget
                self.dinleyiciler.remove(fn)
            except Exception as e:                   # noqa: BLE001
                _log.warning("ayar bölümü tazelenemedi: %s", e)

    def durdur(self):
        """Eklenti kaldirilirken / uygulama kapanirken."""
        self.timer.stop()
        self._pencereyi_kapat()
        self.dinleyiciler.clear()


class AyarBolumu(QWidget):
    def __init__(self, motor, denetleyici, parent=None):
        super().__init__(parent)
        self.motor = motor
        self.denetleyici = denetleyici
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(SPACING["xs"])
        ikincil = f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; background: transparent;"
        aciklama = QLabel("Hedef bitmeden oyun açılırsa uyarır ve kapatır.")
        aciklama.setWordWrap(True)
        aciklama.setStyleSheet(ikincil)
        v.addWidget(aciklama)

        # Alanlar ISTENEN degeri gosterir (bekleyen gevsetme varsa o); yururlukteki deger durum satirinda.
        self.chk_acik = QCheckBox("Oyun engelleyiciyi kullan")
        self.chk_acik.setChecked(motor.istenen("acik"))
        self.chk_acik.toggled.connect(lambda a: self._uygula(motor.acik_ayarla, a))
        self.chk_yuksek = QCheckBox("Yalnız Yüksek seviyede çalışsın (kapalıysa Orta'da da çalışır)")
        self.chk_yuksek.setChecked(motor.istenen("yalniz_yuksek"))
        self.chk_yuksek.toggled.connect(lambda a: self._uygula(motor.yalniz_yuksek_ayarla, a))
        v.addWidget(self.chk_acik)
        v.addWidget(self.chk_yuksek)

        form = QFormLayout()
        self.spn_uyari = self._sayac("uyari_sn", " sn")
        self.spn_izin = self._sayac("izin_dk", " dk")
        self.spn_hak = self._sayac("izin_hakki", "")
        form.addRow("Uyarı süresi", self.spn_uyari)
        form.addRow("Acil izin süresi", self.spn_izin)
        form.addRow("Acil izin hakkı (24 saatte)", self.spn_hak)
        v.addLayout(form)

        baslik = QLabel("Engellenecek programlar (yalnız program adı, ör. oyun.exe)")
        baslik.setStyleSheet(ikincil)
        v.addWidget(baslik)
        self.liste = QListWidget()
        self.liste.setMaximumHeight(160)
        v.addWidget(self.liste)
        satir = QHBoxLayout()
        self.txt_ekle = QLineEdit()
        self.txt_ekle.setPlaceholderText("oyun.exe")
        self.txt_ekle.returnPressed.connect(self.ekle)
        self.btn_ekle = QPushButton("Ekle")
        self.btn_ekle.clicked.connect(self.ekle)
        self.btn_cikar = QPushButton("Seçileni çıkar")
        self.btn_cikar.clicked.connect(self.cikar)
        self.btn_sifirla = QPushButton("Varsayılana dön")
        self.btn_sifirla.clicked.connect(self.sifirla)
        for w in (self.txt_ekle, self.btn_ekle, self.btn_cikar, self.btn_sifirla):
            satir.addWidget(w)
        v.addLayout(satir)
        self.lbl_mesaj = duz_yap(QLabel())
        self.lbl_mesaj.setWordWrap(True)
        self.lbl_mesaj.setStyleSheet(f"color: {DURUM_ASIM_YAZI}; background: transparent;")
        self.lbl_mesaj.hide()
        v.addWidget(self.lbl_mesaj)
        self.lbl_bekleyen = QLabel(mt.BEKLEYEN_METNI)  # engel surerken gevseten degisiklik: suclamasiz tek satir
        self.lbl_bekleyen.setWordWrap(True)
        self.lbl_bekleyen.setStyleSheet(ikincil)
        self.lbl_bekleyen.hide()
        v.addWidget(self.lbl_bekleyen)
        self.lbl_durum = duz_yap(QLabel())
        self.lbl_durum.setWordWrap(True)
        self.lbl_durum.setStyleSheet(ikincil)
        v.addWidget(self.lbl_durum)
        self._liste_doldur()
        self.yenile()
        denetleyici.dinleyiciler.append(self.yenile)

    def _sayac(self, anahtar, sonek):
        _, alt, ust = mt.SAYISAL[anahtar]
        s = QSpinBox()
        s.setRange(alt, ust)
        s.setKeyboardTracking(False)       # "12" yazarken ara deger "1" yururluge girmesin (acil izin yanardi)
        s.setSuffix(sonek)
        s.setValue(self.motor.istenen(anahtar))
        s.valueChanged.connect(lambda d: self._uygula(lambda x: self.motor.sayi_ayarla(anahtar, x), d))
        return s

    def _uygula(self, fn, deger):
        try:
            fn(deger)
        except Exception as e:                       # noqa: BLE001
            _log.exception("ayar uygulanamadı: %s", e)
        self.denetleyici.durumu_uygula()

    def _liste_doldur(self):
        self.liste.clear()
        self.liste.addItems(self.motor.istenen_hedefler())

    def _mesaj(self, metin):
        self.lbl_mesaj.setText(metin)
        self.lbl_mesaj.setVisible(bool(metin))

    def onay_iste(self, uyari):
        """Riskli program (tarayici/iletisim/gelistirici araci) icin onay. (Testler bu metodu degistirebilir.)"""
        return mesaj_kutusu.soru(self, "Emin misin?", uyari)

    def ekle(self):
        ok, mesaj = self.motor.hedef_ekle(self.txt_ekle.text(), onay_f=self.onay_iste)
        self._mesaj("" if ok else mesaj)
        if ok:
            self.txt_ekle.clear()
            self._liste_doldur()
        self.yenile()

    def cikar(self):
        oge = self.liste.currentItem()
        if oge is not None and self.motor.hedef_cikar(oge.text()):
            self._liste_doldur()
        self._mesaj("")
        self.yenile()

    def sifirla(self):
        self.motor.hedefleri_sifirla()
        self._liste_doldur()
        self._mesaj("")
        self.yenile()

    def yenile(self):
        m = self.motor
        if m.engel_aktif():
            durum = "Şu an: engel açık (bugünkü hedef henüz bitmedi)."
        elif m.gerekli and m.izin_aktif():
            durum = f"Şu an: acil izin sürüyor ({max(1, m.izin_kalan_sn() // 60)} dk kaldı)."
        else:
            durum = f"Şu an: engel yok. {m.neden}"
        self.lbl_durum.setText(f"{durum}\nBugün kapatılan: {m.bugunku_sayi()} · Kalan acil izin hakkı: "
                               f"{m.izin_kalan_hak()}")
        self.lbl_bekleyen.setVisible(m.bekleyen_var())
