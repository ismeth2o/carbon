"""Gunluk Kayit Defteri - Repository"""

from core.gun import tr_simdi_metin


def _now_iso() -> str:
    return tr_simdi_metin(dilimli=False)


class DailyLogRepo:
    def __init__(self, db):
        self.db = db
        self._ensure_tables()

    def _ensure_tables(self):
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, """
            CREATE TABLE IF NOT EXISTS daily_notes(
                date TEXT PRIMARY KEY,
                learned TEXT NOT NULL DEFAULT '',
                incomplete TEXT NOT NULL DEFAULT '',
                difficulties TEXT NOT NULL DEFAULT '',
                tomorrow_plan TEXT NOT NULL DEFAULT '',
                general_note TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS daily_tasks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_date TEXT NOT NULL,
                subject_id INTEGER,
                title TEXT NOT NULL,
                is_completed INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT,
                moved_from_date TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_daily_tasks_date ON daily_tasks(log_date);
        """)
        self.db.conn.commit()

    def _fetchone(self, sql, params=()):
        cur = self.db.conn.cursor()
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def _fetchall(self, sql, params=()):
        cur = self.db.conn.cursor()
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    def get_notes(self, date_str):
        row = self._fetchone("SELECT * FROM daily_notes WHERE date = ?", (date_str,))
        if not row:
            return {"date": date_str, "learned": "", "incomplete": "",
                    "difficulties": "", "tomorrow_plan": "", "general_note": "",
                    "exists": False}
        row["exists"] = True
        return row

    def upsert_notes(self, date_str, data):
        now = _now_iso()
        cur = self.db.conn.cursor()
        cur.execute(
            """INSERT INTO daily_notes(date, learned, incomplete, difficulties, tomorrow_plan, general_note, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(date) DO UPDATE SET
                 learned=excluded.learned, incomplete=excluded.incomplete,
                 difficulties=excluded.difficulties, tomorrow_plan=excluded.tomorrow_plan,
                 general_note=excluded.general_note, updated_at=excluded.updated_at""",
            (date_str, data.get("learned",""), data.get("incomplete",""),
             data.get("difficulties",""), data.get("tomorrow_plan",""),
             data.get("general_note",""), now),
        )
        self.db.conn.commit()

    def list_tasks(self, date_str):
        return self._fetchall(
            "SELECT * FROM daily_tasks WHERE log_date = ? ORDER BY is_completed ASC, id ASC",
            (date_str,))

    def add_task(self, date_str, title, subject_id=None):
        now = _now_iso()
        cur = self.db.conn.cursor()
        cur.execute("INSERT INTO daily_tasks(log_date, subject_id, title, created_at) VALUES (?, ?, ?, ?)",
                    (date_str, subject_id, title.strip(), now))
        self.db.conn.commit()
        return cur.lastrowid

    def update_task(self, task_id, **fields):
        allowed = {"title", "subject_id", "is_completed", "completed_at", "moved_from_date", "log_date"}
        sets, vals = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k} = ?"); vals.append(v)
        if not sets: return
        vals.append(task_id)
        cur = self.db.conn.cursor()
        cur.execute(f"UPDATE daily_tasks SET {', '.join(sets)} WHERE id = ?", vals)
        self.db.conn.commit()

    def toggle_task(self, task_id):
        row = self._fetchone("SELECT is_completed FROM daily_tasks WHERE id = ?", (task_id,))
        if not row: return False
        new_state = 0 if row["is_completed"] else 1
        completed_at = _now_iso() if new_state else None
        self.update_task(task_id, is_completed=new_state, completed_at=completed_at)
        return bool(new_state)

