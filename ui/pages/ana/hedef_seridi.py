"""P3: Ana ekran hedef seridi (yalniz bilesen; ana sayfaya baglama entegratorun isi).

Gosterir: "Bugünkü hedef: 190 dk" + ilerleme cubugu (cekirdek hedef cizgisiyle), gri kucuk "Plan: 505 dk",
seri rozeti ("4 gün"; haftalik dondurma kullanildiysa kucuk kar tanesi ikonu + ipucu), "Hedefi küçült" baglantisi.
Ton destekleyici; buyuk harf yok. Renk/yazi tokenlari ui/tokens.py'den.

Kullanim:
    serit = HedefSeridi(hedef_servisi)          # services.hedef_servisi.HedefServisi
    serit.yenile()                               # oturum bitince / periyodik
    # "Hedefi küçült" varsayilan olarak kucuk bir sayi sorusu acar ve servise yazar; ozel akis isteyen:
    serit.kucult_istendi.connect(ozel_isleyici)  ve  HedefSeridi(servis, kendi_kucult=False)

Koc onerileri (2026-12-03): son 7 gunun ortalamasina gore "Öneri: 150 dk" baglantisi (CalismaVerisiServisi). Tikla ->
Kabul et (elle hedef olur) / Kendi hedefimi yazayım (mevcut Düzenle akisi) / Şimdi değil (bugun gizlenir).
Oneri yalniz mevcut hedeften en az 10 dk farkliysa gorunur.
"""
import logging
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from core.ayar_dogrulama import ELLE_HEDEF_ALT_DK as ELLE_ALT_DK, ELLE_HEDEF_UST_DK as ELLE_UST_DK, sinav_geri_sayim
from ui.tokens import COLORS, DURUM_CALISMA, DURUM_MOLA_YAZI, RADIUS, SPACING, TYPO
from ui import mesaj_kutusu
from ui.duz_metin import ipucu_ayarla, ipucu_metni

_log = logging.getLogger("derstakip.ui.pages.ana.hedef_seridi")

YAZI = COLORS["text_primary"]
IKINCIL = COLORS["text_secondary"]
SOLUK = COLORS["text_muted"]
IZ = COLORS["iz"]                   # masa zemininde de seçilen iz
ROZET_ZEMIN = COLORS["bg_sidebar"]  # kâğıt rozet (kenar QSS'te)


def seri_metni(n):
    return f"{int(n)} gün"


def destek_metni(ozet):
    """Kisa, destekleyici alt satir (suclayici degil)."""
    cek = ozet.get("cekirdek_dk", 30)
    if ozet.get("tamam"):
        return "Bugünkü hedef tamam. Gerisi bonus."
    if ozet.get("cekirdek_tuttu"):
        return f"Çekirdek {cek} dk tamam, seri güvende. Kalanı kendi temponla."
    if ozet.get("yapilan_dk", 0) > 0:
        return f"Çekirdek hedefe {cek - ozet['yapilan_dk']} dk kaldı."
    return f"İlk adım: {cek} dk çekirdek hedef."


