"""Saatli engel (2026-12-12): haftanin gunlerine saat pencereleri; pencere icinde site engeli KENDILIGINDEN acilir.

Kullanici istegi: "saat 5'te engel acilsin, kesin". Qt'siz; tablo database/ekler/takvim_engel.py (yalniz ekleme).

Model
- Pencere: (gun, bas_dk, bit_dk). gun 0..6 (0 = Pazartesi), dakika gun icinde (duvar saati, takvim gunu; gece yarisini
  asmaz, bitis en gec 24:00 = 1440). En kisa EN_KISA_DK; bir gunde (birlestirmeden sonra) en cok GUNLUK_EN_FAZLA.
- Takvim: normallestirilmis pencere demeti (gune ve saate gore sirali; ayni gunde cakisan ya da uc uca pencereler
  BIRLESIR: 17-18 + 18-19 = 17-19).
- SURUMLER: [(gecerli epoch sn, takvim), ...] artan. Bir andaki takvim = gecerli <= an olan EN YENI surum; an ilk
  surumden onceyse (saat geri alindi) ILK surum (hicbir zaman "takvim yok"a dusmez).
- Saat dilimi sabit +03:00 (core/gun.py YEREL_OFFSET); gun sinirlari bu ofsetle hesaplanir (telefon ayni aritmetik).

Kesinlik (duzenle_hesapla)
- ARTIRAN degisiklik (yeni takvim simdikini kapsiyor: pencere ekleme / uzatma) HEMEN gecerli olur.
- AZALTAN degisiklik (kaldirma, kisaltma, hepsini kaldirma) yalniz ERTELENIR: artiran kismi hemen gecerli olur
  (simdiki U istenen), istenen takvimin kendisi gevsetme_ani(simdi) anindan (en az BEKLEME_SN sonraki ilk gece
  yarisi; pratikte "yarindan itibaren") gecerli olur. Bugun suren ya da baslayacak pencere hicbir zaman kisalmaz.
- Bekleyen bir azaltma varken yapilan yeni istek eski azaltmanin yerine gecer; bekleme hic ONE CEKILMEZ (yeni istek
  bekleyeni de kapsiyorsa eski tarih korunur, yoksa tarih yeniden hesaplanir ve eskisinden erken olamaz).
- Iki saat (core/guvenli_saat.py): PC'de "simdi" iki saattir (duvar + surec basindan monotonik tahmin) ve
  kalici bir "yuksek su" (gorulmus en gec guvenilir an, database/ekler/guvenli_saat.py). Kurallar sikidan yana:
  "suren takvim" erken..ust araligindaki tum surumlerin BIRLESIMIDIR (ust = max(gec, yuksek su)); gevsetme ani
  gevsetme_ani(ust); budama ve "hemen" surumu `erken` anina. Boylece saati geri alip kaldirmak bugunku pencereyi
  bitirmez, ileri alip eklemek suren surumu budamaz.
- Telefon da ayni kurali kendi guvenli saatiyle uygular (veri/TakvimEngel.kt birlestir): PC'nin saati ileri alinsa
  bile telefon yeni azaltmayi kendi hesapladigi gece yarisindan once uygulamaz.

Gunluk acil hak (Asama 3, fikir 2; yalniz saatli engel): gunde en cok ACIL_GUNLUK (PC + telefon toplami). Kullanilan
takvim gunleri kalici tutulur (tablo takvim_acil, database/ekler/takvim_acil.py). Bir gun acil gunuyse o gunun TUM
pencereleri etkisizdir (aktif_pencere / siradaki_baslangic / sonraki_sinir `acil=` gun kumesiyle); ertesi 00:00'da
pencereler kendiliginden doner. Hak kurali iki saatle (acil_hakki): erken saatin gunu ile ust saatin (yuksek su ve son
acil kullaniminin ani dahil) gunu AYNI olmali ve bu gun kullanilmamis olmali. Boylece saati geri almak (yuksek su
gunu korur) ya da ileri almak (monotonik tahmin gunu korur) ikinci hak vermez; gercekten yeni gun gelince hak yenilenir.
Durdurma ani-bazlidir: `an` hangi takvim gunundeyse o gune bakilir (motor duvar + tahmin iki saatini ayri sorar; ileri
alinmis duvar saatinin gunu dunku acil kullanimindan etkilenmez).
Gelecege yazilmis acil: saati ileri alip uygulamayi yeniden acan biri (monotonik taban yok) yarinin hakkini
bugunden kullanip saati geri alabilirdi. Bu yuzden gunu, simdiki erken saatin gunundan (ACIL_GELECEK_TOLERANS_SN payiyla)
SONRA kalan kayit "yanar": kullanilmis sayilir (o gun yeniden hak yok) ama pencereleri durdurmaz; ani kalici yuksek suya
yazilir. Gercek kullanimda kaydin gunu erken saatin gunudur (acil_hakki), geride kalmasi ancak saat geri alinmasidir.
Kalan sinir: saat duzeltildikten sonra uygulama o gece yarisina dek hic calismazsa kayit yanmaz (ucuncu tanik gerekir).
Gecmis acil gunu: gunu kalici yuksek suyun gununden ONCE kalan acil kaydi artik durdurmaz ve telefona
`acil.gun` olarak gitmez (saati acil gunune geri alip uygulamayi yeniden acmak tek hakla engeli her gun kaldirirdi).
Yuksek su site engeli yenilemesinde (aktif) de yazilir. Saat duzelince engel normal biter; kalici kilit yok.
"""
import sqlite3
from datetime import datetime

