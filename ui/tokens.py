"""
Tasarim Tokenlari - Kâğıt (aydinlik) ve Gece (karanlik) temalari
================================================================
Aydinlik (Kâğıt): masa #E6E1D6 zemin, kâğıt #FBF9F4 kartlar, mürekkep #1D2230 yazi, kobalt #2B45C9 birincil eylem.
Karanlik (Gece): ayni gorsel dilin koyu karsiligi (telefondaki "Gece" paleti): masa #15171D, kâğıt #21242C,
yazi #EFECE4, kobalt #4A63E0.
Kartlarda bulanik golge yok: 2/3 px sert "kalinlik" kenari. Widget kodunda sabit hex YAZMA - buradan kullan.

Tema secimi: arayuz deposunda (QSettings "DersTakipOpus"/"Arayuz") "gorunum/tema" = "acik" | "koyu" (varsayilan
"acik"). Bircok modul token degerlerini ice aktarirken kopyaladigi icin secim uygulama BASLARKEN bir kez okunur; yeni
tema uygulama yeniden acilinca gelir. OPUS_TEMA ortam degiskeni (acik/koyu) kayitli secimi ezer (testler acik temayi
sabitler). Bu dosya PySide6 olmadan da ice aktarilabilir (o durumda aydinlik tema).
"""
import os

# ============================================================
# TEMA SECIMI
# ============================================================
TEMA_ACIK = "acik"
TEMA_KOYU = "koyu"
TEMALAR = (TEMA_ACIK, TEMA_KOYU)
TEMA_ADLARI = {TEMA_ACIK: "Aydınlık", TEMA_KOYU: "Karanlık"}
VARSAYILAN_TEMA = TEMA_ACIK
TEMA_ANAHTARI = "gorunum/tema"          # arayuz deposundaki (QSettings) anahtar; veritabanina yazilmaz
TEMA_ORTAM_DEGISKENI = "OPUS_TEMA"


def tema_normalle(deger):
    """Bilinmeyen / bos deger -> varsayilan (aydinlik)."""
    deger = str(deger or "").strip().lower()
    return deger if deger in TEMALAR else VARSAYILAN_TEMA


def _arayuz_deposu():
    """Arayuz ayar deposu (yalniz okumak icin; eski depodan goc tetiklenmez). Qt yoksa None."""
    try:
        from PySide6.QtCore import QSettings
        from ui.arayuz_ayarlari import YENI_DEPO
        return QSettings(*YENI_DEPO)
    except Exception:
        return None


def kayitli_tema(depo=None):
    """Depodaki tema ("acik" | "koyu"). depo: value(anahtar, varsayilan) bilen nesne (QSettings); None -> arayuz
    deposu. Okunamazsa aydinlik."""
    try:
        depo = depo if depo is not None else _arayuz_deposu()
        if depo is None:
            return VARSAYILAN_TEMA
        return tema_normalle(depo.value(TEMA_ANAHTARI, VARSAYILAN_TEMA))
    except Exception:
        return VARSAYILAN_TEMA


def tema_kaydet(tema, depo=None):
    """Temayi depoya yazar (bir sonraki acilista uygulanir). Yazilan (normallenmis) degeri dondurur."""
    tema = tema_normalle(tema)
    depo = depo if depo is not None else _arayuz_deposu()
    if depo is not None:
        depo.setValue(TEMA_ANAHTARI, tema)
        try:
            depo.sync()
        except Exception:
            pass
    return tema


def baslangic_temasi(ortam=None, depo=None):
    """Uygulama basinda kullanilacak tema: once OPUS_TEMA ortam degiskeni, sonra kayitli secim."""
    ortam = os.environ if ortam is None else ortam
    zorla = str(ortam.get(TEMA_ORTAM_DEGISKENI, "") or "").strip().lower()
    if zorla in TEMALAR:
        return zorla
    return kayitli_tema(depo)


