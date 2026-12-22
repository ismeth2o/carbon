"""Takvim sayfasinin yerel not / yapilacak deposu (calendar_data.db).

Ana uygulama veritabanindan (data/app.db) ayri, eski surumden gelen bir SQLite dosyasidir; yolu ve semasi ayni kalir
(kullanicinin var olan notlari tasinmaz). Arayuz katmani bu dosyaya yalniz bu modul uzerinden gider.

- Her islem kendi baglantisini acar, islem bitince commit eder ve baglantiyi KAPATIR (`with sqlite3.connect()`
  yalniz commit eder, baglantiyi acik birakir).
- Baglanti yalniz acildigi is parcacigindan kullanilabilir (sqlite3 varsayilani); depo arayuz is parcacigindan
  kullanilir.
- Eski dosyaya sutun ekleme yalniz "sutun zaten var" yarisini sessiz gecer; baska bir hata kayda yazilir ve yukari
  firlatilir (yarim sema ile devam edilmez).
"""
import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

_log = logging.getLogger("carbon.takvim")

ORTAM_DEGISKENI = "CARBON_TAKVIM_DB"           # testler gercek takvim verisine dokunmasin diye
VARSAYILAN_YOL = Path(__file__).resolve().parent.parent / "calendar_data.db"
_EK_SUTUNLAR = (("title", "TEXT"), ("note_type", "TEXT"), ("course", "TEXT"))


def varsayilan_yol():
    return os.environ.get(ORTAM_DEGISKENI) or str(VARSAYILAN_YOL)


class TakvimDeposu:
    def __init__(self, db_path=None):
        self.db_path = str(db_path) if db_path is not None else varsayilan_yol()
        self._sema_kur()

    @contextmanager
    def _baglanti(self):
        """Tek islemlik baglanti: hatasiz biterse commit, hata olursa rollback; her durumda kapatilir."""
        with closing(sqlite3.connect(self.db_path)) as c:
            c.row_factory = sqlite3.Row
            with c:
                yield c

    def _sema_kur(self):
        with self._baglanti() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS notes(
                id INTEGER PRIMARY KEY AUTOINCREMENT, note_date TEXT NOT NULL,
                title TEXT, content TEXT NOT NULL, note_type TEXT,
                course TEXT, updated_at TEXT)""")
            var = {r["name"] for r in c.execute("PRAGMA table_info(notes)").fetchall()}
            for sutun, tur in _EK_SUTUNLAR:
                if sutun in var:
                    continue
                try:
                    c.execute(f"ALTER TABLE notes ADD COLUMN {sutun} {tur}")
                except sqlite3.OperationalError as e:
                    if "duplicate column" in str(e).lower():     # baska bir surec ayni anda ekledi
                        continue
                    _log.error("takvim notlari tablosuna %s sutunu eklenemedi: %s", sutun, e)
                    raise
            c.execute("""CREATE TABLE IF NOT EXISTS todos(
                id INTEGER PRIMARY KEY AUTOINCREMENT, todo_date TEXT NOT NULL,
                title TEXT NOT NULL, completed INTEGER DEFAULT 0)""")

    # ------------------------------------------------------------------ notlar
    def get_notes(self, d):
        with self._baglanti() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM notes WHERE note_date=? ORDER BY id", (d.isoformat(),)).fetchall()]

    def add_note(self, d, title, content, ntype, course):
        with self._baglanti() as c:
            return c.execute(
                "INSERT INTO notes(note_date,title,content,note_type,course,updated_at) VALUES(?,?,?,?,?,?)",
                (d.isoformat(), title, content, ntype, course, datetime.now().isoformat())).lastrowid

    def update_note(self, nid, title, content, ntype, course):
        with self._baglanti() as c:
            c.execute("UPDATE notes SET title=?,content=?,note_type=?,course=?,updated_at=? WHERE id=?",
                      (title, content, ntype, course, datetime.now().isoformat(), nid))

    def delete_note(self, nid):
        with self._baglanti() as c:
            c.execute("DELETE FROM notes WHERE id=?", (nid,))

    # ------------------------------------------------------------------ yapilacaklar
    def get_todos(self, d):
        with self._baglanti() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM todos WHERE todo_date=? ORDER BY id", (d.isoformat(),)).fetchall()]

    def add_todo(self, d, title):
        with self._baglanti() as c:
            c.execute("INSERT INTO todos(todo_date,title) VALUES(?,?)", (d.isoformat(), title))

    def toggle_todo(self, tid, done):
        with self._baglanti() as c:
            c.execute("UPDATE todos SET completed=? WHERE id=?", (1 if done else 0, tid))

    def delete_todo(self, tid):
        with self._baglanti() as c:
            c.execute("DELETE FROM todos WHERE id=?", (tid,))
