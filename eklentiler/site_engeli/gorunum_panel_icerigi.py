"""Ders sirasinda rozet panelinin icerigi (saf veri; Qt'siz karar)."""
from .gorunum_ders_ortak import PANEL_EN_COK_SATIR, _guvenli, kadar


# ================================================================================= B2 · rozet paneli (spec-II 2)
def panel_icerigi(sunucu):
    """Panelin hali (saf veri; test edilebilir). Donus:
    {hal, isaret: dolu|bos|uyari, durum, satirlar: [{ad, cihaz, bekleyen}] | None, fazla: int, metin: str|None,
     sol: (metin, eylem)|None, sag: (metin, eylem)|None, soluk: bool, cihaz_sutunu: bool,
     blok: {etkin, acik, neden}|None (elle engel anahtari, spec-IV)}; eylem: 'kapat'|'ayarlar'."""
    d = _guvenli(sunucu.rozet_durumu, {}) or {}
    tur = d.get("tur", "kapali")
    kapatildi = bool(_guvenli(sunucu.ders_icin_kapatildi, False))
    acik = bool(_guvenli(sunucu.acik, True))
    ozet = _guvenli(sunucu.cihaz_ozeti, {}) or {}
    telefon_var = (ozet.get("telefon") or {}).get("durum", "hazir_degil") != "hazir_degil"
    gruplar = _guvenli(sunucu.grup_satirlari, []) or []
    elle = (_guvenli(sunucu.elle_durum, {}) if hasattr(sunucu, "elle_durum") else {}) or {}
    ders_var = any(n.get("kaynak") == "ders" for n in
                   ((_guvenli(sunucu.nedenler, []) if hasattr(sunucu, "nedenler") else []) or []))
    kapatma_turu = _guvenli(sunucu.kapatma_turu, None) if hasattr(sunucu, "kapatma_turu") else None

    etkin, bekleyen = [], []
    for g in gruplar:
        b = g.get("bekleyen") or {}
        if b.get("pc") or (telefon_var and b.get("telefon")):
            bekleyen.append({"ad": g["ad"], "cihaz": None, "bekleyen": True, "silindi": bool(g.get("silindi"))})
        elif g.get("pc") or (telefon_var and g.get("telefon")):
            cihaz = ("iki" if g.get("pc") and g.get("telefon") else "pc" if g.get("pc") else "telefon") \
                if telefon_var else None
            etkin.append({"ad": g["ad"], "cihaz": cihaz, "bekleyen": False})
    if tur == "engelli" and not acik:                # ana anahtar ders sirasinda kapatildi
        bekleyen.insert(0, {"ad": "Site engeli kullanılmayacak", "cihaz": None, "bekleyen": True, "silindi": False})
    tum = etkin + bekleyen
    satirlar, fazla = tum[:PANEL_EN_COK_SATIR], max(0, len(tum) - PANEL_EN_COK_SATIR)

    ayarlar = ("Ayarlar'da düzenle", "ayarlar")
    sonuc = {"satirlar": None, "fazla": 0, "metin": None, "sol": None, "sag": None, "soluk": False,
             "cihaz_sutunu": telefon_var}
    if tur == "sorun":
        sonuc.update(hal="sorun", isaret="uyari", durum="Engel şu an çalışmıyor",
                     metin="Yardımcıdan yanıt gelmedi. Sayacın etkilenmez; biraz sonra kendiliğinden yeniden denenir.",
                     sol=("Ayarlar'da ayrıntı", "ayarlar"))
    elif tur == "kurulu_degil":
        sonuc.update(hal="kurulu_degil", isaret="bos", durum="Kapalı · yardımcı kurulu değil",
                     metin="Bilgisayardaki engel için küçük bir yardımcı gerekir. Bir kez kurulur, sonra her derste "
                           "kendiliğinden çalışır.",
                     sol=("Ayarlar'da kur", "ayarlar"))
    elif tur == "takvim":                            # saatli engel: pencere bitince kendiliginden kalkar (kapatilmaz)
        bitis = d.get("bitis")
        sonuc.update(hal="takvim", isaret="dolu", durum=f"Bilgisayarda {d.get('sayi', 0)} site engelli · saatli engel"
                     + (f", {kadar(bitis)}" if bitis else ""), metin=d.get("metin"),
                     satirlar=satirlar, fazla=fazla, sag=ayarlar)
    elif kapatildi:
        sonuc.update(hal="kapatildi", isaret="bos", durum="Bu ders için kapalı · ders bitince yeniden açılır",
                     satirlar=satirlar, fazla=fazla, sag=ayarlar, soluk=True)
    elif tur == "elle":                              # yalniz dersten bagimsiz engel; anahtarla hemen kapanir
        bitis = d.get("bitis") or elle.get("bitis")
        sonuc.update(hal="elle", isaret="dolu", durum=f"Bilgisayarda {d.get('sayi', 0)} site engelli · "
                     + (kadar(bitis) if bitis else "sen kapatana kadar"),
                     satirlar=satirlar, fazla=fazla, sag=ayarlar)
    elif tur == "engelli":
        bitis = d.get("bitis")
        if elle.get("aktif"):                        # ders + elle: daha genis olan (ders bitisi bilinmiyorsa yazilmaz)
            ebitis = elle.get("bitis")
            bitis = None if not ebitis else (max(bitis, ebitis) if bitis else None)
            sure = kadar(bitis) if bitis else ("sen kapatana kadar" if not ebitis else None)
        else:
            sure = kadar(bitis) if bitis else None
        durum = f"Bilgisayarda {d.get('sayi', 0)} site engelli" + (f" · {sure}" if sure else "")
        sol = "Engeli kapat…" if kapatma_turu == "elle" else "Bu ders için engeli kapat…"
        sonuc.update(hal="engelli", isaret="dolu", durum=durum, satirlar=satirlar, fazla=fazla,
                     sol=(sol, "kapat"), sag=ayarlar)
    elif not acik:
        sonuc.update(hal="kapali", isaret="bos", durum="Site engeli kullanılmıyor", sag=ayarlar)
    elif not any(not g.get("silindi") for g in gruplar):
        sonuc.update(hal="bos", isaret="bos", durum="Listede site yok",
                     metin="Ders sırasında engellenmesini istediğin siteleri Ayarlar'da ekleyebilirsin.",
                     sol=("Ayarlar'da site ekle", "ayarlar"))
    elif not etkin:                                  # liste dolu ama bilgisayar icin secili site yok
        sonuc.update(hal="pc_bos", isaret="bos", durum="Bilgisayar için seçili site yok", sag=ayarlar)
    else:
        n = (ozet.get("pc") or {}).get("sayi", len(etkin))
        sonuc.update(hal="ders_yok", isaret="bos", durum=f"Ders başlayınca {n} site engellenir",
                     satirlar=satirlar, fazla=fazla, sag=ayarlar)
    sonuc["blok"] = _blok(sunucu, sonuc["hal"], elle, ders_var)
    return sonuc


