"""Koc eklentisi: "Koç" kenar sayfasi (sohbet gorunumu). Renk/olcu ui/tokens'tan; sabit hex yok.

Claude cagrisi QThread'de calisir (arayuz donmaz); bekleme gostergesi + Iptal. Oneri geldiyse UYGULAMA kodu oneri kutusuna
yazar (Claude yazamaz) ve cevabin altinda kucuk bir kart gosterilir.
Mod secici: Dusuk / Yuksek. Yuksek modda kapi (kapi.py) kullaniciya sormak isterse kart (Evet / Evet, bu sitede bir
daha sorma / Hayir) bu sayfada cikar; sunucu is parcacigi yanit gelene ya da KART_ZAMAN_ASIMI_SN dolana kadar bekler
(zaman asimi = Hayir).
Sohbet gecmisi (2026-12-03): `gecmis` (gecmis.SohbetGecmisi) verilirse mesajlar uygulamanin kendi DB'sine yazilir, acilista
son sohbet gorunur, "Geçmiş" penceresinden eski sohbet acilip (--resume ile) devam edilir, silinir ya da tumu silinir.
Internet gostergesi: secili moda gore kucuk etiket (internet_etiketi).
"""
import logging

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from ui.tokens import COLORS, TYPO

from . import baglam as bag
from . import claude_istemci as ci
from .is_parcacigi import (  # noqa: F401  (ayri modul; eski import yollari korunur)
    _Is, KAPANIS_BEKLEME_MS, _SAHIPSIZ_ISLER, sahipsiz_birak, CIKIS_BEKLEME_MS, sahipsizleri_bekle)
from ui import mesaj_kutusu
from .sayfa_sabitleri import (  # noqa: F401
    HAZIR_SORULAR, GIRIS_MESAJI, MOD_SECENEKLERI, MOD_ETIKETLERI, YUKSEK_UYARISI, KART_ZAMAN_ASIMI_SN, CIP_YUKSEKLIK,
    BALON_EN_AZ, GUNLUK_ETIKETLERI, DEVAM_NOTLARI, INTERNET_ETIKETLERI, _bos_izin, internet_etiketi, KART_DUGMELERI,
    KART_SONUC_METINLERI, link_notu, _Bekleyen)
from .sayfa_kur import SayfaKurulumu
from .sayfa_balon import SohbetBalonlari
from .sayfa_kart import IzinKarti
from .sayfa_gecmis import GecmisIslemleri


def silme_onayi(parent, metin):
    """Evet/Hayir (testler degistirir); varsayilan Hayir."""
    return mesaj_kutusu.soru(parent, "Sohbet geçmişi", metin)


