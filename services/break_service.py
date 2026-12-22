"""Mola defteri (bakiye) ve ihtiyac molasi kotasi.

ODUL BAGI: calisma odulu hareketi oturuma baglidir (ref_id 'oturum:<id>'; eski kayitlarda o oturumun
'work' olayinin bitis ani). Oturum silinince, "Sifirla"nca ya da yoksayilinca (yanlislikla basladi) odulu
`oturum_odulunu_ayarla` ile geri alinir (ODUL_IPTAL); yoksay kaldirilinca yeniden verilir (ODUL_GERI). Ceza korunur.

SAAT HILESI: ihtiyac molasi gunluk hakki 'bugun'e gore sayilir. Saat ileri alinip (yarina) hak harcanip geri
alinarak hak cogaltilamasin diye: gun siniri ve kayit ani iki saatin ERKEN anindan (core/guvenli_saat; uygulama
acikken saat ileri alinsa da kaymaz) hesaplanir, sayimda gun basindan sonraki TUM kayitlar (ileri tarihli olanlar da)
sayilir. Sahte saatli testlerde (clock._fake) eski davranis.
"""
from datetime import datetime

from core.gun import mantiksal_gun_araligi
from database.repositories import BreaksRepo

ODUL_NEDENLERI = ("work", "penalty_clear")      # calisma odulu hareketleri (WorkService._award)
ODUL_IPTAL = "odul_iptal"                        # silinen / yoksayilan oturumun odulu geri alindi (eksi)
ODUL_GERI = "odul_geri"                          # yoksay geri alindi: odul yeniden verildi (arti)


