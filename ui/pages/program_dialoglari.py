"""Program sayfasi pencereleri: plan duzenleme, kapsam sorusu, bugunu duzenleme, gun iptali, zorlama seviyesi.

Veri yazma islemleri services/program_servisi.py uzerinden yapilir. Sayac/oturum/mola/ceza mantigina DOKUNMAZ.
Testlerde degistirilebilsin diye kapsam_sor, onay_sor, bilgi_goster ve iptal_sebebi_sor modul duzeyinde fonksiyonlardir.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton,
    QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from services.program_servisi import (
    GUN_ADLARI, GUNLUK_AZAMI_DK, IPTAL_SEBEPLERI, M_IPTAL_SAAT_GERIDE, SEVIYE_ACIKLAMALARI, ZORLAMA_SEVIYELERI, dusuruyor_mu,
    itibaren_bildirimi, pazartesi_bul,
)
from ui.duz_metin import duz_etiket
from ui.mesaj_kutusu import guvenli_metin
from ui.pages.program_gorsel import AILE, Segment, YiginCubuk, dugme_qss
from ui.pages.program_page import GUN_KISA, RENK, dk_yaz, hafta_etiketi  # noqa: F401 (RENK: eski ad)
from ui.tokens import COLORS as C, DURUM_ASIM_YAZI as DURUM_ASIM, RADIUS, TYPO   # uyari yazisi: acik zeminde okunur ton


def _qss():
    return f"""