class KocSayfasi(QWidget, SayfaKurulumu, SohbetBalonlari, IzinKarti, GecmisIslemleri):
    kapi_istegi = Signal(object)                 # sunucu is parcacigindan -> arayuz (kuyruklu baglanti)
    kapi_bitti = Signal(object)

    def __init__(self, istemci, istem_fn, oneri_fn, parent=None, gecmis=None, hakkinda_ayari=None,
                 hakkinda_kaydet=None, gunluk_fn=None):
        """istemci: ClaudeIstemci; istem_fn(mesaj) -> stdin metni; oneri_fn(oneri, mesaj) -> dosya adi (kutuya yazar,
        olayi yayinlar) ya da hata firlatir. hakkinda_ayari / hakkinda_kaydet: eski uyumluluk icin
        kabul edilir, kullanilmaz (Hakkinda kullanici karariyla kaldirildi).
        gunluk_fn(metin) -> "eklendi" | "zaten" | "bos": verilirse Koc cevaplarinin altinda "Günlüğe ekle" dugmesi cikar;
        yazan UYGULAMADIR (kullanici basinca), Koc'un yazma izni yoktur. kisisel_notlar izni kapali olsa da calisir
        (kullanici kendi eylemi); Koc'un bu notu sonra OKUMASI durum_api'nin kisisel_notlar kuralina tabidir."""
        super().__init__(parent)
        self.setObjectName("kocSayfasi")
        self.istemci, self._istem_fn, self._oneri_fn = istemci, istem_fn, oneri_fn
        self._hakkinda_ayari, self._hakkinda_kaydet = hakkinda_ayari, hakkinda_kaydet
        self.gecmis, self._sohbet_id = gecmis, None
        self._gunluk_fn = gunluk_fn
        self.gunluk_dugmeleri = []
        self._oturum_izni = _bos_izin()          # bu oturumda (session_id) kullanilan en genis mod/kisisel izin
        self._gonderim_izni = None
        self._is = None
        self.balonlar = []
        self.bekleyenler = []
        self.kart_zaman_asimi = KART_ZAMAN_ASIMI_SN
        self.kapi_istegi.connect(self._kart_goster, Qt.QueuedConnection)
        self.kapi_bitti.connect(self._kart_kapat, Qt.QueuedConnection)
        if hasattr(self.istemci, "kullaniciya_sor"):
            self.istemci.kullaniciya_sor = self.kullaniciya_sor
        self._kur()
        self._balon_ekle(GIRIS_MESAJI, "koc")
        self._son_sohbeti_yukle()
        if self.istemci.claude_yolu() is None:
            self._hata_goster(ci.HATA_METINLERI[ci.CLAUDE_YOK])
        self._etiketleri_guncelle()

    # ---- mod secimi
    def _istemci_modu(self):
        m = getattr(self.istemci, "mod", None)
        return ci.mod_dogrula(m() if callable(m) else None)

    def _model_goster(self, mod):
        i = self.cmb_model.findData(ci.mod_dogrula(mod))
        self.cmb_model.blockSignals(True)
        self.cmb_model.setCurrentIndex(i if i >= 0 else 0)
        self.cmb_model.blockSignals(False)
        self._etiketleri_guncelle()

    def _etiketleri_guncelle(self):
        self.lbl_model.setText(MOD_ETIKETLERI.get(self.secili_mod(), ""))
        if hasattr(self, "lbl_internet"):
            try:
                var = self.istemci.claude_yolu() is not None
            except Exception:                    # noqa: BLE001
                var = False
            self.lbl_internet.setText(internet_etiketi(self.secili_mod(), var))
        self.lbl_uyari.setVisible(self.secili_mod() == "yuksek")

    def secili_mod(self):
        return self.cmb_model.currentData() or ci.VARSAYILAN_MOD

    def _model_degisti(self, _i=None):
        try:
            self.istemci.mod_ayarla(self.secili_mod())
        except Exception as e:                  # noqa: BLE001 - kaydedilemezse eski secime don
            self._hata_goster(f"Mod seçimi kaydedilemedi: {e}")
            self._model_goster(self._istemci_modu())
            return
        self._etiketleri_guncelle()

    # ---- eylemler
    def _gonder_tikla(self):
        m = self.giris.text().strip()
        if m:
            self.gonder(m)

    def mesgul_mu(self):
        return self._is is not None and self._is.isRunning()

    def _simdiki_izin(self):
        """(mod, kisisel) su anki secim; okunamazsa kisisel kapali sayilir."""
        try:
            kisisel = bool(self.istemci.kisisel_acik_mi()) if hasattr(self.istemci, "kisisel_acik_mi") else False
        except Exception:                        # noqa: BLE001
            kisisel = False
        return self._istemci_modu(), kisisel

    def _devam_denetle(self, mod, kisisel):
        """Izin daraldiysa ya da Dusuk -> Yuksek gecildiyse --resume verilmez: yeni oturum + kisa not."""
        from .gecmis import devam_engeli
        if not getattr(self.istemci, "session_id", None):
            return None
        engel = devam_engeli(self._oturum_izni, mod, kisisel)
        if engel:
            self.istemci.yeni_sohbet()
            self._oturum_izni = _bos_izin()
            self._oneri_karti(DEVAM_NOTLARI[engel], "not")
        return engel

    def gonder(self, mesaj):
        mesaj = str(mesaj).strip()
        if not mesaj or self.mesgul_mu():
            return False
        mod, kisisel = self._simdiki_izin()
        self.giris.clear()
        self._balon_ekle(mesaj, "kullanici")
        self._devam_denetle(mod, kisisel)
        self._gonderim_izni = (mod, kisisel)
        self._gecmise_yaz("kullanici", mesaj, mod=mod, kisisel=kisisel)
        try:
            istem = self._istem_fn(mesaj)
        except Exception as e:                  # noqa: BLE001
            self._hata_goster(f"Bağlam hazırlanamadı: {e}")
            return False
        self._mesaj = mesaj
        not_ = link_notu(mesaj, self._istemci_modu())
        if not_:
            self._oneri_karti(not_, "not")
        self._mesgul(True)
        self._is = _Is(self.istemci, istem, self, mesaj=mesaj)
        self._is.bitti.connect(self._bitti)
        self._is.start()
        return True

    def _mesgul(self, acik):
        self.bekle_alani.setVisible(acik)
        for w in [self.btn_gonder, self.giris, self.btn_yeni, self.cmb_model, *self.btn_hazir]:
            w.setEnabled(not acik)

    def iptal_et(self):
        if self._is is not None:
            self._is.iptal.set()
        for b in list(self.bekleyenler):        # bekleyen kartlar Hayir sayilir
            self._kart_yaniti(b, "zaman_asimi")

    def _bitti(self, y):
        self._mesgul(False)
        self._is = None
        mod, kisisel = self._gonderim_izni or self._simdiki_izin()
        self._oturum_izni = {"dusuk": self._oturum_izni["dusuk"] or mod != "yuksek",   # basarisiz tur da sayilir
                             "kisisel": self._oturum_izni["kisisel"] or bool(kisisel)}
        if not y.basarili:
            if y.hata_kodu != ci.IPTAL:
                self._hata_goster(y.hata_mesaji)
            else:
                self._balon_ekle(y.hata_mesaji, "koc")
            return
        self._balon_ekle(y.yanit, "koc", gunluge=True)
        # Kimlik YANITTAN: istek surerken saglayici degisirse istemcinin o anki kimligi baska saglayiciya ait olur
        self._gecmise_yaz("koc", y.yanit, y.session_id, mod=mod, kisisel=kisisel)
        if y.oneri and self._oneri_fn is not None:     # oneri kutusu yalniz gelistirici kopyasinda (oneri_kutusu)
            try:
                self._oneri_fn(y.oneri, getattr(self, "_mesaj", ""))
                self._oneri_karti(f"Koç bir geliştirme önerdi: {y.oneri['baslik']} — yöneticiye iletildi.")
            except Exception:                   # noqa: BLE001
                logging.getLogger("derstakip.eklenti.koc").exception("öneri kutusuna yazılamadı")
                self._oneri_karti(f"Koç bir geliştirme önerdi: {y.oneri['baslik']} — şu an kaydedilemedi.")
        self.giris.setFocus()

    def gecmisi_ac(self):
        if self.gecmis is None or self.mesgul_mu():
            return None
        d = GecmisPenceresi(self, self)
        d.exec()
        return d

    def kapat(self):
        """Kapanis: bekleyen kartlar yanitlanir, suren istek iptal edilir. Arayuz en cok KAPANIS_BEKLEME_MS bekler;
        is parcacigi o surede bitmezse sahipsiz birakilir (calisan QThread yok edilirse uygulama coker) ve bitince
        kendiliginden temizlenir."""
        for b in list(self.bekleyenler):
            b.yanitla("zaman_asimi")
        is_ = self._is
        if is_ is not None:
            is_.iptal.set()
            if not is_.wait(KAPANIS_BEKLEME_MS):
                sahipsiz_birak(is_)

    def closeEvent(self, e):
        self.kapat()
        super().closeEvent(e)


