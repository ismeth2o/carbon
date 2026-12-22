"""Ayarlar > Genel > Uygulama: Kullanım kılavuzu ve Açık kaynak lisansları (proje klasöründeki Markdown dosyaları).

Dosyalar salt okunur gösterilir (QTextBrowser, dış bağlantılar tarayıcıda açılır; yerel dosya bağlantısı izlenmez).
Dosya yoksa ya da okunamıyorsa kısa bir not gösterilir; uygulama bozulmaz.
"""
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parents[1]
KILAVUZ = PROJE_KOKU / "docs" / "KULLANIM.md"
LISANSLAR = PROJE_KOKU / "THIRD_PARTY_LICENSES.md"
EN_FAZLA_BAYT = 512 * 1024
OKUNAMADI = "Bu dosya şu an açılamadı. Proje klasöründe `{ad}` dosyasına doğrudan bakabilirsin."


def metin_oku(yol, en_fazla=EN_FAZLA_BAYT):
    """Markdown metni; yoksa / çok büyükse / okunamazsa kısa bir not (istisna atmaz)."""
    yol = Path(yol)
    try:
        if not yol.is_file() or yol.stat().st_size > en_fazla:
            raise OSError
        return yol.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return OKUNAMADI.format(ad=yol.name)


def guvenli_baglanti_mi(url):
    """Yalnız https bağlantıları tarayıcıda açılır (file:, javascript:, yerel yollar açılmaz)."""
    return str(url).lower().startswith("https://")


def _goster(parent, baslik, yol):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout
    d = QDialog(parent)
    d.setWindowTitle(baslik)
    d.resize(760, 640)
    v = QVBoxLayout(d)
    t = QTextBrowser(d)
    t.setOpenLinks(False)
    t.setOpenExternalLinks(False)
    t.setMarkdown(metin_oku(yol))

    def tikla(url):
        if guvenli_baglanti_mi(url.toString()):
            QDesktopServices.openUrl(QUrl(url.toString()))
    t.anchorClicked.connect(tikla)
    v.addWidget(t)
    k = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=d)
    k.rejected.connect(d.reject)
    v.addWidget(k)
    d.exec()


def uygulama_bolumu(services):
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    lbl = QLabel("Uygulamanın nasıl kullanılacağını ve kullandığı açık kaynak bileşenlerin lisanslarını buradan "
                 "okuyabilirsin.")
    lbl.setWordWrap(True)
    lbl.setStyleSheet("font-size: 12px;")
    satir = QHBoxLayout()
    kilavuz = QPushButton("Kullanım kılavuzu")
    kilavuz.setObjectName("uygulamaKilavuz")
    kilavuz.clicked.connect(lambda: _goster(w, "Kullanım kılavuzu", KILAVUZ))
    lisans = QPushButton("Açık kaynak lisansları")
    lisans.setObjectName("uygulamaLisanslar")
    lisans.clicked.connect(lambda: _goster(w, "Açık kaynak lisansları", LISANSLAR))
    satir.addWidget(kilavuz)
    satir.addWidget(lisans)
    satir.addStretch(1)
    v.addWidget(lbl)
    v.addLayout(satir)
    w.kilavuz_dugmesi, w.lisans_dugmesi = kilavuz, lisans
    return w


try:
    from ui.ayar_bolumleri import ayar_bolumu_kaydet
    ayar_bolumu_kaydet("uygulama", "Uygulama", uygulama_bolumu, sira=990)
except ImportError:                              # Qt'siz testler: kayıt yok, saf işlevler yine kullanılabilir
    pass
