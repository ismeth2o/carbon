"""Oyun engelleyici motoru: acil izin hakki (sure, kalan hak, kullanma)."""
from .motor_sabitleri import IZIN_PENCERE_SN, EYLEM_IZIN


class AcilIzin:
    """EngelMotoru'na karistirilir: acil izin."""

    # ------------------------------------------------------------------ acil izin
    def izin_bitis(self):
        try:
            return float(self._get("izin_bitis") or 0)
        except (TypeError, ValueError):
            return 0.0

    def _izin_kalan_ham(self):
        """Izin bitisine kalan sure. Saat ileri alinip izin alininca bitis yarina yazilir; geri alininca kalan
        sure izin_dk'yi asar. Boyle bir kayit gecersiz sayilir (izin_dk'dan uzun izin olamaz)."""
        kalan = self.izin_bitis() - self._saat()
        if kalan <= 0 or kalan > self.sayi("izin_dk") * 60 + 5:
            return 0.0
        return kalan

    def izin_aktif(self):
        return self._izin_kalan_ham() > 0

    def izin_kalan_sn(self):
        return max(0, int(self._izin_kalan_ham()))

    def _izin_zamanlari(self):
        """Kullanilan acil izinlerin epoch zamanlari. Eski kayit (izin_tarih + izin_kullanilan) bugune aitse o kadar
        izin 'simdi' kullanilmis sayilir (siki taraf)."""
        v = self._get("izin_zamanlari")
        if isinstance(v, (list, tuple)):
            sonuc = []
            for x in v:
                try:
                    sonuc.append(float(x))
                except (TypeError, ValueError):
                    continue
            return sonuc
        if self._get("izin_tarih") == self.bugun():
            try:
                return [float(self._saat())] * max(0, min(10, int(self._get("izin_kullanilan") or 0)))
            except (TypeError, ValueError):
                return []
        return []

    def _son_izinler(self):
        simdi = self._saat()
        return [t for t in self._izin_zamanlari() if simdi - t < IZIN_PENCERE_SN]   # saat geri alinsa da sayilir

    def izin_kullanilan(self):
        """Son 24 saatte kullanilan acil izin sayisi (mantiksal gune degil gercek zamana bagli)."""
        return len(self._son_izinler())

    def izin_kalan_hak(self):
        return max(0, self.sayi("izin_hakki") - self.izin_kullanilan())

    def acil_izin_kullan(self):
        """Gunluk hak varsa izin_dk dakikalik izin baslatir. Donus: True/False."""
        if self.izin_aktif():
            return True
        if self.izin_kalan_hak() <= 0:
            return False
        self._set("izin_zamanlari", (self._son_izinler() + [float(self._saat())])[-20:])
        self._set("izin_bitis", self._saat() + self.sayi("izin_dk") * 60)
        adlar = sorted(set(self.bekleyen.values())) or ["-"]
        for exe in adlar:
            self._kaydet(exe, None, EYLEM_IZIN)
        self.bekleyen.clear()
        return True
