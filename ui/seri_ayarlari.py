"""Paket B: Ayarlar > Seriler bolumu (derse bagli program / video serisi). Liste (ilerleme 14/20), ekle, bir geri al,
arsivle. YouTube oynatma listesi linki verilirse "Listeden doldur" basliklari ve sayiyi uygulama kodu ceker
(services/seri_servisi.listeyi_cek); cekilemezse elle giris yeterli.
"""
import threading

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from services.seri_servisi import AD_UZUNLUK, BIRIMLER, LINK_UZUNLUK, TOPLAM_UST, SeriServisi, listeyi_cek
from ui.ayar_bolumleri import ayar_bolumu_kaydet
from ui.duz_metin import ipucu_metni
from ui.tokens import COLORS, SPACING, TYPO

LISTE_AZAMI_MS = 15_000                             # istek toplam suresi (soket siniri islem basinadir)


class SeriDialog(QDialog):
    _liste_geldi = Signal(int, object)              # (istek no, listeyi_cek sonucu)

    def __init__(self, servis, dersler, parent=None, getir=None):
        """dersler: [(id, ad)]; getir: testte sahte ag fonksiyonu."""
        super().__init__(parent)
        self.servis, self._getir = servis, getir
        self.kayit, self.videolar = None, []
        self._istek_no = 0
        self._liste_geldi.connect(self._liste_sonucu)
        self.setWindowTitle("Seri ekle")
        self.setModal(True)
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.ders = QComboBox()
        self.ders.addItem("Ders seçilmedi", None)
        for cid, ad in dersler:
            self.ders.addItem(ad, cid)
        self.ad = QLineEdit()
        self.ad.setMaxLength(AD_UZUNLUK)
        self.link = QLineEdit()
        self.link.setMaxLength(LINK_UZUNLUK)
        self.link.setPlaceholderText("İsteğe bağlı (YouTube oynatma listesi de olabilir)")
        self.btn_cek = QPushButton("Listeden doldur")
        self.btn_cek.setToolTip("Video başlıkları ve sayısı alınır.")
        self.btn_cek.clicked.connect(self.listeyi_iste)
        satir = QHBoxLayout()
        satir.addWidget(self.link, 1)
        satir.addWidget(self.btn_cek)
        self.birim = QComboBox()
        for k, m in BIRIMLER:
            self.birim.addItem(m, k)
        self.toplam = QSpinBox()
        self.toplam.setRange(1, TOPLAM_UST)
        self.toplam.setValue(20)
        self.son = QSpinBox()
        self.son.setRange(0, TOPLAM_UST)
        self.toplam.valueChanged.connect(lambda n: self.son.setMaximum(n))
        f.addRow("Ders", self.ders)
        f.addRow("Ad", self.ad)
        f.addRow("Link", satir)
        f.addRow("Birim", self.birim)
        f.addRow("Toplam", self.toplam)
        f.addRow("Tamamlanan", self.son)
        v.addLayout(f)
        self.durum = QLabel("")
        self.durum.setWordWrap(True)
        self.durum.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px;")
        v.addWidget(self.durum)
        alt = QHBoxLayout()
        vaz = QPushButton("Vazgeç")
        vaz.setObjectName("text")
        vaz.clicked.connect(self.reject)
        self.btn_kaydet = QPushButton("Kaydet")
        self.btn_kaydet.setObjectName("primary")
        self.btn_kaydet.clicked.connect(self.kaydet)
        alt.addWidget(vaz)
        alt.addStretch(1)
        alt.addWidget(self.btn_kaydet)
        v.addLayout(alt)

    def listeyi_iste(self):
        """Listeyi is parcaciginda ceker: yavas ag arayuzu dondurmaz. Pencere kapanirsa sonuc yok sayilir."""
        self._istek_no += 1
        no, link, getir = self._istek_no, self.link.text(), self._getir
        self.btn_cek.setEnabled(False)
        self.durum.setText("Liste bilgileri alınıyor…")

        def is_():
            r = listeyi_cek(link, getir=getir)
            try:
                self._liste_geldi.emit(no, r)
            except RuntimeError:                    # pencere bu arada silindi
                pass
        threading.Thread(target=is_, name="seri-liste", daemon=True).start()
        QTimer.singleShot(LISTE_AZAMI_MS, self, lambda: self._liste_sonucu(
            no, {"durum": "hata", "mesaj": "Liste bilgileri alınamadı; sayıyı ve adı elle girebilirsin."}))

    def _liste_sonucu(self, no, r):
        if no != self._istek_no or self.btn_cek.isEnabled():
            return                                  # eski istek ya da sure dolduktan sonra gelen cevap
        self.btn_cek.setEnabled(True)
        self._listeyi_uygula(r)

    def listeden_doldur(self):
        return self._listeyi_uygula(listeyi_cek(self.link.text(), getir=self._getir))

    def _listeyi_uygula(self, r):
        if r["durum"] != "tamam":
            self.durum.setText(r["mesaj"])
            return r
        self.videolar = r["videolar"]
        if not self.ad.text().strip():
            self.ad.setText(r["baslik"])
        self.birim.setCurrentIndex(self.birim.findData("video"))
        self.toplam.setValue(r["sayi"])
        self.durum.setText(f"{r['sayi']} video bulundu. Sayı eksikse toplamı elle düzeltebilirsin.")
        return r

    def kaydet(self):
        try:
            self.kayit = self.servis.ekle(self.ad.text(), self.toplam.value(), ders_id=self.ders.currentData(),
                                          link=self.link.text(), birim=self.birim.currentData(),
                                          son_tamamlanan=self.son.value(), videolar=self.videolar)
        except ValueError as e:
            self.durum.setText(str(e))
            return False
        self.accept()
        return True


