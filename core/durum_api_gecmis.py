"""Durum API: telefon ders gecmisi (gun gun islenmis ozet; PC Istatistik sayfasiyla ayni sayilar)."""
from core.durum_api_sabitler import GECMIS_EN_FAZLA_GUN
from core.durum_api_metin import _tarih_metni


class GecmisApi:
    """DurumAPI'ye karistirilir: telefon ders gecmisi."""

    # ---- telefon ders gecmisi (2026-12-07): salt okunur; PC Istatistik sayfasiyla AYNI sayilar
    def gecmis_gunleri(self, bas=None, adet=GECMIS_EN_FAZLA_GUN, telefon_oturumlari=()):
        """Verili mantiksal gunlerin islenmis ozeti, artan sirada: bas (dahil, 'YYYY-MM-DD' | None = en eski veri gunu)
        ve sonrasindaki ilk `adet` (1..GECMIS_EN_FAZLA_GUN) verili gun. Yalniz okur; izin gerektirmez.
        Sayilar PC Istatistik servislerinden: d = stats_grafik_veri.gunluk_ders_serisi (StatsService toplamlariyla ayni:
        biten oturum, net_seconds > 0, silinmis ders ve yoksay=1 haric), saatlik_sn = stats_grafik_veri.saatlik_dakika (SANIYE,
        24 kova, gercek saat), k = KapanisServisi.bloklar (StatsService.get_block_stats ile ayni: net_sn > 0),
        t = d'ye giren oturumlardan id'si telefon_oturumlari icinde olanlarin net toplami.
        Donus: {gun_baslangic_saati, gunluk_hedef_sn | None, dersler: [{id, ad, renk, arsiv}],
                gunler: [{g, d: {"<ders_id>": sn}, saatlik_sn: [24 float], saatlik_ders_sn: {"<ders_id>": [24 float]},
                k: [sn], t: sn}], sonraki: ISO | None}. saatlik_ders_sn: saatlik_dakika'nin ders kirilimi (d'deki dersler).
        Gecersiz bas/adet: ValueError."""
        from core.gun import gun_baslangic_saati, mantiksal_aralik, mantiksal_gun_araligi, ts_mantiksal_gun
        from services.calisma_sorgusu import bitmis_oturumlar_aralik
        from services.kapanis_servisi import KapanisServisi
        from services.stats_grafik_veri import gunluk_ders_serisi, saatlik_dakika
        if isinstance(adet, bool) or not isinstance(adet, int) or not 1 <= adet <= GECMIS_EN_FAZLA_GUN:
            raise ValueError("adet")
        bas = _tarih_metni(bas) if bas is not None else None
        ayar = getattr(self._services, "settings", None)
        db = self._services.db
        conn = db.conn
        # Gun listesi istatistikle ayni tek sorgudan (services/calisma_sorgusu: biten, net > 0, yoksay=1 ve silinmis
        # ders haric): yalniz yoksayilan oturumu olan gun sayfalamada bos sayfa uretmez.
        satirlar = bitmis_oturumlar_aralik(conn, mantiksal_gun_araligi(bas, ayar)[0] if bas else "", "9999",
                                           dersli=True, pozitif=True)
        tum = sorted({g for g in (ts_mantiksal_gun(r["started_at"], ayar) for r in satirlar)
                      if g and (bas is None or g >= bas)})
        sayfa, sonraki = tum[:adet], (tum[adet] if len(tum) > adet else None)
        stats = getattr(self._services, "stats", None)
        sonuc = {"gun_baslangic_saati": gun_baslangic_saati(ayar),
                 "gunluk_hedef_sn": stats.gunluk_hedef_sn() if stats is not None else None,
                 "dersler": [{"id": int(c["id"]), "ad": c["name"], "renk": c.get("color"),
                              "arsiv": bool(c.get("is_archived"))}
                             for c in (dict(x) for x in self._services.courses.list_all())],
                 "gunler": [], "sonraki": sonraki}
        if not sayfa:
            return sonuc
        bas_iso, bit_iso = mantiksal_aralik(sayfa[0], sayfa[-1], ayar)
        konum = {g: i for i, g in enumerate(sayfa)}
        d = [{} for _ in sayfa]
        for ders in gunluk_ders_serisi(db, bas_iso, bit_iso, sayfa, ayar):
            for i, sn in enumerate(ders["saniye"]):
                if sn:
                    d[i][str(ders["ders_id"])] = int(sn)
        t = [0] * len(sayfa)
        tel = {x for x in telefon_oturumlari or () if isinstance(x, int) and not isinstance(x, bool)}
        if tel:
            for r in bitmis_oturumlar_aralik(conn, bas_iso, bit_iso, dersli=True, pozitif=True):
                i = konum.get(ts_mantiksal_gun(r["started_at"], ayar))
                if i is not None and r["id"] in tel:
                    t[i] += int(r["net_seconds"])
        kap = KapanisServisi(db, ayar, getattr(self._services, "clock", None), self._services.courses)
        for i, g in enumerate(sayfa):
            k = [int(b["net_sn"]) for b in kap.bloklar(g) if (b["net_sn"] or 0) > 0]
            if not d[i] and not k:
                continue                         # orn. yalniz silinmis derslerin yoksayilan oturumlari
            sd = saatlik_dakika(db, *mantiksal_gun_araligi(g, ayar)) if d[i] else {"toplam": [0.0] * 24, "dersler": []}
            # ders bazli saat dagilimi (2026-12-17): telefonun gunluk grafigi dersleri ayri renkte cizer; yalniz
            # d'deki (silinmemis, suresi olan) dersler
            saat_ders = {str(x["ders_id"]): x["saniye"] for x in sd["dersler"]
                         if str(x["ders_id"]) in d[i] and any(x["saniye"])}
            sonuc["gunler"].append({"g": g, "d": d[i], "saatlik_sn": sd["toplam"], "saatlik_ders_sn": saat_ders,
                                    "k": k, "t": t[i]})
        return sonuc
