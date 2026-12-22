# Sema, gercek derslik.db ile uyumludur (sqlite_master ifadeleri aynen alinmistir).
# Yalnizca IF NOT EXISTS; eski DB'lerde eksik kolonlari database/migrations.GOCLER (PRAGMA user_version) ekler.
# Kodun baska yerde de olusturdugu tablolar (need_breaks, notifications, daily_*, camera_events,
# program_*) burada ayni tanimla yer alir; boyle olunca sifirdan DB eksiksiz olur.
# Eski/kullanilmayan calendar_* tablolari (takvim ayri calendar_data.db kullanir) bilerek yok.
SCHEMA_VERSION = 5       # database/migrations.GOCLER son adimi (PRAGMA user_version)
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                name TEXT,
                activity_type TEXT,
                started_at TEXT,
                ended_at TEXT,
                elapsed_seconds INTEGER,
                solved INTEGER,
                correct INTEGER,
                wrong INTEGER,
                blank INTEGER,
                notes TEXT,
                missing_topics TEXT,
                earns_break INTEGER,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
CREATE TABLE IF NOT EXISTS break_movements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        ts TEXT NOT NULL,
        amount_seconds INTEGER NOT NULL DEFAULT 0,
        reason TEXT NOT NULL,
        ref_id TEXT
    );
CREATE TABLE IF NOT EXISTS camera_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        course_id INTEGER,
        message TEXT,
        ts TEXT NOT NULL,
        consumed INTEGER NOT NULL DEFAULT 0
    );
CREATE TABLE IF NOT EXISTS course_settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                effective_from TEXT,
                work_minutes REAL,
                break_minutes REAL,
                unauthorized_penalty_multiplier REAL,
                need_break_enabled INTEGER,
                daily_goal_minutes REAL,
                weekly_goal_minutes REAL,
                notifications_json TEXT,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                color TEXT,
                icon TEXT,
                is_archived INTEGER DEFAULT 0
            );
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
CREATE TABLE IF NOT EXISTS debts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                amount REAL,
                reason TEXT,
                created_at TEXT,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS need_breaks(id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL, ts TEXT NOT NULL, used_seconds INTEGER NOT NULL, overdue_seconds INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                title TEXT,
                content TEXT,
                created_at TEXT,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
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
CREATE TABLE IF NOT EXISTS penalties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                seconds INTEGER,
                reason TEXT,
                created_at TEXT, ts TEXT NOT NULL DEFAULT '', penalty_seconds INTEGER NOT NULL DEFAULT 0, unauthorized_seconds INTEGER NOT NULL DEFAULT 0, multiplier REAL NOT NULL DEFAULT 1.0, deducted_seconds INTEGER NOT NULL DEFAULT 0, debt_seconds INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS program_iptal(
            tarih TEXT PRIMARY KEY,
            sebep TEXT NOT NULL,
            zaman TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS program_istisna(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarih TEXT NOT NULL,
            ders_id INTEGER NOT NULL,
            hedef_dk INTEGER NOT NULL CHECK(hedef_dk >= 0),
            zaman TEXT NOT NULL,
            UNIQUE(tarih, ders_id));
CREATE TABLE IF NOT EXISTS program_sablon(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gun INTEGER NOT NULL CHECK(gun BETWEEN 0 AND 6),
            ders_id INTEGER NOT NULL,
            hedef_dk INTEGER NOT NULL CHECK(hedef_dk >= 0),
            gecerli_baslangic TEXT NOT NULL,
            olusturma_zamani TEXT NOT NULL,
            UNIQUE(gecerli_baslangic, gun, ders_id));
CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                day_of_week INTEGER,
                start_time TEXT,
                end_time TEXT,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS timeline_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                start_ts TEXT,
                end_ts TEXT,
                event_type TEXT,
                course_id INTEGER,
                FOREIGN KEY (session_id) REFERENCES work_sessions(id) ON DELETE CASCADE,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE TABLE IF NOT EXISTS work_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER,
                started_at TEXT,
                ended_at TEXT,
                net_seconds INTEGER,
                FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
            );
CREATE INDEX IF NOT EXISTS idx_camera_events_consumed ON camera_events(consumed);
CREATE INDEX IF NOT EXISTS idx_camera_events_ts ON camera_events(ts DESC);
CREATE INDEX IF NOT EXISTS idx_daily_tasks_date ON daily_tasks(log_date);
CREATE INDEX IF NOT EXISTS idx_notif_category ON notifications(category);
CREATE INDEX IF NOT EXISTS idx_notif_created ON notifications(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notif_read ON notifications(is_read);
CREATE INDEX IF NOT EXISTS idx_program_sablon_gecerli ON program_sablon(gecerli_baslangic);
"""
