"""Program (sabit haftalik calisma plani) veri katmani ve mola kilidi mantigi.

Yalnizca EKLEME yapar: uc yeni tablo (program_sablon, program_istisna, program_iptal) gerektiginde
CREATE TABLE IF NOT EXISTS ile olusturulur (need_breaks tablosundaki mevcut kalip). Mevcut tablolara,
migrasyonlara, sayac/oturum/mola/ceza/borc hesaplarina DOKUNMAZ.

Etkin plan (tarih D) = D icin istisna varsa istisna (TUM gunun yerine gecer), yoksa D'den onceki/esit
en yeni sablon surumu. Sablon surumu = ayni gecerli_baslangic (Pazartesi) tarihli tum satirlar.

Saf fonksiyonlar (veritabansiz, birim testli): pazartesi_bul, etkin_plan_hesapla, ilerleme_hesapla,
mola_kilitli_mi_hesapla, plan_dogrula.
"""
import logging
from datetime import date, timedelta

from core.gun import ilerleme_yuzdesi


_log = logging.getLogger("derstakip.program")


# Mantiksal gun yardimcilari core/gun.py'ye tasindi; eski importlar (services.program_servisi) kirilmasin diye
# buradan yeniden disa aktarilir.
from core.gun import gun_baslangic_saati, mantiksal_bugun, ts_mantiksal_gun  # noqa: E402,F401
from services.program_sabitleri import (  # noqa: F401
    GUN_ADLARI, IPTAL_SEBEPLERI, M_IPTAL_SAAT_GERIDE, GUNLUK_AZAMI_DK, ZORLAMA_SEVIYELERI, VARSAYILAN_SEVIYE,
    YUKSEK_EK_ORAN, SEVIYE_ACIKLAMALARI, SEVIYE_ACIKLAMALARI_UYARLANIR, SEBEP_TOPLAM, SEBEP_DERS_BAZLI,
    ISARET_DERS_ID, AY_ADLARI, M_ITIBAREN_BUGUN)
from services.program_hesap import (  # noqa: F401
    tarih_coz, pazartesi_bul, hafta_gunleri, etkin_plan_hesapla, ilerleme_hesapla, seviye_kilit_hesapla,
    mola_kilitli_mi_hesapla, _gun_ay, itibaren_bildirimi, plan_dogrula, dusuruyor_mu)
from services.program_okuyucu import _GunBasiAyari, mantiksal_okuyucu, canli_okuyucu  # noqa: F401
from services.program_duzenleme import ProgramDuzenleme


def _arayuz_seviyesi(an=None):
    """Program sayfasinda secilen zorlama seviyesi (QSettings; yalniz okunur). an (epoch sn): o anda gecerli olan.
    Qt yoksa/hata -> 'orta'."""
    try:
        from ui.arayuz_ayarlari import arayuz_ayarlari
        from core.ayar_gevsetme import andaki_deger, etkin_deger
        if an is not None:
            return str(andaki_deger(arayuz_ayarlari(), "program/zorlama_seviyesi", an, VARSAYILAN_SEVIYE))
        return str(etkin_deger(arayuz_ayarlari(), "program/zorlama_seviyesi", VARSAYILAN_SEVIYE))
    except Exception:
        return VARSAYILAN_SEVIYE


