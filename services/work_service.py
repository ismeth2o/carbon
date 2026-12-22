"""Calisma oturumlari ve zaman cizelgesi (work / paused olaylari).

SAAT HILESI: olay zamanlari duvar saatidir (DB ve istatistik uyumu). Bu surecte acilan bir 'work' olayinin
suresi kapanista (ve acikken okunurken) olay acildigindan bu yana gecen MONOTONIK sureyle sinirlanir: Windows saati
ileri alinarak (bir kerede ya da her saniye azar azar) calisma suresi ve kazanilan mola sisirilemez.

SAAT GERI ALMA: ayni surecte acilan olayin bitisi alttan da monotonik gecen sureyle sinirlanir; saat
calisirken geri alinsa (NTP / CMOS duzeltmesi dahil) parca 0 sayilmaz, ekrandaki sure ile kayit ayni kalir. Bir
oturumun yeni olayi o oturumun son olay anindan once acilmaz (olaylar ust uste binmez). Monotonigi bilinmeyen (onceki
surecten kalan) olaylar duvar saatiyle kapanir ama en az baslangiclari kadar (eksi sure yok).

GUN SINIRI (Asama 3 kurali): gun basindan (general.day_start_hour, varsayilan 04:00) once baslayan ve KESINTISIZ suren
oturum onceki gune sayilir (kasitli). Kesinti olunca (duraklat, mola, uyku/kapanis) gecmis gune ait oturum o kesintinin
basinda (son calisma aninda) kapanir; Devam ile ayni derste YENI oturum baslar ve o gune sayilir. Uygulama kapaliyken ya
da duraklatilmis bekleyen gecmis gun oturumlari `gun_siniri_bakimi` ile (acilista, gun degisiminde, borc devrinden
once) son canli anda kapatilir: acik bir oturum borc devrini gunlerce bekletemez.

ISLEM: cok adimli yazmalar (kapat + odul + bitir, duraklat) tek veritabani isleminde (Database.islem) yapilir; cokmede
yarim durum kalmaz. Mola odulu hareketi oturuma baglanir (ref_id 'oturum:<id>'); oturum silinince ya da
yoksayilinca BreakService.oturum_odulunu_ayarla ile geri alinir.
"""
import logging
import math
import time
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timedelta

from core.engine import earned_break_exact, earned_break_seconds
from core.gun import mantiksal_bugun, ts_mantiksal_gun
from core.timeline import clip_intervals, totals_by_type
from database.repositories import TimelineRepo, WorkSessionsRepo

_log = logging.getLogger("derstakip.calisma")

SAAT_ILERI_TOLERANS_SN = 2     # duvar suresi monotonigi bu kadardan fazla asarsa saat ileri alinmistir


def odul_ref(oturum_id):
    """Mola odulu hareketinin oturum baglantisi (break_movements.ref_id)."""
    return f"oturum:{int(oturum_id)}"


def _dt(metin):
    try:
        return datetime.fromisoformat(str(metin))
    except (TypeError, ValueError):
        return None


def _dilimli(an):
    """Dilimsiz (eski surumden kalma) damga uygulamanin tek dilimi (+03, core.gun.TR) kabul edilir: dilimli duvar
    saatiyle karsilastirma TypeError atmasin."""
    if an is not None and an.tzinfo is None:
        from core.gun import TR
        return an.replace(tzinfo=TR)
    return an


