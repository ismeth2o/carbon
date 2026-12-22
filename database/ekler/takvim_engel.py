"""Saatli engel (2026-12-12): haftanin gunlerine saat pencereleri; pencere icinde site engeli kendiliginden acilir.

Yalniz ekleme: yeni tablo. Surumlu: bir satir = bir surum; `gecerli_baslangic` (ISO, +03:00) anindan itibaren gecerli
takvim `pencereler` (JSON [[gun, bas_dk, bit_dk], ...]; gun 0 = Pazartesi). Kesinlik kurallari (azaltma ertelenir,
artirma hemen) services/takvim_engel_servisi.py'de. kapsam: 'site' (ileride baska engeller icin).
"""

SEMA = """
CREATE TABLE IF NOT EXISTS takvim_engel(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kapsam TEXT NOT NULL DEFAULT 'site',
    gecerli_baslangic TEXT NOT NULL,
    pencereler TEXT NOT NULL,
    olusturma_zamani TEXT NOT NULL,
    UNIQUE(kapsam, gecerli_baslangic));
"""