QDialog {{ background: {C['bg_sidebar']}; }}
QLabel {{ background: transparent; color: {C['text_primary']}; font-family: {AILE}; font-size: 13px; }}
QLabel#dBaslik {{ font-size: 15px; font-weight: 600; }}
QLabel#dYardimci {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#dGun {{ font-size: 12px; color: {C['text_secondary']}; }}
QLabel#dGunBugun {{ font-size: 12px; color: {C['text_primary']}; font-weight: 600; }}
QLabel#dHata {{ font-size: 12px; color: {DURUM_ASIM}; }}
QLabel#dGovde {{ font-size: 13px; }}
QLabel#dGovdeKalin {{ font-size: 13px; font-weight: 600; }}
QLabel#dToplam {{ font-size: 12px; font-weight: 600; font-family: {TYPO['family_mono']}; }}
QLabel#dToplamAsim {{ font-size: 12px; font-weight: 600; color: {DURUM_ASIM}; }}
QFrame#dAyirici {{ background: {C['border']}; border: none; }}
QWidget#dSeffaf {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QSpinBox {{
    background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']}; border-radius: {RADIUS['sm']}px;
    padding: 4px 4px; min-height: 20px; min-width: 50px; font-size: 13px; font-family: {AILE};
}}
QSpinBox[sifir="true"] {{ color: {C['text_muted']}; }}
QSpinBox:focus {{ border: 1px solid {C['focus']}; }}
QSpinBox:disabled {{ color: {C['disabled_text']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0px; border: none; }}
QPushButton#dSecenek {{
    background: transparent; color: {C['text_primary']}; border: 1px solid transparent; border-radius: {RADIUS['btn']}px;
    min-height: 30px; max-height: 30px; padding: 0 12px; text-align: left; font-size: 13px; font-family: {AILE};
}}
QPushButton#dSecenek:hover {{ background: {C['bg_hover']}; }}
QPushButton#dSecenek:checked {{ background: {C['menu_secili']}; border: 1px solid {C['ink']}; }}
QPushButton#dSecenek:focus {{ border: 1px solid {C['focus']}; }}
QPushButton#dSecenek:disabled {{ color: {C['disabled_text']}; }}
""" + dugme_qss("d")


def _etiket(metin, ad, wrap=False):
    return duz_etiket(metin, ad, sar=wrap)               # ders adi HTML sayilmasin


def _dugme(metin, ad):
    b = QPushButton(metin)
    b.setObjectName(ad)
    b.setFocusPolicy(Qt.TabFocus)
    b.setCursor(Qt.PointingHandCursor)
    return b


# ----------------------------------------------------------------------------- basit sorular (testte degistirilebilir)
def bilgi_goster(ust, metin, baslik="Program"):
    kutu = QMessageBox(ust)
    kutu.setWindowTitle(baslik)
    kutu.setText(guvenli_metin(metin))
    kutu.setStyleSheet(_qss())
    kutu.addButton("Tamam", QMessageBox.AcceptRole).setObjectName("dBirincil")
    kutu.exec()


def onay_sor(ust, baslik, metin, evet="Devam et", hayir="Vazge\u00e7"):
    kutu = QMessageBox(ust)
    kutu.setWindowTitle(baslik)
    kutu.setText(guvenli_metin(metin))
    b_evet = kutu.addButton(evet, QMessageBox.AcceptRole)
    b_hayir = kutu.addButton(hayir, QMessageBox.RejectRole)
    kutu.setStyleSheet(_qss())
    b_evet.setObjectName("dBirincil")
    b_hayir.setObjectName("dIkincil")
    kutu.setDefaultButton(b_hayir)
    kutu.exec()
    return kutu.clickedButton() is b_evet


def _kapsam_kutusu(ust, hafta_adi):
    kutu = QMessageBox(ust)
    kutu.setWindowTitle("De\u011fi\u015fiklik nereye uygulans\u0131n?")
    kutu.setText(f"{hafta_adi} haftas\u0131 i\u00e7in kaydediliyor.")
    kutu.setInformativeText(
        "Bu haftadan itibaren: her hafta bu program tekrarlan\u0131r; ge\u00e7mi\u015f haftalar de\u011fi\u015fmez.\n"
        "Sadece bu hafta: yaln\u0131zca bu hafta de\u011fi\u015fir; di\u011fer haftalar ayn\u0131 kal\u0131r.")
    b_itibaren = kutu.addButton("Bu haftadan itibaren", QMessageBox.AcceptRole)
    b_sadece = kutu.addButton("Sadece bu hafta", QMessageBox.AcceptRole)
    kutu.addButton("Vazge\u00e7", QMessageBox.RejectRole)
    kutu.setDefaultButton(b_itibaren)
    return kutu, b_itibaren, b_sadece


def kapsam_sor(ust, hafta_adi):
    """'itibaren' | 'sadece' | None. Duzenleme penceresindeki segmentte secilen kapsam (ust._kapsam_secimi) varsa onu
    dondurur; yoksa (eski yol) soru kutusunu acar. Testler bu fonksiyonu degistirebilir (kopru)."""
    secim = getattr(ust, "_kapsam_secimi", None)
    if secim in ("itibaren", "sadece"):
        return secim
    kutu, b1, b2 = _kapsam_kutusu(ust, hafta_adi)
    kutu.exec()
    c = kutu.clickedButton()
    return "itibaren" if c is b1 else ("sadece" if c is b2 else None)


# ----------------------------------------------------------------------------- plan duzenleme
class PlanDuzenleDialog(QDialog):
    """Ders x gun dakika tablosu. gun_sec verilirse yalnizca o gun gosterilir (Bugunu duzenle; kapsam segmenti yok).
    bugun_gun: bu haftanin bugunu (0-6) ise sutun basligi vurgulanir."""

    def __init__(self, ust, dersler, renk_fn, hedefler, baslik, alt_baslik="", gun_sec=None, bugun_gun=None):
        super().__init__(ust)
        self.setWindowTitle(baslik)
        self.setModal(True)
        self.setStyleSheet(_qss())
        self._dersler, self._gun_sec, self._renk_fn = dersler, gun_sec, renk_fn
        self._gunler = [gun_sec] if gun_sec is not None else list(range(7))
        self._spinler = {}
        self._gun_toplam_lbl = {}
        self._gun_cubuk = {}
        if gun_sec is None:
            self.setMinimumWidth(760)

        kok = QVBoxLayout(self)
        kok.setContentsMargins(24, 20, 24, 20)
        kok.setSpacing(16)
        ust_k = QVBoxLayout()
        ust_k.setSpacing(2)
        ust_k.addWidget(_etiket(baslik, "dBaslik"))
        if alt_baslik:
            ust_k.addWidget(_etiket(alt_baslik, "dYardimci", wrap=True))
        kok.addLayout(ust_k)

        izgara = QGridLayout()
        izgara.setHorizontalSpacing(8)
        izgara.setVerticalSpacing(6)
        son_sutun = len(self._gunler) + 1
        izgara.setColumnMinimumWidth(0, 120)
        izgara.setColumnMinimumWidth(son_sutun, 70)
        for j, g in enumerate(self._gunler):
            bugun_mu = g == bugun_gun
            l = _etiket(GUN_KISA[g] if gun_sec is None else GUN_ADLARI[g], "dGunBugun" if bugun_mu else "dGun")
            l.setAlignment(Qt.AlignCenter)
            izgara.addWidget(l, 0, j + 1)
            izgara.setColumnMinimumWidth(j + 1, 58)
        h = _etiket("Hafta" if gun_sec is None else "Toplam", "dGun")
        h.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        izgara.addWidget(h, 0, son_sutun)
        self._ders_toplam_lbl = {}
        for i, d in enumerate(dersler):
            satir = i + 1
            ad = QWidget()
            ad.setObjectName("dSeffaf")
            ah = QHBoxLayout(ad)
            ah.setContentsMargins(0, 0, 0, 0)
            ah.setSpacing(8)
            nokta = QLabel()
            nokta.setFixedSize(8, 8)
            nokta.setStyleSheet(f"background: {renk_fn(d)}; border-radius: 4px;")
            ah.addWidget(nokta)
            ah.addWidget(_etiket(d["name"], "dGovdeKalin"))
            ah.addStretch()
            izgara.addWidget(ad, satir, 0)
            for j, g in enumerate(self._gunler):
                sp = QSpinBox()
                sp.setRange(0, GUNLUK_AZAMI_DK)
                sp.setSingleStep(5)
                sp.setAlignment(Qt.AlignCenter)
                sp.setValue(int(hedefler.get((g, d["id"]), 0)))
                sp.setAccessibleName(f"{d['name']}, {GUN_ADLARI[g]}, hedef dakika")
                sp.setToolTip("Dakika (0 = o g\u00fcn \u00e7al\u0131\u015fma yok)")
                sp.valueChanged.connect(self._guncelle)
                izgara.addWidget(sp, satir, j + 1)
                self._spinler[(g, d["id"])] = sp
            t = _etiket("", "dYardimci")
            t.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            izgara.addWidget(t, satir, son_sutun)
            self._ders_toplam_lbl[d["id"]] = t
        ayr = QFrame()
        ayr.setObjectName("dAyirici")
        ayr.setFixedHeight(1)
        izgara.addWidget(ayr, len(dersler) + 1, 0, 1, son_sutun + 1)
        son = len(dersler) + 2
        izgara.addWidget(_etiket("G\u00fcnl\u00fck toplam", "dYardimci"), son, 0)
        for j, g in enumerate(self._gunler):
            hucre = QWidget()
            hucre.setObjectName("dSeffaf")
            hv = QVBoxLayout(hucre)
            hv.setContentsMargins(0, 0, 0, 0)
            hv.setSpacing(4)
            cb = YiginCubuk(48, 6)
            hv.addWidget(cb, 0, Qt.AlignHCenter)
            t = _etiket("", "dToplam")
            t.setAlignment(Qt.AlignCenter)
            hv.addWidget(t, 0, Qt.AlignHCenter)
            izgara.addWidget(hucre, son, j + 1)
            self._gun_toplam_lbl[g] = t
            self._gun_cubuk[g] = cb
        self._hafta_toplam_lbl = _etiket("", "dToplam")
        self._hafta_toplam_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        izgara.addWidget(self._hafta_toplam_lbl, son, son_sutun)
        izgara.setRowStretch(son + 1, 1)

        kap = QWidget()
        kap.setObjectName("dSeffaf")
        kap.setLayout(izgara)
        kaydirma = QScrollArea()
        kaydirma.setWidgetResizable(True)
        kaydirma.setFrameShape(QFrame.NoFrame)
        kaydirma.viewport().setObjectName("dSeffaf")
        kaydirma.setWidget(kap)
        kaydirma.setMinimumHeight(min(80 + 36 * (len(dersler) + 2), 460))
        kaydirma.setMinimumWidth(380 if gun_sec is not None else 712)
        kok.addWidget(kaydirma, 1)

        self.lbl_hata = _etiket("", "dHata", wrap=True)
        kok.addWidget(self.lbl_hata)
        alt = QHBoxLayout()
        alt.setSpacing(8)
        self.seg_kapsam = None
        if gun_sec is None:
            alt.addWidget(_etiket("Uygula", "dYardimci"))
            self.seg_kapsam = Segment([("itibaren", "Bu haftadan itibaren"), ("sadece", "Sadece bu hafta")], "itibaren",
                                      "Uygula")
            self.seg_kapsam.setToolTip("Bu haftadan itibaren: her hafta tekrarlan\u0131r, ge\u00e7mi\u015f haftalar de\u011fi\u015fmez.\n"
                                       "Sadece bu hafta: di\u011fer haftalar ayn\u0131 kal\u0131r.")
            alt.addWidget(self.seg_kapsam)
        alt.addStretch()
        self.btn_vazgec = _dugme("Vazge\u00e7", "dIkincil")
        self.btn_vazgec.clicked.connect(self.reject)
        self.btn_kaydet = _dugme("Kaydet", "dBirincil")
        self.btn_kaydet.clicked.connect(self.accept)
        self.btn_kaydet.setDefault(True)
        alt.addWidget(self.btn_vazgec)
        alt.addWidget(self.btn_kaydet)
        kok.addLayout(alt)
        self._guncelle()

    def kapsam(self):
        """'itibaren' | 'sadece' | None (tek gun modu)."""
        return self.seg_kapsam.secili() if self.seg_kapsam is not None else None

    def hedefler(self):
        """{(gun, ders_id): dk} (sifirlar dahil; servis sifirlari yazmaz)."""
        return {k: sp.value() for k, sp in self._spinler.items()}

    def gun_toplami(self, gun):
        return sum(sp.value() for (g, _), sp in self._spinler.items() if g == gun)

    def gecerli_mi(self):
        return all(self.gun_toplami(g) <= GUNLUK_AZAMI_DK for g in self._gunler)

    def _guncelle(self, *_):
        asan = []
        renkler = {d["id"]: self._renk_fn(d) for d in self._dersler}
        for sp in self._spinler.values():
            sifir = sp.value() == 0
            if sp.property("sifir") != sifir:
                sp.setProperty("sifir", sifir)
                sp.style().unpolish(sp)
                sp.style().polish(sp)
        for g in self._gunler:
            t = self.gun_toplami(g)
            lbl = self._gun_toplam_lbl[g]
            lbl.setText(dk_yaz(t) if t <= GUNLUK_AZAMI_DK else "24 sa \u00fcst\u00fc")
            ad = "dToplamAsim" if t > GUNLUK_AZAMI_DK else "dToplam"
            if lbl.objectName() != ad:
                lbl.setObjectName(ad)
                lbl.style().unpolish(lbl)
                lbl.style().polish(lbl)
            self._gun_cubuk[g].veri_ayarla([(renkler[c], sp.value()) for (gg, c), sp in self._spinler.items() if gg == g])
            if t > GUNLUK_AZAMI_DK:
                asan.append(GUN_ADLARI[g])
        for d in self._dersler:
            self._ders_toplam_lbl[d["id"]].setText(dk_yaz(sum(sp.value() for (g, c), sp in self._spinler.items() if c == d["id"])))
        self._hafta_toplam_lbl.setText(dk_yaz(sum(sp.value() for sp in self._spinler.values())))
        self.lbl_hata.setText(("G\u00fcnl\u00fck toplam 24 saati a\u015famaz: " + ", ".join(asan) + ".") if asan else "")
        self.lbl_hata.setVisible(bool(asan))
        self.btn_kaydet.setEnabled(not asan)


# ----------------------------------------------------------------------------- Programi duzenle
def programi_duzenle_ac(sayfa):
    prg = sayfa.program
    bugun = prg.bugun()
    gecerli_pzt = pazartesi_bul(bugun)
    hafta = sayfa._hafta
    if hafta < gecerli_pzt:
        bilgi_goster(sayfa, "Ge\u00e7mi\u015f haftalar de\u011fi\u015ftirilemez.")
        return
    dlg = PlanDuzenleDialog(
        sayfa, sayfa._dersler(), sayfa._renk, prg.hafta_hedefleri(hafta),
        "Program\u0131 d\u00fczenle", f"{hafta_etiketi(hafta)} \u00b7 dakika",
        bugun_gun=bugun.weekday() if hafta == gecerli_pzt else None)
    if dlg.exec() != QDialog.Accepted:
        return
    yeni = dlg.hedefler()
    sayfa._kapsam_secimi = dlg.kapsam()          # segment secimi; kapsam_sor bunu okur (kopru)
    try:
        kapsam = kapsam_sor(sayfa, hafta_etiketi(hafta))
    finally:
        sayfa._kapsam_secimi = None
    if kapsam is None:
        return
    suanki = hafta == gecerli_pzt
    try:
        if kapsam == "itibaren":
            # Tek yol (telefonla ayni): ozel gun planlari yeni plani sessizce golgelemesin; uygulanamayan kisim soylenir.
            metin = itibaren_bildirimi(prg.itibaren_kaydet(yeni, hafta, bugun))
            if metin:
                bilgi_goster(sayfa, metin)
        else:
            if suanki:
                eski_bugun = prg.etkin_plan(bugun)
                yeni_bugun = {cid: dk for (g, cid), dk in yeni.items() if g == bugun.weekday() and dk > 0}
                if dusuruyor_mu(eski_bugun, yeni_bugun) and not onay_sor(
                        sayfa, "Bug\u00fcn\u00fcn hedefleri d\u00fc\u015f\u00fcyor",
                        "Bug\u00fcn\u00fcn hedeflerini d\u00fc\u015f\u00fcr\u00fcyorsun. Bu de\u011fi\u015fiklik kaydedilir ve mola kilidini a\u00e7abilir. Devam edilsin mi?"):
                    return
            prg.sadece_bu_hafta_kaydet(yeni, bugun=bugun if suanki else hafta)
    except ValueError as e:
        bilgi_goster(sayfa, str(e))
        return
    sayfa.yenile()


# ----------------------------------------------------------------------------- Bugunu duzenle
def bugunu_duzenle_ac(sayfa):
    prg = sayfa.program
    bugun = prg.bugun()
    eski = prg.etkin_plan(bugun)
    g = bugun.weekday()
    dlg = PlanDuzenleDialog(
        sayfa, sayfa._dersler(), sayfa._renk, {(g, cid): dk for cid, dk in eski.items()},
        "Bug\u00fcn\u00fc d\u00fczenle", f"{bugun.day} {GUN_ADLARI[g]} \u00b7 yaln\u0131zca bug\u00fcn",
        gun_sec=g, bugun_gun=g)
    if dlg.exec() != QDialog.Accepted:
        return
    yeni = {cid: dk for (_, cid), dk in dlg.hedefler().items() if dk > 0}
    if dusuruyor_mu(eski, yeni) and not onay_sor(
            sayfa, "Bug\u00fcn\u00fcn hedefleri d\u00fc\u015f\u00fcyor",
            "Bug\u00fcn\u00fcn hedeflerini d\u00fc\u015f\u00fcr\u00fcyorsun. Bu de\u011fi\u015fiklik kaydedilir ve mola kilidini a\u00e7abilir. Devam edilsin mi?"):
        return
    try:
        prg.gun_istisnasi_kaydet(bugun, yeni)
    except ValueError as e:
        bilgi_goster(sayfa, str(e))
        return
    sayfa.yenile()


# ----------------------------------------------------------------------------- Bugunu iptal et
class SecenekDialog(QDialog):
    """Secim listeli kucuk pencere (32 px satirlar, secili bg_selected). secenekler: [(anahtar, metin, etkin_mi)]"""

    def __init__(self, ust, baslik, aciklama, secenekler, secili=None, zorunlu=False, tamam_metni="Tamam"):
        super().__init__(ust)
        self.setWindowTitle(baslik)
        self.setModal(True)
        self.setStyleSheet(_qss())
        self.setMinimumWidth(380)
        kok = QVBoxLayout(self)
        kok.setContentsMargins(24, 20, 24, 20)
        kok.setSpacing(16)
        ust_k = QVBoxLayout()
        ust_k.setSpacing(4)
        ust_k.addWidget(_etiket(baslik, "dBaslik"))
        ust_k.addWidget(_etiket(aciklama, "dYardimci", wrap=True))
        kok.addLayout(ust_k)
        self._grup = QButtonGroup(self)
        self._grup.setExclusive(True)
        self._dugmeler = {}
        liste = QVBoxLayout()
        liste.setSpacing(2)
        for anahtar, metin, etkin in secenekler:
            r = QPushButton(metin)
            r.setObjectName("dSecenek")
            r.setCheckable(True)
            r.setEnabled(etkin)
            r.setCursor(Qt.PointingHandCursor)
            r.setFocusPolicy(Qt.TabFocus if etkin else Qt.NoFocus)
            r.setChecked(anahtar == secili)
            self._grup.addButton(r)
            liste.addWidget(r)
            self._dugmeler[anahtar] = r
            r.toggled.connect(self._guncelle)
        kok.addLayout(liste)
        alt = QHBoxLayout()
        alt.setSpacing(8)
        alt.addStretch()
        self.btn_vazgec = _dugme("Vazge\u00e7", "dIkincil")
        self.btn_vazgec.clicked.connect(self.reject)
        self.btn_tamam = _dugme(tamam_metni, "dBirincil")
        self.btn_tamam.clicked.connect(self.accept)
        alt.addWidget(self.btn_vazgec)
        alt.addWidget(self.btn_tamam)
        kok.addLayout(alt)
        self._zorunlu = zorunlu
        self._guncelle()

    def secilen(self):
        for k, r in self._dugmeler.items():
            if r.isChecked():
                return k
        return None

    def dugme(self, anahtar):
        return self._dugmeler[anahtar]

    def _guncelle(self, *_):
        self.btn_tamam.setEnabled(not self._zorunlu or self.secilen() is not None)


def iptal_sebebi_sor(ust):
    """Sebep (str) | None. Sebep secilmeden onaylanamaz."""
    dlg = SecenekDialog(ust, "Bug\u00fcn\u00fc iptal et",
                        "Bir sebep se\u00e7. G\u00fcn iptal edilir, mola kilidi a\u00e7\u0131l\u0131r ve kay\u0131t alt\u0131na al\u0131n\u0131r.",
                        [(s, s, True) for s in IPTAL_SEBEPLERI], zorunlu=True, tamam_metni="Devam")
    return dlg.secilen() if dlg.exec() == QDialog.Accepted else None


def bugunu_iptal_et_ac(sayfa):
    prg = sayfa.program
    bugun = prg.bugun()
    if prg.iptal_mi(bugun) or not prg.etkin_plan(bugun):
        bilgi_goster(sayfa, "Bug\u00fcn i\u00e7in iptal edilecek bir program yok.")
        return
    if hasattr(prg, "iptal_saat_tutarli") and not prg.iptal_saat_tutarli(bugun):   # G15 K03
        bilgi_goster(sayfa, M_IPTAL_SAAT_GERIDE)
        return
    sebep = iptal_sebebi_sor(sayfa)
    if sebep is None:
        return
    if not onay_sor(sayfa, "Bug\u00fcn\u00fc iptal et", f"Bug\u00fcn iptal edilecek ve mola kilidi a\u00e7\u0131lacak.\nSebep: {sebep}\nBu kay\u0131t geri al\u0131namaz.",
                    evet="Bug\u00fcn\u00fc iptal et"):
        return
    prg.gunu_iptal_et(bugun, sebep)
    sayfa.yenile()


# ----------------------------------------------------------------------------- Zorlama seviyesi
def seviye_kaydet(sayfa, yeni):
    """Seviyeyi kaydeder: yukseltme hemen, dusurme sonraki mantiksal gunden itibaren (core/ayar_gevsetme). Hemen
    degistiyse SEVIYE_DEGISTI yayinlar; sayfa her durumda yenilenir (sayfadaki segment + pencere ortak yolu)."""
    from core import ayar_gevsetme as ag
    onceki = sayfa.zorlama_seviyesi()
    ayarlar = getattr(getattr(sayfa, "services", None), "settings", None)
    gun_bas = ayarlar.get(ag.GUN_BAS_ANAHTARI, ag.VARSAYILAN_GUN_BAS_SAATI) if ayarlar is not None else None
    sonuc = ag.degistir(sayfa._ayarlar, ag.SEVIYE_ANAHTARI, yeni, gun_bas_saati=gun_bas, varsayilan=onceki)
    if sonuc.durum == ag.AYNI and sayfa._ayarlar.value(ag.SEVIYE_ANAHTARI, None) is None:
        sayfa._ayarlar.setValue(ag.SEVIYE_ANAHTARI, yeni)          # varsayilan secildi: acikca kaydedilir
    if sonuc.durum == ag.ERTELENDI:
        sayfa.yenile()
        bilgi_goster(sayfa, "Seviyeyi düşürmek " + ag.zaman_metni(sonuc.gecerli) + " itibarıyla geçerli olur; "
                     "o zamana kadar şu anki seviye sürer. Seviyeyi yükseltmek ise hemen geçerli olur.", "Zorlama seviyesi")
        return
    if yeni != onceki:                          # P10: ana ekran kilidi/seridi ve eklentiler tazelensin
        from core import olay_yolu as oy
        oy.yayinla(oy.SEVIYE_DEGISTI, {"onceki": onceki, "yeni": yeni})
    sayfa.yenile()


def seviye_degistir_ac(sayfa):
    secenekler = [(k, ad + ("" if uygulandi else " \u00b7 Yak\u0131nda"), uygulandi) for k, ad, uygulandi in ZORLAMA_SEVIYELERI]
    aciklama = "Program\u0131n ne kadar s\u0131k\u0131 uygulanaca\u011f\u0131n\u0131 belirler.\n" + "\n".join(
        SEVIYE_ACIKLAMALARI[k] for k, _, _ in ZORLAMA_SEVIYELERI)
    dlg = SecenekDialog(sayfa, "Zorlama seviyesi", aciklama,
                        secenekler, secili=sayfa.zorlama_seviyesi(), zorunlu=True)
    if dlg.exec() != QDialog.Accepted or dlg.secilen() is None:
        return
    seviye_kaydet(sayfa, dlg.secilen())
