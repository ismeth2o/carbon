"""Borc devri: hedefi tutturulamayan gunun eksigi ertesi gunun hedefine borc olarak eklenir.

Mevcut `debts` tablosu kullanilir (sema degismez): amount = SANIYE (net_seconds/penalties ile ayni birim),
course_id = ders (genel hedef modunda NULL), reason = 'deficit:YYYY-MM-DD' (kaynak gun anahtari; borc ertesi gune biner).
Ayni kaynak gun icin satir varsa tekrar yazilmaz (idempotent). Borc yoksa amount=0 'islendi' isareti yazilir.
'baslangic:YYYY-MM-DD' satiri ozelligin ilk calistigi gunu tutar; ondan onceki gunler (gecmis veri) borca cevrilmez.

Hedef: o gun program plani varsa DERS BAZLI (plan[ders]*60 + gelen borc[ders]); yoksa work.daily_goal_minutes TOPLAM
(derssiz, course_id NULL). Odeme ayrica kaydedilmez, hesaplanir: ertesi gunun hedefi = plan + borc; o gun hedef+borc
tamamlanirsa yeni borc cikmaz (eski borc kapanir), tamamlanmazsa kalan (eski borc dahil) yeniden devreder.
Iptal edilen gun yeni borc uretmez; gelen borc degismeden bir sonraki gune tasinir.

P3 (hedef.mod = 'uyarlanir', program.hedef bagliyken): hedef = gunun ETKIN hedefi (services/hedef_servisi.py). Planli gunde
Orta/Dusuk: eksik TOPLAM bazli (toplam etkin hedef + borc - gunun toplam net calismasi), derslere plan payiyla dagitilip
yazilir; Yuksek: ders bazli (etkin hedef plan paylarina dagitilmis, her ders ayri). Etkin hedefin ilk calistigi gunden (hedef_gecmisi baslangici) onceki gunler icin borc
yazilmaz ve o gunlerden gelen eski (plana gore yazilmis) borc uygulanmaz; okunan borc work.debt_max_minutes ile
sinirlanir. hedef.mod = 'plan' ya da hedef servisi yoksa davranis birebir eskisidir.

SAAT ILERI ALMA: yasanmamis gunlere borc yazilmaz.
- 'bugun' iki saatle (core/guvenli_saat) hesaplanir: uygulama acikken saat ileri alinirsa duvar saatinin degil surec
  basindan monotonik tahminin (erken saatin) gunu esas alinir; arada 'gecmis' gorunen gunler islenmez.
- Kendini onarma: kaynak gunu henuz bitmemis (>= bugun) ya da yazildigi an simdiden ileride olan deficit satirlari
  ancak saat ilerideyken yazilmis olabilir; acilista / gun degisiminde silinir ve o gunler (geriye bakis icinde)
  gercek veriyle yeniden hesaplanir. Ileride bir gune yazilmis 'baslangic' isareti bugune cekilir.
- Uygulama kapaliyken gercekten gecen gunler eskisi gibi islenir (duvar saati ile tahmin uyusur).

ACIK OTURUM: devirden once `calisma.gun_siniri_bakimi()` gecmis gune ait duraklatilmis / onceki
surecten kalan oturumlari son canli anda kapatir. Devri yalniz bu surecte KESINTISIZ calisan ve en fazla dune ait
oturumun gunu bekletir (gece yarisi kurali); oturum kapaninca o gunden bugune TUM gunler islenir (7 gun siniri yok).
Boylece acik birakilan oturum borc sistemini devre disi birakamaz.
"""
import logging
from contextlib import contextmanager
from datetime import date as DC, datetime, timedelta

from core.ayar_gevsetme import EK_BEKLEME_GUN, andaki_deger, etkin_deger, gunun_ani
from core.gun import TR, gun_baslangic_saati, tr_simdi_metin, ts_mantiksal_gun

_log = logging.getLogger("derstakip.borc")

VARSAYILAN_BORC_TAVANI_DK = 60
GERIYE_BAKIS_GUN = 7
KAYNAK_ONEK = "deficit:"
BASLANGIC_ONEK = "baslangic:"
GELECEK_TOLERANS_SN = 120          # created_at bundan fazla ileride ise satir saat ilerideyken yazilmistir