class SeriBolumu(QWidget):
    def __init__(self, services):
        super().__init__()
        self.services = services
        self.servis = SeriServisi.servislerden(services)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(SPACING["xs"])
        self.liste = QListWidget()
        self.liste.setObjectName("seriListesi")
        self.liste.setMaximumHeight(140)
        v.addWidget(self.liste)
        satir = QHBoxLayout()
        self.btn_ekle = QPushButton("Seri ekle")
        self.btn_ekle.clicked.connect(self._ekle)
        self.btn_geri = QPushButton("Bir geri al")
        self.btn_geri.clicked.connect(lambda: self._secili(self.servis.geri_al))
        self.btn_arsiv = QPushButton("Listeden kaldır")
        self.btn_arsiv.setToolTip("Seri listeden kalkar; kaydı silinmez.")
        self.btn_arsiv.clicked.connect(lambda: self._secili(self.servis.arsivle))
        for b in (self.btn_ekle, self.btn_geri, self.btn_arsiv):
            satir.addWidget(b)
        satir.addStretch(1)
        v.addLayout(satir)
        self.yenile()

    def _ders_adlari(self):
        try:
            return {c["id"]: c["name"] for c in self.services.courses.list_active()}
        except Exception:                        # noqa: BLE001
            return {}

    def yenile(self):
        self.liste.clear()
        adlar = self._ders_adlari()
        for s in self.servis.seriler():
            metin = self.servis.ilerleme_metni(s)
            if s["ders_id"] in adlar:
                metin = f"{adlar[s['ders_id']]} · {metin}"
            it = QListWidgetItem(metin)
            it.setData(256, s["id"])
            if s.get("sonraki"):
                it.setToolTip(ipucu_metni(f"Sıradaki: {s['sonraki']}"))
            self.liste.addItem(it)

    def tazele(self):
        """Ayarlar sayfasi gosterilince: ders sonunda ilerleyen seri bayat gorunmesin; secili satir korunur."""
        secili = self.liste.currentItem().data(256) if self.liste.currentItem() is not None else None
        self.yenile()
        for i in range(self.liste.count()):
            if self.liste.item(i).data(256) == secili:
                self.liste.setCurrentRow(i)

    def _secili(self, fn):
        it = self.liste.currentItem()
        if it is not None:
            fn(it.data(256))
            self.yenile()

    def _ekle(self):
        if SeriDialog(self.servis, list(self._ders_adlari().items()), self).exec():
            self.yenile()


def seri_bolumu(services):
    return SeriBolumu(services)


ayar_bolumu_kaydet("seriler", "Seriler", seri_bolumu, sira=75)
