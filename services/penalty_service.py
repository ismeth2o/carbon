"""Izinsiz mola (asim) cezasi: mola defterine eksi hareket + penalties rapor satiri.

ref_event_id verilirse (ornegin 'asim:<ders>:<mola bitisi>') ayni asim icin ceza IKINCI KEZ yazilmaz (idempotent; mola
defterindeki 'penalty' hareketinin ref_id'si ile denetlenir). Hareket ve rapor satiri tek islemde yazilir.
"""
import logging
from datetime import datetime, timedelta

from core.engine import apply_multiplier, split_penalty
from database.repositories import BreaksRepo

_log = logging.getLogger("derstakip.ceza")


def _bos():
    from contextlib import nullcontext
    return nullcontext()


class PenaltyService:
    def __init__(self, db, breaks, courses, clock):
        self.db = db
        self.breaks = breaks
        self.courses = courses
        self.clock = clock
        self.mv = BreaksRepo(db)

    def _insert_report_row(self, course_id, ts, unauthorized, mult, penalty, deducted, debt, ref):
        """penalties tablosuna, mevcut semadaki sutunlara gore kayit atar."""
        cur = self.db.conn.cursor()
        cols = {r[1] for r in cur.execute("PRAGMA table_info(penalties)").fetchall()}
        values = {
            "course_id": course_id,
            "ts": ts,
            "created_at": ts,
            "unauthorized_seconds": unauthorized,
            "multiplier": mult,
            "penalty_seconds": penalty,
            "seconds": penalty,
            "deducted_seconds": deducted,
            "debt_seconds": debt,
            "reason": "unauthorized",
            "ref_event_id": ref,
        }
        use = {k: v for k, v in values.items() if k in cols}
        names = ", ".join(use.keys())
        marks = ", ".join("?" for _ in use)
        cur.execute(f"INSERT INTO penalties ({names}) VALUES ({marks})", list(use.values()))
        self.db.conn.commit()

    def _asim_basi_katsayisi(self, course_id, sn, bitis_ts):
        """Asim BASLADIGINDA gecerli katsayi (yoksa None): asim surerken dusurulen katsayi o asima uygulanmaz."""
        try:
            bas = datetime.fromisoformat(bitis_ts or self.clock.now_iso()) - timedelta(seconds=sn)
            r = self.courses.cs.get_at(course_id, bas.isoformat())
            return float(r["unauthorized_penalty_multiplier"]) if r else None
        except (AttributeError, TypeError, ValueError, KeyError):
            return None

    def apply_unauthorized_break(self, course_id, unauthorized_seconds, ref_event_id=None, ayar_ts=None):
        """ayar_ts: katsayinin okunacagi an (ISO; asimin cezalandigi an). Yazilamayan ceza sonra yeniden denenirse
        arada degisen ders ayari uygulanmaz. None: simdi."""
        if unauthorized_seconds <= 0:
            raise ValueError("pozitif olmali")

        s = self.courses.get_settings_at(course_id, ayar_ts)
        mult = s.get("unauthorized_penalty_multiplier") or 1.0
        if ref_event_id is not None:                             # elle ceza degil: suren bir asimin cezasi
            mult = max(mult, self._asim_basi_katsayisi(course_id, unauthorized_seconds, ayar_ts) or 0)
        penalty = apply_multiplier(unauthorized_seconds, mult)

        bal_before = self.breaks.balance(0)
        deducted, debt = split_penalty(bal_before, penalty)

        ts = self.clock.now_iso()
        ref = str(ref_event_id) if ref_event_id is not None else None
        if ref is not None and self.db.conn.execute(
                "SELECT 1 FROM break_movements WHERE reason = 'penalty' AND ref_id = ? LIMIT 1", (ref,)).fetchone():
            _log.info("ayni asim icin ceza zaten yazilmis (%s)", ref)
            return {"course_id": course_id, "penalty_seconds": 0, "deducted_seconds": 0, "debt_seconds": 0,
                    "tekrar": True}

        islem = getattr(self.db, "islem", None)
        with (islem() if callable(islem) else _bos()):
            # Asil kayit: mola defterine negatif hareket (bakiye negatife dusebilir = borc)
            self.mv.add(0, ts, -penalty, "penalty", ref)
            # Rapor kaydi: basarisiz olsa da ana akis bozulmasin (hata yutulur, hareket yazilir)
            try:
                self._insert_report_row(course_id, ts, unauthorized_seconds, mult,
                                        penalty, deducted, debt, ref_event_id)
            except Exception:
                _log.exception("penalties rapor kaydi yazilamadi")

        return {
            "course_id": course_id,
            "penalty_seconds": penalty,
            "deducted_seconds": deducted,
            "debt_seconds": debt,
        }