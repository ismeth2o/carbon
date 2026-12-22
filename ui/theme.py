"""
Tema - Tokens'tan QSS uretici (Kâğıt: aydinlik / Gece: karanlik).
Renkler ui/tokens.py'deki etkin paletten gelir (tema uygulama acilisinda secilir).
"""
from ui.tokens import COLORS as C, FONTS as F, SPACING as S, RADIUS as R, SIZES as Z, DURUM_CALISMA, KART_QSS, TYPO, KOYU

# Tum degerler ui/tokens.py'den gelir; bu dosya yalnizca QSS sablonudur.
# Yeni durum renkleri icin ui.tokens.DURUM_* kullanin (bkz. ui/TASARIM.md).
_RADIUS_INPUT = R["sm"]  # 8 px: girdi alanlari (prototipte arama kutusu 8 px)


def generate_qss() -> str:
    return f"""
    /* ============ GENEL ============ */
    * {{
        font-family: {", ".join(F["families"])};
        color: {C["text_primary"]};
        selection-background-color: {C["accent"]};
        selection-color: {C["accent_text"]};
    }}

    QWidget {{ background: {C["bg_window"]}; }}
    QMainWindow {{ background: {C["bg_window"]}; }}

    /* ============ ANA MENU (ui/kenar_menu, spec-masaustu.md bolum 2) ============ */
    QFrame#kenarMenu {{ background: {C["bg_menu"]}; border: none; border-right: 1px solid {C["border"]}; }}
    QFrame#kenarMenu QListWidget {{ background: transparent; border: none; outline: 0; }}

    QLineEdit#menuArama {{
        background: {C["bg_sidebar"]};
        border: 1px solid {C["border"]};
        border-radius: {R["sm"]}px;    /* prototip .side .srch: 8 px */
        padding: 0 4px;
        min-height: 0;
        font-size: {F["size_label"]}px;
        color: {C["text_primary"]};
    }}
    QLineEdit#menuArama:focus {{ border: 1px solid {C["focus"]}; }}

    QListWidget#menuListe::item, QListWidget#menuAlt::item {{
        padding: 0 10px;
        border: none;
        border-radius: {R["sm"]}px;    /* prototip .side button: 8 px */
        color: {C["text_primary"]};
        font-size: {F["size_label"]}px;
        font-weight: {F["weight_regular"]};
    }}
    QListWidget#menuListe::item:hover, QListWidget#menuAlt::item:hover {{ background: {C["bg_hover"]}; }}
    QListWidget#menuListe::item:selected, QListWidget#menuAlt::item:selected {{
        background: {C["menu_secili"]};
        border: 1px solid {C["ink"]};
        color: {C["text_primary"]};
        font-weight: {F["weight_semibold"]};
    }}
    QListWidget#menuListe::item:disabled, QListWidget#menuAlt::item:disabled {{
        background: transparent;
        color: {C["disabled_text"]};
    }}
    QLabel#menuGrupBasligi {{
        background: transparent;
        font-size: {F["size_hint"]}px;
        font-weight: {F["weight_semibold"]};
        color: {C["text_secondary"]};
        padding: 12px 0 4px 0;
    }}
    QFrame#menuAyrac {{ background: {C["border"]}; border: none; }}

    /* ============ METIN ============ */
    QLabel {{ background: transparent; }}

    QLabel#pageTitle {{
        font-size: {F["size_page_title"]}px;
        font-weight: {F["weight_semibold"]};
        color: {C["text_primary"]};
    }}

    QLabel#pageDate {{
        font-size: {F["size_label"]}px;
        color: {C["text_secondary"]};
    }}

    QLabel#sectionTitle {{
        font-size: {F["size_hint"]}px;
        font-weight: {F["weight_medium"]};
        color: {C["text_secondary"]};
    }}

    QLabel#timerLabel {{
        font-family: {TYPO["family_mono"]};
        font-size: {F["size_timer"]}px;
        font-weight: {F["weight_light"]};
        color: {C["text_primary"]};
    }}

    QLabel#timerSubtitle {{
        font-size: {F["size_label"]}px;
        color: {C["text_secondary"]};
    }}

    QLabel#statusValue {{
        font-family: {TYPO["family_mono"]};
        font-size: {F["size_status_value"]}px;
        font-weight: {F["weight_semibold"]};
        color: {C["text_primary"]};
    }}

    QLabel#statusLabel {{
        font-size: {F["size_body"]}px;
        color: {C["text_primary"]};
    }}

    QLabel#statusHint {{
        font-size: {F["size_hint"]}px;
        color: {C["text_secondary"]};
    }}

    /* ============ BUTONLAR (yumusak koseli dikdortgen; daire/hap yok) ============ */
    QPushButton {{
        background: {C["fill"]};
        color: {C["text_primary"]};
        border: 1px solid {C["ink"]};    /* Kâğıt: kâğıt zemin + murekkep kenar */
        border-radius: {R["btn"]}px;
        padding: 6px 14px;              /* 13 px yazi + 6+6 dolgu + 2 kenar = ~32 px: tum dugmeler ayni boy */
        font-size: {F["size_label"]}px;
        font-weight: {F["weight_semibold"]};
    }}

    QPushButton:hover {{ background: {C["fill_hover"]}; }}
    QPushButton:pressed {{ background: {C["fill_pressed"]}; }}
    QPushButton:focus {{ border: 1px solid {C["focus"]}; }}
    QPushButton:disabled {{ color: {C["disabled_text"]}; background: {C["disabled_bg"]}; border-color: {C["border_strong"]}; }}

    QPushButton#primary {{
        background: {C["accent_btn"]};
        color: {C["accent_text"]};
        border: 1px solid {C["accent_btn"]};
        border-bottom: 2px solid {C["accent_golge"]};   /* sert golge (2/3 px kalinlik) */
        font-weight: {F["weight_semibold"]};
    }}
    QPushButton#primary:hover {{ background: {C["accent_btn_hover"]}; }}
    QPushButton#primary:pressed {{ background: {C["accent_btn_pressed"]}; }}
    QPushButton#primary:focus {{ border: 1px solid {C["ink"]}; border-bottom: 2px solid {C["ink"]}; }}
    QPushButton#primary:disabled {{ background: {C["disabled_bg"]}; color: {C["disabled_text"]}; border-color: {C["border_strong"]}; }}

    QPushButton#danger {{ color: {C["danger"]}; border-color: {C["danger"]}; }}

    QPushButton#text {{
        border: none;
        background: transparent;
        color: {C["accent_yazi"]};
        padding: 4px 8px;
        border-radius: {R["btn_sm"]}px;
        font-size: {F["size_label"]}px;
        font-weight: {F["weight_regular"]};
    }}
    QPushButton#text:hover {{ color: {C["accent_yazi_hover"]}; background: {C["bg_hover"]}; }}

    /* ============ INPUT ============ */
    QLineEdit, QTextEdit, QPlainTextEdit {{
        background: {C["bg_input"]};
        border: 1px solid {C["border_strong"]};
        border-radius: {_RADIUS_INPUT}px;
        padding: 0 10px;
        color: {C["text_primary"]};
        font-size: {F["size_label"]}px;
        min-height: {Z["combo_height"] - 2}px;
        selection-background-color: {C["accent"]};
        selection-color: {C["accent_text"]};
    }}

    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {C["accent"]};
    }}

    /* ============ SPINBOX (SVG ok) ============ */
    QSpinBox, QDoubleSpinBox {{
        background: {C["bg_input"]};
        border: 1px solid {C["border_strong"]};
        border-radius: {_RADIUS_INPUT}px;
        padding: 0 28px 0 10px;
        color: {C["text_primary"]};
        font-size: {F["size_label"]}px;
        min-height: {Z["combo_height"] - 2}px;
    }}

    QAbstractSpinBox QLineEdit {{ padding: 0; min-height: 0; border: none; background: transparent; }}

    QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {C["accent"]};
    }}

    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 24px;
        height: 16px;
        background: transparent;
        border: none;
        border-top-right-radius: {_RADIUS_INPUT}px;
    }}

    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 24px;
        height: 16px;
        background: transparent;
        border: none;
        border-bottom-right-radius: {_RADIUS_INPUT}px;
    }}

    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        width: 10px;
        height: 10px;
    }}

    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        width: 10px;
        height: 10px;
    }}

    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover {{
        background: {C["bg_hover"]};
    }}

    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
        background: {C["bg_hover"]};
    }}

    /* ============ COMBOBOX (yumusak koseli, dugmeyle ayni dil) ============ */
    QComboBox {{
        background: {C["fill"]};
        border: 1px solid {C["ink"]};
        border-radius: {R["btn"]}px;
        padding: 0 12px;
        color: {C["text_primary"]};
        font-size: {F["size_label"]}px;
        font-weight: {F["weight_regular"]};
        min-height: {Z["combo_height"]}px;
    }}

    QComboBox:hover {{ background: {C["fill_hover"]}; }}

    QComboBox::drop-down {{
        border: none;
        width: 28px;
        subcontrol-origin: padding;
        subcontrol-position: center right;
    }}

    QComboBox::down-arrow {{
        width: 14px;
        height: 14px;
        margin-right: 10px;
    }}

    QComboBox:focus {{ border: 1px solid {C["accent"]}; }}
    QComboBox:disabled {{ color: {C["disabled_text"]}; background: {C["disabled_bg"]}; border-color: {C["border_strong"]}; }}

    QComboBox QAbstractItemView {{
        background: {C["bg_sidebar"]};
        color: {C["text_primary"]};
        border: 1px solid {C["ink"]};
        border-radius: {R["sm"]}px;
        selection-background-color: {C["menu_secili"]};
        selection-color: {C["text_primary"]};
        padding: 4px;
        outline: 0;
    }}

    /* ============ PROGRESS BAR ============ */
    QProgressBar {{
        background: {C["iz"]};   /* iz: masa ve kâğıt zemininde secilir */
        color: {C["text_primary"]};
        border: none;
        border-radius: {Z["progress_bar"] // 2}px;   /* yaricap = yukseklik/2 (daha buyugu kare cizilir) */
        height: {Z["progress_bar"]}px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background: {DURUM_CALISMA};   /* ilerleme = calisma yesili; mavi yalniz birincil eylem */
        border-radius: {Z["progress_bar"] // 2}px;
    }}

    /* ============ YENI BILESENLER (TASARIM.md) ============ */
    /* Oneri: ders secicinin altinda zeminsiz tek satir ikincil metin (serit degil) */
    QFrame#oneriKart {{ background: transparent; border: none; }}
    QPushButton#oneriSatiri {{
        background: transparent; border: none; border-radius: {R["btn_sm"]}px;
        color: {C["text_secondary"]}; font-size: {F["size_label"]}px; font-weight: {F["weight_regular"]};
        padding: 2px 6px;
    }}
    QPushButton#oneriSatiri:hover {{ color: {C["text_primary"]}; background: {C["bg_hover"]}; }}
    QPushButton#oneriSatiri:disabled {{ color: {C["disabled_text"]}; background: transparent; }}
    QPushButton#oneriBaska {{
        background: transparent; border: none; border-radius: {R["btn_sm"]}px;
        color: {C["text_secondary"]}; font-size: {F["size_hint"]}px; font-weight: {F["weight_regular"]};
        padding: 2px 6px;
    }}
    QPushButton#oneriBaska:hover {{ color: {C["text_primary"]}; background: {C["bg_hover"]}; }}

    /* Koç: sag alt kosedeki balon dugmesi (#kocDugmesi) kendini cizer (ui/koc_kapisi.KocBalonu); kucuk sohbet paneli */
    QFrame#kocKutusu {{
        background: {C["bg_sidebar"]};
        border: 1px solid {C["ink"]};
        border-right: 2px solid {C["kenar_golge"]};
        border-bottom: 3px solid {C["kenar_golge"]};
        border-radius: {R["lg"]}px;
    }}
    QFrame#kocKutusu QLabel {{ background: transparent; border: none; }}
    QLabel#kocPanelBaslik {{ font-size: {F["size_label"]}px; font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; }}
    QLabel#kocKutusuYanit {{ font-size: {F["size_label"]}px; color: {C["text_primary"]}; }}
    QLabel#kocKutusuBos {{ font-size: {F["size_hint"]}px; color: {C["text_secondary"]}; }}
    QFrame#kocKutusu QScrollArea, QFrame#kocKutusu QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QFrame#kocAyirac {{ background: {C["border"]}; border: none; }}
    QFrame#ayarGrup {{ {KART_QSS} }}
    /* Grup kartinin icindekiler kartin zeminini gosterir; girdiler bir ton acik, dugmeler kâğıt + murekkep kenar */
    QFrame#ayarGrup QWidget {{ background: transparent; }}
    QFrame#ayarGrup QLineEdit, QFrame#ayarGrup QSpinBox, QFrame#ayarGrup QDoubleSpinBox,
    QFrame#ayarGrup QTextEdit, QFrame#ayarGrup QPlainTextEdit {{ background: {C["bg_input"]}; }}
    QFrame#ayarGrup QComboBox, QFrame#ayarGrup QPushButton {{ background: {C["fill"]}; }}
    QFrame#ayarGrup QComboBox:hover, QFrame#ayarGrup QPushButton:hover {{ background: {C["fill_hover"]}; }}
    QFrame#ayarGrup QPushButton#primary {{ background: {C["accent_btn"]}; }}
    QFrame#ayarGrup QPushButton#primary:hover {{ background: {C["accent_btn_hover"]}; }}
    QFrame#ayarGrup QPushButton#text {{ background: transparent; }}
    QFrame#ayarGrup QPushButton:pressed, QFrame#ayarGrup QComboBox:pressed {{ background: {C["fill_pressed"]}; }}
    QFrame#ayarGrup QPushButton#primary:pressed {{ background: {C["accent_btn_pressed"]}; }}
    QFrame#ayarGrup QPushButton:disabled, QFrame#ayarGrup QComboBox:disabled,
    QFrame#ayarGrup QLineEdit:disabled, QFrame#ayarGrup QSpinBox:disabled {{ background: {C["disabled_bg"]}; }}
    QLabel#ayarBolumBaslik {{
        font-size: {F["size_label"]}px;
        font-weight: {F["weight_semibold"]};
        color: {C["text_secondary"]};
    }}
    QLabel#odakIpucu {{
        font-size: {F["size_hint"]}px;
        color: {C["text_muted"]};
    }}
    QWidget#miniPencere {{
        background: {C["bg_sidebar"]};
        border: 1px solid {C["ink"]};
        border-radius: {R["lg"]}px;
    }}
    QLabel#miniSayac {{
        font-family: {TYPO["family_mono"]};
        font-size: 28px;
        font-weight: {F["weight_light"]};
        color: {C["text_primary"]};
    }}
    QLabel#miniDers {{
        font-size: {F["size_hint"]}px;
        color: {C["text_secondary"]};
    }}

    /* ============ KART (QFrame#card) ============ */
    QFrame#card {{ {KART_QSS} }}
    QFrame#card QWidget {{ background: transparent; }}
    QLabel#cardTitle {{ font-size: {F["size_body"] + 1}px; font-weight: {F["weight_semibold"]}; color: {C["text_primary"]}; }}
    QLabel#cardHint, QLabel#pageSubtitle {{ font-size: {F["size_label"]}px; color: {C["text_secondary"]}; }}
    QLabel#metric, QLabel#metricAccent {{ font-family: {TYPO["family_mono"]}; font-size: 22px; font-weight: {F["weight_semibold"]}; }}
    QLabel#metricAccent {{ color: {C["accent_yazi"]}; }}

    /* ============ LISTE ============ */
    QListWidget {{ background: transparent; border: none; outline: 0; }}
    QListWidget::item {{ background: transparent; padding: 4px 0; }}

    /* ============ SCROLLBAR ============ */
    QScrollBar:vertical {{
        background: transparent;
        width: 6px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {C["border_strong"]};
        border-radius: 3px;
        min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {C["text_muted"]}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QScrollBar:horizontal {{ background: transparent; height: 6px; margin: 0; }}
    QScrollBar::handle:horizontal {{ background: {C["border_strong"]}; border-radius: 3px; min-width: 20px; }}
    QScrollBar::handle:horizontal:hover {{ background: {C["text_muted"]}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

    /* ============ ONAY KUTUSU (Kâğıt: murekkep kenar, secili kobalt) ============ */
    QCheckBox {{ spacing: 8px; background: transparent; color: {C["text_primary"]}; font-size: {F["size_label"]}px; }}
    QCheckBox::indicator {{
        width: 16px; height: 16px;
        border: 1px solid {C["ink"]};
        border-radius: 4px;
        background: {C["bg_input"]};
    }}
    QCheckBox::indicator:hover {{ border-color: {C["accent"]}; }}
    QCheckBox::indicator:checked {{
        background: {C["accent_btn"]};
        border-color: {C["accent_btn"]};
    }}
    QCheckBox::indicator:disabled {{ border-color: {C["disabled_text"]}; background: {C["disabled_bg"]}; }}
    QCheckBox:disabled {{ color: {C["disabled_text"]}; }}
    QRadioButton {{ spacing: 8px; background: transparent; color: {C["text_primary"]}; font-size: {F["size_label"]}px; }}
    QRadioButton:disabled {{ color: {C["disabled_text"]}; }}

    QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
        color: {C["disabled_text"]}; background: {C["disabled_bg"]};
    }}

    /* ============ MENU ============ */
    QMenu {{
        background: {C["bg_sidebar"]};
        border: 1px solid {C["ink"]};
        border-radius: {R["sm"]}px;
        padding: 6px;
    }}
    QMenu::item {{ padding: 6px 18px; border-radius: 6px; color: {C["text_primary"]}; background: transparent; }}
    QMenu::item:selected {{ background: {C["menu_secili"]}; color: {C["text_primary"]}; }}
    QMenu::item:disabled {{ color: {C["disabled_text"]}; }}
    QMenu::separator {{ height: 1px; background: {C["border"]}; margin: 4px 6px; }}

    /* ============ TOOLTIP ============ */
    QToolTip {{
        background: {C["ink"]};
        color: {C["ink_yazi"]};
        border: 1px solid {C["ink"]};
        border-radius: {R["sm"]}px;
        padding: 4px 8px;
        font-size: {F["size_hint"]}px;
    }}
    """


