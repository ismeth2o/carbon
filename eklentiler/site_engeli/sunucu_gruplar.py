"""Site engeli sunucusu: cihaz ozeti, site gruplari ve cihaz bazli ac/kapa islemleri."""
from . import alanlar as al
from .sunucu_metinleri import CIHAZLAR, _hedef, _harf


class GrupIslemleri:
    """ListeSunucusu'na karistirilir: gruplar ve cihazlar."""

    def _sayilar(self):
        """{pc, telefon}: ders sirasinda engel suruyorsa engellenen (bekleyenler dahil), degilse engellenecek site sayisi."""
        m = self.motor
        acik = m._liste_acik() if hasattr(m, "_liste_acik") else m.acik()
        siteler = m.liste.siteler()
        pc = {s["kimlik"] for s in siteler if acik and s["aktif"] and al.hedef_pc_mi(s["hedef"])}
        tel = {s["kimlik"] for s in siteler if acik and s["aktif"] and al.hedef_telefon_mu(s["hedef"])}
        for k, b in m.bekleyen_cihazlar().items():
            if b["pc"]:
                pc.add(k)
            if b["telefon"]:
                tel.add(k)
        return {"pc": len(pc), "telefon": len(tel)}

    def cihaz_ozeti(self):
        """{"pc": {"sayi", "durum"}, "telefon": {"sayi", "durum"}}. pc.durum: hazir|kurulu_degil|bekleniyor|sorun;
        telefon.durum: hazir_degil (Asama 1: telefon ucu yok, hedef yine kaydedilir)."""
        n = self._sayilar()
        return {"pc": {"sayi": n["pc"], "durum": self._pc_kodu()},
                "telefon": {"sayi": n["telefon"], "durum": "hazir_degil"}}

    def grup_satirlari(self):
        """Ayarlar listesi icin: [{kimlik, ad, harf, alanlar, hazir, pc, telefon, bekleyen: {pc, telefon}, silindi}].
        pc/telefon = kullanicinin secimi (hedef+aktif); bekleyen[x] = ders sirasinda kapatildi, ders bitince gecerli.
        Ders sirasinda silinen ama engeli ders sonuna dek suren siteler listenin sonunda silindi=True satiri olarak
        doner (pc/telefon False, bekleyen ilgili cihazlarda True); sayilar (cihaz_ozeti/rozet) bu satirlarla tutarli."""
        bekleyen = self.motor.bekleyen_cihazlar()
        sonuc = []
        for s in self.motor.liste.siteler():
            b = bekleyen.get(s["kimlik"], {})
            sonuc.append({"kimlik": s["kimlik"], "ad": s["ad"], "harf": _harf(s["ad"]), "alanlar": list(s["alanlar"]),
                          "hazir": bool(s["hazir"]),
                          "pc": bool(s["aktif"] and al.hedef_pc_mi(s["hedef"])),
                          "telefon": bool(s["aktif"] and al.hedef_telefon_mu(s["hedef"])),
                          "bekleyen": {"pc": bool(b.get("pc")), "telefon": bool(b.get("telefon"))}, "silindi": False})
        for k, b in bekleyen.items():
            if b.get("silindi"):
                sonuc.append({"kimlik": k, "ad": b["ad"], "harf": _harf(b["ad"]), "alanlar": list(b["alanlar"]),
                              "hazir": bool(b.get("hazir")), "pc": False, "telefon": False,
                              "bekleyen": {"pc": bool(b["pc"]), "telefon": bool(b["telefon"])}, "silindi": True})
        return sonuc

    def cihaz_ayarla(self, kimlik, cihaz, acik):
        """Bir sitenin tek cihaz dugmesi. Hedef+aktif birlikte guncellenir (ikisi de kapali -> aktif=False, hedef son
        degerinde). Ders sirasinda engeli azaltiyorsa ders bitince gecerli olur ve BEKLEME_METNI doner; artirici ya da
        ders disi degisiklik hemen gecerli, None doner. Bilinmeyen kimlik -> None (degisiklik yok)."""
        if cihaz not in CIHAZLAR:
            raise ValueError(f"cihaz 'pc' ya da 'telefon' olmalı: {cihaz!r}")
        s = self.motor.liste.bul(kimlik)
        if s is None:
            return None
        pc = bool(s["aktif"] and al.hedef_pc_mi(s["hedef"]))
        tel = bool(s["aktif"] and al.hedef_telefon_mu(s["hedef"]))
        if cihaz == "pc":
            pc = bool(acik)
        else:
            tel = bool(acik)
        aktif = pc or tel
        hedef = _hedef(pc, tel) if aktif else s["hedef"]
        if (hedef, aktif) != (s["hedef"], s["aktif"]):
            if self.motor.liste.hedef_aktif_ayarla(kimlik, hedef, aktif):
                self._degisti()
        if self.motor.bekleyen_cihazlar().get(kimlik, {}).get(cihaz):
            return self.bekleme_metni()
        return None

    # ---- kullanici gruplari (model.SiteListesi gruplari; Ayarlar listesi + telefon ozeti)
    def gruplar(self):
        """[{kimlik, ad, harf, siteler: [site kimligi], adlar: [site adi], sayi, pc, telefon, aktif, engelli_sayi,
        bekleyen: {pc, telefon}}]. pc/telefon = gruptaki HER site o cihazda engelli; aktif = her site engelli
        (bos grupta hepsi False); engelli_sayi = en az bir cihazda engelli site sayisi; bekleyen[x] = gruptan bir sitenin
        o cihazdaki engeli ders bitince kalkacak."""
        siteler = self.motor.liste.siteler()
        adlar = {s["kimlik"]: s for s in siteler}
        bekleyen = self.motor.bekleyen_cihazlar()
        sonuc = []
        for g in self.motor.liste.gruplar(siteler):
            uyeler = [adlar[k] for k in g["siteler"]]
            pc = [bool(s["aktif"] and al.hedef_pc_mi(s["hedef"])) for s in uyeler]
            tel = [bool(s["aktif"] and al.hedef_telefon_mu(s["hedef"])) for s in uyeler]
            b = [bekleyen.get(k, {}) for k in g["siteler"]]
            sonuc.append({"kimlik": g["kimlik"], "ad": g["ad"], "harf": _harf(g["ad"]), "siteler": list(g["siteler"]),
                          "adlar": [s["ad"] for s in uyeler], "sayi": len(uyeler),
                          "pc": bool(uyeler) and all(pc), "telefon": bool(uyeler) and all(tel),
                          "aktif": bool(uyeler) and all(p or t for p, t in zip(pc, tel)),
                          "engelli_sayi": sum(p or t for p, t in zip(pc, tel)),
                          "bekleyen": {"pc": any(x.get("pc") for x in b), "telefon": any(x.get("telefon") for x in b)}})
        return sonuc

    def site_grubu(self, kimlik):
        """Sitenin grubunun kimligi ya da None."""
        return self.motor.liste.grup_eslemesi().get(kimlik)

    def grup_olustur(self, ad):
        """(True, yeni grup kimligi) | (False, Turkce hata)."""
        ok, sonuc = self.motor.liste.grup_olustur(ad)
        if ok:
            self._degisti()
        return ok, sonuc

    def grup_yeniden_adlandir(self, kimlik, ad):
        ok, mesaj = self.motor.liste.grup_yeniden_adlandir(kimlik, ad)
        if ok:
            self._degisti()
        return ok, mesaj

    def grup_sil(self, kimlik):
        """Grubu siler; siteleri listede kalir (engelleri degismez)."""
        ok = self.motor.liste.grup_sil(kimlik)
        if ok:
            self._degisti()
        return ok

    def gruba_ekle(self, grup, site):
        ok = self.motor.liste.gruba_ekle(grup, site)
        if ok:
            self._degisti()
        return ok

    def gruptan_cikar(self, site):
        ok = self.motor.liste.gruptan_cikar(site)
        if ok:
            self._degisti()
        return ok

    def _grup_notu(self, grup, cihazlar=CIHAZLAR):
        """Degisiklik sonrasi: gruptan bir sitenin verilen cihazlardaki engeli ders bitince kalkacaksa bekleme metni."""
        g = self.motor.liste.grup_bul(grup)
        if g is None:
            return None
        bekleyen = self.motor.bekleyen_cihazlar()
        if any(bekleyen.get(k, {}).get(c) for k in g["siteler"] for c in cihazlar):
            return self.bekleme_metni()
        return None

    def grup_engel_ayarla(self, grup, aktif):
        """Tek dokunus: gruptaki tum sitelerin engeli (cihaz secimleri korunur). Ders sirasinda azaltan degisiklik
        ders bitince gecerli olur ve bekleme metni doner; artirici/ders disi None."""
        if self.motor.liste.grup_aktif_ayarla(grup, aktif):
            self._degisti()
        return self._grup_notu(grup)

    def grup_hedef_ayarla(self, grup, hedef):
        """Gruptaki tum siteler ayni hedefte (telefon|pc|ikisi) engelli. Donus grup_engel_ayarla gibi."""
        if self.motor.liste.grup_hedef_ayarla(grup, hedef):
            self._degisti()
        return self._grup_notu(grup)

    def grup_cihaz_ayarla(self, grup, cihaz, acik):
        """Grup satirinin cihaz dugmesi: gruptaki HER sitede o cihazi ekler/kaldirir (diger cihaz korunur; iki cihaz
        da bosalan site engelsiz olur, hedefi son degerinde kalir). Donus grup_engel_ayarla gibi."""
        if cihaz not in CIHAZLAR:
            raise ValueError(f"cihaz 'pc' ya da 'telefon' olmalı: {cihaz!r}")

        def uygula(s):
            pc = bool(s["aktif"] and al.hedef_pc_mi(s["hedef"]))
            tel = bool(s["aktif"] and al.hedef_telefon_mu(s["hedef"]))
            if cihaz == "pc":
                pc = bool(acik)
            else:
                tel = bool(acik)
            s["aktif"] = pc or tel
            if s["aktif"]:
                s["hedef"] = _hedef(pc, tel)

        if self.motor.liste.grup_siteleri_degistir(grup, uygula):
            self._degisti()
        return self._grup_notu(grup, (cihaz,))
