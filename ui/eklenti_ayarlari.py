"""Ayarlar > Eklentiler bolumu (P10). ui/ayar_bolumleri kaydi uzerinden Ayarlar sayfasina eklenir.

Her eklenti icin: ad, surum, aciklama, durum (Kapalı / İzin bekliyor / Etkin / Hata / Geçersiz), izinler, "Etkin" kutusu ve
hatalar (yukleme, olay dinleyicisi, kisitlama saglayicisi).
Izinler ikiye ayrilir: ZORUNLU izinler (eklenti acilirken toplu onay istenir; onaylanmadan kurulmaz) ve ISTEGE BAGLI izinler
(her biri ayri bir onay kutusudur; onaylanmazsa eklenti yine calisir ama o veriye/yetkiye sahip olmaz).
Kapatma yeniden baslatma gerektirmez (arka plan isleri/kisitlamalar hemen durur); acma yeniden baslatinca uygulanir.
Gorunum sade tutuldu (renk/duzen tokenlardan); ayrintili tasarim tasarimciya birakildi.
"""
from PySide6.QtWidgets import QCheckBox, QFrame, QLabel, QVBoxLayout, QWidget

from core import eklenti_yukleyici as ey
from ui.ayar_bolumleri import ayar_bolumu_kaydet
from ui.tokens import COLORS, SPACING, TYPO
from ui.duz_metin import duz_yap

YENIDEN_BASLAT_METNI = "Bazı eklentiler uygulamayı yeniden açınca devreye girer."
KAPATILDI_METNI = "Kapatıldı; menüdeki sayfa uygulama yeniden açılınca kalkar."


def izin_metni(izinler):
    if not izinler:
        return "İzin istemiyor."
    return "\n".join(f"• {ey.IZIN_ACIKLAMALARI.get(i, i)}" for i in izinler)


