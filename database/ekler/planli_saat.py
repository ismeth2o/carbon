"""Planli saatler (2026-12-11): haftanin gunlerine ders + saat araligi bloklari (orn. Pazartesi 15:00-16:00 Matematik).

Yalniz ekleme: yeni tablo, mevcut tablolara dokunulmaz (eski, kullanilmayan `schedules` tablosu da oldugu gibi kalir).
Surumlu, program_sablon kalibiyla: bir gunun (gun 0-6) bloklari `gecerli_baslangic` tarihinden itibaren gecerlidir;
tarih D'nin bloklari = D.weekday() gunu icin D'den onceki/esit EN YENI surum. Bos surum isareti: ders_id = 0.
baslangic / bitis: 'SS:DD' (gun icinde; gece yarisini asmaz). Kurallar services/planli_saat_servisi.py'de.
"""

SEMA = """
CREATE TABLE IF NOT EXISTS planli_saat(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    gun INTEGER NOT NULL CHECK(gun BETWEEN 0 AND 6),
    ders_id INTEGER NOT NULL,
    baslangic TEXT NOT NULL,
    bitis TEXT NOT NULL,
    gecerli_baslangic TEXT NOT NULL,
    olusturma_zamani TEXT NOT NULL,
    UNIQUE(gecerli_baslangic, gun, baslangic));
CREATE INDEX IF NOT EXISTS idx_planli_saat_gun ON planli_saat(gun, gecerli_baslangic);
"""
