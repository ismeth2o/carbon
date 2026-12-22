"""P9: hafta_ozeti tablosu (Haftam sayfasinda onaylanan gelecek hafta hedefi; yalniz ekleme).

hafta_baslangic: haftanin pazartesisi (YYYY-AA-GG). secilen_hedef_dk: o haftanin gunluk hedefi icin ust sinir (dk).
"not": isteğe bağlı kisisel not (Haftam sayfasinda gosterilmez). "not" SQL anahtar kelimesi oldugundan tirnakli yazilir.
"""

SEMA = """
CREATE TABLE IF NOT EXISTS hafta_ozeti(
    hafta_baslangic TEXT PRIMARY KEY,
    secilen_hedef_dk INTEGER NOT NULL,
    "not" TEXT,
    ts TEXT
) WITHOUT ROWID;
"""
