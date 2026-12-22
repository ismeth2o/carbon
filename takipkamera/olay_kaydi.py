"""Kamera olaylarini derslik.db'deki camera_events tablosuna yazar (OpenCV/MediaPipe istemez).

denetci.py (ayri alt surec) cagirir; services/kamera_koprusu.py okur. Ayri dosyadir ki yazma kurali ve gecmis
satirlarin duzeltilmesi kamera kutuphaneleri kurulu olmayan makinede de sinanabilsin.

Kurallar:
- Ikinci konumsal arguman MESAJDIR (kamera sureci dersi bilmez; course_id yalniz anahtar sozcukle verilebilir).
  Eskiden ikinci konumsal arguman course_id idi ve denetci.py'deki tum cagrilar mesaji course_id sutununa yaziyordu.
- ts, uygulamanin geri kalaniyla ayni bicimde +03 ISO metnidir ("2026-12-10T12:00:00+03:00"); eskiden SQLite'in
  datetime('now') ciktisi (UTC, dilimsiz) yaziliyordu.
"""
import os
import sqlite3
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))

# --no-olay ile kapatilir (ornegin gercek derslik.db'ye dokunmamasi gereken denemeler icin).
OLAY_YAZ = True


def olay_zamani(simdi=None):
    """Olay zamani metni: +03, saniye hassasiyetinde, dilimli ISO (Clock.now_iso ile ayni bicim)."""
    an = simdi if simdi is not None else datetime.now(timezone.utc)
    if an.tzinfo is None:
        an = an.replace(tzinfo=timezone.utc)
    return an.astimezone(TR).replace(microsecond=0).isoformat()


def varsayilan_db_yolu():
    """Proje kokundeki derslik.db (uygulama da orada acar: app/main.py)."""
    kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    yol = os.path.join(kok, "derslik.db")
    return yol if os.path.exists(yol) else "derslik.db"


def write_camera_event(event_type, message=None, *, course_id=None, db_path=None, simdi=None):
    """Kamera olayini DB'ye yaz. Donus: yazildi mi."""
    if not OLAY_YAZ:
        return False
    if course_id is not None and (isinstance(course_id, bool) or not isinstance(course_id, int)):
        raise TypeError("course_id bir ders kimligi (int) olmali; mesaj icin ikinci argumani kullan")
    try:
        conn = sqlite3.connect(db_path or varsayilan_db_yolu())
        try:
            conn.execute("INSERT INTO camera_events (event_type, course_id, message, ts) VALUES (?, ?, ?, ?)",
                         (event_type, course_id, message, olay_zamani(simdi)))
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception as e:                      # noqa: BLE001  (kamera dongusu DB hatasiyla durmaz)
        print(f"[camera_event] DB yazma hatasi: {e}")
        return False


def eski_satirlari_duzelt(conn):
    """Eski surumun yanlis yazdigi satirlari bir kez duzeltir (tekrar calismasi zararsizdir):
    - course_id sutununa dusmus mesaj metni message'a tasinir, course_id NULL olur;
    - datetime('now') bicimli UTC zaman ("YYYY-MM-DD HH:MM:SS", dilimsiz) +03 ISO'ya cevrilir.
    Donus: duzeltilen satir sayisi."""
    try:
        satirlar = conn.execute(
            "SELECT id, course_id, message, ts FROM camera_events "
            "WHERE typeof(course_id) = 'text' OR (length(ts) = 19 AND substr(ts, 11, 1) = ' ')").fetchall()
    except sqlite3.Error:
        return 0                                # tablo yok (bos/eski veritabani): yapacak is yok
    sayi = 0
    for sid, cid, mesaj, ts in satirlar:
        yeni_cid, yeni_mesaj, yeni_ts = cid, mesaj, ts
        if isinstance(cid, str):
            yeni_cid = None
            yeni_mesaj = mesaj if mesaj else cid
        if isinstance(ts, str) and len(ts) == 19 and ts[10] == " ":
            try:
                yeni_ts = olay_zamani(datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc))
            except ValueError:
                pass
        if (yeni_cid, yeni_mesaj, yeni_ts) != (cid, mesaj, ts):
            conn.execute("UPDATE camera_events SET course_id = ?, message = ?, ts = ? WHERE id = ?",
                         (yeni_cid, yeni_mesaj, yeni_ts, sid))
            sayi += 1
    if sayi:
        conn.commit()
    return sayi
