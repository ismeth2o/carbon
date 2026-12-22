import json
from database.repositories import CoursesRepo, CourseSettingsRepo

DCS = {
    'work_minutes': 60.0,
    'break_minutes': 10.0,
    'unauthorized_penalty_multiplier': 2.0,
    'reward_multiplier': 1.0,
    'need_break_enabled': 1,
    'daily_goal_minutes': None,
    'weekly_goal_minutes': None,
    'notifications_json': '{}'
}

class CourseService:
    def __init__(self, db, s, c):
        self.db = db
        self.courses = CoursesRepo(db)
        self.cs = CourseSettingsRepo(db)
        self.clock = c

    def create(self, name, color, icon=None, work_minutes=60.0, break_minutes=10.0, penalty_multiplier=2.0, reward_multiplier=1.0, daily_goal_minutes=None, weekly_goal_minutes=None):
        cid = self.courses.create(name, color, icon)
        notif_data = json.dumps({'reward_multiplier': float(reward_multiplier)})
        self.cs.insert(
            cid, 
            self.clock.now_iso(), 
            work_minutes, 
            break_minutes, 
            penalty_multiplier, 
            1, 
            daily_goal_minutes, 
            weekly_goal_minutes, 
            notif_data
        )
        return self.courses.get(cid)

    def get(self, cid):
        return self.courses.get(cid)

    def list_active(self):
        return self.courses.list_active()

    def list_all(self):
        return self.courses.list_all()

    def update(self, course_id, name=None, color=None, icon=None):
        """Ders bilgilerini gunceller (name/color/icon)."""
        self.courses.update(course_id, name=name, color=color, icon=icon)
        return self.get(course_id)

    def archive(self, cid):
        self.courses.update(cid, is_archived=1)

    def delete(self, cid):
        """Dersi ve gecmisini (oturumlar, zaman cizelgesi: ON DELETE CASCADE) siler. Borc gecmisi KORUNUR: dersin
        devir satirlari da CASCADE ile gider; o gunun baska satiri kalmayacaksa yerine 'islendi' isareti (NULL, 0)
        yazilir. Yoksa gun islenmemis gorunup (7 gunluk pencerede) dersin oturumlari olmadan yeniden hesaplanir,
        pencere disinda zincir kopardi. Diger derslerin borclari degismez. Oturum ek satirlari (niyet, not, sonuc)
        da silinir (yetim kalmasin). need_breaks korunur: gunun ihtiyac molasi hakki sayimi degismesin.

        Mola odulu KASITLI olarak geri ALINMAZ (oturum silme / yoksaymanin aksine): oturum silmek "bu kayit
        yanlis" demektir, ders silmek ise ders listesini temizlemektir; o derste gercekten calisilarak kazanilmis ve
        belki kullanilmis mola sonradan borca donmesin. Yanlis kayitlar once Gunluk sayfasindan silinmelidir."""
        from database.oturum_ekleri import oturum_eklerini_sil
        conn = self.db.conn
        try:
            simdi = self.clock.now_iso() if self.clock is not None else None
            for (reason,) in conn.execute(
                    "SELECT DISTINCT reason FROM debts WHERE course_id = ? AND reason LIKE 'deficit:%'", (cid,)).fetchall():
                kalan = conn.execute("SELECT 1 FROM debts WHERE reason = ? AND (course_id IS NULL OR course_id != ?) "
                                     "LIMIT 1", (reason, cid)).fetchone()
                if kalan is None:
                    conn.execute("INSERT INTO debts (course_id, amount, reason, created_at) VALUES (NULL, 0, ?, ?)",
                                 (reason, simdi))
            oturumlar = [r[0] for r in conn.execute("SELECT id FROM work_sessions WHERE course_id = ?", (cid,))]
            oturum_eklerini_sil(conn, oturumlar)
        except Exception:
            conn.rollback()
            raise
        self.courses.delete(cid)                         # ayni islemde: DELETE + commit

    def get_settings_at(self, cid, ts=None):
        ts = ts or self.clock.now_iso()
        r = self.cs.get_at(cid, ts)
        if r is None:
            res = dict(DCS)
            res['course_id'] = cid
            return res
        
        res = dict(r)
        try:
            notifs = json.loads(res.get('notifications_json', '{}'))
            res['reward_multiplier'] = float(notifs.get('reward_multiplier', 1.0))
        except (TypeError, ValueError, AttributeError):      # bozuk / bos notifications_json
            res['reward_multiplier'] = 1.0
        return res

    def update_settings(self, cid, at_ts=None, **ch):
        cur = self.get_settings_at(cid, at_ts)
        p = dict(
            course_id=cid, 
            effective_from=at_ts or self.clock.now_iso()
        )
        for k in ['work_minutes', 'break_minutes', 'unauthorized_penalty_multiplier', 'need_break_enabled', 'daily_goal_minutes', 'weekly_goal_minutes']:
            p[k] = ch.get(k, cur[k])
        
        rm = ch.get('reward_multiplier', cur.get('reward_multiplier', 1.0))
        try:
            notifs = json.loads(cur.get('notifications_json', '{}'))
        except:
            notifs = {}
        notifs['reward_multiplier'] = float(rm)
        p['notifications_json'] = json.dumps(notifs)

        self.cs.insert(**p)
        return self.get_settings_at(cid, p['effective_from'])


def ders_kullanimda(services, cid):
    """Ders su an bir oturumda / molada mi? Silme ON DELETE CASCADE ile calisan oturumu da siler; ana sayfa
    olmayan bir oturumu surdurur, asim cezasi silinmis derse yazilir. -> True ise silinmez. Okunamazsa False."""
    try:
        aktif = services.work.get_active()
        if aktif and aktif.get("course_id") == cid and aktif.get("net_seconds") is None:
            return True
    except Exception:
        pass
    try:
        from database.ekler.aktif_durum import AktifDurumDeposu
        kayit = AktifDurumDeposu(services.db).oku()
        if kayit and kayit.get("ders_id") == cid and kayit.get("mod") not in (None, "BOS"):
            return True
    except Exception:
        pass
    return False
