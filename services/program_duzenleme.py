"""ProgramServisi'nin yazma metotlari: sablon / istisna kaydi ve gun iptali."""
from datetime import datetime, timedelta, timezone

from services.program_sabitleri import IPTAL_SEBEPLERI, ISARET_DERS_ID
from services.program_hesap import tarih_coz, pazartesi_bul, hafta_gunleri, plan_dogrula, dusuruyor_mu


class ProgramDuzenleme:
    """ProgramServisi'ne karistirilir: programi degistiren metotlar."""

    # ---- yazma
    def sablon_kaydet(self, hedefler, gecerli_baslangic):
        """Yeni sablon SURUMU yazar (Pazartesi'ye hizalanir). Ayni tarihli onceki surum yerine gecer;
        daha eski surumlere dokunulmaz (gecmis haftalar degismez). Doner: surum tarihi (ISO)."""
        plan_dogrula(hedefler)
        v = pazartesi_bul(gecerli_baslangic).isoformat()
        simdi = self._simdi()
        c = self.db.conn
        try:
            c.execute("DELETE FROM program_sablon WHERE gecerli_baslangic = ?", (v,))
            satirlar = [(g, cid, dk, v, simdi) for (g, cid), dk in sorted(hedefler.items()) if dk > 0]
            if not satirlar:
                satirlar = [(0, ISARET_DERS_ID, 0, v, simdi)]          # bos surum isareti
            c.executemany("INSERT INTO program_sablon(gun, ders_id, hedef_dk, gecerli_baslangic, olusturma_zamani) VALUES (?,?,?,?,?)", satirlar)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return v

    def bu_haftadan_itibaren_kaydet(self, hedefler, bugun=None):
        return self.sablon_kaydet(hedefler, bugun if bugun is not None else self.bugun())

    def sadece_bu_hafta_kaydet(self, hedefler, bugun=None, zaman=None):
        """Bugun ve haftanin kalan gunleri icin ISTISNA yazar (gecmis gunler degismez; kayit zamani loglanir).
        Doner: yazilan tarihler."""
        plan_dogrula(hedefler)
        b = tarih_coz(bugun) if bugun is not None else self.bugun()
        zaman = zaman or self._simdi()
        c = self.db.conn
        yazilan = []
        try:
            for i, g in enumerate(hafta_gunleri(b)):
                if g < b:
                    continue
                iso = g.isoformat()
                c.execute("DELETE FROM program_istisna WHERE tarih = ?", (iso,))
                satirlar = [(iso, cid, dk, zaman) for (gun, cid), dk in sorted(hedefler.items()) if gun == i and dk > 0]
                if not satirlar:
                    satirlar = [(iso, ISARET_DERS_ID, 0, zaman)]       # bos gun isareti
                c.executemany("INSERT INTO program_istisna(tarih, ders_id, hedef_dk, zaman) VALUES (?,?,?,?)", satirlar)
                yazilan.append(iso)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return yazilan

    def gun_istisnasi_kaydet(self, tarih, plan, zaman=None):
        """Tek bir gun icin istisna yazar: plan = {ders_id: dk} (o gunun TUM plani). Kayit zamani loglanir. Doner: tarih (ISO)."""
        iso = tarih_coz(tarih).isoformat()
        plan_dogrula({(0, cid): dk for cid, dk in plan.items()})
        zaman = zaman or self._simdi()
        c = self.db.conn
        try:
            c.execute("DELETE FROM program_istisna WHERE tarih = ?", (iso,))
            satirlar = [(iso, cid, dk, zaman) for cid, dk in sorted(plan.items()) if dk > 0]
            if not satirlar:
                satirlar = [(iso, ISARET_DERS_ID, 0, zaman)]
            c.executemany("INSERT INTO program_istisna(tarih, ders_id, hedef_dk, zaman) VALUES (?,?,?,?)", satirlar)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return iso

    def bu_haftadan_itibaren_guvenli_kaydet(self, hedefler, bugun=None, zaman=None):
        """'Bu haftadan itibaren' kaydi + KORUMA: sablon bugunun hedeflerini DUSURECEKSE bugun, eski planiyla bir istisnayla
        sabitlenir (loglanir) - mola kilidi sessizce acilmaz. Yeni plan yarindan itibaren gecerli olur.
        Sablon surumu Pazartesi'ye hizalandigi icin bu haftanin GECMIS gunleri (istisnasizsa) eski planlariyla
        sabitlenir: gecmis gunlerin hedefi/borcu geriye donuk degismez (guvenlik 2026-12-11).
        Doner: {'surum': ISO, 'bugun_sabitlendi': bool}"""
        b = tarih_coz(bugun) if bugun is not None else self.bugun()
        eski = self.etkin_plan(b)
        istisna_var = bool(self._istisna_satirlari([b]))
        gecmis = [g for g in hafta_gunleri(b) if g < b]
        istisnali = {str(r[0])[:10] for r in self._istisna_satirlari(gecmis)} if gecmis else set()
        gecmis_eski = {g: self.etkin_plan(g) for g in gecmis if g.isoformat() not in istisnali}
        surum = self.sablon_kaydet(hedefler, b)
        for g, plan in gecmis_eski.items():
            if self.etkin_plan(g) != plan:
                self.gun_istisnasi_kaydet(g, plan, zaman)
        # Bu haftanin kalan gunlerindeki ozel gun planlari (onceki "Sadece bu hafta" / "Bugunu duzenle") yeni sablonu
        # SESSIZCE golgeliyordu: kullanici bu haftanin tablosunu (istisnalar dahil) gorup duzenledigi icin yarindan
        # itibaren yeni plan uygulanir. Bugunun ozel plani yalniz yeni plan bugunu DUSURMUYORSA kalkar.
        self._istisnalari_sil([g for g in hafta_gunleri(b) if g > b])
        sabitlendi = False
        if istisna_var:
            gecerli, _ = self._ders_idleri()
            yeni_bugun = {cid: dk for (gun, cid), dk in hedefler.items()
                          if gun == b.weekday() and dk > 0 and (gecerli is None or cid in gecerli)}
            if dusuruyor_mu(eski, yeni_bugun):
                sabitlendi = True                      # bugunun ozel plani korunur (kilit sessizce acilmaz)
            else:
                self._istisnalari_sil([b])
        elif dusuruyor_mu(eski, self.etkin_plan(b)):
            self.gun_istisnasi_kaydet(b, eski, zaman)
            sabitlendi = True
        return {"surum": surum, "bugun_sabitlendi": sabitlendi}

    def _istisnalari_sil(self, tarihler):
        tl = [tarih_coz(t).isoformat() for t in tarihler]
        if not tl:
            return
        c = self.db.conn
        try:
            c.execute(f"DELETE FROM program_istisna WHERE tarih IN ({','.join('?' * len(tl))})", tl)
            c.commit()
        except Exception:
            c.rollback()
            raise

    def itibaren_kaydet(self, hedefler, hafta, bugun=None, zaman=None):
        """"Bu haftadan itibaren" kaydinin TEK yolu (PC ve telefon). hafta: duzenlenen haftanin herhangi bir gunu.
        Bu hafta: bu_haftadan_itibaren_guvenli_kaydet. Gelecek hafta: sablon_kaydet + o haftadaki ozel gun planlari
        kaldirilir (aksi halde yeni plan o hafta sessizce uygulanmiyordu). Yeni planin gecerli OLMAYACAGI yerler
        (daha sonraki bir haftadan baslayan kayitli program, ilerideki haftalarin ozel planlari) silinmez; sonucta
        bildirilir ki kullaniciya soylenebilsin (itibaren_bildirimi).
        Doner: {'surum', 'bugun_sabitlendi', 'sonraki_surum': ISO|None, 'ozel_gunler': [ISO]}"""
        b = tarih_coz(bugun) if bugun is not None else self.bugun()
        h = pazartesi_bul(hafta)
        if h < pazartesi_bul(b):
            raise ValueError("Ge\u00e7mi\u015f haftalar de\u011fi\u015ftirilemez.")
        if h == pazartesi_bul(b):
            sonuc = self.bu_haftadan_itibaren_guvenli_kaydet(hedefler, b, zaman)
        else:
            sonuc = {"surum": self.sablon_kaydet(hedefler, h), "bugun_sabitlendi": False}
            self._istisnalari_sil(hafta_gunleri(h))
        hafta_sonu = (h + timedelta(days=6)).isoformat()
        sonraki = sorted({str(r[3])[:10] for r in self._sablon_satirlari() if str(r[3])[:10] > sonuc["surum"]})
        sonuc["sonraki_surum"] = sonraki[0] if sonraki else None
        sinir = sonuc["sonraki_surum"] or "9999-12-31"
        sonuc["ozel_gunler"] = sorted({str(r[0])[:10] for r in self._istisna_satirlari()
                                       if hafta_sonu < str(r[0])[:10] < sinir})
        return sonuc

    def iptal_saat_tutarli(self, tarih):
        """tarih, kalici saat yuksek suyunun (saat_yuksek_su, takvim_engel; epoch) +03 mantiksal gununden once
        ise False: saat geri alinip 'dun' iptal edilmesin. Yuksek su yoksa/okunamazsa True (eski davranis)."""
        try:
            r = self.db.conn.execute("SELECT deger FROM saat_yuksek_su WHERE anahtar = 'takvim_engel'").fetchone()
            ys = int(r[0]) if r else 0
            if ys <= 0:
                return True
            try:
                h = int(self.gun_baslangic_saglayici()) if self.gun_baslangic_saglayici is not None else 4
            except Exception:
                h = 4
            ys_gun = (datetime.fromtimestamp(ys, timezone(timedelta(hours=3))).replace(tzinfo=None)
                      - timedelta(hours=h)).date()
        except Exception:
            return True
        return tarih_coz(tarih) >= ys_gun

    def gunu_iptal_et(self, tarih, sebep, zaman=None):
        """Gunu iptal eder (gun kilitsiz olur). Ayni gun ikinci kez iptal edilemez (ilk kayit korunur). Doner: yeni kayit mi."""
        if sebep not in IPTAL_SEBEPLERI:
            raise ValueError("Ge\u00e7ersiz iptal sebebi.")
        iso = tarih_coz(tarih).isoformat()
        c = self.db.conn
        cur = c.execute("INSERT OR IGNORE INTO program_iptal(tarih, sebep, zaman) VALUES (?,?,?)", (iso, sebep, zaman or self._simdi()))
        c.commit()
        return cur.rowcount == 1
