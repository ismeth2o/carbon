"""Koç kapisi: Koç eklentisinin uygulamada HER ZAMAN gorunen yuzu (kenar sayfasi + ana ekran kutusu).

- KocKapisi: kenar cubugundaki "Koç" sayfasi (MainWindow cekirdek kaydi; ayni adli eklenti kaydini kenar cubugunda
  gizler). Eklenti YUKLUYSE eklentinin kendi sohbet sayfasini (eklentiler/koc/sayfa.py: gecmis, giris, Gönder, hazir
  sorular, "düşünüyor…" + arka plan is parcacigi) icine yerlestirir. Kapali / izin bekliyorsa "Koç'u etkinleştir"
  dugmesi gosterir; dugme MEVCUT izin onay akisini (ui/eklenti_ayarlari.EklentiSatiri: zorunlu izin diyalogu ->
  zorunlu_izinleri_onayla -> etkinlestir) calistirir, onay olmadan hicbir sey acilmaz. Kapali eklentinin kodu
  calistirilmaz (yalniz yukleyicinin ast ile okudugu bilgi kullanilir).
- KocKutusu: kucuk sohbet paneli (soru satiri + son yanitin kisa hali + "Koç sayfasını aç"). Soruyu kapinin uzerinden
  eklenti sayfasina gonderir; sohbet ve oneri isleme tek yerde (eklenti sayfasi) kalir.
- KocKosesi: pencerenin sag alt kosesinde yuzen sohbet balonu dugmesi (KocBalonu, uc nokta); basinca KocKutusu paneli acilir/kapanir (Esc de
  kapatir). Panel kapaliyken Koç yanit verirse balonda kucuk bildirim noktasi yanar. Koç sayfasi acikken ve odak modunda dugme gizlenir; pencere boyutlaninca kosede kalir.
Bu modul Claude'u dogrudan cagirmaz, eklentinin guvenlik ayarlarina/izin listelerine dokunmaz.
Gorunum: objectName (theme QSS) ile; balon dugmesi ui/tokens.py renkleriyle kendisi cizer; sabit renk yok.
"""
import logging
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from core.olay_yolu import KOC_ONERISI
from ui.tokens import SPACING
from ui.koc_metinleri import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    KOC_KIMLIK, KOC_SAYFA_ADI, ONERI_NOTU, ONERI_NOTR_NOTU, GONDERILEMEDI_METNI, KAPALI_METNI,
    IZIN_BEKLIYOR_METNI, ONAY_YOK_METNI, YENIDEN_AC_METNI, BULUNAMADI_METNI, CLAUDE_YOK_METNI, MESGUL_METNI,
    DUSUNUYOR_METNI, BALON_IPUCU, BALON_ACIK_IPUCU, YENI_YANIT_METNI, BILDIRIM_TURLERI, KISA_SINIR, kisa_metin)
from ui.koc_kosesi import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    KocKutusu, koc_sayfasini_ac, koc_kapisi_bul, KocBalonu, KocKosesi)

_log = logging.getLogger("derstakip.ui.koc_kapisi")



def _ey():
    from core import eklenti_yukleyici as ey
    return ey


