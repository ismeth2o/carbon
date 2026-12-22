"""HedefServisi'nin seri hesabi metotlari: gecmis gun hedefleri, esikler, seri sayimi ve yazimi."""
import json
from datetime import date, timedelta

CEKIRDEK_GECMISI = "hedef.cekirdek_gecmisi"        # JSON [[baslangic gunu, dk], ...]; ilk kaydin gunu "" (en bastan beri)


class SeriHesabi:
    """HedefServisi'ne karistirilir: seri (art arda tutulan gunler) hesabi."""

    # ---- cekirdek / seri
    def _cekirdek_gecmisi(self):
        """[(baslangic gunu ISO, dk)] (eskiden yeniye). Her gun O GUN gecerli olan cekirdekle degerlendirilir: cekirdegi
        yukseltmek gecmiste tutulmus gunleri silmez, dusurmek de tutulmamis gunleri tutmus yapmaz. Degisiklik ilk okumada
        bugunun tarihiyle yazilir; okuma, degisiklik yokken hicbir sey yazmaz (ilk kayit: cekirdek_gecmisini_baslat)."""
        cek = self.cekirdek_dk()
        yaz = getattr(self.settings, "set", None)
        if yaz is None:
            return [("", cek)]
        try:
            kayit = [(str(g), int(dk)) for g, dk in json.loads(self.settings.get(CEKIRDEK_GECMISI, None) or "[]")]
        except (TypeError, ValueError):
            kayit = []
        if not kayit:
            return [("", cek)]
        if kayit[-1][1] == cek:
            return kayit
        bugun = self.bugun().isoformat()
        yeni = [k for k in kayit if k[0] < bugun]                  # ayni gun ikinci degisiklik: son deger gecerli
        if not yeni:
            yeni = [("", kayit[0][1])]
        if yeni[-1][1] != cek:
            yeni.append((bugun, cek))
        yaz(CEKIRDEK_GECMISI, json.dumps(yeni))
        return yeni

    def cekirdek_gecmisini_baslat(self):
        """Uygulama acilisinda bir kez: bugune dek gecerli sayilan cekirdek yazilir (sonraki degisiklik ona gore ayrilir)."""
        if len(self._cekirdek_gecmisi()) == 1:
            self.settings.set(CEKIRDEK_GECMISI, json.dumps([["", self.cekirdek_dk()]]))

    def cekirdek_gunu(self, gun, gecmis=None):
        """gun (date) icin gecerli cekirdek hedef (dk)."""
        gecmis = self._cekirdek_gecmisi() if gecmis is None else gecmis
        g = gun.isoformat()
        return next((dk for bas, dk in reversed(gecmis) if bas <= g), gecmis[0][1])

    def _etkin_cekirdek(self, gun, hedef=None):
        """Etkin cekirdek esigi (dk) = min(cekirdek, o gunun hedefi). Hedef 0 ise (hedefsiz gun) cekirdek aynen.
        hedef verilmezse: bugun icin tam etkin_hedef, gecmis gun icin hesapsiz hafif okuma (kayit varsa kayit)."""
        cek = self.cekirdek_gunu(gun)
        if hedef is None:
            hedef = self.etkin_hedef(gun) if gun == self.bugun() else self._gecmis_gun_hedefi(gun)
        return min(cek, hedef) if hedef > 0 else cek

    def _gecmis_gun_hedefi(self, gun, plan=None):
        """Bugun DISINDAKI bir gunun hedefi (dk), yazmadan: kayit varsa kayit (kucultulmusse kucultulmus), yoksa ust
        sinir (plan toplami / plansiz gunde genel hedef). Plan modunda ust sinir."""
        p = self.plan(gun) if plan is None else plan
        k = self._kayit(gun) if self.uyarlanir_mi() else None
        return self._kayittan_hedef(k, self.plan_dk(gun, p), self.elle_mi())

    @staticmethod
    def _kayittan_hedef(k, ust, elle):
        """Gecmis gun hedefi kurali (tek yer): kayit yoksa ust sinir; elle modda kayit aynen; aksi halde ust sinirla."""
        if k is None:
            return ust
        deger = k["kucultuldu_dk"] if k["kucultuldu_dk"] is not None else k["etkin_dk"]
        return int(deger) if elle else (int(min(deger, ust)) if ust > 0 else 0)

    def _seri_esikleri(self, bas, bit):
        """bas..bit (bit HARIC) gunlerinin etkin cekirdek esigi {date: dk}, TOPLU okumayla: planlar, hedef kayitlari ve
        ayarlar pencere basina bir kez okunur (eskiden gun basina ders listesi + tum sablon + istisna + kayit sorgusu:
        180 gunde ~700 sorgu). Kural _etkin_cekirdek ile aynidir; bugun (varsa) tam yoldan hesaplanir."""
        if bit <= bas:
            return {}
        cekirdekler = self._cekirdek_gecmisi()
        uyar, elle = self.uyarlanir_mi(), self.elle_mi()
        genel = self.plan_dk(bas, {})                            # plansiz gunun ust siniri (ayardan; gune bagli degil)
        planlar = self._planlar(bas, bit)
        kayitlar = {}
        if uyar:
            self._hazirla()
            for t, e, p, kc in self.db.conn.execute(
                    "SELECT tarih, etkin_dk, plan_dk, kucultuldu_dk FROM hedef_gecmisi WHERE tarih >= ? AND tarih < ?",
                    (bas.isoformat(), bit.isoformat())):
                kayitlar[date.fromisoformat(str(t)[:10])] = {"etkin_dk": int(e), "plan_dk": int(p or 0),
                                                              "kucultuldu_dk": None if kc is None else int(kc)}
        bugun = self.bugun()
        sonuc = {}
        d = bas
        while d < bit:
            if d == bugun:
                sonuc[d] = self._etkin_cekirdek(d)
            else:
                p = planlar.get(d) or {}
                ust = int(sum(p.values())) if p else genel
                hedef = self._kayittan_hedef(kayitlar.get(d), ust, elle)
                cek = self.cekirdek_gunu(d, cekirdekler)
                sonuc[d] = min(cek, hedef) if hedef > 0 else cek
            d += timedelta(days=1)
        return sonuc

    def _planlar(self, bas, bit):
        """{date: plan} (bit HARIC); program toplu okumayi destekliyorsa tek seferde."""
        if self.program is None:
            return {}
        toplu = getattr(self.program, "etkin_planlar", None)
        if callable(toplu):
            try:
                return toplu(bas, bit - timedelta(days=1))
            except Exception:
                return {}
        sonuc, d = {}, bas
        while d < bit:
            sonuc[d] = self.plan(d)
            d += timedelta(days=1)
        return sonuc

    def _seri_hesapla(self, bas, gun):
        """bas..gun (gun HARIC) -> (seri, son_dondurma, dondurma_haftalari, kayitlar, kesildi). kesildi: pencere icinde
        seri en az bir kez sifirlandi (ya da ilk gun tutmadi) -> daha eski gunler sonucu degistirmez."""
        toplamlar = self.gunluk_toplamlar(bas, gun)
        esikler = self._seri_esikleri(bas, gun)
        seri, onceki_dond, son_dond, kesildi = 0, False, None, False
        haftalar = set()
        kayitlar = []
        d = bas
        while d < gun:
            tuttu = toplamlar.get(d, 0) >= esikler[d] * 60
            dond = False
            if tuttu:
                seri += 1
                onceki_dond = False
            else:
                hafta = d.isocalendar()[:2]
                if seri > 0 and not onceki_dond and hafta not in haftalar:
                    dond, onceki_dond, son_dond = True, True, d
                    haftalar.add(hafta)
                else:
                    seri, onceki_dond, son_dond, kesildi = 0, False, None, True
            kayitlar.append((d.isoformat(), int(tuttu), int(dond)))
            d += timedelta(days=1)
        if d == bas:                                  # bos pencere
            kesildi = True
        return seri, son_dond, haftalar, kayitlar, kesildi

    def seri(self, gun=None):
        return self.seri_ozeti(gun)["seri"]

    def _seri_yaz(self, kayitlar, gun):
        """Yalniz ozelligin baslangicindan sonraki biten gunler; degisen satirlar guncellenir."""
        bas = self.baslangic()
        if bas is None:
            return
        mevcut = {r[0]: (r[1], r[2]) for r in self.db.conn.execute(
            "SELECT tarih, cekirdek_tuttu, donduruldu FROM seri_kaydi WHERE tarih >= ?", (bas.isoformat(),))}
        yeni = [k for k in kayitlar if bas.isoformat() <= k[0] < gun.isoformat() and mevcut.get(k[0]) != (k[1], k[2])]
        if yeni:
            self.db.conn.executemany("INSERT OR REPLACE INTO seri_kaydi(tarih, cekirdek_tuttu, donduruldu) VALUES (?,?,?)", yeni)
            self.db.conn.commit()
