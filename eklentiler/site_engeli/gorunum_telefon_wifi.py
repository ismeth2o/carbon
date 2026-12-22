"""Site engeli ayarlari: telefon kartinin Wi-Fi engeli alt alani."""
import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from ui.tokens import SPACING as S
from .gorunum_ortak import TEL_WIFI, TEL_WIFI_IPUCU, telefon_kurulum_metni, _etiket

_log = logging.getLogger("derstakip.eklenti.site_engeli")


# ---------------------------------------------------------------- bilesenler
# ---------------------------------------------------------------- bolum
class TelefonWifiAlani(QWidget):
    """Telefon kartinin alt alani: "Telefonu Wi-Fi'dan engelle" + acikken IP ve kisa kurulum (dns_sunucu.TelefonDns)."""

    def __init__(self, dns, degisti=None, parent=None):
        super().__init__(parent)
        self.dns = dns
        self._degisti = degisti
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(S["xs"])
        self.chk = QCheckBox(TEL_WIFI)
        self.chk.setToolTip(TEL_WIFI_IPUCU)
        self.chk.toggled.connect(self._ac_kapa)
        v.addWidget(self.chk)
        self.lbl = _etiket(ad="siteIpucu")
        self.lbl.setWordWrap(True)
        self.lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)   # IP kopyalanabilsin
        v.addWidget(self.lbl)
        self.yenile()

    def _ac_kapa(self, v):
        try:
            self.dns.acik_ayarla(bool(v))
        except Exception as e:                       # noqa: BLE001
            _log.warning("telefon Wi-Fi engeli ayarlanamadi: %s", e)
        self.yenile()
        if self._degisti is not None:
            self._degisti()

    def yenile(self):
        acik = bool(self.dns.acik())
        self.chk.blockSignals(True)
        self.chk.setChecked(acik)
        self.chk.blockSignals(False)
        metin = telefon_kurulum_metni(getattr(self.dns, "ip", None)) if acik else ""
        if metin != self.lbl.text():
            self.lbl.setText(metin)
        self.lbl.setVisible(acik)