# Saf hesaplar ayri modulde; adlar burada da (tk.X) eskisi gibi erisilir.
from services.takvim_engel_hesap import *  # noqa: F401,F403
from services.takvim_engel_hesap import _GUN_RE, _TZ, _sinirlar, _tamsayi, _yonelme  # noqa: F401


# ------------------------------------------------------------------ DB servisi
def _iso(t):
    return datetime.fromtimestamp(int(t), _TZ).replace(microsecond=0).isoformat()


def _epoch(metin):
    try:
        d = datetime.fromisoformat(str(metin))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=_TZ)
    return int(d.timestamp())


def _gunluge(ayarlar, saat, tur, kaynak):
    """Gevsetme gunlugu kaydi (core/gevsetme_gunlugu.py). Depo yoksa ya da hata olursa sessizce gecer: kayit bilgi
    amaclidir, engel kararini etkilemez."""
    if ayarlar is None:
        return
    try:
        from core.gevsetme_gunlugu import GevsetmeGunlugu
        GevsetmeGunlugu(ayarlar, saat=saat).ekle(tur, kaynak if kaynak in KAYNAKLAR else "pc")
    except Exception:                            # noqa: BLE001
        pass


YUKSEK_SU_ANAHTARI = "takvim_engel"
YUKSEK_SU_ADIM_SN = 30                 # yuksek su bundan kucuk artista yeniden yazilmaz


