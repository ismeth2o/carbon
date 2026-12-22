"""Gunluk Kayit Defteri - Servis Katmani (timezone-aware)"""
import logging
from datetime import datetime, timedelta, timezone
from database.daily_log_repo import DailyLogRepo
from core.gun import gun_baslangic_saati, ilerleme_yuzdesi, mantiksal_bugun, mantiksal_gun_araligi, tr_simdi_metin

_log = logging.getLogger("derstakip.gunluk")
from core.sure_bicimi import sure_sn

_LOCAL_TZ = timezone(timedelta(hours=3))
GUNLUGE_EKLE_EN_FAZLA = 4000        # Koc'tan "Günlüğe ekle" ile eklenen bir parcanin ust siniri (karakter)


class DailyLogService:
    def __init__(self, db, work_service, courses_service, breaks_service,
                 penalties_service, settings_service, clock):
        self.db = db
        self.work = work_service
        self.courses = courses_service
        self.breaks = breaks_service
        self.penalties = penalties_service
        self.settings = settings_service
        self.clock = clock
        self.repo = DailyLogRepo(db)
        self.silme_dinleyicileri = []    # silinen oturum sozlugu ile cagrilir (gecmis gunun borcu yeniden hesaplanir)
        self.hedef = None                # HedefServisi (container baglar): gun hedefi hedef seridiyle ayni kaynaktan

    def _fetchone(self, sql, params=()):
        cur = self.db.conn.cursor()
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def _fetchall(self, sql, params=()):
        cur = self.db.conn.cursor()
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    # ---- gun toplami: hedef / borc / program / seri ile AYNI kural ----------------
    # Oturum TUMUYLE basladigi mantiksal gune sayilir (core/gun.py; gun basindan once baslayan onceki gune), yoksay=1
    # oturumlar toplama girmez, net sure duraklama/mola/asim olaylari dusulerek hesaplanir. Biten oturumlar
    # ProgramServisi'nin okuyucusuyla, calisan oturum canli okuyucuyla okunur (hedef seridi ile ayni iki kaynak).
    def _gun_toplamlari(self, date_str):
        """{ders_id: net_sn} = biten oturumlar + calisan oturumun o ana kadarki net suresi."""
        from types import SimpleNamespace
        from services.program_servisi import canli_okuyucu, mantiksal_okuyucu
        toplam = dict(mantiksal_okuyucu(self.db, lambda: gun_baslangic_saati(self.settings))(date_str))
        try:
            canli = canli_okuyucu(SimpleNamespace(work=self.work), self.settings)(date_str)
        except Exception:
            _log.exception("canli sure okunamadi")
            canli = {}
        for cid, sn in canli.items():
            toplam[cid] = toplam.get(cid, 0) + int(sn or 0)
        return {c: int(v) for c, v in toplam.items() if v}

    def _hedef_sn(self, date_str):
        """Gunun hedefi (sn): hedef seridiyle ayni kaynak (HedefServisi.gun_hedefi). Hedef servisi bagli degilse ya da
        hata verirse work.daily_goal_minutes (eski davranis)."""
        hedef = self.hedef
        if hedef is not None:
            try:
                return int(hedef.gun_hedefi(date_str)) * 60
            except Exception:
                _log.exception("gun hedefi okunamadi, genel hedef kullanildi")
        try:
            return int(self.settings.get("work.daily_goal_minutes", 240)) * 60
        except (TypeError, ValueError):
            return 240 * 60

    def get_daily_work_sessions(self, date_str):
        """Mantiksal gunde BASLAYAN oturumlar (baslangic sirasiyla). work_seconds = net sure (biten: kayitli net, suren:
        o ana kadarki net). yoksay=True olan oturum listede gorunur ama gun toplamina girmez."""
        bas, bit = mantiksal_gun_araligi(date_str, self.settings)
        from services.hedef_servisi import yoksay_kosulu
        katil, _ = yoksay_kosulu(self.db.conn)
        yoksay_alani = "COALESCE(ym.yoksay, 0)" if katil else "0"
        rows = self._fetchall(
            f"""SELECT w.id, w.course_id, w.started_at, w.ended_at, w.net_seconds, {yoksay_alani} AS yoksay
                FROM work_sessions w{katil}
                WHERE w.started_at >= ? AND w.started_at < ?
                ORDER BY w.started_at ASC, w.id ASC""", (bas, bit))
        course_map = {c["id"]: c for c in self.courses.list_all()}
        simdi = self.clock.now()
        result = []
        for r in rows:
            try:
                baslangic = _yerel(datetime.fromisoformat(r["started_at"]))
                bitis = _yerel(datetime.fromisoformat(r["ended_at"])) if r["ended_at"] else _yerel(simdi)
            except Exception:
                _log.warning("oturum zamani okunamadi: %r", r["started_at"])
                continue
            if r["net_seconds"] is not None:
                net = int(r["net_seconds"])
            else:
                try:
                    net = int(self.work.compute_net_seconds(r["id"]) or 0)
                except Exception:
                    _log.exception("canli sure okunamadi")
                    net = 0
            c = course_map.get(r["course_id"], {})
            result.append({
                "session_id": r["id"], "course_id": r["course_id"],
                "course_name": c.get("name", "?"),
                "course_color": c.get("color") or "#38bdf8",
                "start_time": baslangic.strftime("%H:%M"),
                "end_time": max(bitis, baslangic).strftime("%H:%M"),
                "work_seconds": max(0, net),
                "status": "tamamlandi" if r["ended_at"] else "devam ediyor",
                "yoksay": bool(r["yoksay"]),
            })
        return result

    def get_daily_summary(self, date_str):
        by_course = self._gun_toplamlari(date_str)
        total_work = sum(by_course.values())
        sessions = self.get_daily_work_sessions(date_str)
        course_map = {c["id"]: c for c in self.courses.list_all()}
        by_course_list = [
            {"course_id": cid,
             "course_name": course_map.get(cid, {}).get("name", "?"),
             "course_color": course_map.get(cid, {}).get("color") or "#38bdf8",
             "seconds": secs}
            for cid, secs in sorted(by_course.items(), key=lambda kv: -kv[1])
        ]

        goal_sec = self._hedef_sn(date_str)
        pct = ilerleme_yuzdesi(total_work, goal_sec)

        break_earned, break_used = self._break_stats_for_day(date_str)
        penalty_sec = self._penalty_for_day(date_str)
        tasks = self.repo.list_tasks(date_str)
        tasks_done = sum(1 for t in tasks if t["is_completed"])

        return {"date": date_str, "total_work_seconds": total_work,
                "goal_seconds": goal_sec, "goal_pct": pct,
                "by_course": by_course_list,
                "break_earned_seconds": break_earned, "break_used_seconds": break_used,
                "penalty_seconds": penalty_sec,
                "tasks_total": len(tasks), "tasks_done": tasks_done,
                "sessions_count": sum(1 for x in sessions if not x["yoksay"])}

    def _break_stats_for_day(self, date_str):
        """(kazanilan, kullanilan) sn: services/mola_siniflama tek kurali (Takvim ve ana sayfa ozetiyle ayni; ceza
        kullanilana eklenmez, ayri 'penalty_seconds' olarak gosterilir)."""
        from services.mola_siniflama import aralik_ozeti
        try:
            names = {c["name"] for c in self._fetchall("PRAGMA table_info(break_movements)")}
            amt = "amount_seconds" if "amount_seconds" in names else "delta_seconds"
            ts = "ts" if "ts" in names else "created_at"
            oz = aralik_ozeti(self.db.conn, *mantiksal_gun_araligi(date_str, self.settings),
                              miktar_kolonu=amt, zaman_kolonu=ts)
        except Exception:
            _log.exception("mola ozeti okunamadi")
            return 0, 0
        return oz.kazanilan, oz.kullanilan

    def _penalty_for_day(self, date_str):
        """O gun uygulanan toplam ceza (fis). Katsayi zaten dahil."""
        try:
            cur = self.db.conn.cursor()
            cur.execute(
                "SELECT COALESCE(SUM(penalty_seconds), 0) FROM penalties "
                "WHERE ts >= ? AND ts < ?",
                mantiksal_gun_araligi(date_str, self.settings))
            row = cur.fetchone()
            return int(row[0] or 0)
        except Exception:
            _log.exception("ceza ozeti okunamadi")
            return 0

    def get_daily_notes(self, date_str): return self.repo.get_notes(date_str)
    def save_daily_notes(self, date_str, data): self.repo.upsert_notes(date_str, data)
    def gunluge_ekle(self, date_str, metin):
        """Metni o gunun genel notunun SONUNA, saatli bir ayracla ekler (uzerine yazmaz; diger not alanlari korunur).
        Tek SQL ile ekler (okuma-yazma yarisi yok). Bolum "— Koç, SS:DD —" ile acilir, "— Koç sonu —" ile kapanir;
        durum_api aradaki her satiri "Koc'un onceki cevabi; veri" diye isaretler. Bos satirlar atilir. En fazla GUNLUGE_EKLE_EN_FAZLA karakter
        (fazlasi kirpilir + "…"). Ayni ayracli parca o gunun notunda zaten varsa eklemez.
        Donus: "eklendi" | "zaten" | "bos". Yazan uygulamadir (Koc'un yazma izni yok)."""
        import re
        metin = "\n".join(s.rstrip() for s in str(metin or "").strip().split("\n") if s.strip())
        if not metin:
            return "bos"
        # Cevap icindeki ayrac satiri bolumu erken kapatip kalanini kullanicinin kendi notu gibi gostermesin
        metin = "\n".join("› " + s if (s.strip() == "— Koç sonu —" or re.match(r"^— Koç, \d{2}:\d{2} —$", s.strip()))
                          else s for s in metin.split("\n"))
        if len(metin) > GUNLUGE_EKLE_EN_FAZLA:
            metin = metin[:GUNLUGE_EKLE_EN_FAZLA].rstrip() + "…"
        mevcut = self.repo.get_notes(date_str).get("general_note") or ""
        if re.search(r"(?m)^— Koç, \d{2}:\d{2} —\n" + re.escape(metin) + r"(?:\n— Koç sonu —|\n\n|\Z)", mevcut):
            return "zaten"
        try:
            saat = self.clock.now().strftime("%H:%M")
        except Exception:                        # noqa: BLE001
            saat = tr_simdi_metin()[11:16]
        parca = f"— Koç, {saat} —\n{metin}\n— Koç sonu —"
        try:
            simdi = self.clock.now_iso()                 # tek zaman damgasi bicimi (+03)
        except Exception:                                # noqa: BLE001
            simdi = tr_simdi_metin()
        cur = self.db.conn.cursor()
        cur.execute(
            """INSERT INTO daily_notes(date, general_note, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(date) DO UPDATE SET
                 general_note = CASE WHEN general_note = '' THEN excluded.general_note
                                     ELSE general_note || char(10) || char(10) || excluded.general_note END,
                 updated_at = excluded.updated_at""",
            (date_str, parca, simdi))
        self.db.conn.commit()
        return "eklendi"

    def get_daily_tasks(self, date_str): return self.repo.list_tasks(date_str)
    def add_task(self, date_str, title, subject_id=None): return self.repo.add_task(date_str, title, subject_id)
    def update_task(self, task_id, **fields): self.repo.update_task(task_id, **fields)
    def toggle_task(self, task_id): return self.repo.toggle_task(task_id)
    def delete_work_session(self, session_id):
        """Oturum + timeline olaylari + oturum ek satirlari silinir; oturumun mola odulu bakiyeden geri alinir (kaydi
        olmayan calismadan mola hakki kalmasin). Ceza korunur; gecmis gunun borcu yeniden hesaplanir.
        Hepsi tek islemde. Suren (bitmemis) oturum silinmez: ValueError (once Durdur)."""
        oturum = self.db.conn.execute("SELECT * FROM work_sessions WHERE id = ?", (session_id,)).fetchone()
        if oturum is not None and oturum["ended_at"] is None and oturum["net_seconds"] is None:
            raise ValueError("Süren oturum silinemez; önce Durdur'a basıp oturumu bitir.")
        try:
            with self.db.islem():
                if oturum is not None and hasattr(self.breaks, "oturum_odulunu_ayarla"):
                    self.breaks.oturum_odulunu_ayarla(session_id, False)
                cur = self.db.conn.cursor()
                cur.execute("DELETE FROM timeline_events WHERE session_id = ?", (session_id,))
                cur.execute("DELETE FROM work_sessions WHERE id = ?", (session_id,))
                from database.oturum_ekleri import oturum_eklerini_sil
                oturum_eklerini_sil(self.db.conn, [session_id])          # niyet/not/sonuc yetim kalmasin
        except Exception:
            _log.exception("oturum silinemedi")
            return False
        for f in list(self.silme_dinleyicileri):
            try:
                f(dict(oturum) if oturum is not None else {})
            except Exception:
                _log.exception("silme dinleyicisi hata verdi")
        return True

    def get_daily_report(self, date_str):
        s = self.get_daily_summary(date_str)
        lines = []
        bugun = str(date_str) == mantiksal_bugun(self.clock, self.settings).isoformat()
        if s["total_work_seconds"] > 0:
            lines.append(f"Toplam {_fmt(s['total_work_seconds'])} çalışıldı.")
        else:
            lines.append("Bugün henüz çalışma kaydı yok." if bugun else "Bu gün için çalışma kaydı yok.")
        if s["goal_seconds"] > 0 and s["total_work_seconds"] > 0:
            lines.append(f"{_fmt(s['goal_seconds'])} hedefin %{s['goal_pct']}'i tamamlandı.")
        if s["by_course"]:
            top = s["by_course"][0]
            lines.append(f"En çok {top['course_name']} çalışıldı ({_fmt(top['seconds'])}).")
        if s["penalty_seconds"] > 0:
            lines.append(f"{_fmt(s['penalty_seconds'])} ceza uygulandı.")
        if s["tasks_total"] > 0:
            lines.append(f"{s['tasks_total']} görevden {s['tasks_done']}'i tamamlandı.")
        else:
            lines.append(("Bugün" if bugun else "Bu gün") + " için görev eklenmemiş.")
        notes = self.get_daily_notes(date_str)
        if notes.get("exists") and notes.get("general_note"):
            lines.append("Gün sonu değerlendirmesi yazılmış.")
        return {"date": date_str, "lines": lines, "summary": s, "notes": notes}


def _yerel(dt):
    """Zaman damgasi -> +03 (metinde dilim yoksa +03 kabul edilir)."""
    return dt.replace(tzinfo=_LOCAL_TZ) if dt.tzinfo is None else dt.astimezone(_LOCAL_TZ)


_fmt = sure_sn                    # core/sure_bicimi (tek kaynak)

