"""Molalar sayfasi (2. dalga gorunumu: Istatistikler sayfasinin dili).

Yalniz GORUNUM degisti; hesaplar ve servis cagrilari ayni:
  services.courses.list_active() / get_settings_at(cid)
  services.breaks.balance(cid) / movements(cid, limit) / need_break_total_today(cid) / need_break_count_today()
  services.penalties.apply_unauthorized_break(cid, secs)
Ek okuma (sadece SELECT, hata olursa bos liste): penalties ve need_breaks tablolari.
Yeni gosterimler (kullanici onayli): kazanim kurali satiri, ihtiyac hakki noktalari, son 7 gun bakiye cizgisi.
Renkler yalniz ui.tokens; kucuk bilesenler molalar_bilesenler.py, saf veri donusumleri molalar_veri.py.
"""
import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget
from ui import mesaj_kutusu

from core.gun import servis_bugunu
from ui.tokens import COLORS as C, DURUM_MOLA_YAZI, DURUM_ASIM_YAZI, DURUM_CALISMA_YAZI
from ui.pages.stats_grafik import ders_rengi_goster
from ui.pages.molalar_bilesenler import BosBlok, HareketSatiri, ayirici, etiket
from ui.pages.molalar_veri import (  # noqa: F401  (fmt_dur/fmt_ts/reason_tr/REASON_TR eski adlarla disariya acik)
    REASON_TR, ceza_ogesi, fmt_dur, fmt_ts, gunlere_grupla, hareket_ogesi, ihtiyac_hakki,
    ihtiyac_ogesi, kazanim_kurali, reason_tr, sayi_tr, son_7_gun_bakiye,
)
from ui.pages.molalar_sayfa_sabitleri import (  # noqa: F401
    DAR, SAG_SUTUN, ICERIK_AZAMI, HAREKET_SINIRI, SUZGECLER, CEZA_IPUCU, SATIR_RENK, F, PAGE_QSS, _renk_noktasi,
    _SatirSayaci,
)
from ui.pages.molalar_sayfa_kurulum import MolalarKurulumu

_log = logging.getLogger("derstakip.ui.pages.breaks_page")