class GecmisPenceresi(QDialog):
    """Gecmis sohbetler: Aç (devam), Sil, Tümünü sil."""

    def __init__(self, sayfa, parent=None):
        super().__init__(parent)
        self.sayfa = sayfa
        self.setWindowTitle("Geçmiş sohbetler")
        self.setMinimumWidth(420)
        v = QVBoxLayout(self)
        self.liste = QListWidget()
        self.liste.setObjectName("kocGecmisListesi")
        self.liste.itemDoubleClicked.connect(lambda _it: self.ac())
        v.addWidget(self.liste)
        bilgi = QLabel("Sohbetler yalnız bu bilgisayarda, uygulamanın kendi veritabanında durur; Beyin'e yazılmaz.")
        bilgi.setWordWrap(True)
        bilgi.setStyleSheet(f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_hint']}px;")
        v.addWidget(bilgi)
        satir = QHBoxLayout()
        self.btn_ac = QPushButton("Aç")
        self.btn_ac.setObjectName("primary")
        self.btn_ac.clicked.connect(self.ac)
        self.btn_sil = QPushButton("Sil")
        self.btn_sil.clicked.connect(self.sil)
        self.btn_tumu = QPushButton("Tümünü sil")
        self.btn_tumu.clicked.connect(self.tumunu_sil)
        satir.addWidget(self.btn_sil)
        satir.addWidget(self.btn_tumu)
        satir.addStretch(1)
        satir.addWidget(self.btn_ac)
        v.addLayout(satir)
        self.yenile()

    def yenile(self):
        self.liste.clear()
        for s in self.sayfa.gecmis.sohbetler():
            it = QListWidgetItem(f"{str(s.get('olusturma') or '')[:16].replace('T', ' ')} · {s.get('baslik') or 'Sohbet'}")
            it.setData(256, s["id"])
            self.liste.addItem(it)
        if self.liste.count():
            self.liste.setCurrentRow(0)

    def _secili(self):
        it = self.liste.currentItem()
        return it.data(256) if it is not None else None

    def ac(self):
        sid = self._secili()
        if sid is not None and self.sayfa.sohbeti_ac(sid):
            self.accept()

    def sil(self):
        sid = self._secili()
        if sid is not None and silme_onayi(self, "Seçili sohbet silinsin mi? Bu geri alınamaz."):
            self.sayfa.sohbeti_sil(sid)
            self.yenile()

    def tumunu_sil(self):
        if self.liste.count() and silme_onayi(self, "Tüm sohbet geçmişi silinsin mi? Bu geri alınamaz."):
            self.sayfa.tumunu_sil()
            self.yenile()


def sayfa_fabrikasi(istemci, durum_api, oneri_fn, gecmis=None, hakkinda_ayari=None, hakkinda_kaydet=None,
                    kisisel_dis_fn=None):
    """kisisel_dis_fn() -> bool: harici yapay zeka saglayicisina serbest kisisel metinler de gitsin mi (varsayilan hayir)."""
    def fabrika(services, pencere):
        istem_fn = (lambda m: istemci.istem_olustur(m, durum_api, kisisel_dis_fn)) if hasattr(
            istemci, "istem_olustur") else (lambda m: bag.istem_olustur(m, durum_api, istemci.kisisel_acik_mi()))
        return KocSayfasi(istemci, istem_fn, oneri_fn,
                          gecmis=gecmis, hakkinda_ayari=hakkinda_ayari, hakkinda_kaydet=hakkinda_kaydet,
                          gunluk_fn=gunluk_yazici(services))
    return fabrika


def gunluk_yazici(services):
    """services.daily_log varsa metni (uygulamanin) mantiksal bugununun gunluk notuna ekleyen fonksiyon; yoksa None."""
    gunluk = getattr(services, "daily_log", None)
    if gunluk is None or not hasattr(gunluk, "gunluge_ekle"):
        return None
    from core.gun import servis_bugunu

    def yaz(metin):
        return gunluk.gunluge_ekle(servis_bugunu(services).isoformat(), metin)
    return yaz


def sohbet_ozeti(mesaj):
    return bag.sohbet_ozeti(mesaj, HAZIR_SORULAR)
