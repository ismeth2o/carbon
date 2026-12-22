"""Kalici saat "yuksek su" degerleri: anahtar basina simdiye dek gorulen en buyuk guvenilir an.

Yalniz ekleme: yeni tablo. Saatli engel (services/takvim_engel_servisi.py) gevsetme anini en az bu degerden hesaplar;
saat geri alinip uygulama yeniden acilsa da "yarindan itibaren" gercekte gorulmus en gec gunun ertesine duser.
deger: epoch sn (yalniz artar); guncelleme: ISO metin (bilgi icin).
"""

SEMA = """
CREATE TABLE IF NOT EXISTS saat_yuksek_su(
    anahtar TEXT PRIMARY KEY,
    deger INTEGER NOT NULL,
    guncelleme TEXT NOT NULL);
"""
