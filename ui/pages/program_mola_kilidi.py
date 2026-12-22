"""Program mola kilidi - Ana Menu'deki NORMAL mola dugmesi icin tek ek kosul.

main_page.py'ye yalnizca uc kucuk cagri eklenir (import, _use_break basi, _update_buttons sonu).
Sayac/oturum/kamera/bildirim, mola bakiyesi, kazanma kurallari, ceza ve borc hesaplarina DOKUNMAZ.
Ihtiyac molasi hic kilitlenmez. Herhangi bir hatada kilit YOK sayilir (fail-open): hata mola kullanimini engellemez.
"""

import logging
from PySide6.QtCore import QTimer

from ui import mesaj_kutusu
from ui.arayuz_ayarlari import arayuz_ayarlari
from core.sure_bicimi import kalan_sn_dk
from ui.duz_metin import ipucu_ayarla

_log = logging.getLogger("derstakip.ui.pages.program_mola_kilidi")

YENILEME_MS = 10000          # dugme durumu icin periyodik tazeleme (gece yarisi / oturum kaydi)
_son_hata = [None]


def _hata_yaz(on_ek, e):
    """Ayni hata 10 sn'de bir tekrar tekrar yazilmasin (kilit yine de yok sayilir)."""
    m = f"{on_ek}: {e}"
    if _son_hata[0] != m:
        _son_hata[0] = m
        _log.warning(f"[ProgramKilidi] {m}")


_kalan_yaz = kalan_sn_dk           # core/sure_bicimi (tek kaynak)


def _servis(sayfa):
    prg = getattr(sayfa, "_program_servisi", None)
    if prg is None:
        from services.program_servisi import ProgramServisi
        prg = ProgramServisi.servislerden(sayfa.services)
        sayfa._program_servisi = prg
    return prg


def _seviye(ayarlar=None):
    from core.ayar_gevsetme import etkin_deger
    a = ayarlar if ayarlar is not None else arayuz_ayarlari()
    return str(etkin_deger(a, "program/zorlama_seviyesi", "orta"))


def gun_bakimi(services):
    """Gun degisiminin YAZAN isleri tek yerde: dunun eksigi bugune borc olarak devredilir, vadesi gelen ertelenmis
    gevsetmeler yururluge girer. Ikisi de idempotent (ayni gun icinde ikinci cagri bir sey yazmaz).
    Cagrildigi yerler: acilis (ServiceContainer), gun_degisti olayi (MainWindow) ve mola karari aninda
    (mola_kilitli_kontrol). Ekran yenileme yollari (Program sayfasi, 10 sn kilit tazelemesi) YAZMAZ."""
    if services is None:
        return
    borclar = getattr(services, "debts", None)
    if borclar is not None and hasattr(borclar, "carry_over_missing"):
        borclar.carry_over_missing()
    ayarlar_sm = getattr(services, "settings", None)
    if ayarlar_sm is not None:
        from core.ayar_gevsetme import uygula_vadesi_gelenler
        uygula_vadesi_gelenler(ayarlar_sm)


def kilit_durumu(sayfa, ayarlar=None):
    """kilit_ozeti sozlugu | None. Program yok / servis eksik / hata => None (kilit yok sayilir). Yalniz okur."""
    try:
        if not getattr(sayfa, "services", None):
            return None
        return _servis(sayfa).kilit_ozeti(seviye=_seviye(ayarlar))
    except Exception as e:
        _hata_yaz("kilit durumu okunamadi, kilit yok sayildi", e)
        return None


def _uyarlanir(durum):
    return bool(durum) and durum.get("mod") == "uyarlanir"


def _hedef_satiri(durum):
    """Uyarlanir modda kilit metinleri etkin hedefi ve plani birlikte gosterir: 'Bugünkü hedef 190 dk · plan 505 dk.'"""
    if not _uyarlanir(durum):
        return ""
    return f"Bugünkü hedef {durum.get('etkin_dk', 0)} dk · plan {durum.get('plan_dk', 0)} dk."


