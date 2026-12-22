"""Istatistik sayfasi tasarim tokenlari - TEK YER.
 
Palet degisirse yalnizca bu dosya degistirilir (stats_page.py ve stats_grafik.py buradan okur).
Degerler ui/tokens.py'deki etkin temadan (Aydinlik / Karanlik) turetilir: sabit hex yok.
"""
from ui.tokens import COLORS as _C, DURUM_ASIM_YAZI as _ASIM_YAZI
 
RENKLER = {
    "zemin": _C["bg_window"],          # sayfa zemini (masa)
    "kart": _C["bg_sidebar"],          # kart yuzeyi (kâğıt)
    "yuksek": _C["bg_hover"],          # hover / secili / izgara
    "kenar": _C["border"],             # kenarlik, ilerleme izi
    "ince_kenar": _C["bg_selected"],   # satir ayiricilari
    "golge": _C["kenar_golge"],        # kartin sert "kalinlik" kenari (2/3 px)
    "iz": _C["iz"],                    # kaydirma cubugu tutamagi, soluk cip kenari (zeminde secilir)
    "murekkep": _C["ink"],             # dugme / secili cip kenari ve secili cip zemini
    "murekkep_yazi": _C["ink_yazi"],   # murekkep zemin ustundeki yazi
    "vurgu": _C["accent"],             # YALNIZCA: secili donem, ilerleme dolgusu, dalga/sutun/isaretci, odak halkasi (kobalt)
    "vurgu_yazi": _C["accent_text"],   # vurgu dolgusu ustundeki yazi
    "metin": _C["text_primary"],
    "ikincil": _C["text_secondary"],
    "soluk": _C["text_muted"],
    "hedef": _ASIM_YAZI,               # hedef cizgisi (amber, zeminde okunur ton)
    "maket_taban": _C["maket_taban"],  # Maket kipi: seritlerin altindaki masa (prototip katmanGrafik)
}
 
# Ders rengi kayitli degilse / gecersizse kullanilan yedek palet (sirayla)
YEDEK_DERS_RENKLERI = [
    "#A78BFA", "#5EEAD4", "#F9A8D4", "#FCD34D", "#86EFAC", "#FDBA74", "#D8B4FE", "#CBD5E1",
]
 
YAZI = {
    "aile": "Segoe UI Variable, Segoe UI, Inter, sans-serif",
    "sayi_aile": "Cascadia Mono, Consolas, monospace",     # toplamlar / sureler: tabular rakam
    "baslik": 20, "kart_baslik": 14, "govde": 13, "yardimci": 12, "metrik": 24,
}
 
OLCU = {
    "kart_yaricap": 12, "denetim_yaricap": 12, "oge_yaricap": 8,
    "kart_ic_bosluk": 16, "bolum_boslugu": 20, "kart_boslugu": 12,
    "sayfa_dikey": 24, "sayfa_yatay": 32, "icerik_azami": 1200,
}
 
# Ders renklerinin kartin uzerinde okunur olmasi icin asgari kontrast orani
ASGARI_KONTRAST = 4.5
 