# ------------------------------------------------------------------ sayfa
class BreaksPage(MolalarKurulumu, QWidget):
    def __init__(self, services):
        super().__init__()
        self.services = services
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(PAGE_QSS)
        self._shown_once = False
        self._stat_cols = 4
        self._dar = False
        self._balance = 0
        self._ogeler = {k: [] for k, _ in SUZGECLER}
        self._hareket_var = False
        self._ders_var = False
        self.tab_earned_table = _SatirSayaci(lambda: len(self._ogeler["kazanilan"]))
        self._build_ui()
        self._refresh_courses()

    # ---------------------------------------------------------- yasam dongusu
    def showEvent(self, event):
        super().showEvent(event)
        # Baska sayfalarda olusan hareketler/yeni dersler icin sayfa her gosterildiginde tazele (ilk gosterim dahil:
        # sayfa acilista kuruldu, ilk kez acilana dek yeni ders/oturum olusmus olabilir).
        self._refresh_courses(keep=self.combo.currentData())
        self._shown_once = True

    def resizeEvent(self, event):
        super().resizeEvent(event)
        g = self.width()
        kenar = 32 if g >= 560 else 24
        self._sayfa_sar.setContentsMargins(kenar, 24, kenar, 24)
        cols = 4 if g >= DAR else 2
        if cols != self._stat_cols:
            self._stat_cols = cols
            for card in self._stat_cards:
                self.stats_grid.removeWidget(card)
            for i, card in enumerate(self._stat_cards):
                self.stats_grid.addWidget(card, i // cols, i % cols)
            for c in range(4):
                self.stats_grid.setColumnStretch(c, 1 if c < cols else 0)
        dar = g < DAR
        if dar != self._dar:
            self._dar = dar
            self.govde.removeWidget(self.sag_sutun)
            if dar:
                self.sag_sutun.setMinimumWidth(0)
                self.sag_sutun.setMaximumWidth(16777215)
                self.govde.addWidget(self.sag_sutun, 1, 0)
            else:
                self.sag_sutun.setFixedWidth(SAG_SUTUN)
                self.govde.addWidget(self.sag_sutun, 0, 1, Qt.AlignTop)

    # ---------------------------------------------------------- veri
    def _refresh_courses(self, keep=None):
        self.combo.blockSignals(True)
        self.combo.clear()
        dersler = list(self.services.courses.list_active() or [])
        for i, c in enumerate(dersler):
            renk = ders_rengi_goster(c.get("color"), C["bg_input"], i)
            self.combo.addItem(_renk_noktasi(renk), c["name"], c["id"])
        if not dersler:
            self.combo.addItem("Ders yok", None)
        self.combo.setEnabled(bool(dersler))
        if keep is not None:
            i = self.combo.findData(keep)
            if i >= 0:
                self.combo.setCurrentIndex(i)
        self.combo.blockSignals(False)
        self._refresh()

    def _query(self, sql, params=()):
        """Salt-okunur ek sorgu. Tablo/sutun yoksa sessizce bos doner."""
        try:
            return self.services.db.conn.execute(sql, params).fetchall()
        except Exception:
            return []

    def _today(self):
        """Mantiksal bugun (general.day_start_hour, varsayilan 04:00) - ihtiyac molasi hakkiyla ayni gun."""
        try:
            return servis_bugunu(self.services).isoformat()
        except Exception:
            return servis_bugunu(None).isoformat()

    def _ayarlar(self):
        return getattr(self.services, "settings", None)

    def _ceza_etkin(self, acik):
        for w in (self.pen_spin, self.pen_btn, *self.pen_chips.values()):
            w.setEnabled(acik)

    def _reset_empty(self):
        for card in self._stat_cards:
            card.set_value("—", C["text_muted"])
            card.hak.setVisible(False)
        self.card_balance.set_hint("Kazanılan − kullanılan")
        self.card_need.set_hint("Bakiyeden düşmez")
        self._ogeler = {k: [] for k, _ in SUZGECLER}
        self._ders_var = False
        self._hareket_var = False
        self.suzgec.setVisible(False)
        self.bakiye_karti.setVisible(False)
        self._listeyi_doldur()
        self._ceza_etkin(False)
        self.pen_preview.setText("")

    def _refresh(self):
        cid = self.combo.currentData()
        if cid is None:
            self._reset_empty()
            return
        self._ders_var = True
        self._ceza_etkin(True)

        bal = int(self.services.breaks.balance(cid) or 0)
        self._balance = bal
        movements = self._defter_hareketleri(cid)
        today = self._today()
        ayarlar = self._ayarlar()     # hareketler de mantiksal gune (04:00) gore

        # --- metrik kartlari
        self.card_balance.set_value(fmt_dur(bal) if bal >= 0 else "0 dk",
                                    DURUM_MOLA_YAZI if bal > 0 else C["text_primary"])
        try:
            kural = kazanim_kurali(self.services.courses.get_settings_at(cid))
        except Exception:
            kural = None
        self.card_balance.set_hint(kural or "Kazanılan − kullanılan")

        try:
            used_today = self.services.breaks.gun_ozeti(today).kullanilan
        except Exception:
            _log.exception("bugun kullanilan mola okunamadi")
            used_today = 0
        self.card_used.set_value(fmt_dur(used_today), C["text_primary"])

        try:
            need_today = int(self.services.breaks.need_break_total_today(cid) or 0)
        except Exception:
            need_today = 0
        try:
            need_n = int(self.services.breaks.need_break_count_today() or 0)
        except Exception:
            need_n = 0
        self.card_need.set_value(f"{need_n} kez", C["text_primary"], ek=f" · {fmt_dur(need_today)}")
        try:
            kota = ayarlar.get("break.need_break_daily_quota", 2) if ayarlar is not None else 2
        except Exception:
            kota = 2
        kalan, kota, hak_metni = ihtiyac_hakki(kota, need_n)
        self.card_need.hak.ayarla(kalan, kota)
        self.card_need.set_hint(hak_metni or "Bugün")

        debt = -bal if bal < 0 else 0
        self.card_debt.set_value(fmt_dur(debt), DURUM_ASIM_YAZI if debt > 0 else C["text_muted"])

        # --- hareketler (eski sekmelerin verisi aynen, tek liste + suzgec)
        need_rows = self._query(
            "SELECT ts, used_seconds, overdue_seconds FROM need_breaks "
            "WHERE course_id = ? ORDER BY id DESC LIMIT 100", (cid,))
        cezalar = self._penalty_rows(cid)
        ceza_ts = {o["ts"]: o["alt"] for o in cezalar}
        son = movements[:HAREKET_SINIRI]
        self._ogeler = {
            "tumu": self._history_rows(son, need_rows, ceza_ts),
            "kazanilan": [hareket_ogesi(m, ayarlar) for m in son
                          if int(m.get("amount_seconds", 0) or 0) > 0 and m.get("reason") != "break_refund"],
            "kullanilan": [hareket_ogesi(m, ayarlar) for m in son
                           if int(m.get("amount_seconds", 0) or 0) < 0 and m.get("reason") != "penalty"],
            "ihtiyac": [ihtiyac_ogesi(r, ayarlar) for r in need_rows],
            "ceza": cezalar,
        }
        self._hareket_var = bool(self._ogeler["tumu"] or cezalar)
        self.suzgec.setVisible(self._hareket_var)
        self._listeyi_doldur()

        self._bakiye_cizgisini_guncelle(bal, today, ayarlar)
        self._update_penalty_preview()

    def _defter_hareketleri(self, cid):
        """Mola defteri: ortak havuz (course_id=0; servis hep oraya yazar) + varsa secili dersin kendi kayitlari.
        Yalniz gosterim; bakiye zaten havuzdan okunur. Yeniden eskiye, tekrar yok, en fazla 500."""
        kayitlar, gorulen = [], set()
        for c in ((0, cid) if cid != 0 else (0,)):
            try:
                liste = self.services.breaks.movements(c, 500) or []
            except Exception:
                liste = []
            for m in liste:
                anahtar = m.get("id", id(m))
                if anahtar not in gorulen:
                    gorulen.add(anahtar)
                    kayitlar.append(m)
        kayitlar.sort(key=lambda m: (str(m.get("ts") or ""), m.get("id") or 0), reverse=True)
        return kayitlar[:500]

    def _bakiye_cizgisini_guncelle(self, bal, today, ayarlar):
        # Bakiye ortak havuzdan okunur (breaks.balance); cizgi ayni havuzun hareketleriyle geriye dogru kurulur.
        try:
            havuz = list(self.services.breaks.movements(0, 500) or [])
        except Exception:
            havuz = []
        model = son_7_gun_bakiye(havuz, bal, today, ayarlar, sinir_doldu=len(havuz) >= 500)
        self.bakiye_karti.setVisible(model is not None)
        if model:
            self.bakiye_cizgisi.veri_ayarla(model["degerler"], model["etiketler"])

    def _listeyi_doldur(self):
        lay = self.liste_lay
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not self._ders_var:
            lay.addWidget(BosBlok("Henüz ders yok", "Önce Dersler sayfasından bir ders ekle."), 1)
            return
        if not self._hareket_var:
            lay.addWidget(BosBlok("Henüz hareket yok"), 1)
            return
        ogeler = self._ogeler.get(self.suzgec.deger(), [])
        if not ogeler:
            lay.addWidget(BosBlok("Bu süzgeçte kayıt yok.", simge=False), 1)
            return
        for i, (baslik, grup) in enumerate(gunlere_grupla(ogeler, self._today())):
            gb = etiket(baslik, "mlGunBas")
            gb.setContentsMargins(0, 12 if i else 0, 0, 2)
            lay.addWidget(gb)
            for j, o in enumerate(grup):
                if j:
                    lay.addWidget(ayirici())
                lay.addWidget(HareketSatiri(o, SATIR_RENK))
        lay.addStretch()

    def _penalty_rows(self, cid):
        """Ceza raporu kayitlari (penalties tablosu) -> liste ogeleri."""
        cols = {r[1] for r in self._query("PRAGMA table_info(penalties)")}
        if not cols:
            return []
        ts_col = "ts" if "ts" in cols else ("created_at" if "created_at" in cols else None)

        def col(name):
            return name if name in cols else "NULL"

        sql = (f"SELECT {ts_col or 'NULL'}, {col('unauthorized_seconds')}, {col('multiplier')}, "
               f"{col('deducted_seconds')}, {col('debt_seconds')}, {col('penalty_seconds')} FROM penalties")
        params = ()
        if "course_id" in cols:
            sql += " WHERE course_id = ?"
            params = (cid,)
        sql += f" ORDER BY {ts_col or 'rowid'} DESC LIMIT 100"
        ayarlar = self._ayarlar()
        return [ceza_ogesi(ts, un, mult, ded, debt, toplam or None, ayarlar)
                for ts, un, mult, ded, debt, toplam in self._query(sql, params)]

    def _history_rows(self, movements, need_rows, ceza_ts=None):
        """Tumu: mola defteri + ihtiyac molalari, yeniden eskiye, en fazla 100."""
        ayarlar = self._ayarlar()
        ceza_ts = ceza_ts or {}
        items = [hareket_ogesi(m, ayarlar, ceza_ts.get(str(m.get("ts") or ""))) for m in movements]
        items += [ihtiyac_ogesi(r, ayarlar) for r in need_rows]
        items.sort(key=lambda o: o["ts"], reverse=True)
        return items[:HAREKET_SINIRI]

    # ---------------------------------------------------------- ceza
    def _penalty_estimate(self, cid, secs):
        """Servisteki hesabin onizlemesi (yazma yok)."""
        try:
            mult = self.services.courses.get_settings_at(cid).get("unauthorized_penalty_multiplier") or 1.0
        except Exception:
            return None
        penalty = int(round(secs * mult))
        deducted = max(0, min(self._balance, penalty))
        return mult, penalty, penalty - deducted

    def _cip_isaretle(self):
        val = self.pen_spin.value()
        for mins, b in self.pen_chips.items():
            b.setChecked(abs(val - mins) < 1e-6)

    def _update_penalty_preview(self, *_):
        self._cip_isaretle()
        cid = self.combo.currentData()
        if cid is None:
            self.pen_preview.setText("")
            return
        est = self._penalty_estimate(cid, int(round(self.pen_spin.value() * 60)))
        if not est:
            self.pen_preview.setText("")
            return
        mult, penalty, debt = est
        txt = f"Katsayı ×{sayi_tr(mult)} · {fmt_dur(penalty)} kesilir"
        if debt > 0:
            txt += f" · {fmt_dur(debt)} borca yazılır"
        self.pen_preview.setText(txt)

    def _apply_penalty(self):
        cid = self.combo.currentData()
        if cid is None:
            return
        secs = int(round(self.pen_spin.value() * 60))

        ask = f"{fmt_dur(secs)} izinsiz mola için ceza uygulansın mı?"
        if self.pen_preview.text():
            ask += "\n\n" + self.pen_preview.text()
        if not mesaj_kutusu.soru(self, "Ceza uygula", ask):
            return
        try:
            self.services.penalties.apply_unauthorized_break(cid, secs)
        except Exception as e:
            mesaj_kutusu.hata(self, "Kaydedilemedi", "İzinsiz mola şu an kaydedilemedi. Biraz sonra yeniden deneyebilirsin.")
            return
        self._refresh()
        self._flash(f"Ceza uygulandı · {fmt_dur(secs)} izinsiz mola", DURUM_CALISMA_YAZI)

    def _flash(self, text, color):
        self.pen_feedback.setStyleSheet(f"color: {color};")
        self.pen_feedback.setText(text)
        self.pen_feedback.setVisible(True)
        QTimer.singleShot(5000, self, self._flash_sil)

    def _flash_sil(self):
        self.pen_feedback.setText("")
        self.pen_feedback.setVisible(False)
