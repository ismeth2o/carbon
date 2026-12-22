"""P9: "Haftam" sayfasi - son 7 mantiksal gunun sade ozeti ve gelecek hafta hedefi onerisi.

Veri services/haftalik_servis.py'den gelir; sayfa yalniz gosterir. Grafik QPainter ile cizilir (paket yok).
Ton destekleyici; kisisel not metinleri bu sayfada gosterilmez. Renk/olcu tokenlardan (ui/tokens.py).
Yerlesim (2026-12 yenileme, spec-molalar-haftam-gunluk.md §2): baslik + basari seridi, 4 metrik karti,
tek "Son 7 gun" grafigi, altta "Ders paylari" (ders basina tek cubuk + plan isareti) ve "Gelecek hafta hedefi".
"""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QWidget

from services.haftalik_servis import HEDEF_ALT_DK, HEDEF_UST_DK, HaftalikServis, sure_metni
from ui.pages.stats_grafik import ders_rengi_goster
from ui.tokens import COLORS as C, DURUM_CALISMA_YAZI
from ui.duz_metin import ipucu_ayarla
from ui.pages.haftalik_bilesenleri import (  # noqa: F401
    GUN_KISA, AY_UZUN, TREND_METNI, KENAR_UST, KENAR_YAN, ARALIK, IC_BOSLUK, ICERIK_AZAMI, GENIS, ORTA, _renk, _font,
    _tarih_araligi, _Simge, _Lejant, GunCubuklari, PayCubugu,
)
from ui.pages.haftalik_kurulum import HaftalikKurulumu

_log = logging.getLogger("derstakip.ui.pages.haftalik_page")