# ============================================================
# PALETLER (TEK HEX KAYNAGI)
# COLORS anahtarlari iki palette de ayni. Aydinlik degerler Kâğıt temasinin degerleridir (degismedi).
# ============================================================
_PALETLER = {
    TEMA_ACIK: {
        "COLORS": {
            # Zeminler
            "bg_window":     "#E6E1D6",   # masa (pencere zemini)
            "bg_sidebar":    "#FBF9F4",   # kâğıt: kart / panel yuzeyi (tarihsel ad; kenar menu zemini "bg_menu")
            "bg_menu":       "#F3F0E8",   # sol kenar menu
            "bg_selected":   "#E3DFD5",   # notr cip / ilerleme izi / secili satir
            "bg_hover":      "#ECE8DF",   # uzerine gelme (serit zemini)
            "bg_input":      "#FFFEFB",   # girdi alani (kâğıt uzerinde bir ton acik)

            # Cizgiler
            "border":        "#DDDAD2",   # ince cizgi (rgba(29,34,48,.12) karsiligi)
            "border_strong": "#B8B2A5",   # girdi kenari / belirgin ayirici
            "ink":           "#1D2230",   # murekkep: dugme kenari, secili cerceve, secili cip zemini
            "ink_yazi":      "#FFFFFF",   # murekkep zemin (secili cip / segment, ipucu) ustundeki yazi
            "kenar_golge":   "#CFC8B8",   # kartin 2/3 px sert "kalinlik" kenari
            "iz":            "#CFC8B8",   # ilerleme / halka izi, masa zemininde secilen ince cizgi

            # Metin
            "text_primary":   "#1D2230",
            "text_secondary": "#5A6072",
            "text_muted":     "#6E7280",
            "dolgu_yazi":     "#1D2230",  # parlak durum dolgusu (yesil rozet / daire) ustundeki yazi: iki temada koyu

            # Vurgu (kobalt: yalniz birincil eylem)
            "accent":        "#2B45C9",
            "accent_btn":    "#2B45C9",
            "accent_btn_hover": "#3651D6",
            "accent_text":   "#FFFFFF",   # kobalt dolgu ustundeki yazi
            "accent_btn_pressed": "#1B2C85",
            "accent_golge":  "#1B2C85",   # birincil dugmenin sert golgesi
            "accent_yazi":   "#2B45C9",   # kobalt YAZI (metin dugmesi, vurgulu sayi): zeminde okunur ton
            "accent_yazi_hover": "#1B2C85",
            "focus":         "#2B45C9",

            # Dugme dolgusu (ikincil dugmeler: kâğıt zemin + 1.5 px murekkep kenar)
            "fill":          "#FBF9F4",
            "fill_hover":    "#FFFFFF",
            "fill_pressed":  "#E3DFD5",

            # Ozel zeminler
            "menu_secili":   "#BFEBD5",   # kenar menude secili oge (yesil ton)
            "sari":          "#F4D27A",   # fosforlu: yalniz bekleyen degisiklik zemini
            "serit":         "#ECE8DF",   # gri bilgi seridi
            "serit_ok":      "#D4F2E3",   # olumlu bilgi seridi
            "amber_zemin":   "#FBE3B8",   # amber rozet zemini
            "kirmizi_zemin": "#F6D9D6",   # hata rozeti zemini
            "maket_taban":   "#EFEADF",   # istatistik Maket kipi: seritlerin altindaki masa

            # Veri varsayilani (gorunum DEGIL): renk secilmeden olusturulan dersin kayitli rengi; temayla degismez
            "ders_varsayilan": "#0A84FF",

            # Durum
            "danger":        "#C8352B",

            # Ozel
            "disabled_text":  "#9EA1AA",
            "disabled_bg":    "#EDEAE3",
        },
        # Durum YAZI tonlari: zeminde okunur karsiliklar (dolgu tonlari iki temada ayni, asagida DURUM)
        "DURUM_YAZI": {"calisma": "#16734B", "mola": "#17807A", "asim": "#9A5B00"},
        # Durtu haritasi isi rampasi (tek tonlu kobalt), seviye 0..4
        "ISI_RAMPASI": ["#E3DFD5", "#B5B8D2", "#8792CF", "#596CCC", "#2B45C9"],
        "BUGUN_ZEMIN": "rgba(29,34,48,0.045)",      # program tablosunda bugun sutunu: hafif murekkep tonu
    },
    TEMA_KOYU: {
        "COLORS": {
            "bg_window":     "#15171D",
            "bg_sidebar":    "#21242C",
            "bg_menu":       "#21242C",
            "bg_selected":   "#333743",
            "bg_hover":      "#2A2D36",
            "bg_input":      "#1B1D24",   # girdi: kâğıdın bir ton altinda (gomulu)

            "border":        "#383C48",
            "border_strong": "#4C5160",
            "ink":           "#EFECE4",   # Gece: kenar / secili cip zemini acik murekkep
            "ink_yazi":      "#15171D",
            "kenar_golge":   "#0B0C10",
            "iz":            "#353946",

            "text_primary":   "#EFECE4",
            "text_secondary": "#A6AAB6",
            "text_muted":     "#7A7F8C",
            "dolgu_yazi":     "#1D2230",

            "accent":        "#4A63E0",
            "accent_btn":    "#4A63E0",
            "accent_btn_hover": "#5A72E8",
            "accent_text":   "#FFFFFF",
            "accent_btn_pressed": "#3A52AE",
            "accent_golge":  "#16226A",
            "accent_yazi":   "#8C9CE6",
            "accent_yazi_hover": "#AAB8FF",
            "focus":         "#7C95FF",

            "fill":          "#2A2D36",
            "fill_hover":    "#333743",
            "fill_pressed":  "#1B1D24",

            "menu_secili":   "#1F4A37",
            "sari":          "#F4D27A",
            "serit":         "#2A2D36",
            "serit_ok":      "#1C3B2E",
            "amber_zemin":   "#4A3B1F",
            "kirmizi_zemin": "#4A2522",
            "maket_taban":   "#1B1D24",

            "ders_varsayilan": "#0A84FF",

            "danger":        "#FF6B5E",

            "disabled_text":  "#6A6F7C",
            "disabled_bg":    "#262930",
        },
        "DURUM_YAZI": {"calisma": "#5FD9A0", "mola": "#6FD6CF", "asim": "#F5B84A"},
        "ISI_RAMPASI": ["#2A2D36", "#2F3F7E", "#3A52AE", "#4562D2", "#7C95FF"],
        "BUGUN_ZEMIN": "rgba(239,236,228,0.05)",
    },
}


