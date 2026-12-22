"""Saatli engel gunluk acil hakki (Asama 3, fikir 2): acil hakkin kullanildigi takvim gunleri.

Yalniz ekleme: yeni tablo. Bir satir = bir kullanilan gun (UNIQUE kapsam + gun: ayni gun ikinci kez yazilamaz, yaris
durumunda da). gun: 'YYYY-MM-DD' (+03:00 takvim gunu); an: kullanim ani (guvenli ust saat, epoch sn; bir "yuksek su"
olarak da okunur); kaynak: 'pc' | 'telefon'; yandi: 1 = gelecege yazilmis kayit (saat geri alinmis): kullanilmis
sayilir ama pencereleri durdurmaz. Kurallar services/takvim_engel_servisi.py'de.
"""

SEMA = """
CREATE TABLE IF NOT EXISTS takvim_acil(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kapsam TEXT NOT NULL DEFAULT 'site',
    gun TEXT NOT NULL,
    an INTEGER NOT NULL,
    kaynak TEXT NOT NULL,
    olusturma TEXT NOT NULL,
    yandi INTEGER NOT NULL DEFAULT 0,
    UNIQUE(kapsam, gun));
"""
