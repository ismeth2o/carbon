"""P5: gun_ozeti (ruh hali, kotu gun, yarinin kucultulmus hedef onerisi) ve oturum_notu (oturum sonu kisa notu).

Yalniz ekleme. Kayit: database/ekler/__init__.py icinde
    from database.ekler.gun_ozeti import SEMA as _GUN_OZETI
    ek_sema_kaydet(_GUN_OZETI)
"""

SEMA = """
CREATE TABLE IF NOT EXISTS gun_ozeti(
    tarih TEXT PRIMARY KEY,
    ruh_hali INTEGER,
    kotu_gun INTEGER NOT NULL DEFAULT 0,
    yarin_hedef_dk INTEGER,
    kapanis_ts TEXT,
    olusturma_ts TEXT
);
CREATE TABLE IF NOT EXISTS oturum_notu(
    session_id INTEGER PRIMARY KEY,
    not_metni TEXT NOT NULL,
    olusturma_ts TEXT
);
"""