# ----------------------------------------------------------------------------- servis
class ProgramServisi(ProgramDuzenleme):
    def __init__(self, db, calisma_okuyucu=None, ders_listesi=None, bugun_fonksiyonu=None):
        """calisma_okuyucu(tarih_iso)->{ders_id: net_saniye}; ders_listesi()->[{'id','name',...}] (siralama kaynagi)."""
        self.db = db
        self._okuyucu = calisma_okuyucu or (lambda t: {})
        self._ders_listesi = ders_listesi
        self._bugun = bugun_fonksiyonu or date.today
        self.borc_saglayici = None       # borc_saglayici(date) -> {ders_id|None: saniye}; DebtService.borc_gunu baglanir
        self.hedef = None                # P3: HedefServisi; None ya da hedef.mod='plan' -> eski (plan) davranis birebir
        self.canli_saglayici = None      # canli_saglayici(tarih_iso) -> {ders_id: net_sn} calisan oturum (ilerleme/kilit/serit icin)
        self.seviye_saglayici = None     # P3: () -> 'hafif'|'orta'|'siki' (borc devri seviyeye gore); None -> 'orta'
        self.gecmis_seviye_saglayici = None  # (an: epoch sn) -> o anda gecerli seviye; None -> simdiki seviye
        self.gun_baslangic_saglayici = None  # () -> saat (general.day_start_hour); None -> 4
        self._tablolari_hazirla()

    @classmethod
    def servislerden(cls, services):
        """Uygulama servis kapsayicisindan kurar (stats, courses, clock mevcut servisleri kullanilir)."""
        clock = getattr(services, "clock", None)
        ayar = getattr(services, "settings", None)
        bugun = lambda: mantiksal_bugun(clock, ayar)
        prg = cls(services.db, calisma_okuyucu=mantiksal_okuyucu(services.db, lambda: gun_baslangic_saati(ayar)),
                  ders_listesi=services.courses.list_active, bugun_fonksiyonu=bugun)
        borclar = getattr(services, "debts", None)
        if borclar is not None and hasattr(borclar, "etkin_borc_gunu"):
            prg.borc_saglayici = borclar.etkin_borc_gunu
        try:
            from services.hedef_servisi import HedefServisi
            prg.hedef = HedefServisi(services.db, ayar, program=prg, bugun_fonksiyonu=bugun, clock=clock)
        except Exception:                           # hedef servisi kurulamazsa eski (plan) davranis
            _log.exception("hedef servisi baslatilamadi")
            prg.hedef = None
        prg.seviye_saglayici = prg.gecmis_seviye_saglayici = _arayuz_seviyesi
        prg.gun_baslangic_saglayici = lambda: gun_baslangic_saati(ayar)
        prg.canli_saglayici = canli_okuyucu(services, ayar)
        return prg

    def canli_sn(self, tarih):
        """Calisan (henuz bitmemis) oturumun o ana kadarki net suresi: {ders_id: saniye}; yoksa {}. canli_saglayici(tarih_iso)
        verilmemisse ya da hata verirse {} (canli sure yok sayilir, hesap bozulmaz). Duraklama/mola/asim saglayicida dusulur."""
        if self.canli_saglayici is None:
            return {}
        try:
            return {c: int(s or 0) for c, s in dict(self.canli_saglayici(tarih_coz(tarih).isoformat()) or {}).items() if s}
        except Exception:
            return {}

    def seviye(self):
        """Zorlama seviyesi (borc devri icin). Saglayici yoksa/hata verirse 'orta'."""
        try:
            return str(self.seviye_saglayici()) if self.seviye_saglayici is not None else VARSAYILAN_SEVIYE
        except Exception:
            return VARSAYILAN_SEVIYE

    def gecmis_seviye(self, an):
        """`an`da (epoch sn) gecerli olan zorlama seviyesi: gecmis gunun borcu o gunun seviyesiyle hesaplanir."""
        if self.gecmis_seviye_saglayici is None:
            return self.seviye()
        try:
            return str(self.gecmis_seviye_saglayici(an))
        except Exception:
            return VARSAYILAN_SEVIYE

    # ---- P3: uyarlanir hedef
    def uyarlanir_mi(self):
        try:
            return self.hedef is not None and self.hedef.uyarlanir_mi()
        except Exception:
            return False

    def gun_hedef_plani(self, tarih, plan=None):
        """Kilit/borc/ilerleme icin ders bazli hedef {ders_id: dk}: uyarlanir modda etkin hedefin plan paylarina dagitimi,
        aksi halde plan. Hedef servisi hata verirse plan (eski davranis)."""
        d = tarih_coz(tarih)
        plan = self.etkin_plan(d) if plan is None else plan
        if not plan or not self.uyarlanir_mi():
            return plan
        try:
            return self.hedef.ders_hedefleri(d, plan)
        except Exception:
            _log.exception("etkin hedef okunamadi, plan kullanildi")
            return plan

    # ---- tablolar (yalniz yeni, ek)
    def _tablolari_hazirla(self):
        c = self.db.conn
        c.execute("""CREATE TABLE IF NOT EXISTS program_sablon(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gun INTEGER NOT NULL CHECK(gun BETWEEN 0 AND 6),
            ders_id INTEGER NOT NULL,
            hedef_dk INTEGER NOT NULL CHECK(hedef_dk >= 0),
            gecerli_baslangic TEXT NOT NULL,
            olusturma_zamani TEXT NOT NULL,
            UNIQUE(gecerli_baslangic, gun, ders_id))""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_program_sablon_gecerli ON program_sablon(gecerli_baslangic)")
        c.execute("""CREATE TABLE IF NOT EXISTS program_istisna(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tarih TEXT NOT NULL,
            ders_id INTEGER NOT NULL,
            hedef_dk INTEGER NOT NULL CHECK(hedef_dk >= 0),
            zaman TEXT NOT NULL,
            UNIQUE(tarih, ders_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS program_iptal(
            tarih TEXT PRIMARY KEY,
            sebep TEXT NOT NULL,
            zaman TEXT NOT NULL)""")
        c.commit()

    def bugun(self):
        return tarih_coz(self._bugun())

    def _simdi(self):
        """Kayit zamani: +03 dilimli (OS saat dilimi degisse de telefonun epoch zamaniyla dogru siralanir)."""
        from core.gun import tr_simdi_metin
        return tr_simdi_metin()

    # ---- okuma
    def gun_toplami(self, tarih_iso):
        """{ders_id: net saniye}: o mantiksal gunun BITEN oturumlari (calisan oturum haric; bkz. canli_saglayici)."""
        return dict(self._okuyucu(str(tarih_iso)[:10]) or {})

    def ders_idleri(self):
        """(gecerli ders id kumesi | None, {id: sira})."""
        return self._ders_idleri()

    def _ders_idleri(self):
        if self._ders_listesi is None:
            return None, {}
        try:
            liste = list(self._ders_listesi())
        except Exception:
            return None, {}
        return {c["id"] for c in liste}, {c["id"]: i for i, c in enumerate(liste)}

    def _sablon_satirlari(self):
        return [tuple(r) for r in self.db.conn.execute(
            "SELECT gun, ders_id, hedef_dk, gecerli_baslangic FROM program_sablon")]

    def _istisna_satirlari(self, tarihler=None):
        if tarihler is None:
            q, p = "SELECT tarih, ders_id, hedef_dk FROM program_istisna", ()
        else:
            tl = [tarih_coz(t).isoformat() for t in tarihler]
            q = f"SELECT tarih, ders_id, hedef_dk FROM program_istisna WHERE tarih IN ({','.join('?' * len(tl))})"
            p = tuple(tl)
        return [tuple(r) for r in self.db.conn.execute(q, p)]

    def etkin_plan(self, tarih):
        """{ders_id: hedef_dk}; sira = ders listesi sirasi (yoksa ders_id)."""
        gecerli, sira = self._ders_idleri()
        plan = etkin_plan_hesapla(tarih, self._sablon_satirlari(), self._istisna_satirlari([tarih]), gecerli)
        return dict(sorted(plan.items(), key=lambda kv: (sira.get(kv[0], 10 ** 6), kv[0])))

    def etkin_planlar(self, bas, bit):
        """bas..bit (dahil) icin {date: etkin_plan} - etkin_plan ile ayni sonuc, veriler bir kez okunur."""
        b, s = tarih_coz(bas), tarih_coz(bit)
        gecerli, sira = self._ders_idleri()
        sablon = self._sablon_satirlari()
        istisna = [tuple(r) for r in self.db.conn.execute(
            "SELECT tarih, ders_id, hedef_dk FROM program_istisna WHERE tarih >= ? AND tarih <= ?",
            (b.isoformat(), s.isoformat() + "~"))]
        sonuc, d = {}, b
        while d <= s:
            plan = etkin_plan_hesapla(d, sablon, istisna, gecerli)
            sonuc[d] = dict(sorted(plan.items(), key=lambda kv: (sira.get(kv[0], 10 ** 6), kv[0])))
            d += timedelta(days=1)
        return sonuc

    def gun_calismasi(self, tarih):
        """O mantiksal gunun ders bazli NET calismasi {ders_id: saniye} (plandan bagimsiz; bugunse suren oturum dahil).
        Telefonun "planli / yapilan" ozeti icin (2026-12-11). Okunamazsa {}."""
        d = tarih_coz(tarih)
        try:
            calisma = {c: int(s or 0) for c, s in dict(self._okuyucu(d.isoformat()) or {}).items() if s}
        except Exception:
            return {}
        for cid, sn in self.canli_sn(d).items():
            calisma[cid] = calisma.get(cid, 0) + int(sn or 0)
        return calisma

    def iptal_mi(self, tarih):
        return self.db.conn.execute("SELECT 1 FROM program_iptal WHERE tarih = ?", (tarih_coz(tarih).isoformat(),)).fetchone() is not None

    def iptal_kaydi(self, tarih):
        r = self.db.conn.execute("SELECT tarih, sebep, zaman FROM program_iptal WHERE tarih = ?", (tarih_coz(tarih).isoformat(),)).fetchone()
        return {"tarih": r[0], "sebep": r[1], "zaman": r[2]} if r else None

    def ilerleme(self, tarih=None):
        d = tarih_coz(tarih) if tarih is not None else self.bugun()
        plan = self.etkin_plan(d)
        hedef_plan = self.gun_hedef_plani(d, plan)
        uyar = self.uyarlanir_mi() and (not plan or hedef_plan is not plan)     # hata -> plan'a dusuldu
        calisma = dict(self._okuyucu(d.isoformat()) or {}) if plan else {}
        if plan:                                  # canli sure: tek ekleme yeri (kilit, serit ve kalan metinleri bunu okur)
            for cid, sn in self.canli_sn(d).items():
                calisma[cid] = int(calisma.get(cid, 0) or 0) + int(sn or 0)
        borc = self.borc_oku(d)
        sonuc = ilerleme_hesapla(hedef_plan, calisma, self.iptal_mi(d), borc)
        sonuc["genel_borc_sn"] = int(borc.get(None, 0) or 0)       # derssiz borc: yalniz gosterilir (planli gunde uygulanmaz)
        sonuc["tarih"] = d.isoformat()
        for x in sonuc["dersler"]:
            x["plan_dk"] = plan.get(x["ders_id"], 0)
        sonuc["mod"] = "uyarlanir" if uyar else "plan"
        sonuc["plan_dk"] = int(sum(plan.values()))
        sonuc["etkin_dk"] = int(sum(hedef_plan.values()))
        if uyar and plan:
            # Uyarlanir: tamam/kalan/yuzde TOPLAM bazli (bir dersin fazlasi digerinin acigini kapatir; Orta/Dusuk bunu
            # kullanir). Yuksek ders bazli kalir: seviye_kilit_hesapla 'dersler' listesinden hesaplar.
            yapilan = sum(int(v or 0) for v in calisma.values())
            hedef_sn = sonuc["hedef_sn"]
            sonuc["toplam_yapilan_sn"] = yapilan
            sonuc["sayilan_sn"] = min(yapilan, hedef_sn)
            sonuc["kalan_sn"] = max(0, hedef_sn - yapilan)
            sonuc["yuzde"] = ilerleme_yuzdesi(min(yapilan, hedef_sn), hedef_sn)
            sonuc["tamam"] = yapilan >= hedef_sn
        return sonuc

    def borc_oku(self, tarih):
        """Dunden devreden borc {ders_id|None: saniye}. Saglayici yoksa/hata verirse {} (borc yok sayilir, kilit bozulmaz)."""
        if self.borc_saglayici is None:
            return {}
        try:
            borc = dict(self.borc_saglayici(tarih_coz(tarih)) or {})
        except Exception:
            return {}
        gecerli, _ = self._ders_idleri()
        return {c: s for c, s in borc.items() if c is None or gecerli is None or c in gecerli}

    def mola_kilitli_mi(self, tarih=None, seviye=VARSAYILAN_SEVIYE):
        return mola_kilitli_mi_hesapla(self.ilerleme(tarih), seviye)

    def kilit_ozeti(self, tarih=None, seviye=VARSAYILAN_SEVIYE):
        """Arayuz icin: {'kilitli', 'kalan_sn', 'yuzde', 'plan_var', 'iptal', 'tamam', 'sebep'}"""
        ilr = self.ilerleme(tarih)
        kilitli, uyari, kalan = seviye_kilit_hesapla(ilr, seviye)
        uyar = ilr.get("mod") == "uyarlanir"
        sebep = ""
        if kilitli and uyar:
            sebep = SEBEP_DERS_BAZLI if seviye == "siki" else SEBEP_TOPLAM
        elif kilitli:
            sebep = "Program bitince a\u00e7\u0131l\u0131r."
        elif uyari:
            sebep = "Bug\u00fcnk\u00fc hedef hen\u00fcz bitmedi." if uyar else "Program hen\u00fcz bitmedi."
        elif ilr["iptal"]:
            sebep = "Bug\u00fcn iptal edildi."
        elif ilr["tamam"]:
            sebep = "Bug\u00fcnk\u00fc hedef tamamland\u0131." if uyar else "Program tamamland\u0131."
        return {"kilitli": kilitli, "uyari": uyari, "kalan_sn": kalan if (kilitli or uyari) else 0, "yuzde": ilr["yuzde"],
                "plan_var": ilr["plan_var"], "iptal": ilr["iptal"], "tamam": ilr["tamam"], "sebep": sebep,
                "borc_sn": ilr["borc_sn"], "mod": ilr.get("mod", "plan"), "etkin_dk": ilr.get("etkin_dk", 0),
                "plan_dk": ilr.get("plan_dk", 0)}

    def hafta_plani(self, hafta_tarihi):
        """Haftanin 7 gunu icin etkin plan (o hafta gecerli/gecerli olacak): {'gunler': [date], 'planlar': [{ders:dk}], 'iptal': [bool]}"""
        gunler = hafta_gunleri(hafta_tarihi)
        return {"gunler": gunler, "planlar": [self.etkin_plan(g) for g in gunler], "iptal": [self.iptal_mi(g) for g in gunler]}

    def sablon_hedefleri(self, tarih):
        """Tarihte gecerli SABLON surumu: {(gun, ders_id): dk} (istisnalar HARIC) - 'bu haftadan itibaren' duzenleme tabani."""
        d = tarih_coz(tarih)
        satirlar = self._sablon_satirlari()
        surumler = {str(r[3])[:10] for r in satirlar if str(r[3])[:10] <= d.isoformat()}
        if not surumler:
            return {}
        v = max(surumler)
        return {(r[0], r[1]): r[2] for r in satirlar if str(r[3])[:10] == v and r[1] != ISARET_DERS_ID and r[2] > 0}

    def hafta_hedefleri(self, hafta_tarihi):
        """O haftanin ETKIN hedefleri (istisnalar dahil): {(gun, ders_id): dk} - 'sadece bu hafta' duzenleme tabani."""
        h = self.hafta_plani(hafta_tarihi)
        return {(i, cid): dk for i, plan in enumerate(h["planlar"]) for cid, dk in plan.items()}


# Eski adlar (testler / eklentiler): yeni kod genel adlari kullanir.
_mantiksal_okuyucu = mantiksal_okuyucu
_canli_okuyucu = canli_okuyucu
