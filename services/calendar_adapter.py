import logging
import sqlite3
from datetime import datetime, timedelta

from core.gun import gun_baslangic_saati, mantiksal_gun_araligi
from services.calisma_sorgusu import bitmis_oturumlar

_log = logging.getLogger("derstakip.takvim")


def _parse(ts):
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except Exception:
        return None
    # Metindeki yerel saat esas alinir (mantiksal gun siniri de yerel saatle tanimli; UTC cevirisi yok).
    return dt.replace(tzinfo=None)


class CalendarAdapter:
    """Takvim sayfasi icin veri kaynagi. Sadece OKUR."""

    def __init__(self, services):
        self.s = services
        self._db_path = None
        try:
            brk_db = services.breaks.db
            for attr in ("db_path", "path", "_path", "file", "file_path"):
                if hasattr(brk_db, attr):
                    self._db_path = getattr(brk_db, attr)
                    break
        except Exception:
            pass
        if not self._db_path:
            try:
                self._shared_conn = services.breaks.db.conn
            except Exception:
                self._shared_conn = None
        else:
            self._shared_conn = None

    def _settings(self):
        return getattr(self.s, "settings", None)

    def _conn(self):
        if self._db_path:
            c = sqlite3.connect(self._db_path)
            c.row_factory = sqlite3.Row
            return c
        return self._shared_conn

    def _has_table(self, name, conn):
        return conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone() is not None

    def get_sessions_for_date(self, d):
        """Mantiksal gun d'de BASLAYAN biten oturumlar (istatistik/hedef/borc ile ayni tek sorgu:
        services/calisma_sorgusu; yoksay=1 haric). Gun basini kesintisiz asan oturumun dakikasi bolunmez, tumu
        basladigi gune sayilir; takvim blogu yalniz cizim icin gun sonunda kesilir."""
        out = []
        conn = self._conn()
        if conn is None:
            return out
        try:
            day0 = datetime(d.year, d.month, d.day, gun_baslangic_saati(self._settings()))
            day1 = day0 + timedelta(days=1)
            for r in bitmis_oturumlar(conn, d, d, self._settings(), dersli=False):
                st, en = _parse(r["started_at"]), _parse(r["ended_at"])
                if not st:
                    continue
                en = en if en is not None and en > st else st
                sec = int(r["net_seconds"] or 0)
                c = {}
                try:
                    c = self.s.courses.get(r["course_id"]) or {}
                except Exception:
                    c = {}

                def _cget(k, dflt):
                    if isinstance(c, dict):
                        return c.get(k, dflt)
                    return getattr(c, k, dflt)

                out.append({
                    "course_id": r["course_id"],
                    "course_name": _cget("name", None) or "Ders",
                    "color": _cget("color", None) or "#38bdf8",
                    "started_at": st,
                    "ended_at": min(en, day1),
                    "duration_minutes": int(round(sec / 60)),
                    "duration_seconds": sec,
                })
        except Exception:
            _log.exception("takvim oturumlari okunamadi")
        finally:
            if self._db_path and conn is not None:
                conn.close()
        return out

    def get_breaks_for_date(self, d):
        bas_iso, bit_iso = mantiksal_gun_araligi(d, self._settings())
        earned = used = pen = needed = 0
        conn = self._conn()
        if conn is None:
            return {"earned_minutes": 0, "used_minutes": 0,
                    "needed_minutes": 0, "penalty_minutes": 0}
        try:
            from services.mola_siniflama import aralik_ozeti
            oz = aralik_ozeti(conn, bas_iso, bit_iso)     # Gunluk sayfasi ve ana sayfa ozetiyle ayni siniflama
            earned, used, pen = oz.kazanilan, oz.kullanilan, oz.ceza

            if self._has_table("need_breaks", conn):
                # Ihtiyac molasi: kullanilan sure (Molalar sayfasiyla ayni; eskiden yalniz hicbir yerde yazilmayan
                # overdue_seconds toplaniyordu ve deger hep 0'di)
                r = conn.execute(
                    "SELECT COALESCE(SUM(used_seconds + overdue_seconds),0) FROM need_breaks "
                    "WHERE ts >= ? AND ts < ?", (bas_iso, bit_iso)).fetchone()
                needed = int(r[0] or 0)
        except Exception as e:
            _log.warning("takvim mola okuma hatasi: %r", e)
        finally:
            if self._db_path and conn is not None:
                conn.close()

        m = lambda x: int(round(max(0, x) / 60))
        return {"earned_minutes": m(earned), "used_minutes": m(used),
                "needed_minutes": m(needed), "penalty_minutes": m(pen)}

    def get_daily_target_minutes(self):
        total = 0
        try:
            for c in self.s.courses.list_active():
                try:
                    cid = c["id"] if isinstance(c, dict) else getattr(c, "id")
                    st = self.s.courses.get_settings_at(cid)
                    if isinstance(st, dict):
                        total += int(st.get("daily_goal_minutes") or 0)
                    else:
                        total += int(getattr(st, "daily_goal_minutes", 0) or 0)
                except Exception:
                    pass
        except Exception as e:
            _log.warning("takvim hedef okuma hatasi: %r", e)
        return total

    def get_daily_work_minutes(self, d):
        """Gunun toplam calismasi (dk): saniyeler toplanip bir kez yuvarlanir (istatistikteki toplamla ayni)."""
        return int(round(sum(s["duration_seconds"] for s in self.get_sessions_for_date(d)) / 60))

    def get_daily_break_minutes(self, d):
        b = self.get_breaks_for_date(d)
        return b["used_minutes"] + b["needed_minutes"]

    def get_daily_general_minutes(self, d):
        return self.get_daily_work_minutes(d) + self.get_daily_break_minutes(d)

