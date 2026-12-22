"""Koc onerileri (2026-12-03): oturum ek bilgisi, deneme sonuclari ve ders serileri (yalniz ekleme).

Kayit: database/ekler/__init__.py icinde
    from database.ekler.calisma_verisi import SEMA as _CALISMA_VERISI
    ek_sema_kaydet(_CALISMA_VERISI)

oturum_sonuc_ek: oturum sonunda istege bagli girilen yarim kalma nedeni (hazir secenek kodu), cozulen soru ve dogru
                 sayisi. oturum_meta'ya ALTER yapilmaz; ayri tablo.
deneme / deneme_ders: deneme sinavi sonucu (tarih, tur TYT/AYT, ders bazinda dogru/yanlis). Net hesaplanir, saklanmaz.
ders_serisi / ders_serisi_oge: derse bagli takip edilen program (gun ya da video serisi) ve (varsa) video basliklari.
AUTOINCREMENT kullanilmaz (sqlite_sequence nesnesi uretmesin); metin anahtarli tablolar WITHOUT ROWID.
"""

SEMA = """
CREATE TABLE IF NOT EXISTS oturum_sonuc_ek(
    session_id INTEGER PRIMARY KEY,
    yarim_neden TEXT,
    soru INTEGER,
    dogru INTEGER,
    olusturma_ts TEXT
);
CREATE TABLE IF NOT EXISTS deneme(
    id INTEGER PRIMARY KEY,
    tarih TEXT NOT NULL,
    tur TEXT NOT NULL,
    ad TEXT,
    olusturma_ts TEXT
);
CREATE TABLE IF NOT EXISTS deneme_ders(
    deneme_id INTEGER NOT NULL,
    ders TEXT NOT NULL,
    dogru INTEGER NOT NULL DEFAULT 0,
    yanlis INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(deneme_id, ders)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ders_serisi(
    id INTEGER PRIMARY KEY,
    ders_id INTEGER,
    ad TEXT NOT NULL,
    link TEXT,
    birim TEXT NOT NULL DEFAULT 'gun',
    toplam INTEGER NOT NULL,
    baslangic TEXT,
    son_tamamlanan INTEGER NOT NULL DEFAULT 0,
    son_tamamlama_ts TEXT,
    aktif INTEGER NOT NULL DEFAULT 1,
    olusturma_ts TEXT
);
CREATE TABLE IF NOT EXISTS ders_serisi_oge(
    seri_id INTEGER NOT NULL,
    sira INTEGER NOT NULL,
    baslik TEXT,
    video_id TEXT,
    PRIMARY KEY(seri_id, sira)
) WITHOUT ROWID;
"""
