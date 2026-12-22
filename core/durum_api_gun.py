"""Durum API: son gun kapanisi ve bir mantiksal gunun ayrintili ozeti (salt okunur)."""
import logging

from core.durum_api_sabitler import KISISEL_NOTLAR
from core.durum_api_metin import (
    _NOT_ALANLARI, _KAPANIS_ALANLARI, _guvenli, _satirlar, _genel_not_satirlari, _tarih_metni)

_log = logging.getLogger("derstakip.durum_api")


class GunAyrintisiApi:
    """DurumAPI'ye karistirilir: gun kapanisi ve gun ayrintisi."""

    def _mola_ozeti(self, bas, bit):
        """{"n": planli mola adedi, "s": kullanilan mola sn}: Gunluk, Takvim ve ana sayfa ile ayni kural
        (services/mola_siniflama: erken bitirilen molanin iadesi dusulur, ceza haric, hareketin ait oldugu gun)."""
        from services.mola_siniflama import aralik_ozeti, planli_mola_sayisi
        try:
            conn = self._services.db.conn
            return {"n": planli_mola_sayisi(conn, bas, bit), "s": aralik_ozeti(conn, bas, bit).kullanilan}
        except Exception as e:                   # noqa: BLE001 - eksik tablo vb. ozeti bozmasin
            _log.warning(f"mola ozeti okunamadi: {e}")
            return {"n": 0, "s": 0}

    def son_kapanis(self):
        db = self._services.db
        var = db.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gun_ozeti'").fetchone()
        if not var:
            return None
        r = db.fetch_one("SELECT tarih, ruh_hali, kotu_gun, yarin_hedef_dk FROM gun_ozeti "
                         "WHERE kapanis_ts IS NOT NULL ORDER BY tarih DESC LIMIT 1")
        if not r:
            return None
        sonuc = {"tarih": r["tarih"], "ruh_hali": r["ruh_hali"], "kotu_gun": bool(r["kotu_gun"]),
                 "yarin_hedef_dk": r["yarin_hedef_dk"], "notlar": None}
        if self.izin_var(KISISEL_NOTLAR):
            from database.daily_log_repo import DailyLogRepo
            n = DailyLogRepo(db).get_notes(r["tarih"]) or {}
            sonuc["notlar"] = {k: (n.get(alan) or "") for k, alan in _NOT_ALANLARI}
            # genel nota "Günlüğe ekle" ile eklenen Koç cevaplari isaretli gider (kullanicinin notu sanilmasin)
            sonuc["notlar"]["genel"] = "\n".join(_genel_not_satirlari(n.get("general_note")))
        return sonuc

    def kapanis_izi(self):
        """(tarih, kapanis_ts) son kapanis kaydi; yoksa None (yeni kapanis yapildi mi diye yoklamak icin)."""
        r = self._sorgu("SELECT tarih, kapanis_ts FROM gun_ozeti WHERE kapanis_ts IS NOT NULL "
                        "ORDER BY tarih DESC LIMIT 1")
        return (r[0]["tarih"], r[0]["kapanis_ts"]) if r else None

    # ---- gun ayrintisi
    def _oturumlar(self, gun):
        from core.gun import mantiksal_gun_araligi
        bas, bit = mantiksal_gun_araligi(gun, getattr(self._services, "settings", None))
        db = self._services.db
        try:
            satirlar = db.fetch_all(
                "SELECT w.id AS sid, c.name AS ders, COALESCE(w.net_seconds,0) AS net, m.konu AS konu, m.sonuc AS sonuc, "
                "m.odak_puani AS odak, COALESCE(m.yoksay,0) AS yoksay FROM work_sessions w "
                "LEFT JOIN courses c ON c.id=w.course_id LEFT JOIN oturum_meta m ON m.session_id=w.id "
                "WHERE w.started_at >= ? AND w.started_at < ? ORDER BY w.started_at, w.id", (bas, bit))
        except Exception:                        # noqa: BLE001 - oturum_meta yoksa
            satirlar = self._sorgu(
                "SELECT w.id AS sid, c.name AS ders, COALESCE(w.net_seconds,0) AS net, NULL AS konu, "
                "NULL AS sonuc, NULL AS odak, 0 AS yoksay FROM work_sessions w "
                "LEFT JOIN courses c ON c.id=w.course_id WHERE w.started_at >= ? AND w.started_at < ? "
                "ORDER BY w.started_at, w.id", (bas, bit))
        return [{"sid": r["sid"], "ders": r["ders"] or "?", "konu": (r["konu"] or "").strip(), "dk": int(r["net"]) // 60,
                 "sonuc": r["sonuc"] or "", "odak": r["odak"], "yoksay": bool(r["yoksay"])} for r in satirlar]

    def gun_ozeti_detay(self, tarih=None):
        """Bir mantiksal gunun ayrintili, salt okunur ozeti. Donus anahtarlari: tarih, hedef/seri (yalniz bugun icin),
        yapilan_dk, dersler, oturumlar [{ders, dk, sonuc, odak (+ konu: izinle)}], oturum_sayisi, blok_sayisi, odak_ort,
        mola, ceza, kapanis, notlar.
        kapanis: {ruh_hali, kotu_gun, yarin_hedef_dk, sayilar{bitti,yarim,zor,yarin_ilk_is}} (+ ayni adli metin listeleri:
        yalniz `kisisel_notlar` izniyle); notlar: yalniz izinle {genel, oturum_notlari}, aksi halde None."""
        from core.gun import mantiksal_gun_araligi
        bugun = self._bugun()
        g = _tarih_metni(tarih) or bugun.isoformat()
        izin = self.izin_var(KISISEL_NOTLAR)
        bas, bit = mantiksal_gun_araligi(g, getattr(self._services, "settings", None))
        tum = self._oturumlar(g)
        sayilan = [o for o in tum if not o["yoksay"]]

        dersler = {}
        for o in sayilan:
            d = dersler.setdefault(o["ders"], {"ders": o["ders"], "dk": 0, "oturum": 0})
            d["dk"] += o["dk"]
            d["oturum"] += 1
        odaklar = [int(o["odak"]) for o in sayilan if o["odak"] is not None]

        hedef = seri = None
        if g == bugun.isoformat():
            hedef = _guvenli(self.hedef)
            seri = _guvenli(self.seri)
        blok_sayisi = None
        try:
            from services.kapanis_servisi import KapanisServisi
            blok_sayisi = len(KapanisServisi.servislerden(self._services).bloklar(g))
        except Exception as e:                   # noqa: BLE001
            _log.warning(f"bloklar okunamadi: {e}")

        bos = [{"n": 0, "s": 0}]
        ceza = (self._sorgu("SELECT COUNT(*) AS n, COALESCE(SUM(penalty_seconds),0) AS s FROM penalties "
                            "WHERE ts >= ? AND ts < ?", (bas, bit)) or bos)[0]
        mola = self._mola_ozeti(bas, bit)
        ihtiyac = (self._sorgu("SELECT COUNT(*) AS n, COALESCE(SUM(used_seconds),0) AS s FROM need_breaks "
                               "WHERE ts >= ? AND ts < ?", (bas, bit)) or bos)[0]

        kapanis = None
        ozet = self._sorgu("SELECT ruh_hali, kotu_gun, yarin_hedef_dk, kapanis_ts FROM gun_ozeti WHERE tarih=?", (g,))
        notlar = self._sorgu("SELECT learned, incomplete, difficulties, tomorrow_plan, general_note FROM daily_notes "
                             "WHERE date=?", (g,))
        if ozet and ozet[0].get("kapanis_ts"):
            n = notlar[0] if notlar else {}
            kapanis = {"ruh_hali": ozet[0]["ruh_hali"], "kotu_gun": bool(ozet[0]["kotu_gun"]),
                       "yarin_hedef_dk": ozet[0]["yarin_hedef_dk"],
                       "sayilar": {k: len(_satirlar(n.get(alan))) for k, alan in _KAPANIS_ALANLARI}}
            if izin:                             # kullanicinin kendi yazdigi serbest metinler
                for k, alan in _KAPANIS_ALANLARI:
                    kapanis[k] = _satirlar(n.get(alan))

        serbest = None
        if izin:
            serbest = {"genel": _genel_not_satirlari(notlar[0].get("general_note")) if notlar else [], "oturum_notlari": []}
            for r in self._sorgu("SELECT n.not_metni AS t FROM oturum_notu n JOIN work_sessions w ON w.id=n.session_id "
                                 "WHERE w.started_at >= ? AND w.started_at < ? ORDER BY w.started_at", (bas, bit)):
                serbest["oturum_notlari"] += _satirlar(r["t"])

        gun_hedefi = None                        # o gunun kayitli hedefi (gecmis gunlerde de; koc onerisi 5)
        if hedef:
            gun_hedefi = hedef.get("hedef_dk")
        else:
            hk = self._sorgu("SELECT etkin_dk, kucultuldu_dk FROM hedef_gecmisi WHERE tarih=?", (g,))
            if hk:
                gun_hedefi = hk[0]["kucultuldu_dk"] if hk[0]["kucultuldu_dk"] is not None else hk[0]["etkin_dk"]
        alanlar = ("ders", "dk", "sonuc", "odak") + (("konu",) if izin else ())
        return {"tarih": g, "hedef": hedef, "gun_hedefi_dk": gun_hedefi, "seri": seri,
                "yapilan_dk": sum(o["dk"] for o in sayilan),
                "dersler": sorted(dersler.values(), key=lambda d: -d["dk"]),
                "oturumlar": [{k: o[k] for k in alanlar} for o in sayilan],
                "oturum_sayisi": len(sayilan), "blok_sayisi": blok_sayisi,
                "odak_ort": round(sum(odaklar) / len(odaklar), 1) if odaklar else None,
                "mola": {"adet": int(mola["n"]), "dk": int(mola["s"]) // 60,
                         "ihtiyac_adet": int(ihtiyac["n"]), "ihtiyac_dk": int(ihtiyac["s"]) // 60},
                "ceza": {"adet": int(ceza["n"]), "dk": int(ceza["s"]) // 60},
                "kapanis": kapanis, "notlar": serbest}
