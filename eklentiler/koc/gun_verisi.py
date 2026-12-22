"""Koc eklentisi: bir mantiksal gunun salt okunur ozeti (hem Koc baglami hem Beyin koprusu kullanir).

Veri ARTIK dogrudan veritabanindan degil, cekirdegin `DurumAPI` metotlarindan gelir (gun_ozeti_detay, kapanis_izi):
- Eklenti ham `services`/db'ye erismez; izin denetimi API'dedir.
- Serbest/kisisel metinler (oturum konusu, kapanis metinleri, gunluk not, oturum notu) yalniz `kisisel_notlar` izni
  onayliysa API'den gelir; izin yoksa kapanis yalniz sayilardan olusur.
"""


def topla(durum_api, gun=None):
    """Gunun ozeti (bkz. DurumAPI.gun_ozeti_detay). Donus anahtarlari: tarih, hedef (yalniz bugun icin), seri, yapilan_dk,
    dersler, oturumlar, oturum_sayisi, blok_sayisi, odak_ort, mola, ceza, kapanis, notlar (yalniz izinle)."""
    return durum_api.gun_ozeti_detay(gun)


def son_kapanis_izi(durum_api):
    """(tarih, kapanis_ts) son kapanis kaydi; yoksa None. Kapanis yapildi mi diye yoklamak icin."""
    return durum_api.kapanis_izi()