# ----------------------------------------------------------------------------- sayfa
class HaftalikPage(HaftalikKurulumu, QWidget):
    def __init__(self, services, program=None):
        super().__init__()
        self.services = services
        self.servis = HaftalikServis.servislerden(services, program)
        self.ozet = {}
        self.onerilen_dk = None
        self._sutun = None
        self._yigin = None
        self.setObjectName("haftalikSayfa")
        self.setStyleSheet(self._qss())
        self._kur()
        self.yenile()

    # ---------------------------------------------------------------- duyarli yerlesim
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._yerlestir()

    def _yerlestir(self):
        g = self.width()
        kenar = KENAR_YAN if g >= ORTA else 16
        self._sar.setContentsMargins(kenar, KENAR_UST, kenar, KENAR_UST)
        sutun = 4 if g >= GENIS else (2 if g >= ORTA else 1)
        if sutun != self._sutun:
            self._sutun = sutun
            for k in self._metrik_kartlari:
                self.kart_izgara.removeWidget(k)
            for i, k in enumerate(self._metrik_kartlari):
                self.kart_izgara.addWidget(k, i // sutun, i % sutun)
            for c in range(4):
                self.kart_izgara.setColumnStretch(c, 1 if c < sutun else 0)
        yigin = g < GENIS
        if yigin != self._yigin:
            self._yigin = yigin
            self.alt_izgara.removeWidget(self.pay_karti)
            self.alt_izgara.removeWidget(self.hedef_karti)
            if yigin:
                self.alt_izgara.addWidget(self.pay_karti, 0, 0)
                self.alt_izgara.addWidget(self.hedef_karti, 1, 0)
                self.alt_izgara.setColumnStretch(0, 1)
                self.alt_izgara.setColumnStretch(1, 0)
            else:
                self.alt_izgara.addWidget(self.pay_karti, 0, 0)
                self.alt_izgara.addWidget(self.hedef_karti, 0, 1)
                self.alt_izgara.setColumnStretch(0, 135)
                self.alt_izgara.setColumnStretch(1, 100)

    # ---------------------------------------------------------------- veri
    def showEvent(self, e):
        super().showEvent(e)
        self.yenile()

    @staticmethod
    def _bos_isaretle(etiket, bos):
        if etiket.property("bos") != bos:
            etiket.setProperty("bos", bos)
            etiket.style().unpolish(etiket)
            etiket.style().polish(etiket)

    def _metrik(self, ad, deger, alt, bos=False):
        b, k = self.kutu[ad]
        b.setText(deger)
        k.setText(alt)
        self._bos_isaretle(b, bos)

    def yenile(self):
        if getattr(self, "ayna_karti", None) is not None:
            self.ayna_karti.yenile()                 # kendi hatasini kendisi yutar
        try:
            o = self.servis.ozet()
        except Exception as e:
            _log.warning(f"[Haftam] okunamadi: {e}")
            self.lbl_basari.setText("Haftalık özet şu an hazırlanamadı.")
            self.ikon_basari.renk_ayarla(C["text_secondary"])
            return
        self.ozet = o
        self.lbl_aralik.setText(_tarih_araligi(o["gunler"]))
        self.lbl_basari.setText(o["basari"])
        self.ikon_basari.renk_ayarla(DURUM_CALISMA_YAZI if o["toplam_dk"] > 0 else C["text_secondary"])
        self.cubuklar.ayarla(o["gunler"], bugun=o.get("gun"))
        ortalama = o["toplam_dk"] // max(1, len(o["gunler"]))
        self._metrik("toplam", sure_metni(o["toplam_dk"]), f"Günde ortalama {sure_metni(ortalama)}",
                     bos=o["toplam_dk"] == 0)

        odak = o["odak"]
        if odak:
            ort = f"{odak['ortalama']:.1f}".replace(".", ",")
            self._metrik("odak", f"{ort}<span style=\"font-size:14px; font-weight:400; "
                                 f"color:{C['text_secondary']}\"> / 5</span>",
                         f"{odak['adet']} oturum" + (f" · {TREND_METNI[odak['trend']]}"
                                                    if odak.get("trend") in TREND_METNI else ""))
        else:
            self._metrik("odak", "—", "Puan verdikçe görünür", bos=True)

        s = o["en_verimli_saat"]
        self.lbl_saat.setText(f"En verimli saatler {s['bas']} – {s['bit']} · {sure_metni(s['dk'])}" if s
                              else "En verimli saatler biraz çalışınca görünür")
        se = o["seri"]
        self._metrik("seri", f"{se['seri']} gün",
                     "Dondurma hakkın duruyor" if se["dondurma_hakki_var"]
                     else f"Bu hafta {se['dondurma_kullanilan']} dondurma kullanıldı", bos=se["seri"] == 0)
        bl = o["bloklar"]
        self._metrik("blok", f"{bl['adet']} blok",
                     f"Ortanca {sure_metni(bl['medyan_dk'])}" if bl["adet"] else "Henüz blok yok", bos=not bl["adet"])
        self._paylari_doldur(o["ders_paylari"])

        g = o["gelecek_hafta"]
        self.onerilen_dk = g["oneri_dk"]
        if g["oneri_dk"] is None:
            self.lbl_oneri.setText("Henüz öneri yok")
            self.lbl_oneri_aciklama.setText("Birkaç gün çalışınca gelecek hafta için bir hedef önerilir.")
        else:
            self.lbl_oneri.setText(f"Gelecek hafta en fazla günde {g['oneri_dk']} dk")
            self.lbl_oneri_aciklama.setText(
                f"Son 7 günde çalıştığın günlerin ortancasına küçük bir artış eklendi; bu haftaki günlük "
                f"hedeflerinin ortalaması ({g['ortalama_etkin_dk']} dk) ile çekirdek hedefin arasında kaldı. "
                f"İstersen değiştirebilirsin.")
        self._bos_isaretle(self.lbl_oneri, g["oneri_dk"] is None)
        self.lbl_oneri_alt.setVisible(g["oneri_dk"] is None)
        ipucu_ayarla(self.lbl_oneri, self.lbl_oneri_aciklama.text())
        ipucu_ayarla(self.ikon_oneri, self.lbl_oneri_aciklama.text() if g["oneri_dk"] is not None else "")
        self.ikon_oneri.setVisible(g["oneri_dk"] is not None)
        self.btn_onayla.setEnabled(g["oneri_dk"] is not None)
        self._onay_metni(g["onayli_dk"])

    def _onay_durumu(self, metin, hata):
        self.lbl_onay.setText(metin)
        if self.lbl_onay.property("hata") != hata:
            self.lbl_onay.setProperty("hata", hata)
            self.lbl_onay.style().unpolish(self.lbl_onay)
            self.lbl_onay.style().polish(self.lbl_onay)
        self.ikon_onay.setVisible(bool(metin) and not hata)
        self.lbl_onay.setVisible(bool(metin))
        self.onay_satiri.setVisible(bool(metin))

    def _hata_goster(self, metin):
        """Dogrulama hatasi gorunur olsun: onay satirinda turuncu metin."""
        self._onay_durumu(metin, True)

    def _onay_metni(self, dk):
        self._onay_durumu(f"Kayıtlı: günde en fazla {dk} dk" if dk else "", False)

    def _paylari_doldur(self, paylar):
        while self.paylar_alani.count():
            w = self.paylar_alani.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        if not paylar:
            self.paylar_alani.addWidget(self._etiket("Henüz ders yok.", "hfIkincil"))
            return
        if not paylar[0]["plan_var"]:
            self.paylar_alani.addWidget(self._etiket("Haftalık planın yok; her ders eşit pay sayıldı."))
        zirve = max([0.0] + [max(s["plan_pay"], s["gercek_pay"]) for s in paylar])
        olcek = min(1.0, zirve * 1.25) if zirve > 0 else 1.0     # en buyuk pay + %25: cubuklar bogulmasin
        for s in paylar:
            renk = ders_rengi_goster(s["renk"], C["bg_sidebar"])
            kap = QWidget()
            kap.setObjectName("hfSatir")
            kap.setMinimumHeight(30)
            kl = QHBoxLayout(kap)
            kl.setContentsMargins(0, 0, 0, 0)
            kl.setSpacing(ARALIK)
            ad_kap = self._seffaf()
            ad_kap.setFixedWidth(120)
            al = QHBoxLayout(ad_kap)
            al.setContentsMargins(0, 0, 0, 0)
            al.setSpacing(8)
            al.addWidget(_Simge("nokta", 8, renk), 0, Qt.AlignVCenter)
            ad = self._etiket("", "hfGovde", sar=False)
            ad.setText(ad.fontMetrics().elidedText(str(s["ad"]), Qt.ElideRight, 100))
            ipucu_ayarla(ad, str(s["ad"]))
            al.addWidget(ad, 1)
            cb = PayCubugu()
            cb.ayarla(s["plan_pay"], s["gercek_pay"], renk, olcek)
            oran = self._etiket("", "hfPay", sar=False)
            oran.setTextFormat(Qt.RichText)      # yalniz yuzdeler
            oran.setFixedWidth(112)
            oran.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            oran.setFont(_font(12, tabular=True))
            oran.setText(f"<span style=\"color:{C['text_primary']}; font-weight:600\">"
                         f"%{round(s['gercek_pay'] * 100)}</span> · %{round(s['plan_pay'] * 100)}")
            ipucu_ayarla(kap, f"{s['ad']} · gerçekleşen %{round(s['gercek_pay'] * 100)} · plan "
                           f"%{round(s['plan_pay'] * 100)}")
            kl.addWidget(ad_kap)
            kl.addWidget(cb, 1)
            kl.addWidget(oran)
            self.paylar_alani.addWidget(kap)

    # ---------------------------------------------------------------- hedef onayi
    def hedef_kaydet(self, dk):
        """Gelecek hafta hedefini kaydeder (dogrulanir). -> kaydedilen dk | None (gecersiz)."""
        try:
            kaydedilen = self.servis.hedef_onayla(dk)
        except ValueError as e:
            self._hata_goster(str(e))
            return None
        self._onay_metni(kaydedilen)
        return kaydedilen

    def hedef_onayla(self):
        if self.onerilen_dk is not None:
            return self.hedef_kaydet(self.onerilen_dk)
        return None

    def hedef_degistir(self):
        alt = max(HEDEF_ALT_DK, self.servis._cekirdek_dk())
        baslangic = self.onerilen_dk or self.ozet.get("gelecek_hafta", {}).get("onayli_dk") or 60
        dk, tamam = QInputDialog.getInt(self, "Gelecek hafta hedefi", "Günlük en fazla hedef (dk):",
                                        int(max(baslangic, alt)), alt, HEDEF_UST_DK, 5)
        return self.hedef_kaydet(dk) if tamam else None
