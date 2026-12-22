"""Ana ekran cekirdek ust ogeleri (Dalga 2 entegrasyonu): hedef seridi (P3, sira=10) ve oneri karti (P6, sira=20).
Oneri karti ayri bir serit degil: yer="ders_alti" ile ders secicinin hemen altinda tek satir ikincil metindir.

Bu ogeler global UST_YUVA listesine YAZILMAZ (o liste eklentiler icindir ve bosken ana sayfa duzeni degismez);
MainWindow, MainPage(services, cekirdek_ust_yuvalar=cekirdek_ust_yuvalar()) ile verir. Fabrikalar ogeyi sayfaya
`hedef_seridi` / `oneri_karti` adlariyla baglar; sinyal baglantilari MainPage._cekirdek_baglantilar'dadir.
"""
from ui.pages.ana.yuvalar import YuvaKaydi

HEDEF_SERIDI_SIRA = 10
ONERI_KARTI_SIRA = 20
ODAK_BASLANGICI_SIRA = 15          # Asama 3 fikir 3: "17:00'de odak saati başlıyor" karti (yalniz bildirim varken)


def hedef_seridi_fabrika(sayfa):
    if not getattr(sayfa, "services", None):
        return None
    from ui.pages.ana.hedef_seridi import HedefSeridi
    from ui.pages.program_mola_kilidi import _servis
    hedef = _servis(sayfa).hedef            # kilitle ayni HedefServisi nesnesi
    if hedef is None:
        return None
    serit = HedefSeridi(hedef)
    sayfa.hedef_seridi = serit
    return serit


def oneri_karti_fabrika(sayfa):
    from ui.pages.ana import oneri_karti
    kart = oneri_karti.fabrika(sayfa)
    sayfa.oneri_karti = kart
    return kart


def odak_baslangici_fabrika(sayfa):
    from ui.pages.ana.odak_baslangici_karti import kart_fabrika
    return kart_fabrika(sayfa)


def cekirdek_ust_yuvalar():
    return [YuvaKaydi(hedef_seridi_fabrika, HEDEF_SERIDI_SIRA), YuvaKaydi(odak_baslangici_fabrika, ODAK_BASLANGICI_SIRA),
            YuvaKaydi(oneri_karti_fabrika, ONERI_KARTI_SIRA, "ders_alti")]
