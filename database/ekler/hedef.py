"""P3: gercekci (uyarlanir) hedef + cekirdek hedef + seri tablolari (yalniz ekleme).

Kayit: database/ekler/__init__.py icinde
    from database.ekler.hedef import SEMA as _HEDEF
    ek_sema_kaydet(_HEDEF)

seri_kaydi: biten her mantiksal gun icin cekirdek tutuldu mu / haftalik dondurma hakki kullanildi mi.
hedef_gecmisi: o gunun etkin hedefi (gun icinde ziplamasin diye ilk hesaplamada yazilir), plan toplami,
               kullanici "hedefi kucult" dediyse kucultulmus deger (NULL = kucultulmedi).
hedef_elle_gun: hedef.mod='elle' iken yazilan/esitlenen gunler; uyarlanir modun kademeli artis/dusus referansina girmez.
borc_gun_hedefi: 'plan' modunda plansiz gunun borc hesabinda kullanilan genel hedef (work.daily_goal_minutes), gunun ilk
               devrinde yazilir. Sonradan yeniden hesaplama (telefon esitlemesi gecmis gune oturum ekler) o gunun
               hedefini kullanir, bugunku ayari degil (services/debt_service).
WITHOUT ROWID: metin birincil anahtar ayri bir sqlite_autoindex_* nesnesi uretmez (sema uyum testi yalniz
database/ekler'de adi gecen yeni nesnelere izin verir).
"""

SEMA = """
CREATE TABLE IF NOT EXISTS seri_kaydi(
    tarih TEXT PRIMARY KEY,
    cekirdek_tuttu INTEGER NOT NULL DEFAULT 0,
    donduruldu INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hedef_gecmisi(
    tarih TEXT PRIMARY KEY,
    etkin_dk INTEGER NOT NULL,
    plan_dk INTEGER NOT NULL DEFAULT 0,
    kucultuldu_dk INTEGER NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hedef_elle_gun(
    tarih TEXT PRIMARY KEY
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS borc_gun_hedefi(
    tarih TEXT PRIMARY KEY,
    genel_dk INTEGER NOT NULL
) WITHOUT ROWID;
"""
