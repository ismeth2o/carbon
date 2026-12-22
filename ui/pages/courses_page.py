"""
Dersler sayfasi (spec-dersler-program.md §1: D1 ana gorunum, D2 ilk kullanim, D3 ekleme/duzenleme penceresi).
Baslik + metrikler + ders listesi tablosu + bu haftaki pay. Eski islevler korunur: ekleme (4 ayar), ayni ad uyarisi,
renk degistirme (QColorDialog), onayli silme, liste yenileme. Yeni: ders duzenleme (ad, renk, 4 ayar).
"""
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QLabel, QMessageBox, QWidget
from ui import mesaj_kutusu

from core.gun import servis_bugunu
from ui.pages.ders_penceresi import DersPenceresi
from ui.pages.dersler_bilesenleri import (
    VARSAYILAN, dk_yaz, goster_rengi, haftalik_ozet, pazartesi, yuzdeler,
)
from ui.pages.stats_tokenlar import OLCU, YEDEK_DERS_RENKLERI
from ui.tokens import COLORS as C
from ui.duz_metin import html_kacis, ipucu_ayarla
from ui.pages.dersler_satir import (  # noqa: F401
    SUTUNLAR, DAR_GIZLENEN, DAR_SINIR, _seffaf, _kart, _satir_yerlesimi, _hucre, DersSatiri, _nokta_ikonu,
)
from ui.pages.dersler_kurulum import DerslerKurulumu