def palet(tema):
    """Temanin paleti (kopya): {"COLORS": {...}, "DURUM_YAZI": {...}, "ISI_RAMPASI": [...], "BUGUN_ZEMIN": str}."""
    p = _PALETLER[tema_normalle(tema)]
    return {"COLORS": dict(p["COLORS"]), "DURUM_YAZI": dict(p["DURUM_YAZI"]),
            "ISI_RAMPASI": list(p["ISI_RAMPASI"]), "BUGUN_ZEMIN": p["BUGUN_ZEMIN"]}


TEMA = baslangic_temasi()          # bu surecte etkin tema (uygulama acilisinda bir kez okunur)
KOYU = TEMA == TEMA_KOYU
_ETKIN = palet(TEMA)

# ============================================================
# RENKLER (etkin paletten)
# ============================================================
COLORS = _ETKIN["COLORS"]
ISI_RAMPASI = _ETKIN["ISI_RAMPASI"]
BUGUN_ZEMIN = _ETKIN["BUGUN_ZEMIN"]

# ============================================================
# FONTLAR
# ============================================================
FONTS = {
    "families":     ["Segoe UI Variable", "Segoe UI", "Inter", "sans-serif"],
    "size_page_title":   20,
    "size_timer":        60,
    "size_status_value": 16,
    "size_body":         14,
    "size_label":        13,
    "size_hint":         12,
    "weight_light":    300,
    "weight_regular":  400,
    "weight_medium":   500,
    "weight_semibold": 600,
    "weight_bold":     700,
}

# ============================================================
# BOSLUK (8px taban)
# ============================================================
SPACING = {
    "xxs": 4,
    "xs":  8,
    "sm":  12,
    "md":  16,
    "lg":  24,
    "xl":  32,
    "xxl": 48,
    "page_top":      32,
    "page_side":     48,
    "sidebar_top":   16,
    "sidebar_side":  12,
    "sidebar_bottom": 24,
    "sidebar_item_h": 36,
    "sidebar_icon_gap": 12,
    "sidebar_item_gap": 2,
}

# ============================================================
# KOSE YARICAPI
# ============================================================
RADIUS = {
    "sm":   8,
    "pill": 999,     # yalniz ince ilerleme cubugu / rozet icin; DUGMEDE KULLANILMAZ
    "btn":  12,      # dugme: Kâğıt temasi, 12 px koseli dikdortgen; daire/hap yok
    "btn_sm": 10,    # kucuk dugme (<= 28 px)
}

# ============================================================
# OLCULER
# ============================================================
SIZES = {
    "sidebar_width":    220,
    "topbar_height":    36,
    "timer_ring":       260,
    "timer_ring_width": 4,
    "progress_bar":     4,
    "button_height":    34,      # tum dugmeler ayni yukseklik (sayac kontrolleri dahil)
    "button_height_sm": 28,
    "button_min_w":     88,
    "combo_height":     32,
    "right_col":        340,
}

# ============================================================
# EK OLCEKLER (mevcut sozluklere ekleme; var olan anahtarlar degismez)
# ============================================================
SPACING.update({"xxxl": 64, "card_padding": 16, "page_margin": 24,
                "section_gap": 16, "item_gap": 8})
