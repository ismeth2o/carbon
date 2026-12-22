"""Program sayfasi: "Planli saatler" karti ve gun saatleri penceresi (2026-12-11).

Veri: services/planli_saat_servisi.py (PlanliSaatServisi; kurallar orada, burada yalniz gosterim + giris). Bir gunun
saatleri "bu gunden itibaren her hafta" kaydedilir; gecmis gunler salt okunur. Sayac/mola/kilit mantigina DOKUNMAZ.
Testlerde degistirilebilsin diye pencereyi acan akis modul duzeyindeki saatleri_duzenle_ac fonksiyonundadir.
"""
import logging
from datetime import datetime

from PySide6.QtCore import QTime, Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QTimeEdit, QVBoxLayout, QWidget,
)

from services.planli_saat_servisi import (
    GUNLUK_EN_FAZLA_BLOK, blok_metni, bloklari_dogrula, gun_adi, siradaki_metni,
)
from services.program_servisi import GUN_ADLARI, hafta_gunleri
from ui.pages.program_dialoglari import _qss as _dialog_qss, bilgi_goster
from ui.duz_metin import duz_etiket, ipucu_ayarla
from ui.tokens import COLORS as C, RADIUS

_log = logging.getLogger("derstakip.ui.pages.program_saatleri")

GUN_KISA = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
YARDIM = "Her hafta tekrarlanır. Bir günün saatlerini o günden itibaren değiştirebilirsin; geçmiş günler aynı kalır."


def _etiket(metin, ad, wrap=False):
    l = duz_etiket(metin, ad)
    l.setWordWrap(wrap)
    return l


def _dugme(metin, ad, ipucu=""):
    b = QPushButton(metin)
    b.setObjectName(ad)
    b.setFocusPolicy(Qt.TabFocus)                 # sayfa kurali: odak halkasi yalniz klavyede
    b.setCursor(Qt.PointingHandCursor)
    if ipucu:
        ipucu_ayarla(b, ipucu)
    return b


