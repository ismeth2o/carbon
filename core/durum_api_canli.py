"""Durum API: telefon /v2/durum alanlari (bugun, aktif oturum, mola, seri, koc durumu; salt okunur)."""
from datetime import datetime

from core.durum_api_sabitler import SERI_UST_GUN, _AKTIF_DURUM
from core.durum_api_metin import _guvenli
from core.durum_api_telefon import DIS_DERS_EN_FAZLA, MOLA_UST_SN


class TelefonDurumApi:
    """DurumAPI'ye karistirilir: telefon esitlemenin anlik durum okumalari."""

    def dersler(self):
        """Etkin dersler [{id, ad, renk}] (ders listesi sirasi)."""
        return [{"id": int(c["id"]), "ad": c["name"], "renk": c.get("color")}
                for c in (dict(x) for x in self._services.courses.list_active())]

    def bugun_detay(self):
        """{toplam_sn, hedef_sn, dersler: [{id, ad, renk, sn, plan_sn}]}: mantiksal bugun; sn = biten oturumlar (yoksay
        haric) + calisan oturumun o ana kadarki net suresi; plan_sn = gunun ders bazli hedefi (uyarlanir hedef dahil)."""
        from core.gun import mantiksal_gun_araligi
        from services.hedef_servisi import yoksay_kosulu
        bugun = self._bugun()
        bas, bit = mantiksal_gun_araligi(bugun, getattr(self._services, "settings", None))
        conn = self._services.db.conn
        katil, kosul = yoksay_kosulu(conn)
        sn = {r[0]: int(r[1] or 0) for r in conn.execute(
            f"SELECT w.course_id, SUM(w.net_seconds) FROM work_sessions w{katil} WHERE w.net_seconds IS NOT NULL "
            f"AND w.started_at >= ? AND w.started_at < ?{kosul} GROUP BY w.course_id", (bas, bit)).fetchall()}
        prg = self._prg()
        for cid, s in prg.canli_sn(bugun).items():
            sn[cid] = sn.get(cid, 0) + int(s or 0)
        plan = _guvenli(lambda: dict(prg.gun_hedef_plani(bugun) or {}), {}) or {}
        hedef = _guvenli(self.hedef) or {}
        adlar = {int(c["id"]): dict(c) for c in self._services.courses.list_all()}
        sira = [d["id"] for d in self.dersler()]
        kimlikler = [c for c in sira if c in plan or sn.get(c)] + sorted(
            c for c in set(plan) | {c for c, s in sn.items() if s} if c not in sira and c in adlar)
        dersler = [{"id": c, "ad": adlar.get(c, {}).get("name"), "renk": adlar.get(c, {}).get("color"),
                    "sn": int(sn.get(c, 0)), "plan_sn": int(plan.get(c, 0)) * 60} for c in kimlikler]
        return {"toplam_sn": int(sum(sn.values())), "hedef_sn": int(hedef.get("hedef_dk") or 0) * 60,
                "dersler": dersler}

    def aktif_oturum(self):
        """{ders_id, ders_adi, basladi (ISO), durum: calisiyor|duraklatildi|mola} | None."""
        d = self._durum()
        if d is None or not d.aktif_oturum:
            return None
        o = d.aktif_oturum
        cid = o.get("course_id", d.ders_id)
        c = self._services.courses.get(cid) if cid else None
        return {"ders_id": cid, "ders_adi": c["name"] if c else None, "basladi": o.get("started_at"),
                "durum": _AKTIF_DURUM.get(self.mod(), "calisiyor")}

    def telefon_mola_kurallari(self):
        """Telefonun bagli degilken tahmini mola hesabi icin (20 Aralik) etkin derslerin SIMDIKI mola kurali:
        {"<ders_id>": [calisma_dk, mola_dk, carpan]} (WorkService._award ile ayni ayarlar; en cok 200 ders). Salt okunur;
        telefon bununla yalniz GOSTERIR/kullandirir, esitlemede PC bakiyesi esastir."""
        sonuc = {}
        for c in (dict(x) for x in self._services.courses.list_active()):
            if len(sonuc) >= DIS_DERS_EN_FAZLA:
                break
            cid = int(c["id"])
            cfg = self._services.courses.get_settings_at(cid)
            try:
                wm, bm = float(cfg["work_minutes"]), float(cfg["break_minutes"])
                rm = float(cfg.get("reward_multiplier", 1.0) or 0.0)
            except (KeyError, TypeError, ValueError):
                continue
            sonuc[str(cid)] = [wm, bm, rm]
        return sonuc

    def mola_bakiye_sn(self):
        """Genel mola havuzu bakiyesi (sn; borc varsa negatif)."""
        return int(self._services.breaks.balance(0) or 0)

    # ---- gunluk kullanim (2026-12-12): /v2/durum ek alanlari (salt okunur; ozet() anahtar seti degismez)
    def telefon_seri(self):
        """{gun, bugun_tuttu}: hedef servisinin seri hesabi (seri_ozeti); gun 0..SERI_UST_GUN."""
        s = self._hedef_servisi().seri_ozeti()
        return {"gun": max(0, min(SERI_UST_GUN, int(s.get("seri") or 0))), "bugun_tuttu": bool(s.get("bugun_tuttu"))}

    def mola_durumu(self):
        """Suren mola (normal ya da ihtiyac molasi) {bitis: ISO +03:00, sure_sn} | None. Asim (mola suresi dolmus) mola
        sayilmaz. bitis = simdi + makinenin kalan suresi; sure_sn = molanin toplam suresi (en cok MOLA_UST_SN)."""
        sayfa = self._ana()
        makine = getattr(sayfa, "_makine", None) if sayfa is not None else None
        d = makine.durum if makine is not None else None
        if d is None or not (d.mola_modu or d.ihtiyac_modu) or d.bitis_ts is None:
            return None
        kalan = max(0, min(MOLA_UST_SN, int(makine.kalan_sn() or 0)))
        if kalan <= 0:
            return None
        sure = max(kalan, min(MOLA_UST_SN, int(d.planlanan_sn or 0)))
        # Bitis her istekte AYNI cikmali (telefon PC molasini bitis dizgesiyle tanir; oynarsa ayni uyari iki kez gelir).
        # kalan_sn() yukari yuvarlanmis tamsayi: simdi'nin kesirli kismiyla toplaninca bitis 1 sn oynuyordu. Kesin kalan
        # (bitis_ts - makine saati) en yakin saniyeye yuvarlanir; kalan_sn()'den (planlanan sinirli) fazla olmaz.
        kesin = float(kalan)
        try:
            kesin = max(0.0, min(float(kalan), float(d.bitis_ts) - float(makine.simdi())))
        except Exception:                                   # noqa: BLE001 - makine saati okunamazsa yuvarlanmis kalan
            pass
        simdi = self._simdi()
        bitis = datetime.fromtimestamp(round(simdi.timestamp() + kesin), tz=simdi.tzinfo)
        return {"bitis": bitis.isoformat(), "sure_sn": sure}

    def koc_durumu(self, bugun=None):
        """Gun durumu {durum: hedef_tamam | geride, eksik_dk 0..1440} | None (widget koc satiri).
        bugun_detay()'in saniyelerinden (widget cubuguyla ayni toplam; telefonun gunDurumu gibi eksik dakika YUKARI
        yuvarlanir). Hedef yoksa (0) None: telefon yerel davranir ("Hedef tamam" gitmez). bugun: ayni istekte zaten
        hesaplanmis bugun_detay() (hesap tekrari olmasin); verilmezse burada hesaplanir."""
        from services.koc_cumlesi import GERIDE, HEDEF_TAMAM
        b = bugun if bugun is not None else self.bugun_detay()
        hedef_sn = max(0, int(b.get("hedef_sn") or 0))
        if hedef_sn <= 0:
            return None
        toplam = max(0, int(b.get("toplam_sn") or 0))
        if toplam >= hedef_sn:
            return {"durum": HEDEF_TAMAM, "eksik_dk": 0}
        return {"durum": GERIDE, "eksik_dk": max(0, min(1440, -(-(hedef_sn - toplam) // 60)))}
