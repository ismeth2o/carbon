"""
İstatistikler - Servis Katmanı
===============================
Tüm istatistik hesaplamaları burada.
UI sadece çizer.

Kararlar:
- Çalışma süresi: work_sessions.net_seconds (molalar hariç)
- Ders rengi: courses.color (kullanıcı seçimi)
- Silinmiş dersler: courses tablosunda olmadığı için otomatik gizli
- Gün: mantıksal gün (general.day_start_hour, varsayılan 04:00); oturum BAŞLADIĞI mantıksal güne sayılır
- Aktif oturumlar: net_seconds NULL olduğu için istatistiklere girmez
- "Yanlışlıkla başladı" (yoksay=1) oturumlar sayılmaz: hedef, borç, seri, Günlük ve Haftam ile AYNI sayılar
  (tek sorgu: services/calisma_sorgusu)
"""
import logging
from datetime import datetime, timedelta, date as date_cls
from collections import defaultdict

from core.gun import ilerleme_yuzdesi, mantiksal_aralik, mantiksal_bugun, ts_mantiksal_gun
from core.sure_bicimi import sure_sn
from services.calisma_sorgusu import bitmis_oturumlar, yoksay_kosulu

_log = logging.getLogger("derstakip.istatistik")


_fmt_duration = sure_sn           # core/sure_bicimi (tek kaynak)