def _temizle(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif it.layout() is not None:
            _temizle(it.layout())


# ----------------------------------------------------------------------------- kart (Program sayfasinda)
class SaatlerKarti(QFrame):
    """Haftanin 7 gunu: her gunun bloklari ve 'Düzenle'. sayfa: ProgramPage (_hafta, _bugun, _renk, _dersler)."""

    def __init__(self, sayfa, servis):
        super().__init__()
        self.setObjectName("pKart")                   # sayfa QSS'i (kart zemini)
        self.sayfa, self.servis = sayfa, servis
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        ust = QHBoxLayout()
        ust.setSpacing(8)
        ust.addWidget(_etiket("Planlı saatler", "pKartBaslik"))
        ust.addStretch()
        self.lbl_siradaki = _etiket("", "pRozet")
        self.lbl_siradaki.setVisible(False)
        ust.addWidget(self.lbl_siradaki)
        lay.addLayout(ust)
        lay.addWidget(_etiket(YARDIM, "pYardimci", wrap=True))
        self.izgara = QGridLayout()
        self.izgara.setHorizontalSpacing(12)
        self.izgara.setVerticalSpacing(6)
        self.izgara.setColumnStretch(1, 1)
        lay.addLayout(self.izgara)
        self.dugmeler = {}

    def yenile(self, dersler, bugun):
        """dersler: etkin dersler [{'id','name','color'}]; bugun: mantiksal bugun."""
        _temizle(self.izgara)
        self.dugmeler = {}
        adlar = {d["id"]: d["name"] for d in dersler}
        renk = {d["id"]: self.sayfa._renk(d) for d in dersler}
        try:
            haftalik = self.servis.hafta_bloklari(self.sayfa._hafta)
        except Exception as e:                       # kart sayfayi bozmaz
            _log.warning(f"[PlanliSaat] okunamadi: {e}")
            haftalik = [[] for _ in range(7)]
        for i, g in enumerate(hafta_gunleri(self.sayfa._hafta)):
            gecmis = g < bugun
            gun = _etiket(("Bugün" if g == bugun else GUN_KISA[i]) + f" {g.day}", "pGunBugun" if g == bugun else "pGunKisa")
            gun.setMinimumWidth(64)
            self.izgara.addWidget(gun, i, 0, Qt.AlignLeft | Qt.AlignVCenter)
            satir = QWidget()
            satir.setObjectName("tp")
            sh = QHBoxLayout(satir)
            sh.setContentsMargins(0, 0, 0, 0)
            sh.setSpacing(6)
            bloklar = haftalik[i]
            if not bloklar:
                sh.addWidget(_etiket("—", "pSoluk"))
            for b in bloklar:
                hap = duz_etiket(f"{b['baslangic']}–{b['bitis']} {adlar.get(b['ders_id'], 'Ders')}")
                ipucu_ayarla(hap, blok_metni(b, adlar.get(b["ders_id"])))
                r = renk.get(b["ders_id"], C["text_secondary"])
                hap.setStyleSheet(
                    f"background: {C['bg_selected']}; border-left: 3px solid {r}; border-radius: 6px; "
                    f"color: {C['text_muted'] if gecmis else C['text_primary']}; padding: 2px 8px; font-size: 12px;")
                sh.addWidget(hap)
            sh.addStretch()
            self.izgara.addWidget(satir, i, 1)
            btn = _dugme("Düzenle", "pKucuk", "Geçmiş günler değiştirilemez." if gecmis
                         else ("Önce ders ekle." if not dersler else f"{GUN_ADLARI[i]} saatlerini düzenle"))
            btn.setEnabled(not gecmis and bool(dersler))
            btn.setAccessibleName(f"{GUN_ADLARI[i]} {g.day} saatlerini düzenle")
            btn.clicked.connect(lambda _=False, t=g: saatleri_duzenle_ac(self.sayfa, self.servis, t))
            self.izgara.addWidget(btn, i, 2, Qt.AlignRight | Qt.AlignVCenter)
            self.dugmeler[g] = btn
        try:
            an = self.servis._simdi()
            sira = self.servis.siradaki(an)
        except Exception:
            an, sira = datetime.now(), None
        metin = siradaki_metni(sira, adlar.get(sira["ders_id"]) if sira else None, an.date()) if sira else ""
        self.lbl_siradaki.setText(metin)
        self.lbl_siradaki.setVisible(bool(metin))


# ----------------------------------------------------------------------------- pencere
def _qss():
    return _dialog_qss() + f"""
QComboBox, QTimeEdit {{
    background: {C['bg_input']}; color: {C['text_primary']}; border: 1px solid {C['border_strong']}; border-radius: {RADIUS['sm']}px;
    padding: 4px 8px; min-height: 20px; font-size: 13px;
}}
QComboBox:focus, QTimeEdit:focus {{ border: 1px solid {C['focus']}; }}
QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0px; border: none; }}
"""


def _qtime(metin):
    s, d = metin.split(":")
    return QTime(int(s), int(d))


class SaatDuzenleDialog(QDialog):
    """Bir gunun bloklari: her satir ders + baslangic + bitis + Kaldir. Kurallar bloklari_dogrula ile canli denetlenir;
    gecersizken Kaydet kapali ve neden yazilir."""

    def __init__(self, ust, dersler, bloklar, baslik, alt_baslik, engel=None):
        super().__init__(ust)
        self._engel = engel                            # Asama 3: "engel saati de yap" anahtari (program_engel_saati)
        self.setWindowTitle(baslik)
        self.setModal(True)
        self.setStyleSheet(_qss())
        self.setMinimumWidth(460)
        self._dersler = list(dersler)
        self._satirlar = []
        kok = QVBoxLayout(self)
        kok.setContentsMargins(24, 20, 24, 20)
        kok.setSpacing(14)
        ust_k = QVBoxLayout()
        ust_k.setSpacing(2)
        ust_k.addWidget(_etiket(baslik, "dBaslik"))
        ust_k.addWidget(_etiket(alt_baslik, "dYardimci", wrap=True))
        kok.addLayout(ust_k)
        self.liste = QVBoxLayout()
        self.liste.setSpacing(6)
        kok.addLayout(self.liste)
        self.lbl_bos = _etiket("Bu gün için planlı saat yok.", "dYardimci")
        kok.addWidget(self.lbl_bos)
        self.btn_ekle = _dugme("Saat ekle", "dIkincil")
        self.btn_ekle.clicked.connect(lambda: self.satir_ekle())
        kok.addWidget(self.btn_ekle, 0, Qt.AlignLeft)
        self.lbl_hata = _etiket("", "dHata", wrap=True)
        kok.addWidget(self.lbl_hata)
        alt = QHBoxLayout()
        alt.setSpacing(8)
        alt.addStretch()
        self.btn_vazgec = _dugme("Vazgeç", "dIkincil")
        self.btn_vazgec.clicked.connect(self.reject)
        self.btn_kaydet = _dugme("Kaydet", "dBirincil")
        self.btn_kaydet.clicked.connect(self.accept)
        self.btn_kaydet.setDefault(True)
        alt.addWidget(self.btn_vazgec)
        alt.addWidget(self.btn_kaydet)
        kok.addLayout(alt)
        for b in bloklar:
            self.satir_ekle(b["ders_id"], b["baslangic"], b["bitis"])
        self._guncelle()

    def satir_ekle(self, ders_id=None, bas=None, bit=None):
        if len(self._satirlar) >= GUNLUK_EN_FAZLA_BLOK:
            return None
        yeni = bas is None
        if bas is None:                                # yeni satir: son blogun bitisinden 1 saat (yoksa 15:00)
            son = max((s["bit"].time() for s in self._satirlar), default=QTime(15, 0))
            b_dk = min(son.hour() * 60 + son.minute(), 22 * 60)
            bas, bit = f"{b_dk // 60:02d}:{b_dk % 60:02d}", f"{(b_dk + 60) // 60:02d}:{(b_dk + 60) % 60:02d}"
        w = QWidget()
        w.setObjectName("dSeffaf")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        ders = QComboBox()
        ders.setFocusPolicy(Qt.StrongFocus)
        for d in self._dersler:
            ders.addItem(d["name"], d["id"])
        if ders_id is not None and ders.findData(ders_id) >= 0:
            ders.setCurrentIndex(ders.findData(ders_id))
        ders.setAccessibleName("Ders")
        b_ed, e_ed = QTimeEdit(_qtime(bas)), QTimeEdit(_qtime(bit))
        for ed, ad in ((b_ed, "Başlangıç saati"), (e_ed, "Bitiş saati")):
            ed.setDisplayFormat("HH:mm")
            ed.setAccessibleName(ad)
            ed.timeChanged.connect(self._guncelle)
        ders.currentIndexChanged.connect(self._guncelle)
        kaldir = _dugme("Kaldır", "dMetin")
        h.addWidget(ders, 1)
        h.addWidget(b_ed)
        h.addWidget(_etiket("–", "dYardimci"))
        h.addWidget(e_ed)
        h.addWidget(kaldir)
        satir = {"w": w, "ders": ders, "bas": b_ed, "bit": e_ed}
        kaldir.clicked.connect(lambda _=False, s=satir: self.satir_kaldir(s))
        self._satirlar.append(satir)
        self.liste.addWidget(w)
        if self._engel is not None:
            satir["ek"] = self._engel.satir_kur(satir, yeni)
            self.liste.addWidget(satir["ek"])
        self._guncelle()
        return satir

    def satir_kaldir(self, satir):
        if satir in self._satirlar:
            self._satirlar.remove(satir)
            for w in (satir["w"], satir.get("ek")):
                if w is not None:
                    w.setParent(None)
                    w.deleteLater()
        self._guncelle()

    def bloklar(self):
        """[(ders_id, 'SS:DD', 'SS:DD')] (girildigi sirayla)."""
        return [(int(s["ders"].currentData()), s["bas"].time().toString("HH:mm"), s["bit"].time().toString("HH:mm"))
                for s in self._satirlar if s["ders"].currentData() is not None]

    def hata(self):
        try:
            bloklari_dogrula(self.bloklar())
        except ValueError as e:
            return str(e)
        return ""

    def _guncelle(self, *_):
        h = self.hata()
        self.lbl_hata.setText(h)
        self.lbl_hata.setVisible(bool(h))
        self.lbl_bos.setVisible(not self._satirlar)
        self.btn_ekle.setEnabled(len(self._satirlar) < GUNLUK_EN_FAZLA_BLOK and bool(self._dersler))
        self.btn_kaydet.setEnabled(not h)


def saatleri_duzenle_ac(sayfa, servis, tarih):
    """Gun saatleri penceresi -> servis.gunden_itibaren_kaydet. Gecmis gun ya da kural hatasi nazikce anlatilir."""
    bugun = servis.bugun()
    if tarih < bugun:
        bilgi_goster(sayfa, "Geçmiş günlerin saatleri değiştirilemez.", "Planlı saatler")
        return
    dersler = sayfa._dersler()
    if not dersler:
        bilgi_goster(sayfa, "Önce ders ekle.", "Planlı saatler")
        return
    ad = gun_adi(tarih)
    from ui.pages.program_engel_saati import EngelSaatleri
    engel = EngelSaatleri.kur(tarih)                  # site engeli eklentisi yoksa None: anahtar gizli
    dlg = SaatDuzenleDialog(sayfa, dersler, servis.gun_bloklari(tarih), f"{ad} saatleri",
                            f"{tarih.day} {ad} gününden itibaren her {ad.lower()} bu saatler geçerli olur.", engel=engel)
    if dlg.exec() != QDialog.Accepted:
        return
    try:
        servis.gunden_itibaren_kaydet(tarih, dlg.bloklar())
    except ValueError as e:
        bilgi_goster(sayfa, str(e), "Planlı saatler")
        return
    if engel is not None:
        _tamam, mesaj = engel.uygula(dlg._satirlar)
        if mesaj:
            bilgi_goster(sayfa, mesaj, "Engel saati")
    sayfa.yenile()

