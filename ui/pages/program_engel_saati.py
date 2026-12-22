"""Asama 3 fikir 3 (B3): Program > Planli saatler gun penceresinde her blok altina "Bu ders saatini engel saati de yap"
anahtari (Qt). Kurallar ve takvim hesabi services/odak_baslangici.py (Qt'siz) + services/takvim_engel_servisi.py.

- Acmak: Kaydet'te blogun araligi saatli engel takvimine eklenir (hemen gecerli).
- Kapatmak (once acikti): blogun ilk araligi takvimden cikarilir; servis kurali geregi ertesi gece yarisi gecerli.
  Kapatilinca yaninda amber "Yarın 00:00'da geçerli" gorunur; yeniden acmak = vazgecmek.
- Takvim zaten kapsiyorsa acik gorunur. Site engeli eklentisi yuklu degilse (takvim sunucusu yok) anahtar hic yok.
- Satir "Kaldır" ile silinirse engel saati kendiliginden kaldirilmaz (gevsetme yalniz anahtarla, acikca).
"""
import logging
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QWidget

from services import odak_baslangici as ob
from services import takvim_engel_servisi as tk
from ui.tokens import COLORS as C, DURUM_ASIM_YAZI

_log = logging.getLogger("derstakip.ui.pages.program_engel_saati")


class EngelSaatleri:
    def __init__(self, sunucu, tarih, ozet):
        self.sunucu, self.tarih, self.ozet = sunucu, tarih, ozet

    @classmethod
    def kur(cls, tarih, sunucu=None):
        """Takvim sunucusu yoksa ya da okunamiyorsa None (anahtar gizli)."""
        sunucu = sunucu or ob.takvim_sunucusu_bul()
        if sunucu is None:
            return None
        ozet = sunucu.ozet()
        if ozet is None:
            return None
        return cls(sunucu, tarih, ozet)

    def _simdi(self):
        return int(self.ozet.get("simdi") or 0)

    def _pencere(self, satir):
        return ob.blok_penceresi(self.tarih, satir["bas"].time().toString("HH:mm"),
                                 satir["bit"].time().toString("HH:mm"))

    def satir_kur(self, satir, yeni):
        """Satirin altina anahtar satiri kurar ve dondurur. yeni: kullanici "Saat ekle" ile ekledi (ilk durum yok)."""
        ilk = None if yeni else self._pencere(satir)
        durum = ob.anahtar_durumu(self.ozet, ilk) if ilk else {"acik": False, "bekleyen": False, "uygun": True}
        w = QWidget()
        w.setObjectName("dSeffaf")
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        cb = QCheckBox(ob.ANAHTAR_METNI)
        cb.setFocusPolicy(Qt.StrongFocus)
        cb.setStyleSheet(f"QCheckBox {{ color: {C['text_secondary']}; font-size: 12px; background: transparent; }}")
        cb.setChecked(durum["acik"])
        amber = QLabel()
        amber.setStyleSheet(f"color: {DURUM_ASIM_YAZI}; font-size: 12px; background: transparent;")
        h.addWidget(cb)
        h.addWidget(amber)
        h.addStretch()
        satir["engel"] = {"cb": cb, "amber": amber, "ilk": ilk, "ilk_acik": durum["acik"],
                          "bekleyen": durum["bekleyen"]}

        def guncelle(*_):
            uygun = ob.uygun_mu(self._pencere(satir))
            cb.setEnabled(uygun or cb.isChecked())     # kisa blok: acilamaz, aciksa kapatilabilir
            cb.setToolTip("" if uygun else ob.M_KISA)
            kapaniyor = not cb.isChecked() and (satir["engel"]["ilk_acik"] or satir["engel"]["bekleyen"])
            amber.setText(ob.amber_metni(self._simdi()) if kapaniyor else "")
            amber.setVisible(kapaniyor)
            cb.setAccessibleDescription(amber.text())
        cb.toggled.connect(guncelle)
        satir["bas"].timeChanged.connect(guncelle)
        satir["bit"].timeChanged.connect(guncelle)
        guncelle()
        return w

    def degisiklikler(self, satirlar):
        """(ekle, cikar) pencere listeleri."""
        ekle, cikar = [], []
        for s in satirlar:
            e = s.get("engel")
            if not e:
                continue
            if e["cb"].isChecked():
                p = self._pencere(s)
                if ob.uygun_mu(p):
                    ekle.append(p)
            elif e["ilk_acik"] and e["ilk"] is not None:
                cikar.append(e["ilk"])
        return ekle, cikar

    def uygula(self, satirlar):
        """Kaydet sonrasi. Donus (tamam, kullaniciya mesaj | '')."""
        ekle, cikar = self.degisiklikler(satirlar)
        if not ekle and not cikar:
            return True, ""
        try:
            tamam, mesaj = ob.anahtarlari_uygula(self.sunucu, ekle, cikar)
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"[EngelSaati] yazilamadi: {e}")
            return False, ob.M_OKUNAMADI
        if not tamam or not mesaj:
            return tamam, mesaj
        if ekle and not cikar and mesaj == tk.M_HEMEN:
            from services.planli_saat_servisi import saat_yaz
            return True, ob.M_ACILDI.format(bas=saat_yaz(ekle[0][1]))
        return True, mesaj