class StatsService:
    def __init__(self, db, courses_service, settings_service, clock):
        self.db = db
        self.courses = courses_service
        self.settings = settings_service
        self.clock = clock

    # ------------------------------------------------------------------
    # Yardımcı: Tarih aralığından SQL parametreleri
    # ------------------------------------------------------------------
    def _date_range_params(self, start_date: str, end_date: str):
        """
        start_date, end_date: 'YYYY-MM-DD' (dahil)
        Döner: (start_iso, end_iso) - end_date + 1 gün 00:00 (hariç)
        Timezone: +03:00 varsayılan (mevcut uygulama ile uyumlu)
        """
        # Mantiksal gun: [D gun_baslangic:00, D+1 gun_baslangic:00) (core/gun.py; 0 ise eski takvim gunu)
        return mantiksal_aralik(start_date, end_date, self.settings)

    # ------------------------------------------------------------------
    # 1) ÖZET İSTATİSTİKLER (6 kart için)
    # ------------------------------------------------------------------
    def get_summary(self, start_date: str, end_date: str) -> dict:
        """
        Döner:
        {
          total_seconds, daily_avg_seconds, longest_day_seconds,
          longest_day_date, days_worked, goal_pct,
          top_course: {name, seconds, color},
          goal_seconds, has_data
        }
        """
        # 1) Toplam + günlük dağılım (ders bilgisiyle JOIN; yoksay=1 hariç)
        rows = bitmis_oturumlar(self.db.conn, start_date, end_date, self.settings)

        total_seconds = 0
        daily = defaultdict(int)  # 'YYYY-MM-DD' -> saniye
        per_course = defaultdict(lambda: {"name": "", "color": "#38bdf8", "seconds": 0})

        for r in rows:
            sec = r["net_seconds"] or 0
            if sec <= 0:
                continue
            total_seconds += sec
            day = ts_mantiksal_gun(r["started_at"], self.settings)
            daily[day] += sec
            cid = r["course_id"]
            pc = per_course[cid]
            pc["name"] = r["course_name"]
            pc["color"] = r["course_color"] or "#38bdf8"
            pc["seconds"] += sec

        # 2) En uzun gün
        if daily:
            longest_day_date, longest_day_seconds = max(daily.items(), key=lambda kv: kv[1])
        else:
            longest_day_date, longest_day_seconds = None, 0

        # 3) Günlük ortalama (çalışılan gün sayısına bölünür, takvim gününe değil)
        days_worked = len([d for d, s in daily.items() if s > 0])
        daily_avg = total_seconds // days_worked if days_worked > 0 else 0

        # 4) Hedef tamamlanma oranı
        goal_sec = self._get_goal_seconds()
        # Seçilen tarih aralığındaki gün sayısı
        try:
            d1 = date_cls.fromisoformat(start_date)
            d2 = date_cls.fromisoformat(end_date)
            total_days = (d2 - d1).days + 1
        except Exception:
            total_days = 1
        total_goal = goal_sec * total_days if goal_sec > 0 else 0
        goal_pct = ilerleme_yuzdesi(total_seconds, total_goal)

        # 5) En çok çalışılan ders
        top_course = None
        if per_course:
            cid, data = max(per_course.items(), key=lambda kv: kv[1]["seconds"])
            top_course = {
                "name": data["name"],
                "color": data["color"],
                "seconds": data["seconds"],
            }

        bloklar = self.get_block_stats(start_date, end_date)
        return {
            "blok_sayisi": bloklar["blok_sayisi"],
            "medyan_blok_saniye": bloklar["medyan_blok_saniye"],
            "total_seconds": total_seconds,
            "daily_avg_seconds": daily_avg,
            "longest_day_seconds": longest_day_seconds,
            "longest_day_date": longest_day_date,
            "days_worked": days_worked,
            "goal_seconds": goal_sec,
            "goal_pct": goal_pct,
            "top_course": top_course,
            "has_data": total_seconds > 0,
        }

    # ------------------------------------------------------------------
    # 1b) OTURUM SAYISI / UZUNLUK: bloklar (P5 mikro oturum birleştirme)
    # ------------------------------------------------------------------
    def get_block_stats(self, start_date: str, end_date: str) -> dict:
        """Oturum sayısı ve uzunluk dağılımı BLOK üzerinden (services/kapanis_servisi.KapanisServisi.bloklar):
        aynı dersin arası <= 2 dk oturumları tek blok; yalnız yoksay=1 (yanlışlıkla başlatılan) oturumlardan oluşan
        blok sayılmaz; süresi 0 olan (bitmemiş) blok sayılmaz. Toplam süreler bu hesaptan ETKİLENMEZ.
        Döner: {blok_sayisi, medyan_blok_saniye, blok_sureleri (sn listesi), ham_oturum_sayisi}"""
        bos = {"blok_sayisi": 0, "medyan_blok_saniye": 0, "blok_sureleri": [], "ham_oturum_sayisi": 0}
        try:
            from statistics import median
            from services.kapanis_servisi import KapanisServisi
            d1, d2 = date_cls.fromisoformat(start_date), date_cls.fromisoformat(end_date)
            kap = KapanisServisi(self.db, self.settings, self.clock, self.courses)
            sureler, ham = [], 0
            d = d1
            while d <= d2:
                for b in kap.bloklar(d.isoformat()):
                    if (b["net_sn"] or 0) > 0:
                        sureler.append(int(b["net_sn"]))
                        ham += b["oturum_sayisi"]
                d += timedelta(days=1)
        except Exception as e:
            _log.exception("blok hesabı yapılamadı: %s", e)
            return bos
        return {"blok_sayisi": len(sureler), "medyan_blok_saniye": int(median(sureler)) if sureler else 0,
                "blok_sureleri": sureler, "ham_oturum_sayisi": ham}

    # ------------------------------------------------------------------
    # 2) DERS DAĞILIMI (donut için)
    # ------------------------------------------------------------------
    def get_subject_distribution(self, start_date: str, end_date: str) -> list:
        """
        Döner: [
            {"course_id", "name", "color", "seconds", "pct"},
            ...
        ] — süreye göre azalan sıralı
        """
        toplamlar = {}
        for r in bitmis_oturumlar(self.db.conn, start_date, end_date, self.settings):
            t = toplamlar.setdefault(r["course_id"], {"course_id": r["course_id"], "course_name": r["course_name"],
                                                      "course_color": r["course_color"], "total": 0})
            t["total"] += int(r["net_seconds"] or 0)
        rows = sorted((t for t in toplamlar.values() if t["total"] > 0), key=lambda t: -t["total"])

        total_all = sum(r["total"] for r in rows) or 1  # 0'a bölmeyi engelle
        return [
            {
                "course_id": r["course_id"],
                "name": r["course_name"],
                "color": r["course_color"] or "#38bdf8",
                "seconds": r["total"],
                "pct": round(r["total"] / total_all * 100, 1),
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # 3) GÜNLÜK ÇALIŞMA SERİSİ (bar chart için)
    # ------------------------------------------------------------------
    def get_daily_work_series(self, start_date: str, end_date: str) -> dict:
        """
        Döner:
        {
          dates: ['2026-10-20', ...],  # her gün için
          seconds: [1800, 0, 3600, ...],
          goal_seconds: 14400,
        }
        """
        rows = bitmis_oturumlar(self.db.conn, start_date, end_date, self.settings)

        daily = defaultdict(int)
        for r in rows:
            day = ts_mantiksal_gun(r["started_at"], self.settings)
            daily[day] += (r["net_seconds"] or 0)

        # Tarih aralığını doldur (boş günler 0)
        try:
            d1 = date_cls.fromisoformat(start_date)
            d2 = date_cls.fromisoformat(end_date)
        except Exception:
            return {"dates": [], "seconds": [], "goal_seconds": self._get_goal_seconds()}

        dates = []
        seconds = []
        cur = d1
        while cur <= d2:
            ds = cur.isoformat()
            dates.append(ds)
            seconds.append(daily.get(ds, 0))
            cur += timedelta(days=1)

        return {
            "dates": dates,
            "seconds": seconds,
            "goal_seconds": self._get_goal_seconds(),
        }

    # ------------------------------------------------------------------
    # 4) DERS BAZLI DETAY (alt tablo için)
    # ------------------------------------------------------------------
    def get_subject_breakdown(self, start_date: str, end_date: str) -> list:
        """
        Döner: [
            {"course_id", "name", "color", "total_seconds", "daily_avg_seconds",
             "days_worked", "goal_pct"}
        ]
        """
        rows = bitmis_oturumlar(self.db.conn, start_date, end_date, self.settings)

        per_course = defaultdict(lambda: {
            "name": "", "color": "#38bdf8",
            "total": 0, "days": set(), "daily": defaultdict(int),
        })
        for r in rows:
            sec = r["net_seconds"] or 0
            if sec <= 0:
                continue
            cid = r["course_id"]
            pc = per_course[cid]
            pc["name"] = r["course_name"]
            pc["color"] = r["course_color"] or "#38bdf8"
            pc["total"] += sec
            day = ts_mantiksal_gun(r["started_at"], self.settings)
            pc["days"].add(day)
            pc["daily"][day] += sec

        # Tarih aralığındaki gün sayısı
        try:
            d1 = date_cls.fromisoformat(start_date)
            d2 = date_cls.fromisoformat(end_date)
            range_days = (d2 - d1).days + 1
        except Exception:
            range_days = 1

        result = []
        for cid, pc in per_course.items():
            days_worked = len(pc["days"])
            daily_avg = pc["total"] // days_worked if days_worked > 0 else 0
            # Hedef: bu aralıkta bu dersin günlük hedefi * gün sayısı (ders hedefi yoksa global)
            goal_sec = self._get_goal_seconds()
            total_goal = goal_sec * range_days if goal_sec > 0 else 0
            goal_pct = ilerleme_yuzdesi(pc["total"], total_goal)

            result.append({
                "course_id": cid,
                "name": pc["name"],
                "color": pc["color"],
                "total_seconds": pc["total"],
                "daily_avg_seconds": daily_avg,
                "days_worked": days_worked,
                "goal_pct": goal_pct,
            })
        result.sort(key=lambda x: -x["total_seconds"])
        return result

    # ------------------------------------------------------------------
    # Yardımcı: Günlük hedef (saniye)
    # ------------------------------------------------------------------
    def gunluk_hedef_sn(self) -> int:
        """Genel gunluk hedef (sn; work.daily_goal_minutes). Bilerek gunun uyarlanir/plan hedefi DEGIL: donemler ayni
        olcuyle karsilastirilir ve telefondaki Istatistik ayni sayiyi kullanir; ekranda "Genel hedef" yazar."""
        return self._get_goal_seconds()

    def _get_goal_seconds(self) -> int:
        try:
            minutes = int(self.settings.get("work.daily_goal_minutes", 240))
        except (TypeError, ValueError):
            minutes = 240
        return minutes * 60

    # ------------------------------------------------------------------
    # Tarih aralığı yardımcıları (UI için)
    # ------------------------------------------------------------------
    def get_today_range(self):
        today = mantiksal_bugun(self.clock, self.settings).isoformat()
        return today, today

    def get_last_n_days_range(self, n: int):
        today = mantiksal_bugun(self.clock, self.settings)
        start = today - timedelta(days=n - 1)
        return start.isoformat(), today.isoformat()

    def get_this_month_range(self):
        today = mantiksal_bugun(self.clock, self.settings)
        start = today.replace(day=1)
        return start.isoformat(), today.isoformat()

    def get_all_time_range(self):
        katil, kosul = yoksay_kosulu(self.db.conn, "ws")
        rows = self.db.conn.execute(
            f"SELECT ws.started_at FROM work_sessions ws{katil} WHERE ws.net_seconds IS NOT NULL AND ws.net_seconds > 0 "
            f"AND ws.started_at IS NOT NULL{kosul}").fetchall()
        gunler = [g for g in (ts_mantiksal_gun(r["started_at"], self.settings) for r in rows) if g]
        if gunler:
            return min(gunler), max(gunler)
        today = mantiksal_bugun(self.clock, self.settings).isoformat()
        return today, today
