"""Durum API: anahtar kumeleri, izin adlari ve sinirlar (core/durum_api.DurumAPI)."""


SURUM = 1
ANAHTARLAR = ("surum", "tarih", "hedef", "seviye", "kilit", "mod", "aktif_ders", "niyet", "seri", "son_7_gun",
              "son_14_gun", "ders_dengesi", "son_kapanis")
HEDEF_ANAHTARLARI = ("hedef_dk", "etkin_dk", "plan_dk", "yapilan_dk", "kalan_dk", "yuzde", "cekirdek_dk",
                     "cekirdek_tuttu", "tamam", "mod")
KILIT_ANAHTARLARI = ("kilitli", "uyari", "sebep", "kalan_sn")
SERI_ANAHTARLARI = ("gun", "bugun_tuttu", "dondurma_kullanildi")
DONEM_ANAHTARLARI = ("gun_sayisi", "toplam_dk", "aktif_gun", "ortalama_dk", "gunler")
KAPANIS_ANAHTARLARI = ("tarih", "ruh_hali", "kotu_gun", "yarin_hedef_dk", "notlar")
NOT_ANAHTARLARI = ("ogrenilen", "yarim_kalan", "zorluk", "yarin_plani", "genel")
KISISEL_NOTLAR = "kisisel_notlar"
PROGRAM_YAZMA = "program_yazma"          # telefondan haftalik program duzenleme (program_duzenle)
SITE_ENGELLEME = "site_engelleme"        # site engeli eklentisi (saatli engeli PC'den duzenler)
EN_FAZLA_GUN = 60
GECMIS_EN_FAZLA_GUN = 120           # gecmis_gunleri: tek cagrida en fazla verili gun (telefon /v2/gecmis)
SERI_UST_GUN = 3650                 # /v2/durum seri.gun ust siniri (telefon dogrulamasiyla ayni)
_AKTIF_DURUM = {"calisma": "calisiyor", "duraklama": "duraklatildi", "mola": "mola", "ihtiyac": "mola", "asim": "mola"}
_MODLAR = {"BOS": "bos", "CALISMA": "calisma", "DURAKLAMA": "duraklama", "MOLA": "mola", "IHTIYAC": "ihtiyac",
           "ASIM": "asim"}
