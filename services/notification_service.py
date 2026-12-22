"""Bildirim Servisi"""
import logging
from datetime import timedelta

_log = logging.getLogger("derstakip.bildirim")
CAT_SESSION = "session"
CAT_BREAK = "break"
CAT_PENALTY = "penalty"
CAT_REMINDER = "reminder"
CAT_SYSTEM = "system"
CAT_CAMERA = "camera"
CAT_TASK = "task"
CAT_DAILY = "daily"

ALL_CATEGORIES = [CAT_SESSION, CAT_BREAK, CAT_PENALTY, CAT_REMINDER,
                  CAT_SYSTEM, CAT_CAMERA, CAT_TASK, CAT_DAILY]

CATEGORY_LABELS = {
    CAT_SESSION: "Calisma Oturumu",
    CAT_BREAK: "Molalar",
    CAT_PENALTY: "Borc ve Cezalar",
    CAT_REMINDER: "Hatirlatmalar",
    CAT_SYSTEM: "Sistem",
    CAT_CAMERA: "Kamera",
    CAT_TASK: "Gorevler",
    CAT_DAILY: "Gunluk Ozet",
}


class NotificationService:
    def __init__(self, db, settings_service, clock):
        self.db = db
        self.settings = settings_service
        self.clock = clock
        self._kamera_olaylari = []          # (tur, epoch_sn); oturum bitince tek ozete cevrilir
        self._ensure_table()

    def _ensure_table(self):
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, """
            CREATE TABLE IF NOT EXISTS notifications(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notif_type TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT,
                ref_id INTEGER,
                is_important INTEGER NOT NULL DEFAULT 0,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                read_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_notif_created ON notifications(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_notif_category ON notifications(category);
            CREATE INDEX IF NOT EXISTS idx_notif_read ON notifications(is_read);
        """)
        self.db.conn.commit()

    def create(self, notif_type, category, title, message=None,
               ref_id=None, is_important=False):
        if category not in ALL_CATEGORIES:
            category = CAT_SYSTEM
        try:
            val = self.settings.get(f"notif.enabled.{category}", "1")
            if str(val).lower() in ("0", "false", "no"):
                return None
        except Exception:
            pass
        if ref_id is not None:
            # created_at saat dilimli ISO (clock.now_iso); esik de ayni bicimde (eskiden datetime('now') ile UTC ve
            # boslukla karsilastiriliyordu: ayni gunun her kaydi "son 5 sn" sayiliyor, tekrar bildirim gun boyu yutuluyordu)
            esik = (self.clock.now() - timedelta(seconds=5)).isoformat()
            recent = self.db.conn.execute(
                "SELECT id FROM notifications WHERE notif_type=? AND ref_id=? "
                "AND created_at > ? LIMIT 1",
                (notif_type, ref_id, esik)
            ).fetchone()
            if recent:
                return None
        now = self.clock.now_iso()
        cur = self.db.conn.cursor()
        cur.execute(
            """INSERT INTO notifications
               (notif_type, category, title, message, ref_id, is_important, is_read, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?)""",
            (notif_type, category, title, message, ref_id, 1 if is_important else 0, now)
        )
        self.db.conn.commit()
        return cur.lastrowid

    def list_all(self, category=None, unread_only=False, limit=200):
        sql = "SELECT * FROM notifications WHERE 1=1"
        params = []
        if category and category != "all":
            sql += " AND category = ?"
            params.append(category)
        if unread_only:
            sql += " AND is_read = 0"
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        rows = self.db.conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def unread_count(self):
        row = self.db.conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE is_read = 0"
        ).fetchone()
        return int(row[0] or 0) if row else 0

    def mark_read(self, notif_id, is_read=True):
        now = self.clock.now_iso()
        self.db.conn.execute(
            "UPDATE notifications SET is_read=?, read_at=? WHERE id=?",
            (1 if is_read else 0, now if is_read else None, notif_id)
        )
        self.db.conn.commit()

    def mark_all_read(self):
        now = self.clock.now_iso()
        self.db.conn.execute(
            "UPDATE notifications SET is_read=1, read_at=? WHERE is_read=0",
            (now,)
        )
        self.db.conn.commit()

    def delete(self, notif_id):
        self.db.conn.execute("DELETE FROM notifications WHERE id=?", (notif_id,))
        self.db.conn.commit()

    def delete_all_read(self):
        self.db.conn.execute("DELETE FROM notifications WHERE is_read=1")
        self.db.conn.commit()

    # ---- kamera olaylari: tek tek bildirim yok, oturum basina tek ozet -----------------------------
    def _simdi_ts(self):
        try:
            return self.clock.now().timestamp()
        except Exception:
            import time
            return time.time()

    def kamera_olayi_say(self, olay, ts=None):
        """Kamera olayini sayar (bildirim YAZMAZ). phone_seen/telefon_algilandi -> telefon; person_lost -> kisi yok."""
        if olay in ("phone_seen", "telefon_algilandi"):
            tur = "telefon"
        elif olay in ("person_lost", "kisi_kayboldu"):
            tur = "kisi"
        else:
            return
        self._kamera_olaylari.append((tur, self._simdi_ts() if ts is None else float(ts)))

    def kamera_sayaci_sifirla(self):
        self._kamera_olaylari.clear()

    def create_camera_event(self, event_name, message=None, ref_id=None):
        """Eski arayuz: artik her olay icin bildirim uretilmez, yalniz sayilir."""
        self.kamera_olayi_say(event_name)
        return None

    def kamera_ozeti_yaz(self, baslangic_ts=None):
        """Biriken telefon anlarini tek ozet bildirimine cevirir ve sayaci sifirlar. Telefon yoksa bildirim yok.

        baslangic_ts: oturum baslangic ani (epoch sn); verilmezse en yogun dakika yazilmaz."""
        olaylar = list(self._kamera_olaylari)
        self._kamera_olaylari.clear()
        telefon = sorted(ts for tur, ts in olaylar if tur == "telefon")
        if not telefon:
            return None
        n = len(telefon)
        mesaj = f"Bu oturumda {n} telefon anı oldu"
        if baslangic_ts is not None:
            sayim = {}
            for ts in telefon:
                dk = max(0, int((ts - baslangic_ts) // 60)) + 1
                sayim[dk] = sayim.get(dk, 0) + 1
            en_yogun = min(sayim, key=lambda k: (-sayim[k], k))
            mesaj += f", en yoğun {en_yogun}. dakikada" if n > 1 else f", {en_yogun}. dakikada"
        return self.create("camera_ozet", CAT_CAMERA, "Kamera özeti", mesaj + ".", is_important=True)

    def list_onemli(self, unread_only=False, limit=200):
        """'Onemli' gorunum: kamera tek-olay bildirimleri haric (ozetler ve diger kategoriler dahil)."""
        sql = "SELECT * FROM notifications WHERE NOT (category = ? AND notif_type != 'camera_ozet')"
        params = [CAT_CAMERA]
        if unread_only:
            sql += " AND is_read = 0"
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.db.conn.execute(sql, params).fetchall()]

    def unread_count_onemli(self):
        row = self.db.conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE is_read = 0 "
            "AND NOT (category = ? AND notif_type != 'camera_ozet')", (CAT_CAMERA,)).fetchone()
        return int(row[0] or 0) if row else 0


def kamera_ozetini_oturuma_bagla(services):
    """Entegrator: uygulama acilisinda bir kez cagirilir. oturum_bitti -> tek kamera ozeti; oturum_basladi -> sayac sifirlanir."""
    from ui.pages.ana.yuvalar import oturum_dinleyicisi_kaydet
    n = services.notifications
    if getattr(n, "_ozet_bagli", False):
        return
    n._ozet_bagli = True

    def _basladi(oturum):
        n.kamera_sayaci_sifirla()
        n._oturum_baslangic = n._simdi_ts()

    def _bitti(oturum):
        try:
            n.kamera_ozeti_yaz(getattr(n, "_oturum_baslangic", None))
        except Exception as e:
            _log.warning("[kamera ozeti] %s", e, exc_info=True)
    oturum_dinleyicisi_kaydet("oturum_basladi", _basladi)
    oturum_dinleyicisi_kaydet("oturum_bitti", _bitti)
