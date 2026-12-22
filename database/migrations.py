"""Sema kurulumu ve surumlu gocler.

1) Her acilista: SCHEMA_SQL ve database/ekler altindaki ek semalar (yalniz CREATE ... IF NOT EXISTS; mevcut tablo ve
   veriye dokunmaz).
2) Surumlu gocler: veritabaninin `PRAGMA user_version` degeri GOCLER listesindeki her adimdan kucukse adim SIRAYLA
   uygulanir ve surum o adima yazilir (adim + surum ayni islemde). Adimlar yalniz ileri gider ve tekrar calissa da
   zararsizdir (eksik kolonu ekler, olani atlar). Uygulamadan YENI bir surumun yazdigi veritabanina (user_version >
   SCHEMA_VERSION) dokunulmaz. Gercek derslik.db'de schema_migrations tablosu yoktur; surum SQLite'in kendi
   basligindaki user_version alaninda tutulur.

Yeni bir sema degisikligi: GOCLER'e (n, fonksiyon) ekle, database/schema.SCHEMA_VERSION = n yap.
"""
from database.schema import SCHEMA_SQL, SCHEMA_VERSION
from database.ekler import EK_SEMALAR


def _tablo_var(conn, tablo):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tablo,)).fetchone() is not None


def _kolon_ekle(conn, tablo, kolon, ddl):
    """Tablo varsa ve kolon yoksa ekler (eski veritabanlari). -> eklendi mi"""
    if not _tablo_var(conn, tablo):
        return False
    if kolon in {r[1] for r in conn.execute(f"PRAGMA table_info({tablo})")}:
        return False
    conn.execute(f"ALTER TABLE {tablo} ADD COLUMN {kolon} {ddl}")
    return True


def _g2_eksik_kolonlar(conn):
    """Eski derslik.db'lerde CREATE IF NOT EXISTS'in ekleyemedigi kolonlar: ceza raporu (penalties) ve oturum
    yoksay isareti (oturum_meta.yoksay). Calisma aninda kolon yoklayan kodlar (penalty_service, yoksay_kosulu) bu
    gocten sonra her zaman tam semayi gorur; yoklama yalniz gocsuz acilmis (testlerdeki el yapimi) tablolar icin kalir."""
    for kolon, ddl in (("ts", "TEXT NOT NULL DEFAULT ''"), ("penalty_seconds", "INTEGER NOT NULL DEFAULT 0"),
                       ("unauthorized_seconds", "INTEGER NOT NULL DEFAULT 0"), ("multiplier", "REAL NOT NULL DEFAULT 1.0"),
                       ("deducted_seconds", "INTEGER NOT NULL DEFAULT 0"), ("debt_seconds", "INTEGER NOT NULL DEFAULT 0"),
                       ("ref_event_id", "TEXT")):
        _kolon_ekle(conn, "penalties", kolon, ddl)
    _kolon_ekle(conn, "oturum_meta", "yoksay", "INTEGER DEFAULT 0")


# Surum 3: sik sorgulanan kolonlara indeks + aktif_durum.asim_anahtar_ts.
G3_INDEKSLER = (
    ("idx_timeline_session", "timeline_events(session_id)"),        # her saniye compute_net_seconds / acik olay
    ("idx_break_movements_ref", "break_movements(ref_id)"),          # odul geri alma, ceza tekrar denetimi
    ("idx_break_movements_ts", "break_movements(ts)"),               # gun ozetleri (Gunluk, Takvim, ana sayfa)
    ("idx_work_sessions_started", "work_sessions(started_at)"),      # tum gun sorgulari
)


def _g3_indeksler_ve_asim_anahtari(conn):
    for ad, hedef in G3_INDEKSLER:
        tablo = hedef.split("(", 1)[0]
        if _tablo_var(conn, tablo):
            conn.execute(f"CREATE INDEX IF NOT EXISTS {ad} ON {hedef}")
    _kolon_ekle(conn, "aktif_durum", "asim_anahtar_ts", "TEXT")


def _g4_aktif_durum_kolonlari(conn):
    """Surum 4: aktif_durum.calisma_siniri_ts (yeniden acilista calisma olayinin guvenilir bitis siniri) ve
    aktif_durum.bekleyen_ceza (yazilamamis asim cezalari, yeniden denenir)."""
    _kolon_ekle(conn, "aktif_durum", "calisma_siniri_ts", "TEXT")
    _kolon_ekle(conn, "aktif_durum", "bekleyen_ceza", "TEXT")


G5_GUN_INDEKSI = "idx_break_movements_gun"


def _g5_mola_kaynak_ani(conn):
    """Surum 5: break_movements.kaynak_ts (hareketin ait oldugu an; gun ozetleri COALESCE(kaynak_ts, ts) gunune sayar,
    services/mola_siniflama) ve o ifadeye indeks."""
    _kolon_ekle(conn, "break_movements", "kaynak_ts", "TEXT")
    if _tablo_var(conn, "break_movements"):
        conn.execute(f"CREATE INDEX IF NOT EXISTS {G5_GUN_INDEKSI} ON break_movements(COALESCE(kaynak_ts, ts))")


# Surumlu goclerin ekledigi/degistirdigi nesneler (gercek veritabani uyum testi bunlara izin verir).
GOC_NESNELERI = {ad for ad, _ in G3_INDEKSLER} | {G5_GUN_INDEKSI}
GOC_KOLONLARI = {"aktif_durum": ("asim_anahtar_ts", "calisma_siniri_ts", "bekleyen_ceza"),
                 "break_movements": ("kaynak_ts",)}


# (surum, adim(conn)) - artan sirada. Surum 1 = yalniz CREATE IF NOT EXISTS (eski, surumsuz veritabanlari 0 okur).
GOCLER = [
    (2, _g2_eksik_kolonlar),
    (3, _g3_indeksler_ve_asim_anahtari),
    (4, _g4_aktif_durum_kolonlari),
    (5, _g5_mola_kaynak_ani),
]


def sema_surumu(db):
    return int(db.conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(db):
    """Eksik tablo/indeksleri olusturur, sonra bekleyen surumlu gocleri uygular. -> son sema surumu."""
    with db.cursor() as cur:
        cur.executescript(SCHEMA_SQL)
        for sema in list(EK_SEMALAR):
            if callable(sema):
                sema(db)
            else:
                cur.executescript(sema)
    conn = db.conn
    surum = sema_surumu(db)
    if surum > SCHEMA_VERSION:
        return surum                                     # daha yeni bir surumun veritabani: dokunma
    for n, adim in GOCLER:
        if surum >= n:
            continue
        try:
            conn.execute("BEGIN")
            adim(conn)
            conn.execute(f"PRAGMA user_version = {int(n)}")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        surum = n
    return surum