def mola_kilitli_kontrol(sayfa, ayarlar=None):
    """_use_break basinda: kilitliyse kullaniciya sebebi + kalan sureyi soyler ve True doner (mola baslamaz).
    Karar aninda gun bakimi yapilir: gun yeni degistiyse ve olay henuz islenmediyse borc yine de kilide girer."""
    try:
        gun_bakimi(getattr(sayfa, "services", None))
    except Exception as e:
        _hata_yaz("gun bakimi yapilamadi", e)
    durum = kilit_durumu(sayfa, ayarlar)
    if durum and durum["kilitli"]:
        if _uyarlanir(durum):
            sebep = durum.get("sebep") or "Bug\u00fcnk\u00fc hedefin toplam\u0131 bitince a\u00e7\u0131l\u0131r."
            metin = (f"{sebep} Kalan {_kalan_yaz(durum['kalan_sn'])}.\n"
                     f"{_hedef_satiri(durum)}\n")
        else:
            metin = f"Program bitince a\u00e7\u0131l\u0131r. Kalan {_kalan_yaz(durum['kalan_sn'])}.\n"
        mesaj_kutusu.bilgi(sayfa, "Mola kilitli", metin +
                                "Mola bakiyen korunuyor; ihtiya\u00e7 molas\u0131 (su, tuvalet) kullan\u0131labilir.")
        return True
    if durum and durum.get("uyari") and _uyarlanir(durum):
        mesaj_kutusu.bilgi(sayfa, "Hedef bitmedi",
                                f"Bugünkü hedef henüz bitmedi. Kalan {_kalan_yaz(durum['kalan_sn'])}.\n"
                                "Düşük seviyede mola kilitlenmez; yine de kullanabilirsin.")
    elif durum and durum.get("uyari"):          # Dusuk seviye: yalniz uyari, mola yine kullanilir
        mesaj_kutusu.bilgi(sayfa, "Program bitmedi",
                                f"Program henüz bitmedi. Kalan {_kalan_yaz(durum['kalan_sn'])}.\n"
                                "Düşük seviyede mola kilitlenmez; yine de kullanabilirsin.")
    return False


def _kilit_olayi(sayfa, durum, kilitli, ayarlar=None):
    """P10: kilit durumu (kilitli + seviye) degisince olay yoluna kilit_degisti yayinlar (ilk denetim de yayinlanir:
    kisitlama saglayicilari acilista gercek durumu ogrensin). Yalniz servisi olan sayfalarda."""
    if not getattr(sayfa, "services", None):
        return
    try:
        seviye = _seviye(ayarlar)
        anahtar = (kilitli, seviye)
        if getattr(sayfa, "_son_kilit_olayi", None) == anahtar:
            return
        sayfa._son_kilit_olayi = anahtar
        from core import olay_yolu as oy
        oy.yayinla(oy.KILIT_DEGISTI, {"kilitli": kilitli, "sebep": (durum or {}).get("sebep", ""), "seviye": seviye,
                                      "kalan_sn": int((durum or {}).get("kalan_sn") or 0)})
    except Exception as e:
        _hata_yaz("kilit olayi yayinlanamadi", e)


def mola_dugmesi_etkin_mi(molada, kilitli):
    """Mola dugmesinin (btn_mola) TEK kurali: mola / ihtiyac molasi surerken ya da program kilidi varken kapali,
    aksi halde acik. Dugmenin etkinligini baska hicbir kod yazmaz; hepsi mola_dugmesini_uygula'dan gecer."""
    return not molada and not kilitli


def _molada(sayfa):
    makine = getattr(sayfa, "_makine", None)
    if makine is None:
        return False
    try:
        return bool(makine.durum.dugmeler()["molada"])
    except Exception as e:
        _hata_yaz("mola durumu okunamadi", e)
        return False


def mola_dugmesini_uygula(sayfa):
    """btn_mola'yi iki girdiden (makinedeki mola durumu + son bilinen program kilidi) yeniden hesaplar.
    Cagri sirasindan bagimsizdir: ayni girdiler her zaman ayni sonucu verir."""
    btn = getattr(sayfa, "btn_mola", None)
    if btn is not None:
        btn.setEnabled(mola_dugmesi_etkin_mi(_molada(sayfa), bool(getattr(sayfa, "_mola_kilitli", False))))


def mola_dugmesini_guncelle(sayfa, ayarlar=None):
    """Program kilidini yeniden okur (sebep/kalan sure ipucu + kilit olayi), sonucu sayfada saklar ve dugmeyi
    mola_dugmesini_uygula ile ayarlar. Ihtiyac molasi dugmesine DOKUNMAZ. Ilk cagrida 10 sn'lik tazeleme
    zamanlayicisi kurulur."""
    try:
        if getattr(sayfa, "_program_kilit_zamanlayici", None) is None:
            t = QTimer(sayfa)
            t.setInterval(YENILEME_MS)
            t.timeout.connect(lambda: mola_dugmesini_guncelle(sayfa))
            t.start()
            sayfa._program_kilit_zamanlayici = t
        btn = getattr(sayfa, "btn_mola", None)
        if btn is None:
            return
        durum = kilit_durumu(sayfa, ayarlar)
        kilitli = bool(durum and durum["kilitli"])
        _kilit_olayi(sayfa, durum, kilitli, ayarlar)
        sayfa._mola_kilitli = kilitli
        if kilitli:
            if _uyarlanir(durum):
                ipucu_ayarla(btn, f"Mola kilitli \u00b7 {durum.get('sebep', '')} "
                               f"Kalan {_kalan_yaz(durum['kalan_sn'])}. {_hedef_satiri(durum)}")
            else:
                ipucu_ayarla(btn, f"Mola kilitli \u00b7 Program bitince a\u00e7\u0131l\u0131r. Kalan {_kalan_yaz(durum['kalan_sn'])}.")
        elif btn.toolTip().startswith("Mola kilitli"):
            btn.setToolTip("")
        mola_dugmesini_uygula(sayfa)
    except Exception as e:
        _hata_yaz("dugme guncellenemedi", e)
