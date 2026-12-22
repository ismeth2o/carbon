"""Site engeli ayar bolumunun ortak parcalari (gorunum'den ayrildi): kullaniciya gorunen metinler, simgeler, harf
tonlari ve kucuk widget yardimcilari."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFrame, QLabel

from ui.tokens import COLORS as C, DURUM_ASIM_YAZI, DURUM_MOLA, FONTS as F, HATA, RADIUS as R, kart_qss
from ui.tokens import SIZES as Z
from ui.duz_metin import duz_yap

from . import simgeler

# ---------------------------------------------------------------- metinler (spec-I bolum 2 + kullanici ekleri)
ACIKLAMA = "Ders başlayınca seçtiğin cihazlarda bu siteler engellenir."
BEKLEYEN = "Ders bitince geçerli olacak"
SILINDI = "Ders bitince kaldırılacak"
KULLANILMIYOR = "Site engeli kullanılmıyor"
IPUCU_NORMAL = "Silüete tıkla: dolu olan cihazda site engelli."
IPUCU_DERS = "Eklediğin engel hemen geçer, kaldırdığın ders sonunda."
BOS_LISTE = "Henüz site eklemedin. Örn. reddit.com"
YER_TUTUCU = "Site adresi, ör. twitch.tv"
KUR_IPUCU = "Bilgisayar için küçük bir yardımcı gerekir."
KUR_MESAJ = ("Yardımcının klasörünü açtım. Kurmak için kur_site_yardimci.ps1 dosyasını yönetici olarak "
             "PowerShell'de çalıştırman yeterli.")
TEL_WIFI = "Telefonu Wi-Fi'dan engelle"
TEL_WIFI_IPUCU = "Telefondaki seçili siteler ders sırasında engellenir."
TEL_WIFI_ILETIYOR = "Wi-Fi DNS çalışıyor, her şeyi iletiyor"
GRUPLAR_BASLIK = "Gruplarım"
GRUP_YER_TUTUCU = "Yeni grup adı, ör. Sosyal medya"
GRUP_OLUSTUR = "Grup oluştur"
GRUP_SITE_YOK = "Site yok"
GRUP_SITE_SEC = "Gruba site ekle…"
GRUP_SILINDI = "Grup silindi, siteler listede kaldı."


def telefon_kurulum_metni(ip):
    """Telefon Wi-Fi engeli acikken kartta gosterilen kisa kurulum (ip: bilgisayarin yerel IP'si ya da None)."""
    adres = ip or "bu bilgisayarın IP adresi"
    return "\n".join((
        f"Bu bilgisayarın adresi: {ip}" if ip else "Bilgisayarın ev ağındaki adresi bulunamadı.",
        "1. Telefonda Özel DNS'i kapat.",
        "2. Wi-Fi → IP ayarları: Statik.",
        f"3. DNS 1: {adres}; DNS 2 boş.",
        "4. Wi-Fi'ı kapatıp aç.",
        "Bilgisayar kapalıyken bu Wi-Fi'da site açılmaz; mobil veride engel yok.",
        "Güvenlik duvarı sorarsa: Özel ağlara izin ver."))


CIHAZ_ADI = {"telefon": "Telefon", "pc": "Bilgisayar"}
CIHAZ_KISA = {"telefon": "Telefon", "pc": "PC"}
MESAJ_SN = 4

# Harf karosunun cok hafif "tanınır ton"u: marka rengi kopyalanmaz; token renklerinden turetilen dusuk doygun karisim.
_TON = {"youtube": HATA, "instagram": ("karisim", HATA, C["accent"]), "tiktok": DURUM_MOLA}
_TON_ORANI = 0.26                                    # bg_selected uzerine ne kadar renk (Kâğıt: acik, yumusak ton)

# ---------------------------------------------------------------- simgeler (spec-I 0.3, simgeler.py)
_CIHAZ_SIMGE = {"telefon": "telefon", "pc": "bilgisayar"}


def pixmap(ad, boyut, renk, kesik=False):
    """simgeler.py (kodcu-veri) uzerinden; telefon/bilgisayar 32'de buyuk silueti verir."""
    return simgeler.pixmap(ad, boyut, renk, kesikli=kesik)


def _karisim(a, b, oran):
    """a rengi uzerine b'yi `oran` kadar karistir (token renklerinden turetme; yeni sabit renk yok)."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * oran), round(ca.green() + (cb.green() - ca.green()) * oran),
                  round(ca.blue() + (cb.blue() - ca.blue()) * oran)).name()


def harf_tonu(kimlik):
    t = _TON.get(kimlik)
    if t is None:
        return C["bg_selected"]
    if isinstance(t, tuple):
        t = _karisim(t[1], t[2], 0.5)
    return _karisim(C["bg_selected"], t, _TON_ORANI)


def hedef_ozeti(tel, pc):
    if tel and pc:
        return "Telefon + PC"
    if tel:
        return "Yalnız telefon"
    if pc:
        return "Yalnız PC"
    return "Engel yok"


def kadar(hhmm):
    """'18:30' -> "18:30'a kadar"; bos/None -> "". Ek kurali gorunum_ders.kadar'da (tek yer)."""
    if not hhmm:
        return ""
    from .gorunum_ders import kadar as _kadar
    return _kadar(hhmm)


def _stil():
    # Ic kartlar: tema "QFrame#ayarGrup QWidget { transparent }" kurali dis kartin icinde onlari da seffaf yapar;
    # bolumun kendi stil sayfasi uygulama stilinden once gelir, kart zemini burada yeniden verilir.
    return f"""
    QFrame#ayarGrup {{ {kart_qss()} }}
    QLabel#siteAciklama, QLabel#siteIkincil, QLabel#siteIpucu, QLabel#siteBos {{
        font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
    QLabel#siteAd {{ font-size: {F["size_label"]}px; font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; }}
    QLabel#siteAd[pasif="1"] {{ color: {C["text_secondary"]}; }}
    QLabel#siteAd:disabled, QLabel#siteIkincil:disabled, QLabel#siteIpucu:disabled {{ color: {C["disabled_text"]}; }}
    QLabel#siteSatirAd {{ font-size: {F["size_label"]}px; color: {C["text_primary"]}; }}
    QLabel#siteSatirAd[pasif="1"] {{ color: {C["text_secondary"]}; }}
    QLabel#siteDurumAmber {{ font-size: {F["size_hint"]}px; color: {DURUM_ASIM_YAZI}; }}
    QLabel#siteHata {{ font-size: {F["size_hint"]}px; color: {DURUM_ASIM_YAZI}; }}
    QLabel#siteHarf {{ border-radius: {R["btn_sm"]}px; font-size: {F["size_hint"]}px;
        font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; }}
    QLabel#siteHarf[pasif="1"] {{ color: {C["text_muted"]}; }}
    QFrame#siteAyirac {{ background: {C["border"]}; border: none; }}
    QToolButton#cihazDugmesi {{ background: transparent; border: 1px solid {C["border"]};
        border-radius: {R["btn_sm"]}px; padding: 0 3px; font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
    QToolButton#cihazDugmesi:hover {{ background: {C["fill_hover"]}; }}
    QToolButton#cihazDugmesi:checked {{ background: {C["menu_secili"]}; border-color: {C["ink"]};
        color: {C["text_primary"]}; }}
    QToolButton#cihazDugmesi:checked:hover {{ background: {C["serit_ok"]}; border-color: {C["ink"]}; }}
    QToolButton#cihazDugmesi[bekliyor="1"] {{ border: 1px dashed {C["text_secondary"]}; background: transparent; }}
    QToolButton#cihazDugmesi:focus {{ border: 1px solid {C["focus"]}; }}
    QToolButton#cihazDugmesi:disabled {{ background: {C["disabled_bg"]}; border-color: {C["disabled_bg"]};
        color: {C["disabled_text"]}; }}
    QToolButton#siteSil {{ background: transparent; border: none; border-radius: {R["btn_sm"]}px; padding: 0; }}
    QToolButton#siteSil:hover {{ background: {C["fill_hover"]}; }}
    QToolButton#siteSil:focus {{ border: 1px solid {C["focus"]}; }}
    QLineEdit#siteGirdi {{ min-height: 32px; max-height: 32px; border-radius: {R["btn"]}px; padding: 0 12px; }}
    QPushButton#siteKucuk {{ min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px;
        border-radius: {R["btn_sm"]}px; padding: 0 10px; font-size: {F["size_hint"]}px; }}
    QPushButton#siteEkle {{ min-height: 32px; max-height: 32px; border-radius: {R["btn"]}px; padding: 0 14px; }}
    QWidget#grupDuzen {{ border-top: 1px solid {C["border"]}; }}
    QLineEdit#grupAdGirdi {{ min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px;
        border-radius: {R["btn_sm"]}px; padding: 0 10px; }}
    QComboBox#grupSiteSec {{ min-height: {Z["button_height_sm"]}px; max-height: {Z["button_height_sm"]}px;
        border-radius: {R["btn_sm"]}px; font-size: {F["size_hint"]}px; }}
    """


def _etiket(metin="", ad="siteIkincil"):
    e = duz_yap(QLabel(metin))
    e.setObjectName(ad)
    return e


def _simge_etiketi(ad, boyut, renk):
    e = QLabel()
    e.setFixedSize(boyut, boyut)
    e.setPixmap(pixmap(ad, boyut, renk))
    return e


def _nokta(renk):
    e = QLabel()
    e.setFixedSize(6, 6)
    e.setStyleSheet(f"background: {renk}; border-radius: 3px;")
    return e


def _kart(ad="ayarGrup"):
    f = QFrame()
    f.setObjectName(ad)
    return f


def _yeniden_cilala(w):
    w.style().unpolish(w)
    w.style().polish(w)
