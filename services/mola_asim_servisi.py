"""Oturum makinesinin yan etkilerini uygular (Qt'siz).

core/oturum_makinesi.OturumMakinesi olaylari yan etki listesi dondurur; bu servis alan etkilerini (work pause/resume/stop,
mola dusumu, iade, asim cezasi, ihtiyac molasi kotasi/kaydi, bakiye okuma) mevcut servislerle uygular, arayuz etkilerini
(etiket, sayac, dugmeler, mesaj...) `arayuz(etki)` geri cagrisina iletir.

Kurallar eski main_page.py ile birebir:
- Iade: breaks.add_earned(0, sn, reason="break_refund"); yazilamazsa sure durum.bekleyen_iade'de kalir.
- Asim cezasi: penalties.apply_unauthorized_break(ders, sn, ref_event_id="asim:<ders>:<mola bitisi>"; ayni asim tek ceza);
  yazilamazsa durum.bekleyen_ceza'da kalir ve sonraki olayda yeniden denenir.
- Ihtiyac molasi hakki: need_breaks (breaks.need_break_count_today), gunluk hak break.need_break_daily_quota.
Kalicilik (P1): kalici_senkron() makinenin durumunu aktif_durum tablosuna yazar (database/ekler/aktif_durum.py).
"""
import logging
import time

from core import olay_yolu
from core import oturum_makinesi as om
from core.gun import mantiksal_gun_araligi
from database.ekler.aktif_durum import AktifDurumDeposu
from services.bekleyen_duraklatma import BekleyenDuraklatma

KALP_ATISI_SN = 15      # durum degismese de 'son canli an' bu siklikla yazilir (kapali sure tahmini icin)
YAZMA_HATASI_UYARI_ESIGI = 3   # aktif_durum bu kadar kez ust uste yazilamazsa kullaniciya bir kez soylenir
YAZMA_HATASI_METNI = ("Oturum durumu kaydedilemiyor (disk dolu ya da veritabanı kilitli olabilir). "
                      "Uygulama kapanırsa son dakikalar kaybolabilir; ayrıntı kayitlar/carbon.log dosyasında.")

_log = logging.getLogger("derstakip.oturum")


class _DurumYazilamadi(Exception):
    """aktif_durum, bir hareketle ayni islemde yazilamadi (islem geri alinir; hareket tek basina yeniden yazilir)."""