class HedefCubugu(QWidget):
    """Ilerleme cubugu + cekirdek hedef cizgisi (oran = cekirdek / hedef)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._oran, self._cekirdek_oran = 0.0, 0.0
        self.setFixedHeight(10)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def ayarla(self, oran, cekirdek_oran):
        self._oran = max(0.0, min(1.0, oran))
        self._cekirdek_oran = max(0.0, min(1.0, cekirdek_oran))
        self.update()

    def oran(self):
        return self._oran

    def cekirdek_orani(self):
        return self._cekirdek_oran

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = 6.0
        y = (self.height() - h) / 2
        r = h / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(IZ))
        p.drawRoundedRect(QRectF(0, y, self.width(), h), r, r)
        w = self.width() * self._oran
        if w > 0:
            p.setBrush(QColor(DURUM_CALISMA))
            p.drawRoundedRect(QRectF(0, y, max(w, h), h), r, r)
        if 0 < self._cekirdek_oran < 1:
            x = round(self.width() * self._cekirdek_oran)
            p.setPen(QPen(QColor(YAZI), 2))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.end()


class KarIkonu(QWidget):
    """Kucuk cizgi kar tanesi (emoji yerine)."""

    def __init__(self, boyut=12, parent=None):
        super().__init__(parent)
        self.setFixedSize(boyut, boyut)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        kalem = QPen(QColor(DURUM_MOLA_YAZI), 1.4)
        kalem.setCapStyle(Qt.RoundCap)
        p.setPen(kalem)
        c = self.width() / 2.0
        r = c - 1
        for i in range(3):
            a = math.pi / 3 * i
            dx, dy = r * math.cos(a), r * math.sin(a)
            p.drawLine(QPointF(c - dx, c - dy), QPointF(c + dx, c + dy))
        p.end()


class HedefSeridi(QWidget):
    kucult_istendi = Signal(int)          # mevcut gun hedefi (dk); yalniz kendi_kucult=False iken yayilir
    kucultuldu = Signal(int)              # yeni gun hedefi (dk)
    degistir_istendi = Signal(int)        # mevcut gun hedefi (dk); yalniz kendi_kucult=False iken yayilir
    hedef_degisti = Signal(int)           # elle belirlenen yeni gun hedefi (dk)

    def __init__(self, hedef_servisi=None, parent=None, kendi_kucult=True):
        super().__init__(parent)
        self.servis = hedef_servisi
        self._kendi_kucult = kendi_kucult
        self.ozet = {}
        self.setObjectName("hedefSeridi")
        self.setAccessibleName("Bugünkü hedef")
        aile = TYPO["family"]
        self.setStyleSheet(
            f"QWidget#hedefSeridi QLabel {{ background: transparent; font-family: {aile}; }}"
            f"QLabel#hsBaslik {{ color: {YAZI}; font-size: {TYPO['size_label']}px; font-weight: 600; }}"
            f"QLabel#hsPlan {{ color: {SOLUK}; font-size: {TYPO['size_hint']}px; }}"
            f"QLabel#hsAlt {{ color: {IKINCIL}; font-size: {TYPO['size_hint']}px; }}"
            f"QLabel#hsSayi {{ color: {IKINCIL}; font-size: {TYPO['size_hint']}px; }}"
            f"QWidget#hsRozet {{ background: {ROZET_ZEMIN}; border: 1px solid {COLORS['border_strong']}; "
            f"border-radius: {RADIUS['sm']}px; }}"
            f"QLabel#hsRozetYazi {{ color: {YAZI}; font-size: {TYPO['size_hint']}px; font-weight: 600; }}"
            f"QPushButton#hsKucult {{ background: transparent; border: none; color: {IKINCIL}; "
            f"font-size: {TYPO['size_hint']}px; padding: 2px 6px; border-radius: {RADIUS['btn_sm']}px; }}"
            f"QPushButton#hsKucult:hover {{ background: {COLORS['bg_hover']}; }}"
            f"QPushButton#hsKucult:hover {{ color: {YAZI}; }}"
            f"QPushButton#hsKucult:focus {{ color: {YAZI}; }}")

        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(SPACING["xs"])

        ust = QHBoxLayout()
        ust.setSpacing(SPACING["xs"])
        self.lbl_baslik = QLabel()
        self.lbl_baslik.setObjectName("hsBaslik")
        self.lbl_baslik.setCursor(Qt.PointingHandCursor)
        self.lbl_baslik.mousePressEvent = self._baslik_tikla          # hedef sayisina tiklayinca degistir
        self.btn_degistir = QPushButton("Düzenle")
        self.btn_degistir.setObjectName("hsKucult")                  # mevcut baglanti stili (QSS degismedi)
        self.btn_degistir.setCursor(Qt.PointingHandCursor)
        self.btn_degistir.setFocusPolicy(Qt.TabFocus)
        self.btn_degistir.setToolTip("Günlük hedefi kendin belirle (Elle modu).")
        self.btn_degistir.setAccessibleName("Günlük hedefi değiştir")
        self.btn_degistir.clicked.connect(self._degistir_tikla)
        self.lbl_plan = QLabel()
        self.lbl_plan.setObjectName("hsPlan")
        self.lbl_plan.setToolTip("Plan, ulaşmak istediğin ideal süre. Bugünkü hedef son iki haftana göre "
                                 "ayarlanır ve yavaş yavaş plana yaklaşır.")
        ust.addWidget(self.lbl_baslik)
        ust.addWidget(self.btn_degistir, 0, Qt.AlignBottom)
        self.btn_oneri = QPushButton("")              # "Öneri: 150 dk" (son 7 gun ortalamasi)
        self.btn_oneri.setObjectName("hsKucult")
        self.btn_oneri.setCursor(Qt.PointingHandCursor)
        self.btn_oneri.setFocusPolicy(Qt.TabFocus)
        self.btn_oneri.setAccessibleName("Önerilen günlük hedef")
        self.btn_oneri.setVisible(False)
        self.btn_oneri.clicked.connect(self._oneri_tikla)
        self._hedef_onerisi = None
        self._calisma = None
        ust.addWidget(self.btn_oneri, 0, Qt.AlignBottom)
        ust.addWidget(self.lbl_plan, 0, Qt.AlignBottom)
        self.lbl_sinav = QLabel()                 # P9: "TYT'ye 45 gün" (general.sinav_tarihi doluysa)
        self.lbl_sinav.setObjectName("hsAlt")
        self.lbl_sinav.setVisible(False)
        ust.addWidget(self.lbl_sinav, 0, Qt.AlignBottom)
        ust.addStretch(1)
        self.lbl_sayi = QLabel()
        self.lbl_sayi.setObjectName("hsSayi")
        ust.addWidget(self.lbl_sayi, 0, Qt.AlignVCenter)
        self.btn_kucult = QPushButton("Hedefi küçült")
        self.btn_kucult.setObjectName("hsKucult")
        self.btn_kucult.setCursor(Qt.PointingHandCursor)
        self.btn_kucult.setFocusPolicy(Qt.TabFocus)
        self.btn_kucult.setToolTip("Bugün zor bir günse günü iptal etmek yerine hedefi küçült; seri devam eder.")
        self.btn_kucult.clicked.connect(self._kucult_tikla)
        ust.addWidget(self.btn_kucult, 0, Qt.AlignVCenter)

        self.rozet = QWidget()
        self.rozet.setObjectName("hsRozet")
        self.rozet.setAttribute(Qt.WA_StyledBackground, True)
        rl = QHBoxLayout(self.rozet)
        rl.setContentsMargins(SPACING["xs"], 2, SPACING["xs"], 2)
        rl.setSpacing(SPACING["xxs"])
        self.lbl_seri = QLabel()
        self.lbl_seri.setObjectName("hsRozetYazi")
        self.kar = KarIkonu(12)
        rl.addWidget(self.lbl_seri)
        rl.addWidget(self.kar)
        ust.addWidget(self.rozet)
        dis.addLayout(ust)

        self.cubuk = HedefCubugu()
        dis.addWidget(self.cubuk)

        # Destek metni gorunur satir kaplamaz: cubugun ipucunda durur (minimal)
        self.lbl_alt = QLabel()
        self.lbl_alt.setObjectName("hsAlt")
        self.lbl_alt.setVisible(False)

        if self.servis is not None:
            self.yenile()

    # ---- veri
    odakta = False                               # ana_gorunum.odak_modu_uygula ayarlar

    def yenile(self):
        """Servisten okuyup gosterir. Hata olursa serit gizlenir (ana ekran bozulmaz)."""
        if self.servis is None:
            return
        try:
            self.goster(self.servis.hedef_ozeti())
        except Exception as e:
            _log.warning(f"[HedefSeridi] okunamadi: {e}")
            self.setVisible(False)

    def goster(self, ozet):
        """ozet: HedefServisi.hedef_ozeti() sozlugu."""
        self.ozet = dict(ozet or {})
        o = self.ozet
        hedef = int(o.get("hedef_dk", 0) or 0)
        yapilan = int(o.get("yapilan_dk", 0) or 0)
        cek = int(o.get("cekirdek_dk", 30) or 30)
        uyar = o.get("mod", "uyarlanir") in ("uyarlanir", "elle")
        self.lbl_baslik.setText(f"Bugünkü hedef: {hedef} dk" if hedef > 0 else "Bugün için hedef yok")
        plan_dk = int(o.get("plan_dk", 0) or 0)
        self.lbl_plan.setText(f"Plan: {plan_dk} dk" if uyar and plan_dk and plan_dk != hedef else "")
        self.lbl_plan.setVisible(bool(self.lbl_plan.text()))
        self._sinav_goster()
        if o.get("kucultuldu_dk") is not None and uyar:
            ipucu_ayarla(self.lbl_baslik, f"Bugün için küçülttün (önerilen {o.get('hesaplanan_dk')} dk).")
        else:
            self.lbl_baslik.setToolTip("")
        self.cubuk.ayarla(yapilan / hedef if hedef > 0 else 0.0, cek / hedef if hedef > 0 else 0.0)
        self.lbl_sayi.setText(f"{yapilan} / {hedef} dk" if hedef > 0 else f"{yapilan} dk")
        self.lbl_alt.setText(destek_metni(o))
        ipucu_ayarla(self.cubuk, destek_metni(o) + "\n" + f"Çizgi: çekirdek hedef ({cek} dk)")

        seri = int(o.get("seri", 0) or 0)
        self.lbl_seri.setText(seri_metni(seri))
        self.rozet.setVisible(seri > 0)
        dond = bool(o.get("dondurma_kullanildi"))
        self.kar.setVisible(dond and seri > 0)
        ipucu = f"Seri: çekirdek hedefi ({cek} dk) tuttuğun ardışık günler."
        if dond:
            ipucu += " Bu seride bir boş gün dondurma hakkıyla korundu (haftada 1)."
        elif o.get("dondurma_hakki_var"):
            ipucu += " Bu hafta 1 dondurma hakkın var: tek boş gün seriyi bozmaz."
        ipucu_ayarla(self.rozet, ipucu)
        self.rozet.setAccessibleName(f"Seri {seri_metni(seri)}" + (", dondurma kullanıldı" if dond else ""))
        self.btn_kucult.setVisible(bool(o.get("kucultulebilir")) and not o.get("tamam"))
        self._oneri_goster(hedef)
        self.setVisible(not self.odakta)         # odak modunda periyodik yenileme seridi geri getirmesin

    # ---- gercekci hedef onerisi (son 7 gun)
    def calisma_servisi(self):
        """CalismaVerisiServisi (ayni HedefServisi ile); servis DB'siz ise None."""
        if self._calisma is None and getattr(self.servis, "db", None) is not None:
            try:
                from services.calisma_verisi_servisi import CalismaVerisiServisi
                self._calisma = CalismaVerisiServisi(self.servis.db, getattr(self.servis, "settings", None),
                                                     getattr(self.servis, "clock", None), hedef=self.servis)
            except Exception as e:              # noqa: BLE001
                _log.warning(f"[HedefSeridi] oneri servisi: {e}")
                return None
        return self._calisma

    def _oneri_goster(self, hedef):
        o = None
        cv = self.calisma_servisi()
        if cv is not None:
            try:
                o = cv.oneri_gosterilsin_mi(hedef)
            except Exception as e:              # noqa: BLE001 - oneri yoksa serit yine calisir
                _log.warning(f"[HedefSeridi] oneri okunamadi: {e}")
        self._hedef_onerisi = o = {**o, "mevcut_dk": int(hedef or 0)} if o else None
        if o:
            self.btn_oneri.setText(f"Öneri: {o['onerilen_dk']} dk")
            self.btn_oneri.setToolTip(ipucu_metni(o["gerekce"] + " Tıkla: kabul et ya da kendi hedefini yaz."))
        self.btn_oneri.setVisible(bool(o))

    @staticmethod
    def _oneri_metni(o):
        """Kucultme yarindan gecerli (gevsetme kurali): kutu bugun degisecekmis gibi soz vermez."""
        kucuk = o.get("mevcut_dk") is not None and o["onerilen_dk"] < o["mevcut_dk"]
        zaman = "Yarından itibaren" if kucuk else "Bugün için"
        return f"{o['gerekce']} {zaman} {o['onerilen_dk']} dk gerçekçi bir hedef olabilir."

    def _oneri_tikla(self):
        o = self._hedef_onerisi
        if not o:
            return
        kutu = QMessageBox(self)
        kutu.setWindowTitle("Bugünün önerilen hedefi")
        kutu.setText(self._oneri_metni(o))
        kabul = kutu.addButton(f"Kabul et ({o['onerilen_dk']} dk)", QMessageBox.AcceptRole)
        kendi = kutu.addButton("Kendi hedefimi yazayım", QMessageBox.ActionRole)
        kutu.addButton("Şimdi değil", QMessageBox.RejectRole)
        kutu.setDefaultButton(kabul)
        kutu.exec()
        secilen = kutu.clickedButton()
        if secilen is kabul:
            self.oneriyi_kabul_et()
        elif secilen is kendi:
            self._degistir_tikla()
        else:
            self.oneriyi_gizle()

    def oneriyi_kabul_et(self):
        o = self._hedef_onerisi
        cv = self.calisma_servisi()
        if not o or cv is None:
            return None
        cv.oneriyi_gizle()
        return self.hedefi_belirle(o["onerilen_dk"])

    def oneriyi_gizle(self):
        cv = self.calisma_servisi()
        if cv is not None:
            cv.oneriyi_gizle()
        self._hedef_onerisi = None
        self.btn_oneri.setVisible(False)

    def _sinav_goster(self):
        """general.sinav_tarihi (YYYY-AA-GG) doluysa 'TYT'ye X gün'; bos/gecersiz/gecmisse gizli."""
        metin = None
        try:
            ayar = getattr(self.servis, "settings", None)
            if ayar is not None:
                metin = sinav_geri_sayim(ayar.get("general.sinav_tarihi", ""), self.servis.bugun())
        except Exception:
            metin = None
        self.lbl_sinav.setText(f"· {metin}" if metin else "")
        self.lbl_sinav.setVisible(bool(metin))

    # ---- hedefi elle degistir
    def _baslik_tikla(self, e):
        if e.button() == Qt.LeftButton:
            self._degistir_tikla()

    def _degistir_tikla(self):
        mevcut = int(self.ozet.get("hedef_dk", 0) or 0)
        if not self._kendi_kucult or self.servis is None:
            self.degistir_istendi.emit(mevcut)
            return
        yeni, tamam = QInputDialog.getInt(
            self, "Günlük hedef", f"Günlük hedefin kaç dakika olsun? ({ELLE_ALT_DK}-{ELLE_UST_DK} dk)\n"
            "Bunu seçince hedef senin belirlediğin değerde sabit kalır.",
            max(ELLE_ALT_DK, min(ELLE_UST_DK, mevcut or int(self.ozet.get("elle_dk", 180) or 180))),
            ELLE_ALT_DK, ELLE_UST_DK, 5)
        if tamam:
            self.hedefi_belirle(yeni)

    def hedefi_belirle(self, dk):
        """Modu 'elle' yapar ve hedefi kaydeder; serit yenilenir, hedef_degisti yayilir (kilit/olaylar icin).
        Bugunun hedefinden dusuk deger gevsetmedir: sonraki gun gecerli olur, kullaniciya ne zaman oldugu soylenir."""
        if self.servis is None:
            return None
        sonuc = self.servis.elle_hedef_ayarla(dk)
        self.yenile()
        self.hedef_degisti.emit(int(sonuc))
        bekleyen = getattr(self.servis, "elle_hedef_bekleyen", lambda: None)()
        if int(sonuc) != int(dk) and bekleyen and int(bekleyen["dk"]) == int(dk):
            from core.ayar_gevsetme import zaman_metni
            mesaj_kutusu.bilgi(self, "Günlük hedef",
                               f"Hedefi düşürmek {zaman_metni(bekleyen['gecerli'])} itibarıyla geçerli olur; bugünkü "
                               f"hedefin {int(sonuc)} dk kalır. Bugün için küçültmek istersen \"Hedefi küçült\"ü "
                               "kullan.")
        return sonuc

    # ---- hedefi kucult
    def _kucult_tikla(self):
        mevcut = int(self.ozet.get("hedef_dk", 0) or 0)
        if not self._kendi_kucult or self.servis is None:
            self.kucult_istendi.emit(mevcut)
            return
        cek = int(self.ozet.get("cekirdek_dk", 30) or 30)
        oneri = max(cek, (mevcut // 2) // 5 * 5)
        yeni, tamam = QInputDialog.getInt(
            self, "Hedefi küçült",
            f"Bugün için yeni hedef (dk). En az çekirdek hedef: {cek} dk.\nZor günlerde küçük adım da sayılır.",
            oneri, cek, max(cek, mevcut), 5)
        if tamam:
            self.hedefi_kucult(yeni)

    def hedefi_kucult(self, yeni_dk):
        if self.servis is None:
            return None
        sonuc = self.servis.hedefi_kucult(None, yeni_dk)
        self.yenile()
        self.kucultuldu.emit(int(sonuc))
        return sonuc