RADIUS.update({"md": 10, "lg": 12, "xl": 16})
# Sayac dugmeleri (Başlat/Duraklat/Devam/Durdur + mola): kullanicinin ilk projesindeki gorunum (Aralik 2026 istegi).
# Tek istisna: hap bicimi (yaricap = yukseklik / 2). Diger tum dugmeler RADIUS["btn"] kalir.
RADIUS.update({"sayac": 20})
SIZES.update({
    "sayac_dugme_h": 40,         # ilk projedeki boy
    "sayac_dugme_min_w": 100,
    "koc_dugme": 40,             # sag alt kosede yuzen Koç sohbet balonu dugmesi (40 x 40 alan)
    "koc_panel_w": 320,          # Koç sohbet paneli
    "koc_panel_h": 300,
    "kose_bosluk": 16,           # yuzen ogelerin pencere kenarina uzakligi
})

# ============================================================
# SEMANTIK DURUM RENKLERI - bkz. ui/TASARIM.md
# DURUM_*: DOLGU tonlari (halka, cubuk, nokta, rozet zemini; iki temada ayni). YAZI olarak kullanma:
# yazi icin DURUM_*_YAZI (etkin temanin kâğıt zemininde >= 4.5:1). Dolgu ustundeki yazi: COLORS["dolgu_yazi"].
# ============================================================
DURUM = {
    "calisma":  "#35C987",   # calisma / aktif (yesil)
    "mola":     "#4DC8C0",   # mola (yumusak camgobegi)
    "asim":     "#F5A623",   # asim / uyari (amber, ASLA kirmizi degil)
    "hata":     COLORS["danger"],   # yalniz gercek hata
    "birincil": COLORS["accent"],   # yalniz birincil eylem
}
DURUM_CALISMA = DURUM["calisma"]
DURUM_MOLA = DURUM["mola"]
DURUM_ASIM = DURUM["asim"]
HATA = DURUM["hata"]
BIRINCIL = DURUM["birincil"]

# Durum YAZI tonlari: etkin temanin zemininde okunur karsiliklar (aydinlikta koyu, karanlikta acik ton).
# Ad tarihsel (DURUM_ACIK = "acik zemin icin"); iki temada da yazi icin bunu kullan.
DURUM_ACIK = {
    "calisma":  _ETKIN["DURUM_YAZI"]["calisma"],
    "mola":     _ETKIN["DURUM_YAZI"]["mola"],
    "asim":     _ETKIN["DURUM_YAZI"]["asim"],
    "hata":     COLORS["danger"],
    "birincil": COLORS["accent_yazi"],
}
DURUM_YAZI = DURUM_ACIK
DURUM_CALISMA_YAZI = DURUM_ACIK["calisma"]
DURUM_MOLA_YAZI = DURUM_ACIK["mola"]
DURUM_ASIM_YAZI = DURUM_ACIK["asim"]

# ============================================================
# TIPOGRAFI
# ============================================================
TYPO = {
    "family":        '"Segoe UI Variable", "Segoe UI", "Inter", sans-serif',
    "family_list":   ["Segoe UI Variable", "Segoe UI", "Inter", "sans-serif"],
    # Tabular (sabit genislikte) rakam icin yedek: sayac sallanmasin
    "family_tabular": ["Cascadia Mono", "Consolas", "monospace"],
    "family_mono":   '"Cascadia Mono", "Consolas", monospace',   # QSS icin: sayac, toplamlar, sureler
    "size_timer":    60,   # sayac, light (300)
    "weight_timer":  300,
    "size_title":    20,   # sayfa basligi
    "size_subtitle": 15,   # kart basligi
    "size_body":     14,
    "size_label":    13,
    "size_hint":     12,
}

# Ayarlar sayfasinda eskiden sabit yazilan renkler (Kâğıt karsiliklari)
AYAR_COLORS = {
    "baslik":      COLORS["text_primary"],
    "alan_zemin":  COLORS["bg_input"],
    "alan_kenar":  COLORS["border_strong"],
}

# ============================================================
# KÂĞIT KART (QSS bildirimi): kâğıt zemin, ince cizgi, sag 2 px / alt 3 px sert "kalinlik" kenari
# (prototipteki box-shadow: 2px 3px 0 #CFC8B8; bulanik golge yok). Kullanim: f"QFrame#x {{ {KART_QSS} }}"
# ============================================================
def kart_qss(yaricap=RADIUS["lg"], zemin=None):
    return (f"background: {zemin or COLORS['bg_sidebar']}; border: 1px solid {COLORS['border']}; "
            f"border-right: 2px solid {COLORS['kenar_golge']}; border-bottom: 3px solid {COLORS['kenar_golge']}; "
            f"border-radius: {yaricap}px;")


KART_QSS = kart_qss()