class EklentiSatiri(QFrame):
    def __init__(self, yukleyici, bilgi, parent=None):
        super().__init__(parent)
        self.yukleyici = yukleyici
        self.bilgi = bilgi
        self.setObjectName("eklentiSatiri")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, SPACING["xs"], 0, SPACING["xs"])
        v.setSpacing(SPACING["xxs"])
        surum = f" · {bilgi.surum}" if bilgi.surum else ""
        self.lbl_ad = duz_yap(QLabel(f"{bilgi.ad or bilgi.kimlik}{surum}"))
        self.lbl_ad.setStyleSheet(f"font-weight: 600; color: {COLORS['text_primary']}; background: transparent;")
        self.lbl_aciklama = duz_yap(QLabel(bilgi.aciklama))
        self.lbl_aciklama.setWordWrap(True)
        self.lbl_izinler = duz_yap(QLabel("Zorunlu izinler:\n" + izin_metni(bilgi.izinler)))
        self.lbl_izinler.setWordWrap(True)
        self.lbl_durum = duz_yap(QLabel())
        self.lbl_hata = duz_yap(QLabel())
        self.lbl_hata.setWordWrap(True)
        self.lbl_hata.setObjectName("eklentiHata")
        self.lbl_hata.setStyleSheet(f"color: {COLORS['danger']}; background: transparent;")
        for lbl in (self.lbl_aciklama, self.lbl_izinler, self.lbl_durum):
            lbl.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; "
                              f"background: transparent;")
        self.chk_etkin = QCheckBox("Etkin")
        self.chk_etkin.setChecked(yukleyici.etkin_mi(bilgi.kimlik))
        self.chk_etkin.setEnabled(bilgi.durum != ey.GECERSIZ)
        self.chk_etkin.toggled.connect(self._degisti)
        for w in (self.lbl_ad, self.lbl_aciklama, self.lbl_izinler):
            v.addWidget(w)
        # isteğe bagli izinler: her biri ayri onay kutusu
        self.chk_izinler = {}
        if bilgi.istege_bagli:
            baslik = QLabel("İsteğe bağlı izinler (istediğini ayrı ayrı açabilirsin):")
            baslik.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; "
                                 f"background: transparent;")
            v.addWidget(baslik)
            onayli = yukleyici.onayli_izinler(bilgi.kimlik)
            for izin in bilgi.istege_bagli:
                c = QCheckBox(ey.IZIN_ACIKLAMALARI.get(izin, izin))
                c.setObjectName(f"izin_{izin}")
                c.setChecked(izin in onayli)
                c.toggled.connect(lambda acik, izin=izin: self._izin_degisti(izin, acik))
                self.chk_izinler[izin] = c
                v.addWidget(c)
        for w in (self.lbl_durum, self.lbl_hata, self.chk_etkin):
            v.addWidget(w)
        self.yenile()

    def yenile(self):
        b = self.bilgi
        metin = ey.DURUM_METINLERI.get(b.durum, b.durum)
        if b.ornek_mi():
            metin += " · örnek iskelet (işlevsiz)"
        self.lbl_durum.setText(f"Durum: {metin}")
        hatalar = self.yukleyici.hatalar(b.kimlik)
        self.lbl_hata.setText("\n".join(f"Hata: {h}" for h in hatalar))
        self.lbl_hata.setVisible(bool(hatalar))

    def izin_onayi_iste(self):
        """Kullaniciya ZORUNLU izinleri gosterir. Evet -> True. (Testler bu metodu degistirebilir.)"""
        from ui import mesaj_kutusu             # eklenti adi duz metin: izin penceresi HTML ile taklit edilemesin
        return mesaj_kutusu.soru(
            self, "Eklenti izinleri",
            f"“{self.bilgi.ad or self.bilgi.kimlik}” şu zorunlu izinleri istiyor:\n\n{izin_metni(self.bilgi.izinler)}\n\n"
            "İsteğe bağlı izinleri ayrıca tek tek açabilirsin. Onaylıyor musun?")

    def _izin_degisti(self, izin, acik):
        """Isteğe bagli izin onay kutusu: tek tek onay / geri alma. Calisan eklentiye etkisi yeniden acilista."""
        try:
            self.yukleyici.istege_bagli_izin_ayarla(self.bilgi.kimlik, izin, acik)
        except ValueError:
            return
        if self.yukleyici.etkin_mi(self.bilgi.kimlik):
            self.lbl_durum.setText(f"Durum: İzin güncellendi · {YENIDEN_BASLAT_METNI}")

    def _degisti(self, acik):
        k = self.bilgi.kimlik
        if acik and self.yukleyici.izin_onayi_gerekli(k):
            if not self.izin_onayi_iste():
                self.chk_etkin.blockSignals(True)
                self.chk_etkin.setChecked(False)
                self.chk_etkin.blockSignals(False)
                return
            self.yukleyici.zorunlu_izinleri_onayla(k)
        self.yukleyici.etkinlestir(k, acik)
        if acik:
            self.lbl_durum.setText(f"Durum: Etkinleştirildi · {YENIDEN_BASLAT_METNI}")
        else:
            self.yukleyici.kapat(k)                  # calisiyorsa hemen durdur (yeniden baslatma gerekmez)
            self.lbl_durum.setText(f"Durum: {KAPATILDI_METNI}")


class EklentilerBolumu(QWidget):
    def __init__(self, services, yukleyici=None, parent=None):
        super().__init__(parent)
        self.yukleyici = yukleyici or ey.etkin_yukleyici() or ey.EklentiYukleyici(
            ayarlar=getattr(services, "settings", None))
        if not self.yukleyici.bilgiler:
            self.yukleyici.tara()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(SPACING["xs"])
        aciklama = QLabel("Varsayılan olarak kapalıdır; açmadan önce izinlerini onaylarsın.")
        aciklama.setToolTip("Eklentiler yeni özellik ekler. Açmadan önce izinlerini onaylarsın.")
        aciklama.setWordWrap(True)
        aciklama.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px; "
                               f"background: transparent;")
        v.addWidget(aciklama)
        self.satirlar = {}
        bilgiler = list(self.yukleyici.bilgiler.values())
        if not bilgiler:
            v.addWidget(QLabel("Yüklü eklenti yok."))
        for b in bilgiler:
            s = EklentiSatiri(self.yukleyici, b)
            self.satirlar[b.kimlik] = s
            v.addWidget(s)

    def yenile(self):
        for s in self.satirlar.values():
            s.yenile()


def fabrika(services):
    return EklentilerBolumu(services)


ayar_bolumu_kaydet("eklentiler", "Eklentiler", fabrika, sira=900)
