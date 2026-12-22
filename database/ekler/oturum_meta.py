"""P4: oturum_meta tablosu (oturum basi niyet + oturum sonu ozeti; yalniz ekleme).

Kayit: database/ekler/__init__.py icinde
    from database.ekler.oturum_meta import SEMA as _OTURUM_META
    ek_sema_kaydet(_OTURUM_META)
"""

SEMA = """
CREATE TABLE IF NOT EXISTS oturum_meta(
    session_id INTEGER PRIMARY KEY,
    konu TEXT,
    hedef_dk INTEGER,
    eger_ise TEXT,
    odak_puani INTEGER,
    sonuc TEXT,
    yoksay INTEGER DEFAULT 0,
    olusturma_ts TEXT
);
"""