class KocKapisi(QWidget):
    """Kenar cubugu "Koç" sayfasi. Sinyaller kutu icin: soru_gitti(metin), yanit_geldi(tur, metin), durum_degisti()."""
    soru_gitti = Signal(str)
    yanit_geldi = Signal(str, str)                # tur: koc | hata | bilgi | oneri
    durum_degisti = Signal()

    def __init__(self, services=None, pencere=None, yukleyici=None, durum_api=None, parent=None):
        super().__init__(parent)
        self.setObjectName("kocKapisi")
        self.services, self.pencere = services, pencere
        self._yukleyici = yukleyici
        self._durum_api = durum_api
        self.ic = None                            # eklentinin sohbet sayfasi (yukluyse)
        self.son_oneri = None
        self._kur()
        self.yenile()
        self._kutuya_baglan()

    # ---- erisim
    @property
    def yukleyici(self):
        if self._yukleyici is not None:
            return self._yukleyici
        y = getattr(self.pencere, "eklentiler", None)
        return y if y is not None else _ey().etkin_yukleyici()

    def bilgi(self):
        y = self.yukleyici
        if y is None:
            return None
        if not y.bilgiler:
            try:
                y.tara()
            except Exception as e:               # noqa: BLE001
                _log.warning(f"[Koç] eklenti taraması başarısız: {e}")
        return y.bilgiler.get(KOC_KIMLIK)

    def eklenti_yuklu_mu(self):
        """Yukleyiciye gore Koç su an etkin VE yuklu mu? (her yenile/gonder oncesi denetlenir)"""
        y = self.yukleyici
        b = self.bilgi()
        try:
            return y is not None and b is not None and y.etkin_mi(KOC_KIMLIK) and b.durum == _ey().YUKLENDI
        except Exception:                        # noqa: BLE001
            return False

    def etkin_mi(self):
        """Eklenti yuklu ve sohbet sayfasi kurulu mu? Eklenti kapatildiysa sayfa birakilir."""
        if self.ic is not None and not self.eklenti_yuklu_mu():
            self.yenile()
        return self.ic is not None

    def claude_var_mi(self):
        try:
            return self.ic is not None and self.ic.istemci.claude_yolu() is not None
        except Exception:                        # noqa: BLE001
            return False

    def mesgul_mu(self):
        try:
            return self.ic is not None and self.ic.mesgul_mu()
        except Exception:                        # noqa: BLE001
            return False

    # ---- arayuz
    def _kur(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.yigin = QStackedWidget()
        v.addWidget(self.yigin, 1)

        self.kapali = QWidget()
        self.kapali.setObjectName("kocKapali")
        k = QVBoxLayout(self.kapali)
        m = SPACING["page_margin"]
        k.setContentsMargins(m, m, m, m)
        k.setSpacing(SPACING["sm"])
        baslik = QLabel("Koç")
        baslik.setObjectName("pageTitle")
        k.addWidget(baslik)
        self.lbl_durum = QLabel()
        self.lbl_durum.setObjectName("statusHint")
        self.lbl_durum.setStyleSheet("font-size: 13px;")
        self.lbl_durum.setMaximumWidth(560)
        self.lbl_durum.setWordWrap(True)
        self.lbl_durum.setTextFormat(Qt.PlainText)
        k.addWidget(self.lbl_durum)
        self.lbl_izinler = QLabel()
        self.lbl_izinler.setObjectName("statusHint")
        self.lbl_izinler.setMaximumWidth(560)
        self.lbl_izinler.setWordWrap(True)
        self.lbl_izinler.setTextFormat(Qt.PlainText)
        k.addWidget(self.lbl_izinler)
        satir = QHBoxLayout()
        self.btn_etkinlestir = QPushButton("Koç'u etkinleştir")
        self.btn_etkinlestir.setObjectName("primary")
        self.btn_etkinlestir.setCursor(Qt.PointingHandCursor)
        self.btn_etkinlestir.clicked.connect(self.etkinlestir)
        satir.addWidget(self.btn_etkinlestir)
        satir.addStretch(1)
        k.addLayout(satir)
        self.lbl_mesaj = QLabel()
        self.lbl_mesaj.setObjectName("kocKapiMesaji")
        self.lbl_mesaj.setWordWrap(True)
        self.lbl_mesaj.setTextFormat(Qt.PlainText)
        self.lbl_mesaj.setVisible(False)
        k.addWidget(self.lbl_mesaj)
        k.addStretch(1)
        self.yigin.addWidget(self.kapali)

        self.lbl_oneri_notu = QLabel()
        self.lbl_oneri_notu.setObjectName("kocOneriNotu")
        self.lbl_oneri_notu.setWordWrap(True)
        self.lbl_oneri_notu.setTextFormat(Qt.PlainText)
        self.lbl_oneri_notu.setContentsMargins(m, 0, m, SPACING["sm"])
        self.lbl_oneri_notu.setVisible(False)
        v.addWidget(self.lbl_oneri_notu)

    def _mesaj(self, metin):
        self.lbl_mesaj.setText(metin)
        self.lbl_mesaj.setVisible(bool(metin))

    def yenile(self):
        """Eklenti yukluyse sohbet sayfasini kurar, degilse etkinlestirme panelini gosterir."""
        ey = _ey()
        b = self.bilgi()
        yuklu = self.eklenti_yuklu_mu()
        if self.ic is not None and not yuklu:
            self._ic_birak()                      # eklenti kapatildi: sayfa artik claude cagiramaz
        if self.ic is None and yuklu:
            self._ic_kur()
        if self.ic is not None:
            self.yigin.setCurrentWidget(self.ic)
            self.durum_degisti.emit()
            return
        self.yigin.setCurrentWidget(self.kapali)
        if b is None or b.durum == ey.GECERSIZ:
            self.lbl_durum.setText(BULUNAMADI_METNI)
            self.lbl_izinler.setText("")
            self.btn_etkinlestir.setEnabled(False)
        else:
            from ui.eklenti_ayarlari import izin_metni
            self.lbl_durum.setText(IZIN_BEKLIYOR_METNI if b.durum == ey.IZIN_BEKLIYOR else KAPALI_METNI)
            if b.durum == ey.HATA and b.hata:
                self._mesaj(f"Koç yüklenemedi: {b.hata}")
            self.lbl_izinler.setText("Koç'un istediği izinler:\n" + izin_metni(b.izinler))
            self.btn_etkinlestir.setEnabled(True)
        self.durum_degisti.emit()

    def kapali_metni(self):
        """Kutu icin kisa durum metni."""
        if self.ic is not None:
            return ""
        return self.lbl_mesaj.text() or self.lbl_durum.text()

    # ---- eklenti sayfasi
    def _eklenti_kaydi(self):
        from ui import kenar_sayfalari as ks
        for k in ks.KENAR_SAYFALARI:
            if k.sahip == KOC_KIMLIK and k.ad == KOC_SAYFA_ADI:
                return k
        return None

    def _ic_kur(self):
        kayit = self._eklenti_kaydi()
        if kayit is None:
            return None
        try:
            ic = kayit.fabrika(self.services, self.pencere)
        except Exception as e:                   # noqa: BLE001 - eklenti sayfasi hatasi kapiyi bozmaz
            b = self.bilgi()
            if b is not None:
                b.hata = f"'{KOC_SAYFA_ADI}' sayfası kurulamadı: {type(e).__name__}: {e}"
            _log.warning(f"[Koç] sayfa kurulamadı: {e}")
            self._mesaj(f"Koç sayfası açılamadı: {e}")
            return None
        if ic is None:
            return None
        self._ic_sar(ic)
        self.ic = ic
        self.yigin.addWidget(ic)
        self._kapanis_haberi_al(ic)
        return ic

    def _kapanis_haberi_al(self, ic):
        """Eklenti kapatilinca (yukleyici.kapat / kaldir_hepsi) haber al: eklenti baglaminin temizlik kaydina
        (baglam.temizlik_kaydet) sayfayi birakan bir fonksiyon eklenir. Bulunamazsa yenile/gonder denetimi yeter."""
        baglam = (getattr(self.yukleyici, "_baglamlar", None) or {}).get(KOC_KIMLIK)
        if baglam is None or not callable(getattr(baglam, "temizlik_kaydet", None)):
            return

        def birak():
            try:
                if self.ic is ic:
                    self._ic_birak()
                    # geri alma surerken durum hala "yuklendi": gorunum olay dongusunde (kayitlar kalkinca) tazelenir
                    QTimer.singleShot(0, self, self.yenile)
            except RuntimeError:                 # kapi zaten yikilmis
                pass
        baglam.temizlik_kaydet(birak)

    def kapat(self):
        """Calisan istegi iptal edip bekler (pencere kapanisi)."""
        if self.ic is not None:
            try:
                self.ic.kapat()
            except Exception:                    # noqa: BLE001
                pass

    def _ic_birak(self):
        """Eklenti sayfasini durdurur (iptal + bekle), yigindan cikarir ve siler."""
        ic, self.ic = self.ic, None
        if ic is None:
            return
        try:
            ic.kapat()
        except Exception:                        # noqa: BLE001
            pass
        try:
            self.yigin.removeWidget(ic)
            ic.setVisible(False)
            is_ = getattr(ic, "_is", None)
            if is_ is not None and is_.isRunning():          # hala bitmediyse is parcacigi bitince sil
                is_.finished.connect(ic.deleteLater)
            else:
                ic.deleteLater()
        except RuntimeError:
            pass
        self.lbl_oneri_notu.setVisible(False)

    def _ic_sar(self, ic):
        """Eklenti sayfasinin gonder/_bitti adimlarini (ornek ozniteligiyle) sarar: kutu bilgilendirilir, oneri notu
        gosterilir. Sayfanin kendi davranisi aynen calisir (once asil metot)."""
        asil_gonder = getattr(ic, "gonder", None)
        asil_bitti = getattr(ic, "_bitti", None)
        if callable(asil_gonder):
            def gonder(mesaj):
                ok = asil_gonder(mesaj)
                if ok:
                    self.soru_gitti.emit(str(mesaj).strip())
                return ok
            ic.gonder = gonder
        if callable(asil_bitti):
            def bitti(y):
                # Oneri GERCEKTEN kaydedildi mi? Eklenti kaydettiginde koc_onerisi olayini senkron yayinlar.
                kaydedilen = []
                yol = getattr(self.yukleyici, "yol", None)
                dinleyici = kaydedilen.append
                if yol is not None:
                    yol.abone_ol(KOC_ONERISI, dinleyici)
                try:
                    asil_bitti(y)
                finally:
                    if yol is not None:
                        yol.abonelikten_cik(KOC_ONERISI, dinleyici)
                self._yanit_isle(y, oneri_kaydedildi=bool(kaydedilen) if yol is not None else None)
            ic._bitti = bitti

    def _yanit_isle(self, y, oneri_kaydedildi=None):
        if not getattr(y, "basarili", False):
            tur = "bilgi" if getattr(y, "hata_kodu", None) == "iptal" else "hata"
            self.yanit_geldi.emit(tur, str(getattr(y, "hata_mesaji", "") or "Koç şu an yanıt veremedi."))
            return
        self.yanit_geldi.emit("koc", str(y.yanit))
        oneri = getattr(y, "oneri", None)
        if oneri:
            self.son_oneri = oneri
            if oneri_kaydedildi:
                self.lbl_oneri_notu.setText(f"Koç bir öneride bulundu: {oneri.get('baslik', '')}. {ONERI_NOTU}")
                not_ = ONERI_NOTU
            else:
                self.lbl_oneri_notu.setText(ONERI_NOTR_NOTU)
                not_ = ONERI_NOTR_NOTU
            self.lbl_oneri_notu.setVisible(True)
            self.yanit_geldi.emit("oneri", not_)

    # ---- eylemler
    def gonder(self, mesaj):
        """Kutudan gelen soru. Donus: (True, "") ya da (False, kullaniciya_mesaj)."""
        mesaj = str(mesaj or "").strip()
        if not mesaj:
            return False, ""
        if self.ic is None or not self.eklenti_yuklu_mu():
            self.yenile()                         # kapatildiysa sayfayi birak, kapali gorunume gec
            return False, self.kapali_metni() or KAPALI_METNI
        if not self.claude_var_mi():
            return False, CLAUDE_YOK_METNI
        if self.mesgul_mu():
            return False, MESGUL_METNI
        try:
            ok = self.ic.gonder(mesaj)
        except Exception as e:                   # noqa: BLE001
            return False, f"Koç'a gönderilemedi: {e}"
        if ok:
            return True, ""
        return False, (MESGUL_METNI if self.mesgul_mu() else GONDERILEMEDI_METNI)

    def _izin_satiri(self, yukleyici, bilgi):
        """MEVCUT izin onay akisi (Ayarlar > Eklentiler satiri). Testler EklentiSatiri.izin_onayi_iste'yi degistirir."""
        from ui.eklenti_ayarlari import EklentiSatiri
        s = EklentiSatiri(yukleyici, bilgi, self)
        s.setVisible(False)
        return s

    def etkinlestir(self):
        """Mevcut izin onay akisini calistirir (onay atlanmaz, izin otomatik verilmez). Onay verilirse eklenti
        yukleyicinin normal (izin denetimli) yukle() yoluyla hemen acilmaya calisilir. Donus: True = Koç acildi."""
        ey = _ey()
        y = self.yukleyici
        b = self.bilgi()
        if y is None or b is None or b.durum == ey.GECERSIZ:
            self._mesaj(BULUNAMADI_METNI)
            return False
        if b.durum != ey.YUKLENDI:
            satir = self._izin_satiri(y, b)
            try:
                chk = satir.chk_etkin
                if chk.isChecked():               # zaten "etkin" isaretli (izin bekliyor): akisi yeniden tetikle
                    chk.blockSignals(True)
                    chk.setChecked(False)
                    chk.blockSignals(False)
                chk.setChecked(True)              # -> izin_onayi_iste (diyalog) -> zorunlu_izinleri_onayla -> etkinlestir
            finally:
                satir.deleteLater()
            if not y.etkin_mi(KOC_KIMLIK) or y.izin_onayi_gerekli(KOC_KIMLIK):
                self._mesaj(ONAY_YOK_METNI)
                self.yenile()
                return False
            db = getattr(self.services, "db", None)
            api = self._durum_api if self._durum_api is not None else getattr(self.pencere, "durum_api", None)
            try:
                b = y.yukle(KOC_KIMLIK, api, db) or b
            except Exception as e:               # noqa: BLE001
                _log.warning(f"[Koç] yüklenemedi: {e}")
                self._mesaj(f"Koç yüklenemedi: {type(e).__name__}: {e}")
                self.yenile()
                return False
        if b.durum == ey.YUKLENDI:
            self._mesaj("")
            self.yenile()
            if self.ic is not None and not self.claude_var_mi():
                self.yanit_geldi.emit("hata", CLAUDE_YOK_METNI)
            return self.ic is not None
        self._mesaj(f"Koç yüklenemedi: {b.hata}" if b.durum == ey.HATA and b.hata else YENIDEN_AC_METNI)
        self.yenile()
        return False

    # ---- kutu baglantisi
    def _kutuya_baglan(self):
        pages = getattr(self.pencere, "pages", None) or {}
        kutular = [getattr(p, "koc_kutusu", None) for p in pages.values()]
        kose = getattr(self.pencere, "koc_kosesi", None)
        kutular.append(getattr(kose, "kutu", None))
        for kutu in kutular:
            if isinstance(kutu, KocKutusu):
                kutu.kapi_bagla(self)

    def closeEvent(self, e):
        self.kapat()
        super().closeEvent(e)