class DebtService:
    def __init__(self, db, s, c, program=None, bugun_fonksiyonu=None, iki_saat=None):
        """iki_saat: core.guvenli_saat.IkiSaat benzeri (oku() -> Okuma). Verilmezse: uygulama saati gercekse surec
        geneli guvenli saat, sahteyse (testler) yok."""
        self.db = db
        self.settings = s
        self.clock = c
        self.program = program                 # ProgramServisi (etkin plan, iptal, gun bazli calisma)
        self._bugun_f = bugun_fonksiyonu
        self._son_islenen = None               # ayni gun icinde tekrar tekrar sorgulamamak icin
        self._iki_saat = iki_saat
        self.calisma = None                    # WorkService (gun_siniri_bakimi, kesintisiz_gecmis_gun); container baglar
        self._bakimda = False                  # gun siniri bakimi suruyor: kapanan oturumlarin gunu toplanir
        self._gun_ani = None                   # _gunun_kurallari icinde: o takvim gununun son ani (epoch sn)
        self._bakimda_kapanan = None           # bakimda kapanan en eski oturum gunu

    def baglan(self, program):
        self.program = program

    # ---- ayarlar / tarih
    def _ayar(self, anahtar, varsayilan):
        try:
            if anahtar in EK_BEKLEME_GUN and hasattr(self.settings, "set"):
                v = etkin_deger(self.settings, anahtar, varsayilan)      # vadesi gelen ertelenmis gevsetme uygulanir
            else:
                v = self.settings.get(anahtar, varsayilan)
        except Exception:
            return varsayilan
        return varsayilan if v is None else v

    def _gun_ayari(self, anahtar, varsayilan, gun):
        """`gun`un devri icin gecerli deger (bkz. core/ayar_gevsetme.gunun_ani)."""
        if gun is None or not hasattr(self.settings, "set"):
            return self._ayar(anahtar, varsayilan)
        try:
            v = andaki_deger(self.settings, anahtar, gunun_ani(anahtar, gun), varsayilan)
        except Exception:
            return self._ayar(anahtar, varsayilan)
        return varsayilan if v is None else v

    @contextmanager
    def _gunun_kurallari(self, gun):
        """Gecmis `gun`un eksigi, o gunun hedef ayarlari ve zorlama seviyesiyle hesaplanir: borc ertesi sabah yazilir, o
        sabah gecerli olan bir hedef degisikligi bir onceki gunun borcunu silmemeli ya da buyutmemeli."""
        hs = getattr(self.program, "hedef", None)
        if gun >= self.bugun() or not hasattr(self.settings, "set"):
            yield
            return
        eski, self._gun_ani = self._gun_ani, gunun_ani("work.daily_goal_minutes", gun)
        eski_hs = getattr(hs, "gun_ani", None)
        if hasattr(hs, "gun_ani"):
            hs.gun_ani = self._gun_ani
        try:
            yield
        finally:
            self._gun_ani = eski
            if hasattr(hs, "gun_ani"):
                hs.gun_ani = eski_hs

    def _genel_hedef_ayari(self):
        if self._gun_ani is None:
            return int(self._ayar("work.daily_goal_minutes", 240))
        return int(andaki_deger(self.settings, "work.daily_goal_minutes", self._gun_ani, 240))

    def _hic_etkin_mi(self):
        """Devir simdi ya da geriye bakilan gunlerden birinde acik mi?"""
        return self.etkin_mi() or self.etkin_mi(self.bugun() - timedelta(days=GERIYE_BAKIS_GUN))

    def etkin_mi(self, gun=None):
        v = self._gun_ayari("work.carry_over_enabled", True, gun)
        return str(v).strip().lower() not in ("false", "0", "", "none")

    def bugun(self):
        """Mantiksal gun: day_start_hour'dan once ise onceki gun sayilir."""
        if self._bugun_f is not None:
            return self._bugun_f()
        from services.program_servisi import mantiksal_bugun       # program/kilit ile ayni tek 'bugun'
        gun = mantiksal_bugun(self.clock, self.settings)
        erken = self._erken_gun()
        return gun if erken is None else min(gun, erken)

    def _guvenli_saat(self):
        if self._iki_saat is not None:
            return self._iki_saat
        if self.clock is not None and getattr(self.clock, "_fake", True) is None:   # gercek Clock (sahte degil)
            from core import guvenli_saat as gs
            return gs.varsayilan()
        return None

    def _erken_gun(self):
        """Iki saatin ERKEN anina (saat ileri alinsa da kaymayan) gore mantiksal gun | None (guvenli saat yok)."""
        iki = self._guvenli_saat()
        if iki is None:
            return None
        try:
            an = datetime.fromtimestamp(float(iki.oku().erken), TR).replace(tzinfo=None)
            return (an - timedelta(hours=gun_baslangic_saati(self.settings))).date()
        except Exception:
            return None

    @staticmethod
    def _iso(d):
        return d.isoformat() if hasattr(d, "isoformat") else str(d)[:10]

    # ---- P3: uyarlanir hedef
    def _hedef(self):
        """Uyarlanir modda HedefServisi, aksi halde None (eski davranis)."""
        h = getattr(self.program, "hedef", None)
        try:
            return h if h is not None and h.uyarlanir_mi() else None
        except Exception:
            return None

    def _seviye(self):
        try:
            if self._gun_ani is not None and hasattr(self.program, "gecmis_seviye"):
                return str(self.program.gecmis_seviye(self._gun_ani))
            f = getattr(self.program, "seviye", None)
            return str(f()) if callable(f) else "orta"
        except Exception:
            return "orta"

    @staticmethod
    def _toplam_eksik(plan, plan_h, gelen, yapilan, gecerli):
        """Uyarlanir + Orta/Dusuk: eksik = (toplam etkin hedef + gelen dersli borc) - gunun toplam net calismasi;
        derslere PLAN payiyla dagitilarak yazilir (debts tablosunun ders bazli yapisi korunur)."""
        from services.hedef_servisi import payla
        gec = lambda c: c is not None and (gecerli is None or c in gecerli)
        hedef = sum(dk for c, dk in plan_h.items() if gec(c)) * 60 + sum(s for c, s in gelen.items() if gec(c))
        eksik = hedef - sum(int(v or 0) for v in yapilan.values())
        agirlik = {c: w for c, w in plan.items() if gec(c) and w > 0}
        if eksik <= 0 or not agirlik:
            return {}
        return {c: p for c, p in payla(eksik, agirlik).items() if p > 0}

    def _ham_borc(self, d):
        """borc_gunu; uyarlanir modda baslangictan onceki kaynak gunlerin borcu yok sayilir ve tavanla sinirlanir."""
        ham = self.borc_gunu(d)
        hedef = self._hedef()
        if hedef is None or not ham:
            return ham
        bas = hedef.baslangic()
        if bas is None or d - timedelta(days=1) < bas:
            return {}
        return self._tavanla(ham, d - timedelta(days=1))

    # ---- okuma
    def borc_gunu(self, d):
        """d gunune binen borc {ders_id|None: saniye} (kaynak gun = d-1)."""
        d = d if isinstance(d, DC) else DC.fromisoformat(str(d)[:10])
        reason = KAYNAK_ONEK + (d - timedelta(days=1)).isoformat()
        sonuc = {}
        for cid, amount in self.db.conn.execute("SELECT course_id, amount FROM debts WHERE reason = ?", (reason,)).fetchall():
            if amount and amount > 0:
                sonuc[cid] = sonuc.get(cid, 0) + int(round(amount))
        return sonuc

    def etkin_borc_gunu(self, d):
        """d gununde UYGULANACAK borc (hedef/kilit/ekran bunu kullanir):
        - planli gun: derssiz (NULL) borc, plan hedefleriyle ORANTILI derslere dagitilir (yuvarlama artigi en buyuk derse);
          dersli borclar oldugu gibi kalir -> {ders_id: sn}
        - plansiz gun: tum borc toplanip genel hedefe eklenir -> {None: sn}"""
        d = d if isinstance(d, DC) else DC.fromisoformat(str(d)[:10])
        ham = self._ham_borc(d)
        if not ham:
            return {}
        plan = self.program.etkin_plan(d) if self.program is not None else {}
        if not plan:
            return {None: sum(ham.values())}
        sonuc = {c: s for c, s in ham.items() if c is not None}
        genel = ham.get(None, 0)
        if genel > 0:
            toplam_w = sum(plan.values())
            paylar = {c: genel * w // toplam_w for c, w in plan.items()}
            artik = genel - sum(paylar.values())
            if artik:
                paylar[max(plan, key=lambda c: plan[c])] += artik
            for c, p in paylar.items():
                if p > 0:
                    sonuc[c] = sonuc.get(c, 0) + p
        return sonuc

    def _islendi_mi(self, kaynak_gun):
        return self.db.conn.execute("SELECT 1 FROM debts WHERE reason = ? LIMIT 1", (KAYNAK_ONEK + kaynak_gun.isoformat(),)).fetchone() is not None

    def _baslangic(self):
        r = self.db.conn.execute("SELECT reason FROM debts WHERE reason LIKE ? ORDER BY id LIMIT 1", (BASLANGIC_ONEK + "%",)).fetchone()
        return DC.fromisoformat(r[0][len(BASLANGIC_ONEK):]) if r else None

    # ---- hesap
    def eksik_hesapla(self, d):
        """d gunu bittiginde ertesi gune devredecek eksik {ders_id|None: saniye} (tavan UYGULANMAMIS)."""
        prg = self.program
        hs = self._hedef()
        if hs is not None:
            bas = hs.baslangic()
            if bas is None or d < bas:
                return {}                                        # uyarlanir: ilk calisma gununden onceki gunler borc olmaz
        if prg is not None and prg.iptal_mi(d):
            return dict(self._ham_borc(d))                       # iptal: yeni borc yok, eski borc (ham) aynen tasinir
        gelen = self.etkin_borc_gunu(d)
        plan = prg.etkin_plan(d) if prg is not None else {}
        if plan:
            yapilan = prg.gun_toplami(d.isoformat())
            gecerli, _ = prg.ders_idleri()
            if hs is not None:
                plan_h = hs.ders_hedefleri(d, plan)              # etkin hedef, plan paylarina dagitilmis
                if self._seviye() != "siki":
                    return self._toplam_eksik(plan, plan_h, gelen, yapilan, gecerli)
                plan = plan_h                                    # Yuksek: ders bazli (asagidaki eski dongu)
            sonuc = {}
            for cid in list(plan) + [c for c in gelen if c is not None and c not in plan]:
                if gecerli is not None and cid not in gecerli:
                    continue
                hedef = plan.get(cid, 0) * 60 + gelen.get(cid, 0)
                eksik = hedef - int(yapilan.get(cid, 0) or 0)
                if eksik > 0:
                    sonuc[cid] = eksik
            return sonuc
        if hs is not None:
            genel = int(hs.etkin_hedef(d, {})) * 60 + gelen.get(None, 0)
        else:
            genel = self._gun_genel_hedefi(d) * 60 + gelen.get(None, 0)
        if genel <= 0 or prg is None:
            return {}
        yapilan = sum(int(v or 0) for v in prg.gun_toplami(d.isoformat()).values())
        return {None: genel - yapilan} if genel - yapilan > 0 else {}

    def _gun_genel_hedefi(self, d):
        """'plan' modunda plansiz gunun genel hedefi (dk): o gunun ilk devrinde sabitlenen deger (borc_gun_hedefi),
        yoksa simdiki work.daily_goal_minutes. Gecmis gunun borcu sonradan yeniden hesaplanirken bugun yukseltilen hedef
        geriye donuk uygulanmaz."""
        try:
            r = self.db.conn.execute("SELECT genel_dk FROM borc_gun_hedefi WHERE tarih = ?", (d.isoformat(),)).fetchone()
            if r is not None:
                return int(r[0])
        except Exception:                                        # tablo yok (goc gormemis el yapimi DB)
            pass
        return self._genel_hedef_ayari()

    def _gun_hedefini_sabitle(self, d):
        """Gunun ilk devrinde genel hedefi yazar (cagiranin isleminde; varsa dokunmaz)."""
        if self._hedef() is not None:
            return
        try:
            self.db.conn.execute("INSERT OR IGNORE INTO borc_gun_hedefi(tarih, genel_dk) VALUES (?, ?)",
                                 (d.isoformat(), self._genel_hedef_ayari()))
        except Exception:
            _log.debug("gun hedefi sabitlenemedi", exc_info=True)

    def _tavanla(self, eksikler, gun=None):
        tavan = int(self._gun_ayari("work.debt_max_minutes", VARSAYILAN_BORC_TAVANI_DK, gun)) * 60
        toplam = sum(eksikler.values())
        if toplam <= tavan or toplam <= 0:
            return dict(eksikler)
        return {c: s * tavan // toplam for c, s in eksikler.items() if s * tavan // toplam > 0}

    # ---- yazma
    def carry_over(self, kaynak_gun, _commit=True):
        """kaynak_gun (date) icin eksigi hesaplayip ertesi gune borc yazar. Idempotent. -> {ders_id|None: saniye} | None
        (None: devir kapali / gun henuz bitmedi / program yok). Zaten islendiyse mevcut borc doner."""
        kaynak_gun = kaynak_gun if isinstance(kaynak_gun, DC) else DC.fromisoformat(str(kaynak_gun)[:10])
        if self.program is None or not self.etkin_mi(kaynak_gun):
            return None
        if kaynak_gun >= self.bugun():
            return None
        if self._islendi_mi(kaynak_gun):
            return self.borc_gunu(kaynak_gun + timedelta(days=1))
        acik = self._acik_oturum_gunu()
        if acik is not None and acik <= kaynak_gun:
            return None                                          # gun hala suruyor sayilir: acik oturum kapaninca islenir
        with self._gunun_kurallari(kaynak_gun):
            self._gun_hedefini_sabitle(kaynak_gun)
            eksik = self.eksik_hesapla(kaynak_gun)
        borc = self._tavanla(eksik, kaynak_gun)
        reason = KAYNAK_ONEK + kaynak_gun.isoformat()
        simdi = self.clock.now_iso() if self.clock is not None else tr_simdi_metin()
        if borc:
            for cid, sn in borc.items():
                self.db.conn.execute("INSERT INTO debts (course_id, amount, reason, created_at) VALUES (?,?,?,?)", (cid, float(sn), reason, simdi))
        else:
            self.db.conn.execute("INSERT INTO debts (course_id, amount, reason, created_at) VALUES (NULL,0,?,?)", (reason, simdi))
        if _commit:
            self.db.conn.commit()
        return borc

    def _acik_oturum_gunu(self):
        """Devri bekleten acik oturumun mantiksal gunu (date) | None. Bu gun ve sonrasi, oturum kapanana kadar devre
        girmez: kapanmamis oturumun suresi gunluk toplama henuz yazilmamistir (yanlis kalici borc).
        - calisma (WorkService) bagliysa: yalniz bu surecte kesintisiz calisan gecmis gun oturumu (gece yarisi kurali);
          duraklatilmis / eski oturumlar bakimda kapatilmistir.
        - bagli degilse: en eski acik oturum, ama en fazla dun: daha eski acik oturum devri bekletmez (kacis yolu yok)."""
        if self.calisma is not None and hasattr(self.calisma, "kesintisiz_gecmis_gun"):
            try:
                return self.calisma.kesintisiz_gecmis_gun()
            except Exception:
                _log.exception("acik oturum okunamadi")
                return None
        try:
            r = self.db.conn.execute("SELECT started_at FROM work_sessions WHERE ended_at IS NULL AND net_seconds IS NULL ORDER BY started_at DESC LIMIT 1").fetchone()
        except Exception:
            return None
        if not r or not r[0]:
            return None
        g = ts_mantiksal_gun(r[0], self.settings)
        if not g:
            return None
        g = DC.fromisoformat(g)
        return g if g >= self.bugun() - timedelta(days=1) else None

    def _gun_siniri_bakimi(self):
        """Gecmis gune ait kesintisiz calismayan acik oturumlari kapattirir (WorkService). Kapanan oturumlarin en eski
        gunu doner (None: yok). Bakim sirasinda oturum_kapandi tek tek hesaplamaz, gunu toplar."""
        if self.calisma is None or not hasattr(self.calisma, "gun_siniri_bakimi") or self._bakimda:
            return None
        self._bakimda, self._bakimda_kapanan = True, None
        try:
            self.calisma.gun_siniri_bakimi()
            return self._bakimda_kapanan
        finally:
            self._bakimda, self._bakimda_kapanan = False, None

    def oturum_kapandi(self, oturum):
        """WorkService kapanis kancasi: gecmis gunde baslamis oturum kapandiysa o gun (ve zinciri) yeniden hesaplanir,
        acik oturum yuzunden bekleyen gunler (7 gunden eskiler dahil) islenir. Hata disari firlatmaz."""
        try:
            g = ts_mantiksal_gun((oturum or {}).get("started_at"), self.settings)
            if not g:
                return
            gun = DC.fromisoformat(g)
            if gun >= self.bugun():
                return
            if self._bakimda:                                    # carry_over_missing bakimin sonunda isler
                if self._bakimda_kapanan is None or gun < self._bakimda_kapanan:
                    self._bakimda_kapanan = gun
                return
            self.gun_yeniden_hesapla(gun)
            self._son_islenen = None
            self.carry_over_missing(en_eski=gun)
        except Exception:
            _log.exception("oturum kapanisinda borc yeniden hesaplanamadi")

    def gun_yeniden_hesapla(self, kaynak_gun):
        """Gecmis gune SONRADAN calisma eklendi (telefon esitleme): o gunden dune kadar islenmis devirler silinip
        sirayla yeniden hesaplanir (her gunun borcu bir oncekinin borcuna bagli). Islenmemis gunlere dokunulmaz
        (carry_over_missing zaten isler). TEK ISLEM: hata olursa hicbir gun degismez. En fazla GERIYE_BAKIS_GUN*5 gun.
        -> yeniden hesaplanan gun sayisi. Hata disari firlatmaz."""
        conn = self.db.conn
        try:
            if self.program is None or not self._hic_etkin_mi():
                return 0
            gun = kaynak_gun if isinstance(kaynak_gun, DC) else DC.fromisoformat(str(kaynak_gun)[:10])
            bugun = self.bugun()
            gun = max(gun, bugun - timedelta(days=GERIYE_BAKIS_GUN * 5))
            self._hedefleri_sabitle(gun, bugun)
            conn.commit()                                        # onceki yarim islem karismasin
            n = 0
            while gun < bugun:
                if self._islendi_mi(gun) and self.etkin_mi(gun):
                    conn.execute("DELETE FROM debts WHERE reason = ?", (KAYNAK_ONEK + gun.isoformat(),))
                    self.carry_over(gun, _commit=False)
                    n += 1
                gun += timedelta(days=1)
            conn.commit()
            return n
        except Exception as e:
            try:
                conn.rollback()
            except Exception:
                pass
            _log.exception("borc yeniden hesaplanamadi: %s", e)
            return 0

    def _hedefleri_sabitle(self, bas, bugun):
        """gun_yeniden_hesapla'nin TEK ISLEMI icin: zincirin okuyacagi hedef kayitlari (hedef_gecmisi, tablolar) islem
        BASLAMADAN yazilir. HedefServisi eksik kaydi yazarken kendi commit()'ini (ilk kullanimda executescript'i) cagirir;
        bu islemin ortasinda olsa silinen devir satirlari yarida kalici olurdu."""
        hs = self._hedef()
        if hs is None:
            return
        gun = bas
        while gun < bugun:
            if self._islendi_mi(gun):
                with self._gunun_kurallari(gun):
                    hs.etkin_hedef(gun)
            gun += timedelta(days=1)

    def _simdi_dt(self):
        try:
            if self.clock is not None and hasattr(self.clock, "now"):
                return self.clock.now()
            if self.clock is not None:
                return datetime.fromisoformat(str(self.clock.now_iso()))
        except Exception:
            return None
        return None

    def _ileri_saat_kayitlarini_temizle(self, bugun):
        """Saat ilerideyken yazilmis deficit satirlarini siler (yasanmamis gunlerin borcu). Ilk supheli kaynak gunden
        sonraki tum devirler de silinir (zincir: her gunun borcu bir oncekine bagli); carry_over_missing geriye
        bakis icindekileri gercek veriyle yeniden hesaplar. -> silinen kaynak gun sayisi."""
        conn = self.db.conn
        satirlar = conn.execute("SELECT reason, created_at FROM debts WHERE reason LIKE ?", (KAYNAK_ONEK + "%",)).fetchall()
        simdi = self._simdi_dt()
        ilk = None
        for reason, created in satirlar:
            try:
                kaynak = DC.fromisoformat(str(reason)[len(KAYNAK_ONEK):][:10])
            except ValueError:
                continue
            supheli = kaynak >= bugun
            if not supheli and simdi is not None and created:
                try:
                    c = datetime.fromisoformat(str(created))
                    if (c.tzinfo is None) == (simdi.tzinfo is None):
                        supheli = (c - simdi).total_seconds() > GELECEK_TOLERANS_SN
                except (ValueError, TypeError):
                    pass
            if supheli and (ilk is None or kaynak < ilk):
                ilk = kaynak
        if ilk is None:
            return 0
        silinecek = sorted({str(r)[len(KAYNAK_ONEK):][:10] for r, _ in satirlar if str(r)[len(KAYNAK_ONEK):][:10] >= ilk.isoformat()})
        for g in silinecek:
            conn.execute("DELETE FROM debts WHERE reason = ?", (KAYNAK_ONEK + g,))
        try:                                                     # saat ilerideyken sabitlenen gun hedefleri de
            conn.execute("DELETE FROM borc_gun_hedefi WHERE tarih >= ?", (ilk.isoformat(),))
        except Exception:
            pass
        conn.commit()
        _log.warning("saat ilerideyken yazilmis %d gunluk devir silindi, yeniden hesaplanacak", len(silinecek))
        return len(silinecek)

    def carry_over_missing(self, en_eski=None):
        """Acilis / gun degisiminde: islenmemis gecmis gunleri (en fazla GERIYE_BAKIS_GUN, ozelligin baslangicindan sonra)
        eskiden yeniye isler. en_eski: bu gunden itibaren (7 gun sinirina bakmadan) islenir: acik oturum kapaninca
        bekletilen tum gunler. Once gun siniri bakimi (gecmis gune ait acik oturumlar kapanir). -> islenen gun sayisi.
        Hata disari firlatmaz."""
        try:
            if self.program is None or not self._hic_etkin_mi():
                return 0
            kapanan = self._gun_siniri_bakimi()
            bugun = self.bugun()
            if kapanan is not None and kapanan < bugun:
                self.gun_yeniden_hesapla(kapanan)
                en_eski = kapanan if en_eski is None else min(en_eski, kapanan)
                self._son_islenen = None
            if en_eski is None and self._son_islenen == bugun:
                return 0
            hs = self._hedef()
            if hs is not None:
                hs.etkin_hedef(bugun)            # bugunun hedefi sabitlenir (ilk calismada baslangic = bugun)
            self._ileri_saat_kayitlarini_temizle(bugun)
            bas = self._baslangic()
            if bas is not None and bas > bugun:          # saat ilerideyken yazilmis baslangic: bugune cekilir
                self.db.conn.execute("DELETE FROM debts WHERE reason LIKE ?", (BASLANGIC_ONEK + "%",))
                self.db.conn.commit()
                bas = None
            if bas is None:
                self.db.conn.execute("INSERT INTO debts (course_id, amount, reason, created_at) VALUES (NULL,0,?,?)",
                                     (BASLANGIC_ONEK + bugun.isoformat(), self.clock.now_iso()))
                self.db.conn.commit()
                bas = bugun
            ilk = bugun - timedelta(days=GERIYE_BAKIS_GUN)
            if en_eski is not None:
                en_eski = en_eski if isinstance(en_eski, DC) else DC.fromisoformat(str(en_eski)[:10])
                ilk = min(ilk, en_eski)
            gun = max(bas, ilk)
            n = 0
            while gun < bugun:
                if not self._islendi_mi(gun) and self.etkin_mi(gun):
                    if self.carry_over(gun) is None and not self._islendi_mi(gun):
                        break                                # kesintisiz calisan oturum: bu gun ve sonrasi kapaninca
                    n += 1
                gun += timedelta(days=1)
            self._son_islenen = bugun
            return n
        except Exception:
            _log.exception("borc devri hesaplanamadi")
            return 0
