import sqlite3
import os
from database.db import Database


class SettingsRepo:
    def __init__(self, db):
        self.db = db
    def get(self, key, default=None):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT value FROM app_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        return row[0] if row else default
    def set(self, key, value):
        cursor = self.db.conn.cursor()
        cursor.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", (key, str(value)))
        self.db.conn.commit()
    def all(self):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT key, value FROM app_settings")
        rows = cursor.fetchall()
        return {row[0]: row[1] for row in rows}

class CoursesRepo:
    def __init__(self, db):
        self.db = db
    def create(self, name, color=None, icon=None):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT id FROM courses WHERE name = ?", (name,))
        row = cursor.fetchone()
        if row:
            cid = row['id']
            cursor.execute("UPDATE courses SET is_archived = 0, color = ?, icon = ? WHERE id = ?", (color, icon, cid))
            self.db.conn.commit()
            return cid
        else:
            cursor.execute(
                "INSERT INTO courses (name, color, icon, is_archived) VALUES (?, ?, ?, 0)",
                (name, color, icon)
            )
            self.db.conn.commit()
            return cursor.lastrowid
    def get(self, cid):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM courses WHERE id = ?", (cid,))
        row = cursor.fetchone()
        return dict(row) if row else None
    def list_active(self):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM courses WHERE is_archived = 0")
        return [dict(row) for row in cursor.fetchall()]
    def list_all(self):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM courses")
        return [dict(row) for row in cursor.fetchall()]
    def update(self, cid, name=None, color=None, icon=None, is_archived=None):
        cursor = self.db.conn.cursor()
        fields = []
        vals = []
        if name is not None:
            fields.append("name = ?"); vals.append(name)
        if color is not None:
            fields.append("color = ?"); vals.append(color)
        if icon is not None:
            fields.append("icon = ?"); vals.append(icon)
        if is_archived is not None:
            fields.append("is_archived = ?"); vals.append(is_archived)
        if not fields:
            return
        vals.append(cid)
        cursor.execute(f"UPDATE courses SET {', '.join(fields)} WHERE id = ?", vals)
        self.db.conn.commit()
    def delete(self, cid):
        cursor = self.db.conn.cursor()
        cursor.execute("DELETE FROM courses WHERE id = ?", (cid,))
        self.db.conn.commit()

class CourseSettingsRepo:
    def __init__(self, db):
        self.db = db
    def insert(self, course_id, effective_from, work_minutes, break_minutes, unauthorized_penalty_multiplier, need_break_enabled, daily_goal_minutes, weekly_goal_minutes, notifications_json):
        cursor = self.db.conn.cursor()
        cursor.execute("""
            INSERT INTO course_settings (
                course_id, effective_from, work_minutes, break_minutes, 
                unauthorized_penalty_multiplier, need_break_enabled, 
                daily_goal_minutes, weekly_goal_minutes, notifications_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (course_id, effective_from, work_minutes, break_minutes, unauthorized_penalty_multiplier, need_break_enabled, daily_goal_minutes, weekly_goal_minutes, notifications_json))
        self.db.conn.commit()
        return cursor.lastrowid
    def get_at(self, course_id, ts):
        cursor = self.db.conn.cursor()
        cursor.execute("""
            SELECT * FROM course_settings 
            WHERE course_id = ? AND effective_from <= ? 
            ORDER BY effective_from DESC, id DESC LIMIT 1
        """, (course_id, ts))
        row = cursor.fetchone()
        return dict(row) if row else None

class WorkSessionsRepo:
    def __init__(self, db):
        self.db = db
    def create(self, course_id, started_at):
        cursor = self.db.conn.cursor()
        cursor.execute("INSERT INTO work_sessions (course_id, started_at) VALUES (?, ?)", (course_id, started_at))
        self.db.conn.commit()
        return cursor.lastrowid
    def get(self, sid):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM work_sessions WHERE id = ?", (sid,))
        row = cursor.fetchone()
        return dict(row) if row else None
    def get_running(self):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM work_sessions WHERE ended_at IS NULL ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        return dict(row) if row else None
    def finish(self, sid, ended_at, net_seconds):
        cursor = self.db.conn.cursor()
        cursor.execute("UPDATE work_sessions SET ended_at = ?, net_seconds = ? WHERE id = ?", (ended_at, net_seconds, sid))
        self.db.conn.commit()

class TimelineRepo:
    def __init__(self, db):
        self.db = db
    def open_event(self, session_id, start_ts, event_type, course_id):
        cursor = self.db.conn.cursor()
        cursor.execute("INSERT INTO timeline_events (session_id, start_ts, event_type, course_id) VALUES (?, ?, ?, ?)", (session_id, start_ts, event_type, course_id))
        self.db.conn.commit()
        return cursor.lastrowid
    def close_event(self, eid, end_ts):
        cursor = self.db.conn.cursor()
        cursor.execute("UPDATE timeline_events SET end_ts = ? WHERE id = ?", (end_ts, eid))
        self.db.conn.commit()
    def get_open_for_session(self, session_id):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM timeline_events WHERE session_id = ? AND end_ts IS NULL ORDER BY id DESC LIMIT 1", (session_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    def list_for_session(self, session_id):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT * FROM timeline_events WHERE session_id = ?", (session_id,))
        return [dict(row) for row in cursor.fetchall()]

class BreaksRepo:
    def __init__(self, db):
        self.db = db

    def add(self, course_id, ts, amount_seconds, reason="work", ref_id=None, kaynak_ts=None):
        """kaynak_ts: hareketin AIT OLDUGU an (gun ozetleri bu anin mantiksal gunune sayar; services/mola_siniflama).
        None: yazildigi an (ts). Iade molanin dusuldugu ana, oturum odulu ve odul duzeltmesi oturumun baslangicina
        baglanir; boylece gun sinirini asan mola / dun silinen oturum yanlis gune sayilmaz."""
        cursor = self.db.conn.cursor()
        if kaynak_ts is not None and self._kaynak_kolonu_var():
            cursor.execute("INSERT INTO break_movements (course_id, ts, amount_seconds, reason, ref_id, kaynak_ts) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (course_id, ts, amount_seconds, reason, ref_id, kaynak_ts))
        else:
            cursor.execute("INSERT INTO break_movements (course_id, ts, amount_seconds, reason, ref_id) "
                           "VALUES (?, ?, ?, ?, ?)", (course_id, ts, amount_seconds, reason, ref_id))
        self.db.conn.commit()

    def _kaynak_kolonu_var(self):
        """Goc gormemis (el yapimi / eski) tabloda kaynak_ts yoksa hareket yine yazilir (ozet yazilma anina sayar)."""
        if getattr(self, "_kaynak_var", None) is None:
            self._kaynak_var = "kaynak_ts" in {r[1] for r in self.db.conn.execute("PRAGMA table_info(break_movements)")}
        return self._kaynak_var

    def balance(self, course_id):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT SUM(amount_seconds) FROM break_movements WHERE course_id = ?", (course_id,))
        row = cursor.fetchone()
        return row[0] if row and row[0] else 0

    def list_for_course(self, course_id, limit=200):
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT id, course_id, amount_seconds, reason, ref_id, ts FROM break_movements WHERE course_id = ? ORDER BY id DESC LIMIT ?", (course_id, limit))
        return [dict(row) for row in cursor.fetchall()]