BLOK_NEDENLERI = {                                   # spec-IV 6: devre disi anahtarin altindaki tek satir
    "kurulu_degil": "Başlatmak için önce yardımcıyı kur.",
    "bos": "Listede bilgisayarda engellenecek site yok.",
    "pc_bos": "Listede bilgisayarda engellenecek site yok.",
    "kapali": "Site engeli kullanılmıyor.",
    "sorun": "Yardımcı yanıt verince başlatabilirsin.",
}


def _blok(sunucu, hal, elle, ders_var):
    """Elle engel anahtari: None (gizli: API yok ya da ders suruyor ve elle engel yok) | {etkin, acik, neden}.
    Ders + elle birlikteyken anahtar acik gorunur: elle_durdur yalniz elle engeli kapatir, ders engeli surer."""
    if not hasattr(sunucu, "elle_baslat"):
        return None
    if elle.get("aktif"):
        return {"etkin": True, "acik": True, "neden": None}
    if ders_var:
        return None
    if hal in BLOK_NEDENLERI:
        return {"etkin": False, "acik": False, "neden": BLOK_NEDENLERI[hal]}
    if hal != "ders_yok":
        return None
    ok, neden = _guvenli(getattr(sunucu, "elle_baslatilabilir", lambda: (True, "")), (True, "")) or (True, "")
    return {"etkin": bool(ok), "acik": False, "neden": None if ok else neden}