class CoursesPage(DerslerKurulumu, QWidget):
    def __init__(self, services=None):
        super().__init__()
        self.services = services
        self.satirlar = []
        self._sutun = 4
        self._dar = False
        self._build_ui()
        self.load_courses()

    # ============================================================
    # YERLESIM
    # ============================================================
    def resizeEvent(self, event):
        super().resizeEvent(event)
        g = self.width()
        kenar = OLCU["sayfa_yatay"] if g >= 560 else 24
        self._sayfa_sar.setContentsMargins(kenar, OLCU["sayfa_dikey"], kenar, OLCU["sayfa_dikey"])
        sutun = 4 if g >= 900 else (2 if g >= 560 else 1)
        if sutun != self._sutun:
            self._sutun = sutun
            for k in self._metrik_kartlari:
                self.metrik_izgara.removeWidget(k["widget"])
            for i, k in enumerate(self._metrik_kartlari):
                self.metrik_izgara.addWidget(k["widget"], i // sutun, i % sutun)
            for c in range(4):
                self.metrik_izgara.setColumnStretch(c, 1 if c < sutun else 0)
        dar = g < DAR_SINIR
        if dar != self._dar:
            self._dar = dar
            self._sutunlari_ayarla()

    def _sutunlari_ayarla(self):
        for k in DAR_GIZLENEN:
            self.baslik_hucreleri[k].setVisible(not self._dar)
        for s in self.satirlar:
            s.sutunlari_ayarla(self._dar)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_courses()                 # baska sayfada calisilan sure / yeni ders hemen yansisin

    # ============================================================
    # VERI
    # ============================================================
    def _hafta_kirilimi(self):
        stats = getattr(self.services, "stats", None)
        if stats is None:
            return []
        try:
            bugun = servis_bugunu(self.services)
            return stats.get_subject_breakdown(pazartesi(bugun).isoformat(), bugun.isoformat()) or []
        except Exception:
            return []

    def load_courses(self):
        for s in self.satirlar:
            self.satir_lay.removeWidget(s)
            s.hide()
            s.deleteLater()
        self.satirlar = []
        if not self.services:
            self._bos_goster(True)
            return

        dersler = list(self.services.courses.list_active())
        try:
            arsiv = max(0, len(self.services.courses.list_all()) - len(dersler))
        except Exception:
            arsiv = 0
        self._bos_goster(not dersler)
        if not dersler:
            return

        ayarlar = {d["id"]: self.services.courses.get_settings_at(d["id"]) for d in dersler}
        renkler = {d["id"]: goster_rengi(d.get("color"), i) for i, d in enumerate(dersler)}
        sure, toplam = haftalik_ozet(dersler, self._hafta_kirilimi())
        en_cok = max(sure.values()) if sure else 0

        for i, d in enumerate(dersler):
            satir = DersSatiri(self, d, ayarlar[d["id"]], renkler[d["id"]], sure[d["id"]],
                               (sure[d["id"]] / en_cok) if en_cok else 0, son=(i == len(dersler) - 1))
            satir.sutunlari_ayarla(self._dar)
            self.satir_lay.addWidget(satir)
            self.satirlar.append(satir)

        # Baslik + metrikler
        self.lbl_alt.setText(f"{len(dersler)} ders · bu hafta {dk_yaz(toplam)}")
        self.m_sayi["value"].setText(str(len(dersler)))
        self.m_sayi["sub"].setText(f"{arsiv} arşivde" if arsiv else "hepsi etkin")
        self.m_hafta["value"].setText(dk_yaz(toplam))
        self.m_hafta["sub"].setText("Pazartesiden beri")
        if en_cok > 0:
            lider = next(d for d in dersler if sure[d["id"]] == en_cok)
            self.m_en["value"].setText(lider["name"])
            ipucu_ayarla(self.m_en["value"], lider["name"])
            self.m_en["dot"].renk = renkler[lider["id"]]
            self.m_en["dot"].setVisible(True)
            self.m_en["dot"].update()
            self.m_en["sub"].setText(dk_yaz(en_cok))
        else:
            self.m_en["value"].setText("—")
            self.m_en["value"].setToolTip("")
            self.m_en["dot"].setVisible(False)
            self.m_en["sub"].setText("Bu hafta henüz kayıt yok")
        ort_w = sum(float(a.get("work_minutes", VARSAYILAN["work"])) for a in ayarlar.values()) / len(ayarlar)
        ort_b = sum(float(a.get("break_minutes", VARSAYILAN["break"])) for a in ayarlar.values()) / len(ayarlar)
        self.m_blok["value"].setText(dk_yaz(ort_w))
        self.m_blok["sub"].setText(f"mola {dk_yaz(ort_b)}")

        # Bu haftaki pay
        calisilan = [d for d in dersler if sure[d["id"]] > 0]
        self.pay_karti.setVisible(bool(calisilan))
        self.lbl_pay_toplam.setText(dk_yaz(toplam))
        self.pay_cubugu.ayarla([(renkler[d["id"]], sure[d["id"]]) for d in calisilan])
        oranlar = yuzdeler([sure[d["id"]] for d in calisilan])
        parcalar = []
        for d, y in zip(calisilan, oranlar):
            ad = html_kacis(d["name"])
            parcalar.append(f'<span style="color:{renkler[d["id"]]}">●</span>&nbsp;{ad}&nbsp;<b>%{y}</b>')
        self.lbl_lejant.setText("&nbsp;&nbsp;&nbsp;&nbsp; ".join(parcalar))

    def _bos_goster(self, bos):
        self.bos_karti.setVisible(bos)
        for w in (self.metrik_kap, self.liste_karti, self.pay_karti, self.btn_ekle):
            w.setVisible(not bos)
        if bos:
            self.lbl_alt.setText("Henüz ders yok")

    # ============================================================
    # AKSIYONLAR
    # ============================================================
    def change_course_color(self, course_id, current_color):
        if not self.services:
            return
        try:
            initial = QColor(current_color) if current_color else QColor(C["ders_varsayilan"])
            color = QColorDialog.getColor(initial, self, "Ders rengi seç")
            if not color.isValid():
                return
            self.services.courses.update(course_id, color=color.name())
            self.load_courses()
        except Exception as e:
            mesaj_kutusu.hata(self, "Renk değiştirilemedi", "Dersin rengi şu an değiştirilemedi. Biraz sonra yeniden deneyebilirsin.")

    def _pencere_ac(self, **kw):
        """Ayri metot: testler pencereyi buradan yakalar."""
        return DersPenceresi(self, **kw).exec()

    def add_course(self, ad="", renk=None):
        """Ekleme penceresini acar (D3). Ekle = eski servis cagrisi + ayni uyarilar."""
        if not self.services:
            return
        sira = len(self.services.courses.list_active())
        varsayilan_renk = renk or YEDEK_DERS_RENKLERI[sira % len(YEDEK_DERS_RENKLERI)]
        self._pencere_ac(ad=ad, renk=varsayilan_renk, kaydet_fn=self._ders_olustur)

    def _ders_olustur(self, veri):
        name = (veri.get("name") or "").strip()
        if not name:
            mesaj_kutusu.uyari(self, "Ders adı", "Dersin bir adı olmalı. Bir ad yazıp yeniden deneyebilirsin.")
            return False
        # Depo ayni adli dersi sessizce gunceller; etkin bir ders varsa eski "zaten mevcut" uyarisi gosterilir
        # (arsivdeki ayni adli ders ise eskisi gibi yeniden etkinlesir).
        if any(d["name"] == name for d in self.services.courses.list_active()):
            mesaj_kutusu.uyari(self, "Ders zaten var", f"'{name}' adında bir ders zaten var. Başka bir ad seçebilirsin.")
            return False
        try:
            self.services.courses.create(
                name, veri.get("color") or C["ders_varsayilan"],
                work_minutes=float(veri["work_minutes"]),
                break_minutes=float(veri["break_minutes"]),
                penalty_multiplier=float(veri["penalty_multiplier"]),
                reward_multiplier=float(veri["reward_multiplier"]),
            )
        except Exception as e:
            err = str(e)
            if "UNIQUE constraint failed" in err:
                mesaj_kutusu.uyari(self, "Ders zaten var", f"'{name}' adında bir ders zaten var. Başka bir ad seçebilirsin.")
            else:
                mesaj_kutusu.hata(self, "Ders eklenemedi", "Ders şu an eklenemedi. Biraz sonra yeniden deneyebilirsin.")
            return False
        self.load_courses()
        return True

    def edit_course(self, cid):
        """Duzenleme hali: ad, renk ve 4 ayar (ayar degisikligi yeni ayar surumu olarak yazilir)."""
        if not self.services:
            return
        ders = self.services.courses.get(cid)
        if not ders:
            return
        ders = dict(ders)
        ayar = self.services.courses.get_settings_at(cid)
        self._pencere_ac(ders=ders, ayarlar=ayar,
                         kaydet_fn=lambda v: self._ders_guncelle(cid, ders, ayar, v),
                         sil_fn=lambda: self.delete_course_by_id(cid))

    def _ders_guncelle(self, cid, ders, ayar, veri):
        name = (veri.get("name") or "").strip()
        if not name:
            mesaj_kutusu.uyari(self, "Ders adı", "Dersin bir adı olmalı. Bir ad yazıp yeniden deneyebilirsin.")
            return False
        try:
            yeni_ad = name if name != ders.get("name") else None
            yeni_renk = veri["color"] if (veri["color"] or "").upper() != (ders.get("color") or "").upper() else None
            if yeni_ad or yeni_renk:
                self.services.courses.update(cid, name=yeni_ad, color=yeni_renk)
            # Yalniz kullanicinin degistirdigi alanlar yazilir; dokunulmayanlar (ondalik / aralik disi eski degerler dahil)
            # update_settings tarafindan kayitli degeriyle aynen tasinir.
            degisen = veri.get("degisen")
            if degisen is None:         # eski cagri bicimi: tum alanlar
                degisen = {k: veri[k] for k in ("work_minutes", "break_minutes", "penalty_multiplier",
                                                "reward_multiplier")}
            anahtar = {"work_minutes": "work_minutes", "break_minutes": "break_minutes",
                       "penalty_multiplier": "unauthorized_penalty_multiplier", "reward_multiplier": "reward_multiplier"}
            ch = {anahtar[k]: float(v) for k, v in degisen.items()
                  if round(float(v), 2) != round(float(ayar.get(anahtar[k], 0) or 0), 2)}
            if ch:
                self.services.courses.update_settings(cid, **ch)
        except Exception as e:
            err = str(e)
            if "UNIQUE constraint failed" in err:
                mesaj_kutusu.uyari(self, "Ders zaten var", f"'{name}' adında bir ders zaten var. Başka bir ad seçebilirsin.")
            else:
                mesaj_kutusu.hata(self, "Ders kaydedilemedi", "Değişiklikler şu an kaydedilemedi. Biraz sonra yeniden deneyebilirsin.")
            return False
        self.load_courses()
        return True

    def delete_course_by_id(self, cid):
        if not self.services:
            return False
        from services.course_service import ders_kullanimda
        if ders_kullanimda(self.services, cid):
            mesaj_kutusu.bilgi(self, "Ders Sil", "Bu derste oturum ya da mola sürüyor. Önce Ana sayfadan "
                                                      "oturumu bitir, sonra dersi silebilirsin.")
            return False
        reply = QMessageBox.question(
            self, "Ders Sil",
            "Bu ders ve tüm geçmiş kayıtları silinsin mi?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return False
        try:
            self.services.courses.delete(cid)
            self.load_courses()
            return True
        except Exception as e:
            mesaj_kutusu.hata(self, "Ders silinemedi", "Ders şu an silinemedi. Biraz sonra yeniden deneyebilirsin.")
            return False