class BreakService:
    def __init__(self, db, clock, settings=None, iki_saat=None):
        self.db = db
        self.clock = clock
        self.settings = settings
        self.repo = BreaksRepo(db)
        self._iki_saat = iki_saat

    def _simdi(self):
        """Uygulama saati; gercek saatte iki saatin erken anindan ileri gecmez (saat ileri alinsa da)."""
        now = self.clock.now()
        iki = self._iki_saat
        if iki is None and getattr(self.clock, "_fake", True) is None:
            from core import guvenli_saat as gs
            iki = gs.varsayilan()
        if iki is None or now.tzinfo is None:
            return now
        try:
            erken = datetime.fromtimestamp(float(iki.oku().erken), now.tzinfo)
        except Exception:
            return now
        return min(now, erken)

    def add_earned(self, cid, amount, reason="work", ref_id=None, kaynak_ts=None):
        """kaynak_ts: hareketin ait oldugu an (gun ozetleri icin; database/repositories.BreaksRepo.add)."""
        if amount <= 0:
            return
        self.repo.add(0, self.clock.now_iso(), amount, reason, ref_id, kaynak_ts=kaynak_ts)

    def use(self, cid, amount, reason="planned_break", ref_id=None, kaynak_ts=None):
        if amount <= 0:
            return
        self.repo.add(0, self.clock.now_iso(), -amount, reason, ref_id, kaynak_ts=kaynak_ts)

    def son_mola_dusumu_ani(self):
        """PC'de bakiyeden yapilan son planli mola dusumunun ait oldugu an (ISO) | None. Iade bu ana baglanir: gun
        sinirini asan molanin iadesi dusumle ayni gune sayilir."""
        try:
            r = self.db.conn.execute(
                "SELECT ts FROM break_movements WHERE reason = 'planned_break' AND ref_id IS NULL "
                "ORDER BY id DESC LIMIT 1").fetchone()
        except Exception:
            return None
        return r[0] if r else None

    def oturum_gunu_ani(self, oturum_id):
        """Oturumun gun atamasinda kullanilan an (baslangici, ISO) | None. Odul ve odul duzeltmeleri buna baglanir."""
        try:
            r = self.db.conn.execute("SELECT started_at FROM work_sessions WHERE id = ?", (int(oturum_id),)).fetchone()
        except Exception:
            return None
        return r[0] if r else None

    def balance(self, cid=None):
        """Genel mola bakiyesi (sn). Tek havuz (course_id=0): cid tarihsel, yok sayilir."""
        return self.repo.balance(0)

    def gun_ozeti(self, gun):
        """Gunun MolaOzeti'si (sn): Gunluk, Takvim ve ana sayfa ile ayni siniflama (services/mola_siniflama)."""
        from services.mola_siniflama import aralik_ozeti
        return aralik_ozeti(self.db.conn, *mantiksal_gun_araligi(gun, self.settings))

    def movements(self, cid, limit=200):
        return self.repo.list_for_course(cid, limit)

    # ---- ihtiyac molasi: mola defterinden (bakiyeden) bagimsiz ayri tablo ----
    def _ensure_need_table(self):
        self.db.conn.execute(
            "CREATE TABLE IF NOT EXISTS need_breaks("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL, "
            "ts TEXT NOT NULL, used_seconds INTEGER NOT NULL, overdue_seconds INTEGER NOT NULL DEFAULT 0)")
        self.db.conn.commit()

    def log_need_break(self, cid, used_seconds, overdue_seconds=0):
        """Ihtiyac molasi kaydi ekler; kayit id'sini dondurur."""
        self._ensure_need_table()
        cur = self.db.conn.execute(
            "INSERT INTO need_breaks(course_id, ts, used_seconds, overdue_seconds) VALUES (?,?,?,?)",
            (cid, self._simdi().isoformat(), int(used_seconds), int(overdue_seconds)))
        self.db.conn.commit()
        return cur.lastrowid

    def set_need_break_used(self, row_id, used_seconds):
        """Erken biten ihtiyac molasinda yalniz gercekten kullanilan sureyi yazar."""
        self._ensure_need_table()
        self.db.conn.execute("UPDATE need_breaks SET used_seconds = ? WHERE id = ?",
                             (max(0, int(used_seconds)), row_id))
        self.db.conn.commit()

    def _day_bounds(self):
        """Uygulamanin gunu (core.gun tek kurali; general.day_start_hour, varsayilan 04:00), iki saatin erken anina gore.
        (baslangic, bitis) ISO."""
        from datetime import timedelta
        from core.gun import gun_baslangic_saati
        now = self._simdi()
        if now.tzinfo is not None:
            from core.gun import TR
            now = now.astimezone(TR)
        gun = (now.replace(tzinfo=None) - timedelta(hours=gun_baslangic_saati(self.settings))).date()
        bas, bit = mantiksal_gun_araligi(gun, self.settings)
        if now.tzinfo is None:                   # dilimsiz (eski/sahte) saat: dilimsiz karsilastirma
            from core.gun import YEREL_OFFSET
            bas, bit = bas.replace(YEREL_OFFSET, ""), bit.replace(YEREL_OFFSET, "")
        return bas, bit

    def need_break_count_today(self):
        """Bugunku (gun basi saatine gore) ihtiyac molasi sayisi - tum dersler, gunluk hak icin."""
        self._ensure_need_table()
        a, _ = self._day_bounds()
        # Ust sinir yok: saat ilerideyken yazilmis (ileri tarihli) kayitlar da bugunun hakkindan sayilir.
        row = self.db.conn.execute(
            "SELECT COUNT(*) FROM need_breaks WHERE ts >= ?", (a,)).fetchone()
        return int(row[0] or 0)

    def need_break_total_today(self, cid=None):
        """Bugunku ihtiyac molasi toplami (sn; kullanilan + gecikme) - tum dersler (cid tarihsel, yok sayilir).
        need_break_count_today ile ayni aralik: saat ilerideyken yazilmis kayitlar da bugune sayilir."""
        self._ensure_need_table()
        a, _ = self._day_bounds()
        row = self.db.conn.execute(
            "SELECT COALESCE(SUM(used_seconds + overdue_seconds), 0) FROM need_breaks WHERE ts >= ?", (a,)).fetchone()
        return int(row[0] or 0)

    # ---- oturum odulu
    def _odul_refleri(self, oturum_id):
        from services.work_service import odul_ref
        refler = [odul_ref(oturum_id)]
        try:                                      # eski kayitlar: ref_id = o oturumun 'work' olayinin bitis ani
            refler += [r[0] for r in self.db.conn.execute(
                "SELECT end_ts FROM timeline_events WHERE session_id = ? AND event_type = 'work' AND end_ts IS NOT NULL",
                (int(oturum_id),)).fetchall()]
        except Exception:
            pass
        return refler

    def oturum_odulu(self, oturum_id):
        """(kazanilan, duzeltme): oturumun calisma odulu toplami ve odul_iptal/odul_geri toplami (sn)."""
        refler = self._odul_refleri(oturum_id)
        yer = ",".join("?" * len(refler))
        kazanilan = duzeltme = 0
        for miktar, neden in self.db.conn.execute(
                f"SELECT amount_seconds, reason FROM break_movements WHERE ref_id IN ({yer})", refler).fetchall():
            if neden in ODUL_NEDENLERI:
                kazanilan += int(miktar or 0)
            elif neden in (ODUL_IPTAL, ODUL_GERI):
                duzeltme += int(miktar or 0)
        return kazanilan, duzeltme

    def oturum_odulunu_ayarla(self, oturum_id, gecerli):
        """Oturumun calisma odulunu bakiyede gecerli (True: verilmis) ya da gecersiz (False: geri alinmis) yapar.
        Idempotent; yalniz fark yazilir. Oturum SILINMEDEN once cagrilmali (eski kayitlarin bagi olaylardan okunur).
        -> yazilan fark (sn)."""
        from services.work_service import odul_ref
        kazanilan, duzeltme = self.oturum_odulu(oturum_id)
        fark = (kazanilan if gecerli else 0) - (kazanilan + duzeltme)
        if fark:
            self.repo.add(0, self.clock.now_iso(), fark, ODUL_GERI if fark > 0 else ODUL_IPTAL, odul_ref(oturum_id),
                          kaynak_ts=self._odul_kaynak_ani(oturum_id))
        return fark

    def _odul_kaynak_ani(self, oturum_id):
        """Odul duzeltmesinin ait oldugu an: oturumun baslangici; oturum satiri yoksa odul hareketlerinin en erken
        ait oldugu an. Dun silinen oturumun odul iptali dunun kazancindan duser (bugunun degil)."""
        an = self.oturum_gunu_ani(oturum_id)
        if an is not None:
            return an
        refler = self._odul_refleri(oturum_id)
        yer = ",".join("?" * len(refler))
        from services.mola_siniflama import gun_ifadesi
        try:
            r = self.db.conn.execute(f"SELECT MIN({gun_ifadesi(self.db.conn)}) FROM break_movements "
                                     f"WHERE ref_id IN ({yer}) AND reason IN (?, ?)", refler + list(ODUL_NEDENLERI)).fetchone()
        except Exception:
            return None
        return r[0] if r else None
