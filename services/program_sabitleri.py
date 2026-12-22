"""Program sabitleri: gun / ay adlari, seviyeler, sinirlar ve kullaniciya gorunen metinler."""


GUN_ADLARI = ["Pazartesi", "Sal\u0131", "\u00c7ar\u015famba", "Per\u015fembe", "Cuma", "Cumartesi", "Pazar"]
IPTAL_SEBEPLERI = ["Hastal\u0131k", "S\u0131nav", "Plan de\u011fi\u015fti", "Di\u011fer"]
# saat geri alinmis gorunurken gun iptali (PC ve telefon ayni metin)
M_IPTAL_SAAT_GERIDE = "Bilgisayar saati geride g\u00f6r\u00fcn\u00fcyor; saat d\u00fczelince yeniden dene."
GUNLUK_AZAMI_DK = 24 * 60
# (anahtar, gorunen ad, uygulandi_mi) - kayitli anahtarlar (hafif/orta/siki) degismez, yalniz gorunen ad
ZORLAMA_SEVIYELERI = [("hafif", "D\u00fc\u015f\u00fck", True), ("orta", "Orta", True), ("siki", "Y\u00fcksek", True)]
VARSAYILAN_SEVIYE = "orta"
# Yuksek (siki) seviye: her dersin hedefi bu oran kadar asilmadan normal mola acilmaz (hedef * (1 + oran)).
YUKSEK_EK_ORAN = 0.20
SEVIYE_ACIKLAMALARI = {
    "hafif": "D\u00fc\u015f\u00fck: Mola kilitlenmez; program bitmediyse mola \u00f6ncesi yaln\u0131zca uyar\u0131 g\u00f6sterilir.",
    "orta": "Orta: Program bitene kadar normal mola kilitli kal\u0131r.",
    "siki": f"Y\u00fcksek: Normal mola, her dersin hedefi %{int(YUKSEK_EK_ORAN * 100)} a\u015f\u0131lana kadar kilitli kal\u0131r.",
}
# P3: hedef.mod = 'uyarlanir' iken kilit bugunku (gercekci) hedefe baglidir
SEVIYE_ACIKLAMALARI_UYARLANIR = {
    "hafif": "D\u00fc\u015f\u00fck: Mola kilitlenmez; bug\u00fcnk\u00fc hedef bitmediyse mola \u00f6ncesi yaln\u0131zca uyar\u0131 g\u00f6sterilir.",
    "orta": "Orta: Bug\u00fcnk\u00fc hedefin toplam\u0131 bitince mola a\u00e7\u0131l\u0131r.",
    "siki": f"Y\u00fcksek: Her dersin hedefi %{int(YUKSEK_EK_ORAN * 100)} fazlas\u0131yla bitince a\u00e7\u0131l\u0131r.",
}
# Uyarlanir modda kilit sebepleri (Orta/Dusuk toplam bazli, Yuksek ders bazli)
SEBEP_TOPLAM = "Bug\u00fcnk\u00fc hedefin toplam\u0131 bitince a\u00e7\u0131l\u0131r."
SEBEP_DERS_BAZLI = f"Her dersin hedefi %{int(YUKSEK_EK_ORAN * 100)} fazlas\u0131yla bitince a\u00e7\u0131l\u0131r."
ISARET_DERS_ID = 0      # bos surum / bos gun isareti (gercek ders id'leri 1'den baslar)
AY_ADLARI = ["Ocak", "\u015eubat", "Mart", "Nisan", "May\u0131s", "Haziran", "Temmuz", "A\u011fustos", "Eyl\u00fcl", "Ekim",
             "Kas\u0131m", "Aral\u0131k"]
M_ITIBAREN_BUGUN = ("Bug\u00fcn\u00fcn hedefleri d\u00fc\u015f\u00fcr\u00fclmedi; yeni plan yar\u0131ndan itibaren ge\u00e7erli.\n"
                    "Bug\u00fcn\u00fc d\u00fc\u015f\u00fcrmek i\u00e7in \u201cSadece bu hafta\u201d veya \u201cBug\u00fcn\u00fc iptal et\u201d se\u00e7ene\u011fini kullan.")