class TakvimEngelServisi:
    """Surumleri `takvim_engel` tablosunda tutar (kapsam='site'). saat: () -> epoch sn.
    iki_saat: core.guvenli_saat.IkiSaat benzeri (oku() -> Okuma). Verilmezse: saat verilmediyse surec geneli gercek
    iki saat, verildiyse tek saat (eski davranis; sahte saatli testler).
    ayarlar: get/set deposu (SettingsManager) | None: gevsetme gunlugu (ACIL / YARIN / VAZGECILDI) buraya yazilir."""

    def __init__(self, db, saat=None, kapsam=KAPSAM_SITE, iki_saat=None, ayarlar=None):
        import time
        from core import guvenli_saat as gs
        self.db = db
        self.saat = saat or time.time
        self.kapsam = kapsam
        self.ayarlar = ayarlar
        if iki_saat is None:
            iki_saat = gs.varsayilan() if saat is None else gs.TekSaat(self.saat)
        self.iki_saat = iki_saat
        from database.ekler.takvim_engel import SEMA
        from database.ekler.guvenli_saat import SEMA as SAAT_SEMA
        from database.ekler.takvim_acil import SEMA as ACIL_SEMA
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA, SAAT_SEMA, ACIL_SEMA)
        try:                                     # yandi sutunu sonradan eklendi (erken surum tablosu)
            self.db.conn.execute("ALTER TABLE takvim_acil ADD COLUMN yandi INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:         # zaten var
            pass
        self.db.conn.commit()

    @classmethod
    def servislerden(cls, services):
        return cls(services.db)

    def simdi(self):
        return int(self.saat())

    # ---- iki saat + yuksek su
    def yuksek_su(self):
        """Kalici: simdiye dek gorulen en gec guvenilir an (epoch sn) | 0."""
        try:
            r = self.db.conn.execute("SELECT deger FROM saat_yuksek_su WHERE anahtar = ?",
                                     (YUKSEK_SU_ANAHTARI,)).fetchone()
        except Exception:                        # noqa: BLE001
            return 0
        try:
            return int(r[0]) if r else 0
        except (TypeError, ValueError):
            return 0

    def _yuksek_su_yaz(self, an, eski):
        """Yalniz artirir; kucuk artislarda yazmaz. Hata engeli bozmaz (deger yalniz sikilastirir)."""
        an = int(an)
        if an < eski + YUKSEK_SU_ADIM_SN:
            return
        c = self.db.conn
        try:
            c.execute("INSERT INTO saat_yuksek_su(anahtar, deger, guncelleme) VALUES (?,?,?) "
                      "ON CONFLICT(anahtar) DO UPDATE SET deger = MAX(deger, excluded.deger), "
                      "guncelleme = excluded.guncelleme", (YUKSEK_SU_ANAHTARI, an, _iso(an)))
            c.commit()
        except Exception:                        # noqa: BLE001  (rollback yok: baska bekleyen yazimi silmesin)
            pass

    def zamanlar(self):
        """{duvar, erken, gec, ust, kayit} (epoch sn). ust = max(gec, yuksek su). Yuksek su monotonik TAHMINLE
        guncellenir: surec icinde saati ileri ya da geri almak onu degistirmez (geri alinmis saat dusuremez, ileri
        alinmis saat sisirmez; yalniz yeniden acilista duvar saati taban olur).
        kayit = max(tahmin, yuksek su): gevsetme gunlugu ani (duvar saati degil: surecte saati ileri alip
        bir gevsetme yazmak gunlugu budayip acil kaydini silerdi, geri alip yazmak kaydi aynanin 7 gununden atardi)."""
        o = self.iki_saat.oku()
        ys = self.yuksek_su()
        duvar, erken, gec = int(o.duvar), int(o.erken), int(o.gec)
        self._yuksek_su_yaz(int(o.tahmin), ys)
        return {"duvar": duvar, "erken": erken, "gec": gec, "ust": max(gec, ys), "kayit": max(int(o.tahmin), ys)}

    def surumler(self):
        """Gecerli surumler [(gecerli, takvim)]. Bozuk satir atlanir (o surum yokmus gibi). Yapi denetimi: "hemen" birlesim
        surumu gunluk 6 sinirini asabilir ve atlanmamali (yoksa eklenen saatler hemen gecerli olmazdi)."""
        satirlar = self.db.conn.execute(
            "SELECT gecerli_baslangic, pencereler FROM takvim_engel WHERE kapsam = ? ORDER BY gecerli_baslangic",
            (self.kapsam,)).fetchall()
        sonuc = []
        for gecerli, metin in satirlar:
            t = _epoch(gecerli)
            if t is None:
                continue
            try:
                takvim = kayit_pencereleri(json.loads(metin))
            except (ValueError, TypeError, RecursionError):
                continue
            sonuc.append((t, takvim))
        return surumleri_normallestir(sonuc)

    def _yaz(self, surumler, simdi):
        surumler = budanmis(surumler, simdi)[:EN_FAZLA_SURUM]
        c = self.db.conn
        zaman = _iso(simdi)
        try:
            c.execute("DELETE FROM takvim_engel WHERE kapsam = ?", (self.kapsam,))
            c.executemany(
                "INSERT INTO takvim_engel(kapsam, gecerli_baslangic, pencereler, olusturma_zamani) VALUES (?,?,?,?)",
                [(self.kapsam, _iso(g), json.dumps([list(p) for p in t]), zaman) for g, t in surumler])
            c.commit()
        except Exception:
            c.rollback()
            raise

    def duzenle(self, pencereler, gevsetme_izni=True, taban_imza=None, kaynak=None):
        """pencereler: istenen takvimin tamami ([[gun, bas, bit], ...]). Donus {tamam, kod, mesaj, gecerli}.
        gevsetme_izni False iken azaltan istek yazilmaz (IZIN_YOK). taban_imza verilir ve tutmazsa DEGISTI.
        Bicim: BicimHatasi; kural: {tamam: False, kod: KURAL, mesaj}. kaynak ("pc" | "telefon") verilirse ertelenen
        (gevseten) yazim gevsetme gunlugune YARIN olarak eklenir."""
        try:
            istenen = pencereleri_dogrula(pencereler)
        except KuralHatasi as e:
            return {"tamam": False, "kod": KURAL, "mesaj": str(e), "gecerli": None}
        z = self.zamanlar()
        simdi = z["erken"]
        mevcut = self.surumler()
        if taban_imza is not None and taban_imza != imza(budanmis(mevcut, simdi)):
            return {"tamam": False, "kod": DEGISTI, "mesaj": M_DEGISTI, "gecerli": None}
        yeni, kod, gecerli = duzenle_hesapla(mevcut, istenen, simdi, ust=z["ust"])
        if kod == ERTELENDI and not gevsetme_izni:
            return {"tamam": False, "kod": IZIN_YOK, "mesaj": M_IZIN_YOK, "gecerli": None}
        if kod == DEGISIKLIK_YOK:
            return {"tamam": True, "kod": kod, "mesaj": M_DEGISIKLIK_YOK, "gecerli": gecerli}
        self._yaz(yeni, simdi)
        if kod == ERTELENDI and kaynak is not None:
            from core.gevsetme_gunlugu import YARIN
            _gunluge(self.ayarlar, lambda: z["kayit"], YARIN, kaynak)
        mesaj = M_HEMEN if kod == HEMEN else M_ERTELENDI.format(zaman=zaman_metni(gecerli, z["duvar"]))
        return {"tamam": True, "kod": kod, "mesaj": mesaj, "gecerli": gecerli}

    def vazgec(self, kaynak="pc"):
        """Bekleyen (ertelenmis) azaltmadan vazgec: yururlukteki takvim yeniden istenir (sikilastirma, hemen gecerli;
        eklenen saatler kalir). Donus duzenle() bicimi; bekleyen yoksa DEGISIKLIK_YOK. Gunluge VAZGECILDI."""
        z = self.zamanlar()
        mevcut = self.surumler()
        if not any(g > z["ust"] for g, _ in mevcut):
            return {"tamam": True, "kod": DEGISIKLIK_YOK, "mesaj": M_DEGISIKLIK_YOK, "gecerli": None}
        suren = aralik_birlesimi(mevcut, z["erken"], z["ust"])
        yeni, kod, gecerli = duzenle_hesapla(mevcut, suren, z["erken"], ust=z["ust"])
        if kod != HEMEN:                         # olmamali (suren takvim kendini kapsar); yine de gevsetme yazilmaz
            return {"tamam": False, "kod": kod, "mesaj": M_DEGISIKLIK_YOK, "gecerli": None}
        self._yaz(yeni, z["erken"])
        from core.gevsetme_gunlugu import VAZGECILDI
        _gunluge(self.ayarlar, lambda: z["kayit"], VAZGECILDI, kaynak)
        return {"tamam": True, "kod": kod, "mesaj": M_VAZGECILDI, "gecerli": None}

    # ---- gunluk acil hak
    def _acil_satirlari(self):
        """[(gun sayaci, an, yandi)] (bozuk satir atlanir; tablo okunamazsa bos). Gunu simdiki erken saatin gununden
        sonra kalan (gelecege yazilmis) kayit burada kalici olarak yakilir (modul belgesi)."""
        try:
            satirlar = self.db.conn.execute("SELECT id, gun, an, yandi FROM takvim_acil WHERE kapsam = ?",
                                            (self.kapsam,)).fetchall()
        except Exception:                        # noqa: BLE001
            return []
        sonuc = []
        for kimlik, gun, an, yandi in satirlar:
            g = iso_gun(gun)
            if g is None or isinstance(an, bool) or not isinstance(an, int):
                continue
            sonuc.append((kimlik, g, an, bool(yandi)))
        if any(not y for _, _, _, y in sonuc):
            sonuc = self._gelecegi_yak(sonuc)
        return [(g, an, y) for _, g, an, y in sonuc]

    def _gelecegi_yak(self, satirlar):
        """Gunu simdiki erken saatin gununden sonra olan yanmamis kayitlari yakar; hata olursa kayitlar okunanca kalir
        ama yine de yanmis sayilir (sikidan yana)."""
        try:
            esik = gun_indeksi(int(self.iki_saat.oku().erken) + ACIL_GELECEK_TOLERANS_SN)
        except Exception:                        # noqa: BLE001
            return satirlar
        yakilacak = [(k, g, an) for k, g, an, y in satirlar if not y and g > esik]
        if not yakilacak:
            return satirlar
        c = self.db.conn
        try:
            c.executemany("UPDATE takvim_acil SET yandi = 1 WHERE id = ?", [(k,) for k, _, _ in yakilacak])
            c.commit()
        except Exception:                        # noqa: BLE001
            c.rollback()
        self._yuksek_su_yaz(max(an for _, _, an in yakilacak), self.yuksek_su())
        ids = {k for k, _, _ in yakilacak}
        return [(k, g, an, y or k in ids) for k, g, an, y in satirlar]

    @staticmethod
    def _acil_esigi(ys):
        """Acil hakkin hala durdurabildigi ilk gun: kalici yuksek suyun gunu (ACIL_GELECEK_TOLERANS_SN payiyla). Daha
        onceki bir acil gunu GECMISTIR: saat o gune geri alinip uygulama yeniden acilsa da pencereleri
        durdurmaz ve telefona `acil.gun` olarak gitmez. Yuksek su yalniz artar; gercek yeni gunde zaten gecmistir."""
        return gun_indeksi(max(0, int(ys) - ACIL_GELECEK_TOLERANS_SN))

    def _durdurulan_gunler(self, satirlar, ys):
        esik = self._acil_esigi(ys)
        return frozenset(g for g, _, y in satirlar if not y and g >= esik)

    def acil_gunleri(self):
        """Acil hakla durdurulmus gun sayaclari (frozenset; yanmis kayitlar ve yuksek su gununden onceki gunler haric)."""
        satirlar = self._acil_satirlari()
        return self._durdurulan_gunler(satirlar, self.yuksek_su())

    def _acil_hesapla(self, erken, ust, satirlar=None):
        """Hak icin yanmis kayitlar da kullanilmis sayilir; `gun` (durdurulan son gun) yalniz yanmamislardan."""
        satirlar = self._acil_satirlari() if satirlar is None else satirlar
        ust = max([int(ust), int(erken)] + [a for _, a, _ in satirlar])
        h = acil_hakki({g for g, _, _ in satirlar}, erken, ust)
        durdurulan = [g for g, _, y in satirlar if not y and g <= h["bugun"]]
        return dict(h, gun=max(durdurulan) if durdurulan else None)

    @staticmethod
    def _acil_nesnesi(h):
        return {"kalan": int(h["kalan"]), "gun": gun_iso(h["gun"]) if h["gun"] is not None else None,
                "bugun": gun_iso(h["bugun"]), "saat_tutarsiz": bool(h["tutarsiz"])}

    def acil_durumu(self, an=None):
        """{"kalan": 0|1, "gun": "YYYY-MM-DD"|None, "bugun": "YYYY-MM-DD", "saat_tutarsiz": bool}. an verilmezse iki
        saat + yuksek su; verilirse erken = an, ust = max(an, yuksek su)."""
        if an is None:
            z = self.zamanlar()
            erken, ust = z["erken"], z["ust"]
        else:
            erken = int(an)
            ust = max(erken, self.yuksek_su())
        return self._acil_nesnesi(self._acil_hesapla(erken, ust))

    def acil_kullan(self, kaynak="pc", gun=None):
        """Bugunun kalan saatli engel pencerelerini ertesi 00:00'a dek etkisiz kilar (gunde en cok ACIL_GUNLUK).
        gun ('YYYY-MM-DD', telefonun bugunu) verilirse PC'nin bugunuyle (erken ya da ust saatin gunu) eslesmeli; yoksa
        ya da bicim bozuksa BicimHatasi. Donus {tamam, kod: ACIL_TAMAM | HAK_YOK, mesaj, acil}."""
        kaynak = kaynak if kaynak in KAYNAKLAR else "pc"
        z = self.zamanlar()
        satirlar = self._acil_satirlari()
        h = self._acil_hesapla(z["erken"], z["ust"], satirlar)
        if gun is not None:
            g = iso_gun(gun)
            if g is None or g not in (gun_indeksi(z["erken"]), h["bugun"]):
                raise BicimHatasi("gün PC'nin bugünüyle eşleşmiyor")
        if h["kalan"] <= 0:
            return {"tamam": False, "kod": HAK_YOK, "mesaj": M_SAAT_TUTARSIZ if h["tutarsiz"] else M_HAK_YOK,
                    "acil": self._acil_nesnesi(h)}
        ust = max([z["ust"], z["erken"]] + [a for _, a, _ in satirlar])
        c = self.db.conn
        try:
            c.execute("INSERT INTO takvim_acil(kapsam, gun, an, kaynak, olusturma) VALUES (?,?,?,?,?)",
                      (self.kapsam, gun_iso(h["bugun"]), int(ust), kaynak, _iso(z["duvar"])))
            c.execute("DELETE FROM takvim_acil WHERE kapsam = ? AND id NOT IN (SELECT id FROM takvim_acil WHERE "
                      "kapsam = ? ORDER BY gun DESC LIMIT ?)", (self.kapsam, self.kapsam, EN_FAZLA_ACIL_KAYIT))
            c.commit()
        except sqlite3.IntegrityError:           # ayni gun zaten yazilmis (yaris): hak yok
            c.rollback()
            return {"tamam": False, "kod": HAK_YOK, "mesaj": M_HAK_YOK, "acil": self.acil_durumu()}
        except Exception:
            c.rollback()
            raise
        from core.gevsetme_gunlugu import ACIL
        _gunluge(self.ayarlar, lambda: z["kayit"], ACIL, kaynak)
        return {"tamam": True, "kod": ACIL_TAMAM, "mesaj": M_ACIL_TAMAM, "acil": self.acil_durumu()}

    def istenen(self):
        """Kullanicinin istedigi (en son) takvim: bekleyen azaltma varsa o."""
        s = self.surumler()
        return s[-1][1] if s else ()

    def simdiki(self, an=None):
        an = self.simdi() if an is None else int(an)
        return etkin_takvim(self.surumler(), an)

    def aktif(self, an=None):
        """`an`da suren pencere (acil hak gunlerinde None).

        G11-2: `an` verilmezse duvar saatinin yaninda guvenilir ust an (yuksek su / iki saatin gec ani; saat geri alinip
        uygulama yeniden acilsa da dusmez) de denetlenir: duvar saati bundan gerideyse (saat geri alindi) ve o anda
        bir pencere suruyorsa engel kalkmaz. Iki andan birinde suren pencere doner: saati geri almak hicbir zaman
        engeli kaldirmaz (en fazla kullanicinin kendi geri aldigi saatte engel erken baslar)."""
        acil = None
        if an is None:
            z = self.zamanlar()                  # G11-1: site engeli yenilemesi de yuksek suyu ilerletir (tanik)
            an, ust = int(z["duvar"]), int(z["ust"])
        else:
            an = int(an)
            self.zamanlar()
            ust = an
        surumler = self.surumler()
        acil = self.acil_gunleri()
        p = aktif_pencere(surumler, an, acil=acil)
        if p is None and ust > an + YUKSEK_SU_ADIM_SN:
            p = aktif_pencere(surumler, ust, acil=acil)
        return p

    def ozet(self, an=None):
        """Arayuz/telefon icin: {surumler (budanmis), imza, simdi, ofset_dk, aktif, siradaki, metin, bekleyen, acil,
        acil_bugun, acil_gunleri}. acil: acil_durumu() (gecmis acil gunu, G11-1: gun None); acil_bugun: `simdi`nin gunu
        acil hakla durduruldu mu."""
        satirlar = self._acil_satirlari()
        if an is None:
            z = self.zamanlar()
            an, budama = z["duvar"], z["erken"]
            h = self._acil_hesapla(z["erken"], z["ust"], satirlar)
        else:
            an = budama = int(an)
            h = self._acil_hesapla(an, max(an, self.yuksek_su()), satirlar)
        ys = self.yuksek_su()
        acil = self._durdurulan_gunler(satirlar, ys)
        if h["gun"] is not None and h["gun"] < self._acil_esigi(ys):
            h = dict(h, gun=None)                # G11-1: gecmis acil gunu telefona `acil.gun` olarak gitmez
        s = budanmis(self.surumler(), budama)
        bekleyen = [{"gecerli": g, "zaman_metni": zaman_metni(g, an), "satirlar": gruplu_satirlar(t)}
                    for g, t in s if g > an]
        return {"surumler": s, "imza": imza(s), "simdi": an, "ofset_dk": OFSET_SN // 60,
                "satirlar": gruplu_satirlar(etkin_takvim(s, an)), "bekleyen": bekleyen,
                "acil": self._acil_nesnesi(h), "acil_bugun": gun_indeksi(an) in acil, "acil_gunleri": sorted(acil),
                **durum_metinleri(s, an, acil=acil)}


def telefon_nesnesi(ozet, gevsetme_izni):
    """GET /v2/takvim-engel cevabi (sozlesme: telefon/SOZLESME-KOD.md "Saatli engel"). Asama 3: istege bagli
    `acil: {kalan: 0|1, gun: "YYYY-MM-DD"|null}` (docs/ASAMA3_SOZLESME.md 2): gun telefonun bugunuyse saatli engel
    bugun 00:00'a dek kalkmistir; surumler degismez (telefon pencereleri kendisi bastirir)."""
    nesne = {"surum": SURUM, "simdi": int(ozet["simdi"]), "ofset_dk": int(ozet["ofset_dk"]),
             "surumler": [{"gecerli": int(g), "pencereler": [list(p) for p in t]} for g, t in ozet["surumler"]],
             "imza": ozet["imza"], "gevsetme_izni": bool(gevsetme_izni),
             "kurallar": {"en_kisa_dk": EN_KISA_DK, "gunluk_en_fazla": GUNLUK_EN_FAZLA, "bekleme_dk": BEKLEME_SN // 60}}
    a = ozet.get("acil")
    if isinstance(a, dict):
        nesne["acil"] = {"kalan": 1 if a.get("kalan") else 0, "gun": a.get("gun") if isinstance(a.get("gun"), str)
                         else None}
    return nesne