def _koyu_palet_uygula(app):
    """Karanlik temada Qt'nin yerel paleti de koyu olsun (QSS'in ulasmadigi yerler: yer tutucu yazi, yerel
    diyalog parcalari). Aydinlik temada palete dokunulmaz (eski gorunum birebir)."""
    try:
        from PySide6.QtGui import QColor, QPalette
    except Exception:
        return
    p = QPalette(app.palette())
    roller = {
        QPalette.Window: C["bg_window"], QPalette.WindowText: C["text_primary"],
        QPalette.Base: C["bg_input"], QPalette.AlternateBase: C["bg_sidebar"],
        QPalette.Text: C["text_primary"], QPalette.Button: C["fill"], QPalette.ButtonText: C["text_primary"],
        QPalette.Highlight: C["accent_btn"], QPalette.HighlightedText: C["accent_text"],
        QPalette.ToolTipBase: C["ink"], QPalette.ToolTipText: C["ink_yazi"],
        QPalette.PlaceholderText: C["text_muted"], QPalette.Link: C["accent_yazi"],
    }
    for rol, renk in roller.items():
        p.setColor(rol, QColor(renk))
    for rol in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, rol, QColor(C["disabled_text"]))
    app.setPalette(p)


def apply_theme(app, theme_name=None):
    """Global QSS'i uygular. theme_name eski imza icin kabul edilir ve yok sayilir: tema ui/tokens.py'de
    (gorunum/tema) uygulama acilisinda secilir."""
    if KOYU:
        _koyu_palet_uygula(app)
    app.setStyleSheet(generate_qss())