class MolaAsimServisi(BekleyenDuraklatma):
    def __init__(self, servisler, makine, arayuz=None):
        """servisler: ServiceContainer ya da onu donduren fonksiyon (sayfa.services sonradan degisebilir)."""
        self._servisler = servisler if callable(servisler) else (lambda: servisler)
        self.makine = makine
        self.arayuz = arayuz or (lambda etki: None)
        self._depo_nesnesi = None
        self._son_anahtar = None
        self._son_yazma = float("-inf")
        self._yazma_hatasi = 0                 # ust uste aktif_durum yazma hatasi
        self._yazma_uyarildi = False
        if getattr(makine, "azami_parca", "yok") is None:
            makine.azami_parca = self.azami_parca_sn      # kesintisiz calisma ust siniri (work.azami_parca_dk)

    @property
    def services(self):
        return self._servisler()

    # ---- uygulama ------------------------------------------------------------
    def uygula(self, etkiler):
        for etki in etkiler or ():
            self._uygula_tek(etki)

    def _uygula_tek(self, etki):
        isleyici = getattr(self, "_e_" + type(etki).__name__, None)
        if isleyici is not None:
            isleyici(etki)
        else:
            self.arayuz(etki)

    def _e_Grup(self, e):
        try:
            self.uygula(e.etkiler)
        except Exception as hata:
            if e.log is not None:
                _log.warning("%s %s", e.log, hata, exc_info=True)
            if e.hata_durumu:
                for alan, deger in e.hata_durumu.items():
                    setattr(self.makine.durum, alan, deger)
            if e.mesaj:
                tur, baslik, sablon = e.mesaj
                self.arayuz(om.Mesaj(tur, baslik, sablon.format(e=hata)))

    def _e_DurumAyarla(self, e):
        for alan, deger in e.alanlar.items():
            setattr(self.makine.durum, alan, deger)

    def _e_Log(self, e):
        _log.info("%s", e.metin)

    def _e_WorkPause(self, e):
        self._bekleyen_duraklatmayi_yaz()
        an = self._simdiki_calisma_ani(e.oturum_id)
        try:
            self.services.work.pause(e.oturum_id)
        except Exception:
            if self.makine.durum.duraklatildi:             # makine coktan duraklatti (kamera, ihtiyac): kayit yetissin
                self._duraklatma_beklet(e.oturum_id, an)
            raise

    def _e_WorkResume(self, e):
        try:
            self._bekleyen_duraklatmayi_yaz()
            self._oturumu_surdur(e.oturum_id)
            self._surdurme_yazilamadi = False
        except Exception:
            self._surdurme_yazilamadi = True               # makine yine de surerse zamanlayici yeniden dener
            raise

    def _oturumu_surdur(self, oturum_id):
        """Devam. Oturum gun basi gectigi icin (ya da bakimda) kapandiysa WorkService ayni derste yeni oturum acar:
        makine yeni oturumu alir ve sayac sifirdan baslar (her parca basladigi gune sayilir)."""
        yeni = self.services.work.resume(oturum_id)
        d = self.makine.durum
        if isinstance(yeni, dict) and yeni.get("id") != oturum_id and d.aktif_oturum \
                and d.aktif_oturum.get("id") == oturum_id:
            d.aktif_oturum = yeni
            self.makine.gecen_ayarla(0.0)
            _log.info("oturum %s gun basinda bolundu, yeni oturum %s", oturum_id, yeni.get("id"))

    def _e_WorkStop(self, e):
        self._bekleyen_duraklatmayi_yaz()
        work = self.services.work
        if getattr(e, "son_calisma_aninda", False):
            work.son_calisma_aninda_kapat(e.oturum_id)     # mola/asim/ihtiyacta Durdur: kesinti basinda biter
        else:
            work.stop(e.oturum_id)

    def _e_MolaDus(self, e):
        """Genel havuzdan dus + mola durumunu (aktif_durum) AYNI islemde yaz: cokmede bakiye dusulmus ama mola kaydi
        yok durumu olmaz. Makine durumu (mola_modu, bitis) bu etkiden once ayarlanir."""
        s = self.services
        islem = getattr(s.db, "islem", None) if getattr(s, "db", None) is not None else None
        if not callable(islem):
            s.breaks.use(0, e.sn, reason="planned_break")
            return
        with islem():
            s.breaks.use(0, e.sn, reason="planned_break")
            self._aktif_durumu_yaz(zorla=True, hata_firlat=True)

    def _durumla_birlikte(self, yaz):
        """yaz() ile makinenin guncel durumunu (aktif_durum) AYNI islemde yazar: iade/ceza yazilip durum
        kaydi eski kalirsa cokmeden sonra ayni mola geri gelir (iade iki kez) ya da ayni asim yeniden cezalanir.
        Islem yoksa (sahte servis) ya da aktif_durum yazilamazsa yaz() tek basina calisir: iade/ceza kaybolmaz.
        yaz()'in kendi hatasi disari cikar. -> yaz() donusu"""
        s = self.services
        db = getattr(s, "db", None)
        islem = getattr(db, "islem", None) if db is not None else None
        if callable(islem) and self._depo() is not None:
            try:
                with islem():
                    sonuc = yaz()
                    try:
                        self._aktif_durumu_yaz(zorla=True, hata_firlat=True)
                    except Exception as hata:
                        raise _DurumYazilamadi(hata) from hata
                return sonuc
            except _DurumYazilamadi as hata:
                _log.warning("[AktifDurum] islemle birlikte yazilamadi, yalniz hareket yaziliyor: %s", hata)
        return yaz()

    def _e_IadeYaz(self, e):
        d = self.makine.durum

        breaks = self.services.breaks
        kaynak_bul = getattr(breaks, "son_mola_dusumu_ani", None)
        kaynak = kaynak_bul() if callable(kaynak_bul) else None    # iade dusulen molanin gunune sayilir

        def yaz():
            if kaynak is not None:
                breaks.add_earned(0, e.sn, reason="break_refund", kaynak_ts=kaynak)
            else:
                breaks.add_earned(0, e.sn, reason="break_refund")
            d.bekleyen_iade = 0                  # durum kaydi (ayni islem) iadenin yazildigini gostersin
        try:
            self._durumla_birlikte(yaz)
            _log.info("[Mola] %s sn iade edildi", e.sn)
        except Exception as hata:
            # Yazilamadi: sure bellekte (bekleyen_iade) kalir, sonraki cagrida yeniden denenir
            d.bekleyen_iade = e.sn
            _log.warning("[Mola] iade yazilamadi, bekletiliyor: %s", hata)

    def _e_CezaYaz(self, e):
        """Asim cezasi; durum kaydiyla ayni islemde yazilir. Yazilamazsa (DB kilitli, disk dolu) ceza kaybolmaz:
        durum.bekleyen_ceza'ya eklenir (aktif_durum'da saklanir) ve sonraki olayda ayni anahtarla yeniden denenir."""
        d = self.makine.durum
        ref = e.anahtar or f"break_stop_{int(time.time())}"
        an = e.an or self._simdi_iso()
        kayit = {"ders_id": e.ders_id, "sn": int(e.sn), "anahtar": ref}
        if an is not None:
            kayit["an"] = an
        ek = {"ayar_ts": an} if an is not None else {}   # yeniden denemede de asim anindaki katsayi

        def yaz():
            sonuc = self.services.penalties.apply_unauthorized_break(e.ders_id, e.sn, ref_event_id=ref, **ek)
            d.bekleyen_ceza = [c for c in d.bekleyen_ceza if c.get("anahtar") != ref]   # durum kaydi ayni islemde
            return sonuc
        try:
            sonuc = self._durumla_birlikte(yaz)
            _log.info("[Ceza] %s sn ceza uygulandi", e.sn)
        except Exception:
            if not any(c.get("anahtar") == ref for c in d.bekleyen_ceza):
                d.bekleyen_ceza = d.bekleyen_ceza + [kayit]
            _log.exception("[Ceza] asim cezasi yazilamadi, bekletiliyor")
            return
        if isinstance(sonuc, dict) and sonuc.get("tekrar"):
            return
        olay_yolu.yayinla(olay_yolu.CEZA_YAZILDI, {"ders_id": e.ders_id, "sn": int(e.sn), "neden": "asim"})

    def _simdi_iso(self):
        clock = getattr(self.services, "clock", None)
        try:
            return clock.now_iso() if clock is not None else None
        except Exception:
            return None

    def _e_OturumuDuraklatAt(self, e):
        """Acik 'work' olayini e.ts (son canli an) aninda kapatir, mola odulunu o ana kadar verir, 'paused' acar
        (WorkService.duraklat_at, tek islem). e.ts None: yedek canlilik izi (kapanis_izi_durum.son_canli, ~60 sn'de bir),
        o da yoksa olay baslangici. Olay 'work' degilse dokunulmaz. Gecmis gune ait oturum
        bu kesintide son calisma aninda kapanir (gun siniri kurali); makine Devam'da yeni oturum alir."""
        an = e.ts
        try:
            if e.once is not None:             # ayni surecte: saat oynasa da dogru an
                once_an = self.services.work.once_ani(e.oturum_id, e.once)
                an = e.ts if once_an is None else once_an
            self._duraklat_ve_gun_siniri(e.oturum_id, an)
        except Exception:
            self._duraklatma_beklet(e.oturum_id, an)
            raise

    def _e_CalismaSuresiOku(self, e):
        self.uygula(e.devam(self.services.work.compute_net_seconds(e.oturum_id)))

    def _e_IhtiyacKapat(self, e):
        self.services.breaks.set_need_break_used(e.kayit_id, e.kullanilan_sn)

    def _e_BakiyeOku(self, e):
        self.uygula(e.devam(self.services.breaks.balance(0)))  # Genel havuz

    def _e_IhtiyacHakkiOku(self, e):
        kullanilan = self.ihtiyac_kullanilan()
        self.uygula(e.devam(kullanilan, self.ihtiyac_hakki()))

    def _e_IhtiyacKaydet(self, e):
        # Hak kaydi ONCE yazilir (yazilamazsa mola baslamaz: sayim atlanip sinirsiz hak olmasin)
        self.uygula(e.devam(self.services.breaks.log_need_break(e.ders_id, e.sn)))

    # ---- sorgular / yardimcilar ---------------------------------------------
    def ihtiyac_hakki(self, varsayilan=om.IHTIYAC_GUNLUK_HAK):
        hak = varsayilan
        try:
            hak = int(self.services.settings.get("break.need_break_daily_quota", hak))
        except Exception:
            pass
        return hak

    def ihtiyac_kullanilan(self):
        """Bugun (gun basi saatine gore) kac ihtiyac molasi basladi? Tek kaynak: need_breaks tablosu."""
        return self.services.breaks.need_break_count_today()

    def bakiye(self):
        return self.services.breaks.balance(0)

    def azami_parca_sn(self):
        """Kesintisiz calisma ust siniri (sn): work.azami_parca_dk (varsayilan 240 dk; 0 = kapali)."""
        dk = om.AZAMI_PARCA_DK
        try:
            s = self.services
            if s is not None:
                dk = float(s.settings.get("work.azami_parca_dk", dk))
        except Exception:
            pass
        return max(0.0, dk) * 60

    def kapali_asim_ust_sinir_sn(self):
        dk = om.KAPALI_ASIM_UST_SINIR_DK
        try:
            dk = float(self.services.settings.get("break.kapali_asim_ust_sinir_dk", dk))
        except Exception:
            pass
        return max(0.0, dk) * 60

    # ---- kalicilik (aktif_durum) -----------------------------------------------
    def _depo(self):
        s = self.services
        db = getattr(s, "db", None) if s else None
        if db is None:
            return None
        if self._depo_nesnesi is None or self._depo_nesnesi.db is not db:
            self._depo_nesnesi = AktifDurumDeposu(db)
        return self._depo_nesnesi

    def aktif_durum_oku(self):
        try:
            depo = self._depo()
            return depo.oku() if depo else None
        except Exception as e:
            _log.warning("[AktifDurum] okunamadi: %s", e)
            return None

    def kalici_senkron(self, zorla=False):
        """Durum degistiyse (ya da KALP_ATISI_SN gectiyse / zorla) aktif_durum'u yazar; BOS'ta siler. Hata disari
        firlatmaz: gunluge yazilir, ust uste YAZMA_HATASI_UYARI_ESIGI hatada kullaniciya bir kez soylenir.
        Yazilamamis duraklatma varsa once o yeniden denenir."""
        self._bekleyen_duraklatmayi_dene()
        self._aktif_durumu_yaz(zorla=zorla, hata_firlat=False)

    def _aktif_durumu_yaz(self, zorla=False, hata_firlat=False):
        try:
            depo = self._depo()
            if depo is None:
                return
            kayit = self.makine.kalici_kayit()
            simdi = self.makine.simdi()
            anahtar = None if kayit is None else tuple(sorted(kayit.items()))
            if anahtar == self._son_anahtar and not zorla:
                if kayit is None or simdi - self._son_yazma < KALP_ATISI_SN:
                    return
            if kayit is None:
                depo.temizle()
            else:
                depo.yaz(dict(kayit, guncelleme_ts=simdi, calisma_siniri_ts=self._calisma_siniri(kayit)))
            self._son_anahtar = anahtar
            self._son_yazma = simdi
            self._yazma_hatasi = 0
        except Exception:
            if hata_firlat:
                raise
            self._yazma_hatasi += 1
            _log.exception("[AktifDurum] yazilamadi (%d. kez ust uste)", self._yazma_hatasi)
            if self._yazma_hatasi >= YAZMA_HATASI_UYARI_ESIGI and not self._yazma_uyarildi:
                self._yazma_uyarildi = True
                self.arayuz(om.Mesaj("uyari", "Kayıt sorunu", YAZMA_HATASI_METNI))

    def _calisma_siniri(self, kayit):
        """Calisirken acik 'work' olayinin guvenilir 'simdi'si (epoch; WorkService.canli_calisma_ani) | None.
        Makinenin saati (guncelleme_ts) saat ileri kaydirilinca gelecege kayabilir; bu sinir kaymaz."""
        if kayit.get("mod") != om.CALISMA or not kayit.get("oturum_id"):
            return None
        try:
            f = getattr(self.services.work, "canli_calisma_ani", None)
            return f(kayit["oturum_id"]) if callable(f) else None
        except Exception:                                # okunamadi: yalniz guncelleme_ts kullanilir
            _log.debug("calisma siniri okunamadi", exc_info=True)
            return None

    def varsayilan_ders(self, renk):
        """Ders secili degilse ilk aktif ders; hic ders yoksa 'Matematik' olusturulur (eski davranis)."""
        dersler = self.services.courses.list_active()
        if not dersler:
            return self.services.courses.create("Matematik", renk)
        return dersler[0]["id"]

    def bugunu_sil(self, gun):
        """MANTIKSAL gun 'gun' ('yyyy-MM-dd'; general.day_start_hour, varsayilan 04:00) icinde baslayan calisma
        oturumlarini, zaman cizelgelerini ve oturum ek satirlarini siler (ust 'Sifirla'); oturumlarin mola odulu
        bakiyeden geri alinir. Tek islem.

        Bugunun araligi DISINDA baslamis ama hala acik bir oturum (gun basindan once baslayip kesintisiz suren, yani
        mantiksal olarak dunun oturumu) silinmez; once su anda (son canli anda) durdurulur ki kayitta yetim acik oturum
        kalmasin (yoksa Baslat 'already running' ile kilitlenir, yeniden acilista uygulamanin acik kaldigi tum sure
        dunun calismasi yazilir). -> silinen ya da durdurulan oturum id'leri (OturumMakinesi.gun_sifirlandi)."""
        s = self.services
        bas, bit = mantiksal_gun_araligi(gun, getattr(s, "settings", None))
        durdurulan = []
        for (sid,) in s.db.conn.execute(
                "SELECT id FROM work_sessions WHERE ended_at IS NULL AND NOT (started_at >= ? AND started_at < ?)",
                (bas, bit)).fetchall():
            s.work.stop(sid)
            durdurulan.append(sid)
        with s.db.islem():
            cursor = s.db.conn.cursor()
            cursor.execute("SELECT id FROM work_sessions WHERE started_at >= ? AND started_at < ?", (bas, bit))
            sids = [r[0] for r in cursor.fetchall()]
            for sid in sids:
                if hasattr(s.breaks, "oturum_odulunu_ayarla"):
                    s.breaks.oturum_odulunu_ayarla(sid, False)
                cursor.execute("DELETE FROM timeline_events WHERE session_id = ?", (sid,))
                cursor.execute("DELETE FROM work_sessions WHERE id = ?", (sid,))
            from database.oturum_ekleri import oturum_eklerini_sil
            oturum_eklerini_sil(s.db.conn, sids)
        silindi = getattr(s.work, "silindi", None)
        for sid in sids:
            if callable(silindi):
                silindi(sid)
        return sids + durdurulan
