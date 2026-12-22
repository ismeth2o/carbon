"""aktif_durum: ana sayfanin oturum/mola durumunu kapanip acilmaya karsi saklayan TEK satirlik tablo (P1).

Yalniz ekleme: CREATE TABLE IF NOT EXISTS; mevcut tablolara dokunmaz. Her mod gecisinde ve calisirken periyodik olarak
yazilir (guncelleme_ts = son canli an); BOS'a donulunce (bekleyen iade yoksa) satir silinir.
Zaman alanlari ISO 8601 metin (saat dilimli).
"""
from datetime import datetime, timezone

SEMA = """CREATE TABLE IF NOT EXISTS aktif_durum(
    id INTEGER PRIMARY KEY CHECK(id = 1),
    mod TEXT NOT NULL,
    ders_id INTEGER,
    oturum_id INTEGER,
    bitis_ts TEXT,
    planlanan_sn INTEGER NOT NULL DEFAULT 0,
    ihtiyac_kaydi INTEGER,
    bekleyen_iade INTEGER NOT NULL DEFAULT 0,
    guncelleme_ts TEXT NOT NULL,
    asim_anahtar_ts TEXT,
    calisma_siniri_ts TEXT,
    bekleyen_ceza TEXT
);"""

ALANLAR = ("mod", "ders_id", "oturum_id", "bitis_ts", "planlanan_sn", "ihtiyac_kaydi", "bekleyen_iade",
           "guncelleme_ts", "asim_anahtar_ts", "calisma_siniri_ts", "bekleyen_ceza")
ZAMAN_ALANLARI = ("bitis_ts", "guncelleme_ts", "asim_anahtar_ts", "calisma_siniri_ts")
# Sonradan eklenen kolonlar (eski tablolara surumlu gocler ekler, database/migrations; goc gormemis el yapimi tablolar
# icin _hazirla da ekler):
# - asim_anahtar_ts: asimin ASIL mola bitisi; ceza anahtari ona baglidir (sinirlanan bitis_ts degil).
# - calisma_siniri_ts: calisirken acik 'work' olayinin guvenilir 'simdi'si (olay baslangici + monotonik gecen sure).
#   Yeniden acilista olay bundan sonra kapatilmaz: saat kapanmadan once ileri kaydirildiysa guncelleme_ts gelecekte
#   kalsa da calisma sismez.
# - bekleyen_ceza: yazilamamis asim cezalari (JSON liste: {"ders_id", "sn", "anahtar"}); sonraki olayda yeniden denenir.
SONRADAN_EKLENEN = ("asim_anahtar_ts", "calisma_siniri_ts", "bekleyen_ceza")


def epoch_iso(sn):
    """epoch -> ISO metni, uygulamanin TEK saat dilimiyle (+03, core.gun.TR; OS dilimine bagli degil).
    Aware UTC'den cevrilir (Windows: saf tarihte 1970 yakini OSError)."""
    from core.gun import TR
    return None if sn is None else datetime.fromtimestamp(float(sn), tz=timezone.utc).astimezone(TR).isoformat()


def iso_epoch(metin):
    if not metin:
        return None
    try:
        return datetime.fromisoformat(str(metin)).timestamp()
    except Exception:
        return None


class AktifDurumDeposu:
    """oku()/yaz() epoch saniye ile calisir; DB'de ISO metin tutulur."""
    def __init__(self, db):
        self.db = db
        self._hazir = False

    def _hazirla(self):
        if not self._hazir:
            c = self.db.conn
            c.execute(SEMA)                     # migrate calismamis eski DB icin de guvenli
            var = {r[1] for r in c.execute("PRAGMA table_info(aktif_durum)")}
            for kolon in SONRADAN_EKLENEN:
                if kolon not in var:
                    c.execute(f"ALTER TABLE aktif_durum ADD COLUMN {kolon} TEXT")
            self._hazir = True

    def oku(self):
        self._hazirla()
        r = self.db.conn.execute(f"SELECT {', '.join(ALANLAR)} FROM aktif_durum WHERE id = 1").fetchone()
        if not r:
            return None
        kayit = dict(zip(ALANLAR, tuple(r)))
        for a in ZAMAN_ALANLARI:
            kayit[a] = iso_epoch(kayit[a])
        return kayit

    def yaz(self, kayit):
        self._hazirla()
        degerler = {a: kayit.get(a) for a in ALANLAR}
        for a in ZAMAN_ALANLARI:
            degerler[a] = epoch_iso(degerler[a])
        degerler["bekleyen_iade"] = int(degerler["bekleyen_iade"] or 0)
        degerler["planlanan_sn"] = int(degerler["planlanan_sn"] or 0)
        self.db.conn.execute(
            f"INSERT OR REPLACE INTO aktif_durum(id, {', '.join(ALANLAR)}) VALUES (1, {', '.join('?' * len(ALANLAR))})",
            [degerler[a] for a in ALANLAR])
        self.db.conn.commit()

    def temizle(self):
        self._hazirla()
        self.db.conn.execute("DELETE FROM aktif_durum WHERE id = 1")
        self.db.conn.commit()
