"""Istatistik sayfasinin cizimleri (stats_page'den ayrildi): metrik kartlari, ders halkasi, zaman grafigi ve ders
tablosu. StatsPage bu sinifi karisim (mixin) olarak alir; veri ve durum StatsPage'dedir."""
from datetime import date
 
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel
 
from ui.pages.stats_tokenlar import RENKLER as R
from ui.pages.stats_grafik import IlerlemeCubugu, sayi_yaz, sure_yaz
from services.stats_grafik_veri import (gunluk_ders_serisi, haftalik_topla, saat_araligi_etiketi, saat_penceresi,
                                        saatlik_dakika)
from ui.pages.stats_yardimci import (
    AY_KISA, GUN_KISA, TABLO_AGIRLIKLARI, _fmt_duration, _tarih_yaz, _etiket, _seffaf, _TabloSatiri,
)


class StatsCizimleri:
    """StatsPage karisimi: yalniz cizim ve grafik modelleri; alanlar StatsPage._build_ui'da kurulur."""

    # ------------------------------------------------------------------ kartlar
    def _update_cards(self, s):
        self.card_total["value"].setText(_fmt_duration(s["total_seconds"]))
        alt = f"{s['days_worked']} g\u00fcn \u00e7al\u0131\u015f\u0131ld\u0131"
        if s.get("blok_sayisi"):                 # P5: oturum sayisi/medyan bloklara gore (yanlislikla baslatilanlar haric)
            alt += f" \u00b7 {s['blok_sayisi']} blok, medyan {_fmt_duration(s.get('medyan_blok_saniye', 0))}"
        self.card_total["sub"].setText(alt)
        self.card_total["sub"].setToolTip("Blok: ayn\u0131 dersin aras\u0131 2 dakikadan k\u0131sa oturumlar\u0131 tek "
                                          "\u00e7al\u0131\u015fma blo\u011fu say\u0131l\u0131r; yanl\u0131\u015fl\u0131kla "
                                          "ba\u015flat\u0131lan oturumlar say\u0131lmaz.")
        self.card_avg["value"].setText(_fmt_duration(s["daily_avg_seconds"]))
        tc = s.get("top_course")
        sag = [f"g\u00fcnde ort. {_fmt_duration(s['daily_avg_seconds'])}"]
        if tc:
            sag.append(f"en \u00e7ok: {tc['name']}")
        self.lbl_grafik_sag.setText("\n".join(sag))
        hedef = s.get("goal_seconds") or 0
        self.card_avg["sub"].setText(f"Genel hedef {sayi_yaz(hedef / 3600.0)} sa" if hedef > 0 else "Hedef yok")
        if s["longest_day_date"]:
            self.card_longest["value"].setText(_fmt_duration(s["longest_day_seconds"]))
            self.card_longest["sub"].setText(_tarih_yaz(s["longest_day_date"]))
        else:
            self.card_longest["value"].setText("\u2014")
            self.card_longest["sub"].setText("")
        self.card_goal["value"].setText(f"%{s['goal_pct']}")
        self.card_goal["bar"].yuzde_ayarla(s["goal_pct"])
 
    # ------------------------------------------------------------------ halka
    def halka_dilimleri(self, dist):
        """Halka i\u00e7in dilimler: >6 ders ise ilk 5 + Di\u011fer."""
        dilimler = [(d["name"], self._ders_rengi(d["course_id"], d.get("color")), d["seconds"]) for d in dist]
        if len(dilimler) > 6:
            kalan = dilimler[5:]
            dilimler = dilimler[:5] + [("Di\u011fer", R["ikincil"], sum(k[2] for k in kalan))]
        return dilimler
 
    def _draw_donut(self, dist, total_seconds, summary=None):
        while self.donut_liste.count():
            it = self.donut_liste.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)                # hemen gizle (deleteLater tek ba\u015f\u0131na bir kare gecikir)
                w.deleteLater()
        dilimler = self.halka_dilimleri(dist) if total_seconds > 0 else []
        self.halka.veri_ayarla(dilimler, _fmt_duration(total_seconds))
        toplam = float(sum(d[2] for d in dilimler)) or 1.0
        ozet = []
        if not dilimler:
            self.donut_liste.addWidget(_etiket("Veri yok", "stYardimci"))
        for ad, renk, sn in dilimler:
            satir = QHBoxLayout()
            satir.setSpacing(8)
            nokta = QLabel()
            nokta.setFixedSize(8, 8)
            nokta.setStyleSheet(f"background: {renk}; border-radius: 4px;")
            yuzde = sn / toplam * 100.0
            yaz = "<%1" if 0 < yuzde < 1 else f"%{round(yuzde)}"
            satir.addWidget(nokta)
            satir.addWidget(_etiket(ad, "stGovde", wrap=True), 1)
            satir.addWidget(_etiket(yaz, "stGovdeKalin"))
            kap = _seffaf(QWidget())
            kap.setLayout(satir)
            self.donut_liste.addWidget(kap)
            ozet.append(f"{ad} {yaz}")
        self.donut_liste.addStretch()
        self.halka.setAccessibleDescription(
            "Toplam " + _fmt_duration(total_seconds) + ". " + ", ".join(ozet) if ozet else "Veri yok.")
        tc = (summary or {}).get("top_course")
        self.lbl_en_cok.setText(f"En \u00e7ok \u00e7al\u0131\u015f\u0131lan: {tc['name']} \u00b7 {_fmt_duration(tc['seconds'])}" if tc else "")
 
    # ------------------------------------------------------------------ grafik
    def _aralik_iso(self, bas, bit):
        try:
            return self.services.stats._date_range_params(bas, bit)
        except Exception:
            from core.gun import mantiksal_aralik
            return mantiksal_aralik(bas, bit, getattr(self.services, "settings", None))
 
    def _draw_bar(self, series, start=None, end=None):
        """\u00c7al\u0131\u015fma yo\u011funlu\u011fu grafi\u011fini g\u00fcncelle (eski ad\u0131 korunur; art\u0131k dalga/s\u00fctun/alan)."""
        if start is None:
            start, end = self._get_date_range()
        dates, seconds = series["dates"], series["seconds"]
        goal = series.get("goal_seconds") or 0
        model = None
        if self.current_range == "today":
            model = self._saatlik_model(start, end)
        elif dates:
            model = self._gunluk_model(series, start, end, goal)
        if model is None or max(model["degerler"] or [0]) <= 0:
            model = {"mod": "gunluk", "etiketler": [], "degerler": [], "dersler": [], "hedef": None, "ozet": ""}
            self._mod_adi = "g\u00fcn"
        self.grafik.veri_ayarla(model)
        self.maket.veri_ayarla(model)                 # ayni model: ders katmanlari (yeni sorgu yok)
        self.lejant.ayarla(self.maket.katmanlar())
        self._ders_secildi(self.maket.secili_ad())    # donem degisince olmayan ders secimi kalkar
        self._gorunum_uygula()
 
    def _grafik_alt_yaz(self):
        birim = self.grafik.birim_adi()
        parca = [self._donem_adi, f"{self._mod_adi} baz\u0131nda"]
        if self._gorunum == "maket":
            if self.maket.katmanlar():
                parca.append("her ders kendi \u015feridinde")
        elif birim:
            parca.append(birim)
        self.lbl_grafik_alt.setText(" \u00b7 ".join(parca))
 
    def _ders_katmanlari(self, ham_dersler, kesit=None):
        sonuc = []
        for d in ham_dersler:
            sn = d["saniye"] if kesit is None else [d["saniye"][i] for i in kesit]
            sonuc.append({"ad": d["ad"], "renk": self._ders_rengi(d["ders_id"], d.get("renk")), "saniye": sn})
        return sonuc
 
    def _saatlik_model(self, bas, bit):
        """Bug\u00fcn: saat baz\u0131nda. X aral\u0131\u011f\u0131: ilk\u22121sa \u2026 son+1sa, en az 8 etiket."""
        self._mod_adi = "saat"
        db = getattr(self.services, "db", None)
        if db is None:
            return None
        bas_iso, bit_iso = self._aralik_iso(bas, bit)
        veri = saatlik_dakika(db, bas_iso, bit_iso)
        toplam = veri["toplam"]
        from core.gun import gun_baslangic_saati
        # Gun sirasiyla (gun 04:00'te basliyorsa 23:00'ten sonra 00:00 gelir; gece calismasi gunun basina kaymaz)
        saatler = saat_penceresi(toplam, gun_baslangic_saati(getattr(self.services, "settings", None)))
        if not saatler:
            return None
        degerler = [toplam[h] for h in saatler]
        model = {
            "mod": "saatlik",
            "etiketler": [f"{h:02d}:00" for h in saatler],
            "ipucu_ust": [saat_araligi_etiketi(h) for h in saatler],
            "degerler": degerler,
            "dersler": self._ders_katmanlari(veri["dersler"], saatler),
            "hedef": None,
        }
        tepe = max(range(len(degerler)), key=lambda i: degerler[i])
        model["ozet"] = (f"{self._donem_adi}, saat baz\u0131nda. Toplam {sure_yaz(sum(degerler))}. "
                         f"En yo\u011fun saat {model['etiketler'][tepe]}, {sure_yaz(degerler[tepe])}.")
        return model
 
    def _gunluk_model(self, series, bas, bit, hedef_gunluk):
        """G\u00fcnl\u00fck noktalar; T\u00fcm Zamanlar > 60 g\u00fcn ise haftal\u0131k toplamlar."""
        dates, seconds = series["dates"], series["seconds"]
        db = getattr(self.services, "db", None)
        bas_iso, bit_iso = self._aralik_iso(bas, bit)
        ders = gunluk_ders_serisi(db, bas_iso, bit_iso, dates, getattr(self.services, "settings", None)) if db is not None else []
        haftalik = self.current_range == "all" and len(dates) > 60
        if haftalik:
            self._mod_adi = "hafta"
            araliklar, toplamlar = haftalik_topla(dates, seconds, *[d["saniye"] for d in ders])
            degerler = toplamlar[0]
            dersler = [{"ders_id": d["ders_id"], "ad": d["ad"], "renk": d["renk"], "saniye": toplamlar[i + 1]}
                       for i, d in enumerate(ders)]
            etiketler = [_tarih_yaz(a, yil=False) for a, _ in araliklar]
            ust = []
            for a, b in araliklar:
                ust.append(f"{_tarih_yaz(a, yil=False)} \u2013 {_tarih_yaz(b)}")
            hedef = {"saniye": hedef_gunluk * 7, "etiket": "Haftal\u0131k hedef"} if hedef_gunluk > 0 else None
            ad_g = "hafta"
        else:
            self._mod_adi = "g\u00fcn"
            degerler = list(seconds)
            dersler = ders
            etiketler, ust = [], []
            for t in dates:
                d = date.fromisoformat(t)
                etiketler.append(f"{d.day} {AY_KISA[d.month - 1]}")
                ust.append(f"{d.day} {AY_KISA[d.month - 1]} {d.year} \u00b7 {GUN_KISA[d.weekday()]}")
            hedef = {"saniye": hedef_gunluk, "etiket": "G\u00fcnl\u00fck hedef"} if hedef_gunluk > 0 else None
            ad_g = "g\u00fcn"
        model = {
            "mod": "haftalik" if haftalik else "gunluk",
            "etiketler": etiketler, "ipucu_ust": ust, "degerler": degerler,
            "dersler": self._ders_katmanlari(dersler), "hedef": hedef,
        }
        if max(degerler or [0]) > 0:
            tepe = max(range(len(degerler)), key=lambda i: degerler[i])
            model["ozet"] = (f"{self._donem_adi}, {ad_g} baz\u0131nda. Toplam {sure_yaz(sum(degerler))}. "
                             f"En y\u00fcksek: {ust[tepe]}, {sure_yaz(degerler[tepe])}.")
        return model
 
    # ------------------------------------------------------------------ tablo
    def _update_table(self, breakdown):
        while self.table_container.count():
            item = self.table_container.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
 
        if not breakdown:
            self.table_container.addWidget(_etiket("Bu aral\u0131kta veri yok.", "stYardimci"))
            self.tablo_kaydirma.setAccessibleDescription("Bu aral\u0131kta veri yok.")
            self.table_container.addStretch()
            return
 
        baslik = _TabloSatiri("stTabloBasi")
        h = QHBoxLayout(baslik)
        h.setContentsMargins(12, 8, 12, 8)
        for i, txt in enumerate(["Ders", "Toplam", "Ortalama", "G\u00fcn", "Hedef"]):
            h.addWidget(_etiket(txt, "stTabloBaslik"), TABLO_AGIRLIKLARI[i])
        self.table_container.addWidget(baslik)
 
        ozet = []
        for b in breakdown:
            satir = _TabloSatiri()
            h = QHBoxLayout(satir)
            h.setContentsMargins(12, 12, 12, 12)
 
            ad_kap = _seffaf(QWidget())
            nl = QHBoxLayout(ad_kap)
            nl.setContentsMargins(0, 0, 0, 0)
            nl.setSpacing(8)
            nokta = QLabel()
            nokta.setFixedSize(8, 8)
            nokta.setStyleSheet(f"background: {self._ders_rengi(b['course_id'], b.get('color'))}; border-radius: 4px;")
            nl.addWidget(nokta)
            nl.addWidget(_etiket(b["name"], "stGovde"), 1)
            h.addWidget(ad_kap, TABLO_AGIRLIKLARI[0])
            h.addWidget(_etiket(_fmt_duration(b["total_seconds"]), "stGovdeSayi"), TABLO_AGIRLIKLARI[1])
            h.addWidget(_etiket(_fmt_duration(b["daily_avg_seconds"]), "stGovdeSayi"), TABLO_AGIRLIKLARI[2])
            h.addWidget(_etiket(str(b["days_worked"]), "stGovdeSayi"), TABLO_AGIRLIKLARI[3])
            hedef = QHBoxLayout()
            hedef.setSpacing(8)
            hedef.addWidget(IlerlemeCubugu(b["goal_pct"]), 1)
            hedef.addWidget(_etiket(f"%{b['goal_pct']}", "stGovdeSayi"))
            hk = _seffaf(QWidget())
            hk.setLayout(hedef)
            h.addWidget(hk, TABLO_AGIRLIKLARI[4])
            self.table_container.addWidget(satir)
            ozet.append(f"{b['name']}: toplam {_fmt_duration(b['total_seconds'])}, "
                        f"g\u00fcnl\u00fck ortalama {_fmt_duration(b['daily_avg_seconds'])}, "
                        f"{b['days_worked']} g\u00fcn, hedef %{b['goal_pct']}")
        self.table_container.addStretch()
        self.tablo_kaydirma.setAccessibleDescription("Ders bazl\u0131 detay. " + "; ".join(ozet) + ".")