class WorkService:
    def __init__(self, db, co, br, cl, monoton=None, ayar=None):
        """monoton() -> sn | None. Verilmezse: uygulama saati gercekse time.monotonic, sahteyse (testler) yok.
        ayar: SettingsManager (gun basi saati; verilmezse 04:00)."""
        self.db = db; self.courses = co; self.breaks = br; self.clock = cl
        self.ayar = ayar
        self.sessions = WorkSessionsRepo(db); self.timeline = TimelineRepo(db)
        self._monoton = monoton
        self._acilis_m = {}      # oturum id -> (acik olayin start_ts metni, acildigi monotonik an)
        self._canli = set()      # bu surecte acilmis, hala acik 'work' olayi olan oturumlar (kesintisiz calisma)
        self.kapanis_dinleyicileri = []   # oturum kapaninca cagrilir: f(oturum_sozlugu) (borc yeniden hesabi vb.)
        self._odul_artigi = {}   # tasima anahtari (oturum id) -> verilmemis kesirli odul (0 <= x < 1 sn)
        self._onceki_son_canli = self._iz_oku()   # onceki calismanin son canli ani (yedek iz)

    # ---- yardimcilar
    @contextmanager
    def _islem(self):
        """Veritabani islemi + bellek izleri birlikte: islem geri alinirsa monotonik acilis, canli ve odul kesiri de
        eski haline doner (yoksa suren oturum 'onceki surecten kalmis' sayilir, saat hilesi siniri kalkar)."""
        f = getattr(self.db, "islem", None)
        izler = (dict(self._acilis_m), set(self._canli), dict(self._odul_artigi))
        try:
            with (f() if callable(f) else nullcontext()):
                yield
        except BaseException:
            self._acilis_m, self._canli, self._odul_artigi = izler
            raise

    def _mono(self):
        try:
            if self._monoton is not None:
                return self._monoton()
            if getattr(self.clock, "_fake", True) is None:      # gercek core.clock.Clock
                return time.monotonic()
        except Exception:
            return None
        return None

    def bugun(self):
        """Mantiksal bugun (core.gun tek kurali)."""
        return mantiksal_bugun(self.clock, self.ayar)

    def oturum_gunu(self, oturum):
        """Oturumun mantiksal gunu (date) | None."""
        g = ts_mantiksal_gun((oturum or {}).get("started_at"), self.ayar)
        return date.fromisoformat(g) if g else None

    def gecmis_gune_ait_mi(self, oturum):
        """Oturum gecmis bir mantiksal gune mi ait (gun basindan once baslamis)?"""
        g = self.oturum_gunu(oturum)
        return g is not None and g < self.bugun()

    def _son_olay_ani(self, sid):
        """Oturumun en son olay ani (bitis ya da acik olay baslangici) | None."""
        son = None
        for r in self.timeline.list_for_session(sid):
            for metin in (r["start_ts"], r["end_ts"]):
                d = _dt(metin) if metin else None
                if d is None:
                    continue
                try:
                    if son is None or d > son:
                        son = d
                except TypeError:                      # dilimli / dilimsiz karisik eski veri
                    continue
        return son

    def _simdi(self, sid=None):
        """Simdi; verilen oturumun son olayindan once degil (saat geri alinsa da olaylar ust uste binmez)."""
        simdi = self.clock.now()
        if sid is None:
            return simdi
        son = self._son_olay_ani(sid)
        try:
            return son if son is not None and son > simdi else simdi
        except TypeError:
            return simdi

    def _ac(self, sid, ts, tur, cid):
        self.timeline.open_event(sid, ts, tur, cid)
        m = self._mono()
        if m is None:
            self._acilis_m.pop(sid, None)
        else:
            self._acilis_m[sid] = (ts, m)
        if tur == "work":
            self._canli.add(sid)
        else:
            self._canli.discard(sid)

    def _unut(self, sid):
        self._acilis_m.pop(sid, None)
        self._canli.discard(sid)

    def silindi(self, sid):
        """Oturum kayitlardan silindi ("Gunu sifirla"): bellekteki izleri (monotonik acilis, canli, odul kesiri) atilir."""
        self._unut(sid)
        self._odul_artigi.pop(sid, None)

    # ---- saat hilesi siniri
    def _bitis_hesapla(self, sid, start_ts, duvar):
        """Acik 'work' olayinin bitisi: bu surecte acildiysa olay acildigindan bu yana gecen monotonik sureyle iki
        yonden sinirli (ileri alma sisirmez, geri alma sifirlamaz); degilse duvar saati, en az baslangic."""
        bas = _dilimli(datetime.fromisoformat(start_ts))
        duvar = _dilimli(duvar)
        kayit = self._acilis_m.get(sid)
        m = self._mono()
        if not kayit or kayit[0] != start_ts or m is None:
            return duvar if duvar >= bas else bas
        gercek = max(0.0, m - kayit[1])
        alt = bas + timedelta(seconds=gercek)
        if (duvar - bas).total_seconds() > gercek + SAAT_ILERI_TOLERANS_SN:
            return alt
        if duvar < alt - timedelta(seconds=SAAT_ILERI_TOLERANS_SN):
            _log.info("saat geri alinmis: calisma parcasi monotonik sureyle kapatildi (%.0f sn fark)",
                      (alt - duvar).total_seconds())
            return alt
        return duvar if duvar >= bas else bas

    def _azami_parca_sn(self):
        """Kesintisiz calisma ust siniri (sn; work.azami_parca_dk, varsayilan 240 dk; 0 = kapali). Oturum makinesi
        kesintisiz calismayi bu surede duraklatir; bu yuzden tek bir 'work' olayi bundan uzun olamaz."""
        from core.oturum_durumu import AZAMI_PARCA_DK
        dk = AZAMI_PARCA_DK
        try:
            if self.ayar is not None:
                dk = float(self.ayar.get("work.azami_parca_dk", dk))
        except Exception:
            dk = AZAMI_PARCA_DK
        return max(0.0, dk) * 60

    def olay_simdi_siniri(self, sid, acik):
        """Acik 'work' olayinin en gec bitebilecegi an (aware datetime): 'simdi'nin bu olay icin guvenilir karsiligi.
        Bu surecte acildiysa olay baslangici + gecen monotonik sure (saat ileri/geri alinsa da), degilse duvar saati;
        en az olay baslangici."""
        return _dilimli(self._bitis_hesapla(sid, acik["start_ts"], self.clock.now()))

    def canli_calisma_ani(self, sid):
        """Oturumun acik 'work' olayi varsa onun guvenilir 'simdi'si (epoch sn), yoksa None. Kalp atisi bunu
        aktif_durum.calisma_siniri_ts'e yazar: yeniden acilista olay bu andan sonra kapatilmaz (duvar saati kapanmadan
        once ileri kaydirilmis olsa da)."""
        acik = self.timeline.get_open_for_session(sid)
        if not acik or acik["event_type"] != "work":
            return None
        return self.olay_simdi_siniri(sid, acik).timestamp()

    # ---- oturum yasam dongusu
    def start(self, cid):
        if self.sessions.get_running():
            raise RuntimeError("already running")
        if self.courses.get(cid) is None:          # silinmis ders: kayitsiz derse oturum acilmaz
            raise ValueError("Seçili ders bulunamadı; bir ders seçip yeniden başlatabilirsin.")
        sa = self.clock.now_iso()
        with self._islem():
            sid = self.sessions.create(cid, started_at=sa)
            self._ac(sid, sa, 'work', cid)
        return self.sessions.get(sid)

    def pause(self, sid, et='paused'):
        """Calismayi duraklatir. Gecmis gune ait (gun basindan once baslamis, kesintisiz surmus) oturum duraklatilinca
        o anda kapanir (Devam yeni oturum acar). Bitmis oturumda bir sey yapmaz."""
        o = self.sessions.get(sid)
        if not o or o.get("ended_at") is not None:
            return
        with self._islem():
            ets = self._close(sid)
            self._ac(sid, ets or self._simdi(sid).isoformat(), et, o["course_id"])
        if self.gecmis_gune_ait_mi(o):
            self.son_calisma_aninda_kapat(sid)

    def resume(self, sid):
        """Calismayi surdurur; calisan oturumu (sozluk) dondurur. Oturum bitmisse ya da gecmis gune ait ve
        duraklatilmissa (gun basi gecti) eski oturum son calisma aninda kapanir ve AYNI derste yeni oturum baslar:
        her parca basladigi gune sayilir. Oturum yoksa None."""
        o = self.sessions.get(sid)
        if not o:
            return None
        bitmis = o.get("ended_at") is not None
        acik = None if bitmis else self.timeline.get_open_for_session(sid)
        if acik is not None and acik["event_type"] == "work":
            return o                                            # zaten calisiyor
        if bitmis or self.gecmis_gune_ait_mi(o):
            if not bitmis:
                self.son_calisma_aninda_kapat(sid)
            calisan = self.sessions.get_running()
            if calisan is not None:                             # baska bir oturum zaten suruyor
                return calisan
            yeni = self.start(o["course_id"])
            self._niyet_tasi(sid, yeni["id"])
            _log.info("gun basi gecti / oturum kapanmisti: %s yerine ayni derste %s basladi", sid, yeni["id"])
            return yeni
        with self._islem():
            self._close(sid)
            self._ac(sid, self._simdi(sid).isoformat(), 'work', o["course_id"])
        return self.sessions.get(sid)

    def stop(self, sid):
        """Oturumu bitirir. Zaten bitmisse (ornegin gun bakimi kapattiysa) dokunmadan kaydi dondurur."""
        o = self.sessions.get(sid)
        if o is not None and o.get("ended_at") is not None:
            return o
        with self._islem():
            bitis = self._close(sid)              # saat oynadiysa sinirli bitis; ended_at da onu kullanir
            net_secs = self.compute_net_seconds(sid)
            self.sessions.finish(sid, bitis or self._simdi(sid).isoformat(), net_secs)
        self._unut(sid)
        self.odul_tasimasini_bitir(sid)
        oturum = self.sessions.get(sid)
        self._dinleyicilere_bildir(oturum)
        return oturum

    def _dinleyicilere_bildir(self, oturum):
        for f in list(self.kapanis_dinleyicileri):
            try:
                f(oturum)
            except Exception:
                _log.exception("oturum kapanis dinleyicisi hata verdi")

    def get_active(self):
        return self.sessions.get_running()

    # ---- son canli anda duraklatma / kapatma
    def once_ani(self, sid, once):
        """Bu surecte acilan 'work' olayi icin 'once' saniye onceki an (epoch sn); olay baska surectense None."""
        acik = self.timeline.get_open_for_session(sid)
        kayit = self._acilis_m.get(sid)
        if not acik or acik["event_type"] != "work" or not kayit or kayit[0] != acik["start_ts"] or self._mono() is None:
            return None
        return self.olay_simdi_siniri(sid, acik).timestamp() - max(0.0, float(once))

    def duraklat_at(self, sid, ts=None):
        """Acik 'work' olayini ts (epoch; son canli an) aninda kapatir, mola odulunu o ana kadar verir, 'paused' acar
        (tek islem). ts None: son canli an tahmini (aktif_durum / kapanis izi), yoksa olay baslangici. Olay 'work'
        degilse dokunulmaz. -> kapanis ani (datetime) | None

        ZAMAN SOZLESMESI: ts, cagiran hangi saatten (oturum makinesinin duzeltilmis saati, onceki surecin kalp atisi)
        gelirse gelsin burada dogrulanir: [olay baslangici, olay_simdi_siniri] araligina ve olay baslangici + azami
        parca suresine kirpilir. Boylece gelecekteki bir damga (saat ileri kaydirilip uygulama kapatildiysa) calisma
        ve mola odulu olarak yazilamaz; kayitli net sure gercek gecen sureyi asmaz."""
        acik = self.timeline.get_open_for_session(sid)
        if not acik or acik["event_type"] != "work":
            return None
        bas = _dilimli(datetime.fromisoformat(acik["start_ts"]))
        if ts is None:
            ts = self.son_canli_tahmini(sid)
        ust = self.olay_simdi_siniri(sid, acik).timestamp()
        if sid not in self._acilis_m:                    # onceki surecten: saat sonradan geri alindiysa duvar saati geride
            ust = max(ust, self._kayitli_calisma_siniri(sid))
        azami = self._azami_parca_sn()
        if azami > 0:
            ust = min(ust, bas.timestamp() + azami)
        an_sn = bas.timestamp() if ts is None else max(bas.timestamp(), min(float(ts), ust))
        an = datetime.fromtimestamp(an_sn, tz=bas.tzinfo)
        an_iso = an.isoformat()
        with self._islem():
            self.timeline.close_event(acik["id"], an_iso)
            self._award(acik["course_id"], max(0.0, an_sn - bas.timestamp()), an_iso, tasima=sid)
            self.timeline.open_event(sid, an_iso, "paused", acik["course_id"])
        self._unut(sid)
        return an

    def _kayitli_calisma_siniri(self, sid):
        """aktif_durum.calisma_siniri_ts (epoch sn; olay baslangici + MONOTONIK gecen sure) | 0. Duvar saatinden
        bagimsizdir, bu yuzden saat geri alinmis olsa da o ana kadarki calismayi kanitlar."""
        try:
            r = self.db.conn.execute("SELECT calisma_siniri_ts FROM aktif_durum WHERE id = 1 AND oturum_id = ?", (sid,)).fetchone()
            return datetime.fromisoformat(str(r[0])).timestamp() if r and r[0] else 0.0
        except Exception:                                # tablo yok / bicim bozuk
            return 0.0

    def son_canli_tahmini(self, sid):
        """Onceki surecin son canli ani (epoch sn) | None: aktif_durum satiri bu oturuma aitse onun guncelleme ani
        (kalp atisinin yazdigi calisma siniri daha erkense o), degilse kapanis izinin (~60 sn'de bir yazilir) servis
        kurulurken okunan son canli ani."""
        conn = self.db.conn
        try:
            r = conn.execute("SELECT * FROM aktif_durum WHERE id = 1").fetchone()
            if r is not None:
                kayit = dict(zip([k[0] for k in conn.execute("SELECT * FROM aktif_durum LIMIT 0").description], r))
                if kayit.get("oturum_id") == sid and kayit.get("guncelleme_ts"):
                    an = datetime.fromisoformat(str(kayit["guncelleme_ts"])).timestamp()
                    if kayit.get("calisma_siniri_ts"):
                        an = min(an, datetime.fromisoformat(str(kayit["calisma_siniri_ts"])).timestamp())
                    return an
        except Exception:                                # tablo yok / bicim bozuk
            pass
        return self._onceki_son_canli

    def _iz_oku(self):
        """Kapanis izinin son canli ani (epoch sn) | None: SERVIS KURULURKEN okunur, yani bu surecin
        KapanisIzi.acilis() ile uzerine yazmasindan once (onceki calismanin degeri). Boylece geri yukleme ile iz
        acilisi arasindaki sira bir kosul olmaktan cikar."""
        try:
            r = self.db.conn.execute("SELECT son_canli FROM kapanis_izi_durum WHERE id = 1").fetchone()
            return float(r[0]) if r and r[0] else None
        except Exception:                                # tablo yok / okunamadi
            return None

    def son_calisma_aninda_kapat(self, sid):
        """Oturumu son calisma aninda bitirir (acik kesinti olayi kendi baslangicinda kapanir). Acik olay 'work' ise
        once duraklatilir: bu surecte kesintisiz suruyorsa simdi, onceki surecten kaldiysa son canli anda.
        -> oturum sozlugu"""
        o = self.sessions.get(sid)
        if not o or o.get("ended_at") is not None:
            return o
        acik = self.timeline.get_open_for_session(sid)
        if acik is not None and acik["event_type"] == "work":
            if sid in self._canli:                 # bu surecte kesintisiz calisiyor: son calisma ani SIMDI
                with self._islem():
                    ets = self._close(sid)
                    self._ac(sid, ets or self._simdi(sid).isoformat(), "paused", acik["course_id"])
                self._unut(sid)
            else:
                self.duraklat_at(sid, None)        # onceki surecten: son canli an tahmini
            acik = self.timeline.get_open_for_session(sid)
        with self._islem():
            if acik is not None:
                son = acik["start_ts"]
                self.timeline.close_event(acik["id"], son)
            else:
                son_an = self._son_olay_ani(sid)
                son = son_an.isoformat() if son_an is not None else o["started_at"]
            self.sessions.finish(sid, son, self.compute_net_seconds(sid))
        self._unut(sid)
        self.odul_tasimasini_bitir(sid)
        oturum = self.sessions.get(sid)
        self._dinleyicilere_bildir(oturum)
        return oturum

    def gun_siniri_bakimi(self):
        """Gecmis mantiksal gune ait, kesintisiz calismayan (duraklatilmis / molada / onceki surecten kalan) acik
        oturumlari son calisma aninda kapatir. Bu surecte kesintisiz calisan oturuma dokunmaz (gece yarisi kurali).
        -> kapatilan oturum id listesi. Hata disari firlatmaz."""
        kapanan = []
        try:
            acik_oturumlar = self.db.conn.execute(
                "SELECT id FROM work_sessions WHERE ended_at IS NULL ORDER BY id").fetchall()
            for (sid,) in acik_oturumlar:
                o = self.sessions.get(sid)
                if not self.gecmis_gune_ait_mi(o):
                    continue
                acik = self.timeline.get_open_for_session(sid)
                if acik is not None and acik["event_type"] == "work" and sid in self._canli:
                    continue
                self.son_calisma_aninda_kapat(sid)
                kapanan.append(sid)
        except Exception:
            _log.exception("gun siniri bakimi yapilamadi")
        return kapanan

    def kesintisiz_gecmis_gun(self):
        """Bu surecte kesintisiz calisan ve gecmis gune ait acik oturumun gunu (date) | None (borc devri bekletir)."""
        for sid in list(self._canli):
            o = self.sessions.get(sid)
            if o and o.get("ended_at") is None and self.gecmis_gune_ait_mi(o):
                return self.oturum_gunu(o)
        return None

    def _niyet_tasi(self, eski, yeni):
        """Bolunen oturumun niyetini (konu, hedef, eger-ise) yeni parcaya kopyalar (oturum_meta varsa)."""
        try:
            with self._islem():
                self.db.conn.execute(
                    "INSERT OR IGNORE INTO oturum_meta(session_id, konu, hedef_dk, eger_ise, olusturma_ts) "
                    "SELECT ?, konu, hedef_dk, eger_ise, ? FROM oturum_meta WHERE session_id = ?",
                    (int(yeni), self.clock.now_iso(), int(eski)))
        except Exception:                                # tablo yok: niyet kaydi kullanilmiyor
            pass

    # ---- sure
    def compute_net_seconds(self, sid):
        rows = self.timeline.list_for_session(sid)
        ivs = []
        for r in rows:
            sd = _dilimli(datetime.fromisoformat(r['start_ts']))
            if r['end_ts'] is None:
                ed = _dilimli(self.clock.now())
                if r['event_type'] == 'work':
                    ed = self._bitis_hesapla(sid, r['start_ts'], ed)
            else:
                ed = _dilimli(datetime.fromisoformat(r['end_ts']))
            ivs.append((sd.timestamp(), ed.timestamp(), r['event_type']))
        return int(round(totals_by_type(clip_intervals(ivs)).get('work', 0.0)))

    def _close(self, sid):
        e = self.timeline.get_open_for_session(sid)
        if not e:
            return None
        duvar = self.clock.now()
        if e['event_type'] == 'work':
            bitis = self._bitis_hesapla(sid, e['start_ts'], duvar)
        else:
            bas = _dilimli(datetime.fromisoformat(e['start_ts']))
            bitis = duvar if _dilimli(duvar) >= bas else bas
        ets = bitis.isoformat()
        self._unut(sid)
        with self._islem():
            self.timeline.close_event(e['id'], ets)
            if e['event_type'] == 'work':
                sec = (_dilimli(bitis) - _dilimli(datetime.fromisoformat(e['start_ts']))).total_seconds()
                self._award(e['course_id'], max(0.0, sec), ets, tasima=sid)
        return ets

    # ---- mola odulu
    def odul_ver(self, cid, saniye, ts, oturum_id):
        """Disaridan (telefon) eklenen oturumun bir calisma parcasi icin mola odulu: PC'deki kuralla (kesir tasima, eksi
        bakiyeyi once kapatma), oturuma bagli (ref 'oturum:<id>'). Cagiranin isleminde calisir."""
        self._award(cid, max(0.0, float(saniye)), ts, tasima=int(oturum_id))

    def odul_tasimasini_bitir(self, anahtar):
        """Oturum bitti: tasinan kesirli odul (< 1 sn) atilir."""
        self._odul_artigi.pop(anahtar, None)

    def _odul_hesapla(self, s, cfg, tasima):
        rm = cfg.get('reward_multiplier', 1.0)
        if tasima is None:                      # tek parca (eski kural): sure ve odul ayri ayri yuvarlanir
            return earned_break_seconds(int(round(s)), cfg['work_minutes'], cfg['break_minutes'], rm)
        # Parca parca (kamera titremesi, duraklat/devam): odul kesirli hesaplanir, verilmeyen kesir ayni oturumun
        # sonraki parcasina tasinir. Toplam odul, oturumun yuvarlamasiz odulunden en fazla 1 sn eksik olur.
        tam = earned_break_exact(s, cfg['work_minutes'], cfg['break_minutes'], rm) + self._odul_artigi.get(tasima, 0.0)
        ver = int(math.floor(tam + 1e-9))
        self._odul_artigi[tasima] = max(0.0, tam - ver)
        return ver

    def _award(self, cid, s, ts, tasima=None):
        """Mola odulu ver - TEK SEFERDE, cift odul YOK. s: calisma saniyesi (kesirli olabilir).
        tasima: ayni oturumun parcalari icin anahtar (oturum id); verilirse kesir parcalar arasinda tasinir ve hareket
        oturuma baglanir (ref_id 'oturum:<id>'). Borc kapatma + kalan odul tek islemde yazilir."""
        if s <= 0:
            return
        cfg = self.courses.get_settings_at(cid, ts)
        _log.debug("odul net_saniye=%s wm=%s bm=%s rm=%s", s, cfg.get('work_minutes'),
                   cfg.get('break_minutes'), cfg.get('reward_multiplier', 1.0))
        e = self._odul_hesapla(s, cfg, tasima)
        if e <= 0:
            return
        oturumlu = isinstance(tasima, int) and not isinstance(tasima, bool)
        ref = odul_ref(tasima) if oturumlu else ts
        # Odul oturumun gunune sayilir (gun ozeti): 04:00'u kesintisiz asan oturum da, telefondan sonradan gelen
        # gecmis gun oturumu da kendi gununun kazancidir. Bakiye etkilenmez.
        kaynak = self.breaks.oturum_gunu_ani(tasima) if oturumlu else None
        with self._islem():
            bal = self.breaks.balance(0)
            if bal < 0:
                debt = abs(bal)
                if e >= debt:
                    self.breaks.add_earned(0, debt, reason="penalty_clear", ref_id=ref, kaynak_ts=kaynak)
                    remainder = e - debt
                    if remainder > 0:
                        self.breaks.add_earned(0, remainder, reason="work", ref_id=ref, kaynak_ts=kaynak)
                else:
                    self.breaks.add_earned(0, e, reason="penalty_clear", ref_id=ref, kaynak_ts=kaynak)
            else:
                self.breaks.add_earned(0, e, reason="work", ref_id=ref, kaynak_ts=kaynak)
