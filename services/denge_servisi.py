"""P6: ders dengesi onerisi.

Son 7 mantiksal gunde her dersin plan payi (program_sablon / program_istisna; plan yoksa esit pay) ile gerceklesen payi
karsilastirilir; plana gore en geride kalan ders onerilir. Salt okunur (hicbir seye yazmaz).

oneri(gun, haric=()) -> {ders_id, ad, renk, sure_dk, gerceklesen_yuzde, gerekce} ya da None.
gerceklesen_yuzde = gerceklesen pay / plan payi (100 = planin tam payi).
"""
from datetime import timedelta
from statistics import median

from core.gun import mantiksal_aralik, mantiksal_bugun
from services.hedef_servisi import yoksay_kosulu
from services.program_servisi import etkin_plan_hesapla, tarih_coz

GUN_SAYISI = 7
MIN_BLOK_DK = 15
MAX_BLOK_DK = 50
MEDYAN_GUN = 60          # sure medyani icin bakilan gun sayisi
MIN_OTURUM_SN = 60       # bundan kisa oturumlar sure medyanina girmez


def _sinirla(dk):
    return int(min(MAX_BLOK_DK, max(MIN_BLOK_DK, round(dk / 5.0) * 5)))


class DengeServisi:
    def __init__(self, db, courses=None, settings=None, clock=None):
        self.db = db
        self.courses = courses
        self.settings = settings
        self.clock = clock

    @classmethod
    def servislerden(cls, services):
        return cls(services.db, getattr(services, "courses", None), getattr(services, "settings", None),
                   getattr(services, "clock", None))

    def bugun(self):
        return mantiksal_bugun(self.clock, self.settings)

    # ---------------------------------------------------------------- veri
    def _dersler(self):
        if self.courses is not None:
            return [dict(c) for c in self.courses.list_active()]
        return self.db.fetch_all("SELECT * FROM courses WHERE COALESCE(is_archived,0)=0 ORDER BY id")

    def _plan_dakikalari(self, gunler, gecerli):
        """{ders_id: toplam planli dk} (iptal edilen gunler sayilmaz)."""
        sablon = [tuple(r) for r in self.db.conn.execute(
            "SELECT gun, ders_id, hedef_dk, gecerli_baslangic FROM program_sablon")]
        iso = [g.isoformat() for g in gunler]
        istisna = [tuple(r) for r in self.db.conn.execute(
            f"SELECT tarih, ders_id, hedef_dk FROM program_istisna WHERE tarih IN ({','.join('?' * len(iso))})", iso)]
        iptal = {r[0] for r in self.db.conn.execute(
            f"SELECT tarih FROM program_iptal WHERE tarih IN ({','.join('?' * len(iso))})", iso)}
        toplam = {}
        for g in gunler:
            if g.isoformat() in iptal:
                continue
            for cid, dk in etkin_plan_hesapla(g, sablon, istisna, gecerli).items():
                toplam[cid] = toplam.get(cid, 0) + dk
        return toplam

    def _net_sn(self, bas_gun, bit_gun):
        bas, bit = mantiksal_aralik(bas_gun, bit_gun, self.settings)
        katil, kosul = yoksay_kosulu(self.db.conn)               # yoksay=1 oturumlar sayilmaz (hedef/seri ile ayni)
        return {r[0]: int(r[1] or 0) for r in self.db.conn.execute(
            f"SELECT w.course_id, SUM(w.net_seconds) FROM work_sessions w{katil} WHERE w.net_seconds IS NOT NULL "
            f"AND w.started_at >= ? AND w.started_at < ?{kosul} GROUP BY w.course_id", (bas, bit))}

    def blok_suresi(self, ders_id):
        """Dersin onerilen blok suresi (dk, 15-50): son 60 gundeki >=60 sn oturumlarin medyani; veri yoksa ders ayari."""
        bugun = self.bugun()
        bas, bit = mantiksal_aralik(bugun - timedelta(days=MEDYAN_GUN), bugun, self.settings)
        sn = [r[0] for r in self.db.conn.execute(
            "SELECT w.net_seconds FROM work_sessions w LEFT JOIN oturum_meta m ON m.session_id=w.id "
            "WHERE w.course_id=? AND w.net_seconds>=? AND w.started_at>=? AND w.started_at<? "
            "AND COALESCE(m.yoksay,0)=0", (ders_id, MIN_OTURUM_SN, bas, bit))] if self._meta_var() else [
            r[0] for r in self.db.conn.execute(
                "SELECT net_seconds FROM work_sessions WHERE course_id=? AND net_seconds>=? "
                "AND started_at>=? AND started_at<?", (ders_id, MIN_OTURUM_SN, bas, bit))]
        if sn:
            return _sinirla(median(sn) / 60.0)
        dk = 25
        try:
            ayar = self.courses.get_settings_at(ders_id)
            dk = float(ayar.get("work_minutes") or 25)
        except Exception:
            pass
        return _sinirla(dk)

    def _meta_var(self):
        return self.db.conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='oturum_meta'").fetchone() is not None

    # ---------------------------------------------------------------- hesap
    def siralama(self, gun=None):
        """En geride kalandan basa: [{ders_id, ad, renk, plan_pay, gercek_pay, oran, yuzde, plan_var}]."""
        gun = tarih_coz(gun) if gun is not None else self.bugun()
        gunler = [gun - timedelta(days=i) for i in range(GUN_SAYISI - 1, -1, -1)]
        dersler = self._dersler()
        if not dersler:
            return []
        idler = {c["id"] for c in dersler}
        plan = {cid: dk for cid, dk in self._plan_dakikalari(gunler, idler).items() if dk > 0}
        plan_var = bool(plan)
        if not plan_var:
            plan = {c["id"]: 1 for c in dersler}                     # plan yok: esit pay
        net = self._net_sn(gunler[0], gunler[-1])
        plan_top = float(sum(plan.values()))
        net_top = float(sum(net.get(cid, 0) for cid in plan))
        sira = {c["id"]: i for i, c in enumerate(dersler)}
        ad = {c["id"]: c for c in dersler}
        satirlar = []
        for cid, p in plan.items():
            plan_pay = p / plan_top
            gercek = (net.get(cid, 0) / net_top) if net_top > 0 else 0.0
            oran = gercek / plan_pay
            satirlar.append({"ders_id": cid, "ad": ad[cid]["name"], "renk": ad[cid].get("color"),
                             "plan_pay": plan_pay, "gercek_pay": gercek, "oran": oran,
                             "yuzde": int(round(oran * 100)), "plan_var": plan_var})
        satirlar.sort(key=lambda s: (s["oran"], -s["plan_pay"], sira.get(s["ders_id"], 10 ** 6)))
        return satirlar

    def bugun_dk(self, gun=None):
        gun = tarih_coz(gun) if gun is not None else self.bugun()
        return {cid: sn / 60.0 for cid, sn in self._net_sn(gun, gun).items()}

    def oneri(self, gun=None, haric=()):
        """Oneri sozlugu ya da None (ders yok / hepsi icin bugun yeterince calisildi / hepsi haric tutuldu).
        haric: 'baska oner' ile gecilen ders id'leri."""
        satirlar = self.siralama(gun)
        if not satirlar:
            return None
        bugun = self.bugun_dk(gun)
        haric = set(haric or ())
        for s in satirlar:
            if s["ders_id"] in haric:
                continue
            sure = self.blok_suresi(s["ders_id"])
            if bugun.get(s["ders_id"], 0) >= sure:          # bugun zaten yeterli: siradakine gec
                continue
            if s["plan_var"]:
                gerekce = f"son {GUN_SAYISI} günde plana göre %{s['yuzde']}"   # ek almayan kalip (%13'ü / %5'i uyumu gerekmez)
            else:
                gerekce = f"son {GUN_SAYISI} günde en az çalıştığın derslerden"
            return {"ders_id": s["ders_id"], "ad": s["ad"], "renk": s["renk"], "sure_dk": sure,
                    "gerceklesen_yuzde": s["yuzde"], "gerekce": gerekce}
        return None
