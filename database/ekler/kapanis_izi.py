"""Kapanis izi: uygulama engel surerken kapanirsa sonraki acilista iz kalsin.

Yalniz ekleme: iki yeni tablo.
- kapanis_izi_durum: tek satir (id=1). temiz: son kapanis normal mi; son_canli: en son "uygulama calisiyor" ani
  (epoch sn, ~60 sn'de bir); engeller: o an suren engeller (JSON ["oyun", "saatli", ...]).
- kapanis_kaydi: engel surerken kapanmalar (en cok 50 satir). nasil: 'cikis' (Cikis ile) | 'beklenmedik'
  (Gorev Yoneticisi, cokme, elektrik). Mantik core/kapanis_izi.py'de.
"""

SEMA = """
CREATE TABLE IF NOT EXISTS kapanis_izi_durum(
    id INTEGER PRIMARY KEY CHECK (id = 1),
    temiz INTEGER NOT NULL,
    acilis_an INTEGER NOT NULL,
    son_canli INTEGER NOT NULL,
    engeller TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS kapanis_kaydi(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kapanis_an INTEGER NOT NULL,
    acilis_an INTEGER NOT NULL,
    kapali_sn INTEGER NOT NULL,
    engeller TEXT NOT NULL,
    nasil TEXT NOT NULL,
    olusturma TEXT NOT NULL);
"""
