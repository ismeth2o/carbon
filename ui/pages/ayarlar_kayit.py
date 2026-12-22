"""Ayarlar sayfasinin degisiklik sayimi, dogrulama ve kaydetme islemleri (mixin)."""
import logging

from PySide6.QtWidgets import QWidget, QComboBox, QCheckBox, QLineEdit, QSpinBox, QDoubleSpinBox, QAbstractSpinBox

from ui import mesaj_kutusu
from ui import ayar_kategorileri as ak
from ui.p9_ayarlari import GUN_UYARI_METNI

_log = logging.getLogger("derstakip.ui.pages.settings_page")


class AyarlarKayit:
    """SettingsPage karisimi: degisiklik izleme ve kaydetme; durum SettingsPage'dedir."""

    # ------------------------------------------------------------------ kaydedilmemis degisiklik
    def _izlenen_girdiler(self):
        """Kaydet ile yazilan (cekirdek kategorilerdeki) girdiler."""
        girdiler = []
        for k in ak.KATEGORILER:
            sayfa = self.kategori_sayfalari.get(k.kimlik)
            if k.cekirdek and sayfa is not None:
                girdiler += [g for g in sayfa.findChildren(QWidget)
                             if isinstance(g, (QSpinBox, QDoubleSpinBox, QComboBox, QCheckBox, QLineEdit))
                             and not isinstance(g.parentWidget(), (QAbstractSpinBox, QComboBox))]  # ic duzenleyici
        return girdiler

    @staticmethod
    def _degisim_sinyali(g):
        if isinstance(g, (QSpinBox, QDoubleSpinBox)):
            return g.valueChanged
        if isinstance(g, QComboBox):
            return g.currentIndexChanged
        if isinstance(g, QCheckBox):
            return g.toggled
        return g.textChanged

    @staticmethod
    def _girdi_degeri(g):
        if isinstance(g, (QSpinBox, QDoubleSpinBox)):
            return g.value()
        if isinstance(g, QComboBox):
            return g.currentIndex()
        if isinstance(g, QCheckBox):
            return g.isChecked()
        return g.text()

    def _girdi_degerleri(self):
        return [self._girdi_degeri(g) for g in self._izlenen]

    def degisiklik_sayisi(self):
        """Kaydedilmemis (cekirdek) girdi sayisi."""
        return sum(1 for g, ilk in zip(self._izlenen, self._ilk_degerler) if self._girdi_degeri(g) != ilk)

    def _degisiklik_denetle(self, *_):
        self._cubugu_guncelle()

    def _cubugu_guncelle(self):
        """Kaydet cubugu cekirdek kategorilerde hep, digerlerinde yalniz kaydedilmemis degisiklik varken gorunur."""
        n = self.degisiklik_sayisi() if hasattr(self, "_ilk_degerler") else 0
        self.degisiklik_etiketi.setText(f"● {n} değişiklik kaydedilmedi" if n else "")
        k = ak.kategori(self.aktif_kategori)
        self.kaydet_cubugu.setVisible(bool(n) or (k is not None and k.cekirdek))

    # ------------------------------------------------------------------ kaydetme (davranis degismedi)
    def _formu_tazele(self):
        """Alanlari kayitli degerlerden yeniden doldurur; kaydedilmemis degisiklik varken cagrilmaz."""
        from core.ayar_gevsetme import istenen_deger
        self.goal_spin.setValue(int(istenen_deger(self.services.settings, "work.daily_goal_minutes", 240)))
        self._ilk_gunluk_hedef = self.goal_spin.value()
        for w in self.bolumler.values():
            if hasattr(w, "tazele"):
                w.tazele()
        self._ilk_degerler = self._girdi_degerleri()
        self._cubugu_guncelle()

    def _alanlar_arasi_hatalar(self):
        """Alanlar arasi dogrulama: cekirdek hedef, gunluk hedeften (work.daily_goal_minutes) buyuk olamaz
        (gunluk hedef 0 = hedefsiz gun; o durumda denetlenmez)."""
        hedef = self.bolumler.get("hedef")
        alan = getattr(hedef, "alanlar", {}).get("hedef.cekirdek_dk") if hedef is not None else None
        gunluk = self.goal_spin.value()
        if alan is not None and gunluk > 0 and alan.value() > gunluk:
            return [f"Çekirdek hedef ({alan.value()} dk), günlük hedeften ({gunluk} dk) büyük olamaz."]
        return []

    def _save(self):
        """Once tum P9 bolumleri dogrulanir (hata varsa hicbir sey yazilmaz); sonra cekirdek + bolumler kaydedilir."""
        hatalar, ilk_hatali = [], None
        for anahtar, w in self.bolumler.items():
            if hasattr(w, "dogrula"):
                h = w.dogrula()
                if h and ilk_hatali is None:
                    ilk_hatali = self.bolum_kategorileri.get(anahtar)
                hatalar += h
        arasi = self._alanlar_arasi_hatalar()
        if arasi and ilk_hatali is None:
            ilk_hatali = ak.CEKIRDEK_SATIR_KATEGORI["gunluk_hedef"]
        hatalar += arasi
        if hatalar:
            if ilk_hatali:
                self.kategoriye_git(ilk_hatali)               # hatali alanin kategorisi acilir
            mesaj_kutusu.uyari(self, "Kontrol et", "Şu alanları düzeltelim:\n\n" + "\n".join(f"• {h}" for h in hatalar))
            return False
        from core import ayar_gevsetme as ag
        from ui.p9_ayarlari import bekleyeni_birak
        st = self.services.settings
        yedek = st.anlik_kopya()                              # hepsi-ya-hic: bir bolum patlarsa buraya donulur
        bolum = "Günlük hedef"
        try:
            once = ag.anlik_degerler(st)                      # gevsetme kurali: once yururlukteki degerler
            gun_bas_once = st.get(ag.GUN_BAS_ANAHTARI, ag.VARSAYILAN_GUN_BAS_SAATI)
            if self.goal_spin.value() != self._ilk_gunluk_hedef:   # dokunulmamis alan yazilmaz
                bekleyeni_birak(st, "work.daily_goal_minutes", self.goal_spin.value(), 240)
                st.set("work.daily_goal_minutes", self.goal_spin.value())
            degisen = []
            for anahtar, w in self.bolumler.items():
                if hasattr(w, "kaydet"):
                    bolum = self.bolum_basliklari.get(anahtar) or anahtar
                    degisen += w.kaydet() or []
            bolum = "Gevşetme kuralı"
            ertelenen = [(k, r.gecerli) for k, r in ag.sonradan_uygula(st, once, gun_bas_saati=gun_bas_once)
                         if r.durum == ag.ERTELENDI]
        except Exception:
            try:
                st.geri_yukle(yedek)
                geri = "Hiçbir değişiklik uygulanmadı; ayarlar önceki haliyle duruyor."
            except Exception:
                _log.exception("Ayarlar geri alinamadi")
                geri = "Önceki ayarlara dönülemedi; uygulamayı yeniden başlatıp ayarları kontrol et."
            mesaj_kutusu.hata(self, "Kaydedilemedi", f"„{bolum}“ bölümü kaydedilemedi.\n\n{geri}")
            return False
        if ertelenen:
            degisen = [k for k in degisen if k not in {k for k, _ in ertelenen}]
        self._formu_tazele()
        if self.on_theme_change:
            self.on_theme_change()
        mesaj = "Ayarlar başarıyla kaydedildi."
        if "general.day_start_hour" in degisen:
            mesaj += "\n\n" + GUN_UYARI_METNI
        if ertelenen:
            mesaj += "\n\n" + ag.bekleyen_metni(max(g for _, g in ertelenen))
        mesaj_kutusu.bilgi(self, "Kaydedildi", mesaj)
        return True
