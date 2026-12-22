"""P3: gercekci (uyarlanir) gunluk hedef, cekirdek hedef ve seri (Qt'siz).

Etkin hedef (mantiksal gun G icin, dakika):
  1. Pencere: G'den onceki 14 mantiksal gun (G'nin kendisi dahil degil -> hedef gun icinde ziplamaz).
  2. Aktif gun: net calismasi >= AKTIF_ESIK_DK olan gun. Calisilmayan gunler medyana 0 olarak GIRMEZ
     (0'lar medyani cokertir; bos gun "kapasite" degil "kopus" bilgisidir, onu seri/dondurma tasir).
  3. Yeterli veri (>= MIN_AKTIF_GUN aktif gun): aday = medyan(aktif gunler) x hedef.carpan (varsayilan 1.1).
     Az veri: aday = plan toplami x AZ_VERI_KESRI (0.4). Gerekce: planlar genelde gerceklesenin cok ustunde
     yapilir; 0.4 genel hedef 420 dk icin ~170 dk verir - veri biriktiginde medyan formulunun uretecegi degere
     yakin, ulasilabilir bir baslangic.
  4. 5 dk'ya yuvarlanir ("190 dk" gibi okunur sayilar).
  5. Kademeli artis: son 7 gunde yazilmis en yuksek etkin hedeften en fazla +%10 (tavan 5 dk'ya asagi yuvarlanir).
     (Yalniz bir onceki gun degil son 7 gunun en yuksegi: plani hafif bir gun, ertesi agir gunun hedefini kilitlemesin.)
     Dusus yumusatma: ayni referanstan en fazla %15 (DUSUS_SINIRI): medyan dalgalansa da hedef bir gunde cokmez.
  6. Alt sinir = cekirdek hedef (hedef.cekirdek_dk, 30); ust sinir = plan toplami (plansiz gunde work.daily_goal_minutes).
     Dusus tabani da bu sinirlara tabidir: hedef cekirdegin altina inmez, plan toplamini asmaz.
Hesaplanan deger hedef_gecmisi'ne gunde BIR kez yazilir (idempotent); sonraki okumalar kayittan gelir.
Geriye donuk yazma yok: ozelligin ilk calistigi gunden (hedef_gecmisi'ndeki en eski tarih) onceki gunlere satir yazilmaz.

Gun hedefi = kullanici "hedefi kucult" dediyse kucultulmus deger, degilse etkin hedef (ve bugunku plandan buyuk olamaz).
Planli gunde ders bazli hedef = gun hedefi, plan paylari oraninda dagitilir (en buyuk kalan yontemi).

Seri: cekirdek tutulan ardisik mantiksal gunler. Haftada (ISO hafta) 1 dondurma hakki: tek bos gun seriyi sifirlamaz,
otomatik kullanilir (seri_kaydi.donduruldu=1); ust uste iki bos gun seriyi sifirlar. Bugun henuz tutmadiysa seri bozulmaz
(gun bitmedi). Seri gecmis veriden hesaplanir; seri_kaydi satirlari yalniz ozelligin baslangicindan sonraki biten gunler
icin yazilir.

hedef.mod = 'plan' -> eski davranis: kilit ve borc plan toplamina gore (bu servis yine de bilgi icin hesaplar).
hedef.mod = 'elle' -> etkin hedef = hedef.elle_dk (10-900); medyan x carpan, artis/dusus siniri, plan ust siniri ve P9 hafta
siniri UYGULANMAZ. Geri kalan her sey uyarlanir gibidir (cekirdek = min(cekirdek, hedef), kilit/borc gun hedefine gore,
seri, hedef_gecmisi). Bugunun kaydi elle degeri ile esitlenir (elle_dk degisince bugunku kucultme sifirlanir).
Elle hedef bugunun etkin hedefinden DUSUKSE bu bir gevsetmedir: sonraki mantiksal gunden gecerli olur (ertelenmis ayar,
core/ayar_gevsetme); yukseltme hemen gecerlidir. Bugun icin dusurmenin yolu "Hedefi kucult"tur (en az cekirdek hedef).
"""
import logging
from datetime import date, timedelta

from core.ayar_gevsetme import SIKI_YON, andaki_deger
from core.gun import ilerleme_yuzdesi, mantiksal_bugun
from database.ekler.hedef import SEMA
from database.ekler.hafta_ozeti import SEMA as HAFTA_SEMA

_log = logging.getLogger("derstakip.hedef")

SERI_EN_FAZLA_GUN = 3650     # seri en fazla bu kadar geriye hesaplanir (telefon da 3650'de keser)
VARSAYILAN_MOD = "uyarlanir"


# P5 yoksay=1 kosulu tek yerde (services/calisma_sorgusu); eski import yolu kirilmasin diye buradan da verilir.
from services.calisma_sorgusu import yoksay_kosulu  # noqa: E402,F401
from services.hedef_hesap import (  # noqa: F401
    PENCERE_GUN, AKTIF_ESIK_DK, MIN_AKTIF_GUN, AZ_VERI_KESRI, ARTIS_ORANI, DUSUS_SINIRI, ARTIS_PENCERE_GUN,
    YUVARLAMA_DK, SERI_GERIYE_GUN, VARSAYILAN_CEKIRDEK_DK, VARSAYILAN_CARPAN, VARSAYILAN_GENEL_HEDEF_DK, ELLE_ALT_DK,
    ELLE_UST_DK, ELLE_VARSAYILAN_DK, ELLE_ANAHTARLARI, _tarih, yuvarla, payla, etkin_hedef_hesapla)
from services.hedef_elle import ElleHedef
from services.hedef_seri import SeriHesabi


class HedefServisi(ElleHedef, SeriHesabi):
    def __init__(self, db, settings=None, program=None, bugun_fonksiyonu=None, clock=None, calisma_okuyucu=None):
        """program: ProgramServisi (etkin_plan icin; None ise her gun plansiz).
        calisma_okuyucu(tarih_iso) -> {ders_id: net_sn} verilirse gun toplamlari ondan okunur (varsayilan: work_sessions)."""
        self.db = db
        self.settings = settings
        self.program = program
        self.clock = clock
        self._bugun_f = bugun_fonksiyonu
        self._okuyucu = calisma_okuyucu
        self.gun_ani = None                  # doluysa ayarlar o anda (epoch sn) gecerli olan degerleriyle okunur (borc)
        self._tablolar_hazir = False         # tablolar ilk kullanimda (migrate calismamis DB'de de) olusturulur

    def _hazirla(self):
        if not self._tablolar_hazir:
            from database.sema_kur import sema_uygula
            sema_uygula(self.db.conn, SEMA, HAFTA_SEMA)     # islem icinde de guvenli (commit etmez)
            self._tablolar_hazir = True

    # ---- ayarlar
    def _ayar(self, k, v):
        if self.settings is not None and k in ELLE_ANAHTARLARI:
            self._vadesi_gelenleri_uygula()
        try:
            if self.gun_ani is not None and self.settings is not None and k in SIKI_YON:
                x = andaki_deger(self.settings, k, self.gun_ani, v)
            else:
                x = self.settings.get(k, v) if self.settings is not None else v
        except Exception:
            return v
        return v if x is None else x

    def mod(self):
        m = str(self._ayar("hedef.mod", VARSAYILAN_MOD)).strip().lower()
        return m if m in ("plan", "elle") else "uyarlanir"

    def elle_mi(self):
        return self.mod() == "elle"

    def uyarlanir_mi(self):
        """Gun hedefi (plan toplami degil) esas alinir: uyarlanir ve elle modlari."""
        return self.mod() in ("uyarlanir", "elle")

    def cekirdek_dk(self):
        try:
            return max(1, int(self._ayar("hedef.cekirdek_dk", VARSAYILAN_CEKIRDEK_DK)))
        except (TypeError, ValueError):
            return VARSAYILAN_CEKIRDEK_DK

    def carpan(self):
        try:
            return min(3.0, max(0.5, float(self._ayar("hedef.carpan", VARSAYILAN_CARPAN))))
        except (TypeError, ValueError):
            return VARSAYILAN_CARPAN

    def bugun(self):
        if self._bugun_f is not None:
            return _tarih(self._bugun_f())
        return mantiksal_bugun(self.clock, self.settings)

    # ---- veri
    def gunluk_toplamlar(self, bas, bit):
        """bas..bit (dahil) mantiksal gunleri icin {date: net_sn} (calisilmayan gun anahtari yok)."""
        bas, bit = _tarih(bas), _tarih(bit)
        sonuc = {}
        if bit < bas:
            return sonuc
        if self._okuyucu is not None:
            d = bas
            while d <= bit:
                sn = sum(int(v or 0) for v in (self._okuyucu(d.isoformat()) or {}).values())
                if sn:
                    sonuc[d] = sn
                d += timedelta(days=1)
            return sonuc
        from services.calisma_sorgusu import bitmis_oturumlar, gunlere_dagit     # tek gun toplami sorgusu
        for g, sn in gunlere_dagit(bitmis_oturumlar(self.db.conn, bas, bit, self.settings, dersli=False),
                                   self.settings).items():
            if sn:
                k = date.fromisoformat(g)
                sonuc[k] = sonuc.get(k, 0) + sn
        return sonuc

    def yapilan_dk(self, gun):
        gun = _tarih(gun)
        return self.gunluk_toplamlar(gun, gun).get(gun, 0) // 60

    def canli_dk(self, gun):
        """Calisan oturumun o ana kadarki net suresi (dk; ProgramServisi.canli_sn tek kaynak). Yalniz gosterim icindir:
        seri, cekirdek_tutuldu/gun_tamamlandi olaylari ve borc yine yalniz biten oturumlara gore calisir."""
        if self.program is None:
            return 0
        try:
            return sum(int(v or 0) for v in self.program.canli_sn(_tarih(gun)).values()) // 60
        except Exception:
            return 0

    def plan(self, gun):
        if self.program is None:
            return {}
        try:
            return dict(self.program.etkin_plan(_tarih(gun)))
        except Exception:
            return {}

    def plan_dk(self, gun, plan=None):
        """Ust sinir: planli gunde plan toplami, plansiz gunde work.daily_goal_minutes."""
        p = self.plan(gun) if plan is None else plan
        if p:
            return int(sum(p.values()))
        try:
            return max(0, int(self._ayar("work.daily_goal_minutes", VARSAYILAN_GENEL_HEDEF_DK)))
        except (TypeError, ValueError):
            return VARSAYILAN_GENEL_HEDEF_DK

    def _kayit(self, gun):
        self._hazirla()
        r = self.db.conn.execute("SELECT etkin_dk, plan_dk, kucultuldu_dk FROM hedef_gecmisi WHERE tarih = ?",
                                 (_tarih(gun).isoformat(),)).fetchone()
        return None if r is None else {"etkin_dk": int(r[0]), "plan_dk": int(r[1] or 0),
                                       "kucultuldu_dk": None if r[2] is None else int(r[2])}

    def baslangic(self):
        """Ozelligin ilk calistigi gun (hedef_gecmisi'ndeki en eski tarih) | None."""
        self._hazirla()
        r = self.db.conn.execute("SELECT MIN(tarih) FROM hedef_gecmisi").fetchone()
        return date.fromisoformat(r[0]) if r and r[0] else None

    def _onceki_etkin(self, gun):
        self._hazirla()
        r = self.db.conn.execute("SELECT MAX(etkin_dk) FROM hedef_gecmisi WHERE tarih >= ? AND tarih < ? "
                                 "AND tarih NOT IN (SELECT tarih FROM hedef_elle_gun)",       # elle gunler referans olmaz
                                 ((gun - timedelta(days=ARTIS_PENCERE_GUN)).isoformat(), gun.isoformat())).fetchone()
        return int(r[0]) if r and r[0] is not None else None

    # ---- etkin hedef
    def hesapla(self, gun, plan=None):
        """Yazmadan hesaplar (kayit olsa bile yeniden)."""
        gun = _tarih(gun)
        toplamlar = self.gunluk_toplamlar(gun - timedelta(days=PENCERE_GUN), gun - timedelta(days=1))
        gunluk = [sn / 60.0 for sn in toplamlar.values()]
        h = etkin_hedef_hesapla(gunluk, self.plan_dk(gun, plan), self.cekirdek_dk(), self.carpan(),
                                self._onceki_etkin(gun))
        if self.elle_mi():
            h["etkin_dk"] = self.elle_dk()
            h["elle"] = True
            return h
        sinir = self.hafta_siniri(gun)
        if sinir is not None and h["etkin_dk"] > sinir:          # P9: Haftam'da onaylanan haftalik ust sinir
            h["etkin_dk"] = int(max(self.cekirdek_dk(), sinir))
            h["hafta_siniri"] = True
        return h

    def hafta_siniri(self, gun):
        """P9: gunun haftasi (pazartesi) icin Haftam'da onaylanan gunluk hedef ust siniri (dk) | None.
        Yalniz uyarlanir modda uygulanir; hedef_gecmisi'ne zaten yazilmis gunler degismez (yalniz yeni hesaplanan
        gunlerde etkili); cekirdek hedefin altina inmez; tablo/kayit yoksa None (eski davranis)."""
        if self.mod() != "uyarlanir":
            return None
        gun = _tarih(gun)
        pazartesi = (gun - timedelta(days=gun.weekday())).isoformat()
        try:
            self._hazirla()
            r = self.db.conn.execute("SELECT secilen_hedef_dk FROM hafta_ozeti WHERE hafta_baslangic = ?",
                                     (pazartesi,)).fetchone()
        except Exception:
            return None
        return int(r[0]) if r and r[0] else None

    def _yazilabilir_mi(self, gun):
        bugun = self.bugun()
        if gun > bugun:
            return False
        bas = self.baslangic()
        return gun == bugun if bas is None else gun >= bas

    def _kayit_al(self, gun, plan=None):
        """Gunun kaydi; yoksa hesaplar ve (yazilabilirse) INSERT OR IGNORE ile yazar."""
        k = self._kayit(gun)
        if k is not None:
            if self.elle_mi() and gun == self.bugun() and k["etkin_dk"] != self.elle_dk():
                self.db.conn.execute("UPDATE hedef_gecmisi SET etkin_dk = ?, kucultuldu_dk = NULL WHERE tarih = ?",
                                     (self.elle_dk(), gun.isoformat()))
                self.db.conn.execute("INSERT OR IGNORE INTO hedef_elle_gun(tarih) VALUES (?)", (gun.isoformat(),))
                self.db.conn.commit()
                k = self._kayit(gun) or k
            return k
        h = self.hesapla(gun, plan)
        k = {"etkin_dk": h["etkin_dk"], "plan_dk": h["plan_dk"], "kucultuldu_dk": None}
        if self._yazilabilir_mi(gun):
            self.db.conn.execute("INSERT OR IGNORE INTO hedef_gecmisi(tarih, etkin_dk, plan_dk) VALUES (?,?,?)",
                                 (gun.isoformat(), k["etkin_dk"], k["plan_dk"]))
            if self.elle_mi():
                self.db.conn.execute("INSERT OR IGNORE INTO hedef_elle_gun(tarih) VALUES (?)", (gun.isoformat(),))
            self.db.conn.commit()
            k = self._kayit(gun) or k
        return k

    def etkin_hedef(self, gun=None, plan=None):
        """Gunun hedefi (dk): kucultulmusse kucultulmus deger, degilse etkin hedef; bugunku plan toplamini asmaz."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        p = self.plan(gun) if plan is None else plan
        k = self._kapanis_onerisi(gun, self._kayit_al(gun, p))
        deger = k["kucultuldu_dk"] if k["kucultuldu_dk"] is not None else k["etkin_dk"]
        if self.elle_mi():
            return int(deger)                      # elle: kullanicinin hedefi plan toplamiyla sinirlanmaz
        ust = self.plan_dk(gun, p)
        return int(min(deger, ust)) if ust > 0 else 0

    def _kapanis_onerisi(self, gun, k):
        """P5 kancasi (entegrasyon): dunku gunluk kapanista kabul edilen "yarin N dk" onerisi bugunun hedefini kucultur
        (hedefi_kucult kurali: yalniz kucultur, en az cekirdek hedef). Yalniz bugun, uyarlanir VE elle modda (kullanici
        kapanista "yarin N dk"yi kabul ettiyse bilincli olarak elle hedefi de kucultur) ve gun henuz kucultulmemisken
        uygulanir; kullanici elle_hedef_ayarla ile hedefi yeniden belirlediyse o gun bir daha uygulanmaz; kucultulunce kucultuldu_dk dolar ve bir daha uygulanmaz. Hata -> dokunulmaz."""
        if (k.get("kucultuldu_dk") is not None or gun != self.bugun() or not self.uyarlanir_mi()
                or getattr(self, "_kapanis_atla", None) == gun):
            return k
        try:
            if getattr(self, "_kapanis", None) is None:
                from services.kapanis_servisi import KapanisServisi
                self._kapanis = KapanisServisi(self.db, self.settings, self.clock)
            oneri = self._kapanis.yarin_hedef_onerisi(gun - timedelta(days=1))
        except Exception as e:
            _log.warning("[Hedef] kapanis onerisi okunamadi: %s", e, exc_info=True)
            return k
        if not oneri:
            return k
        yeni = max(self.cekirdek_dk(), int(oneri))
        if yeni >= k["etkin_dk"] or self._kayit(gun) is None:
            return k
        self.db.conn.execute("UPDATE hedef_gecmisi SET kucultuldu_dk = ? WHERE tarih = ?", (yeni, gun.isoformat()))
        self.db.conn.commit()
        return self._kayit(gun)

    def ders_hedefleri(self, gun, plan=None):
        """Planli gunde {ders_id: dk}: gun hedefi plan paylari oraninda dagitilir (gun hedefi >= plan ise plan aynen)."""
        gun = _tarih(gun)
        p = self.plan(gun) if plan is None else dict(plan)
        if not p:
            return {}
        toplam = self.etkin_hedef(gun, p)
        if self.elle_mi() and toplam > sum(p.values()):
            return self._elle_fazla_dagit(toplam, p)
        if toplam >= sum(p.values()):
            return dict(p)
        paylar = payla(toplam, p)
        return {c: paylar[c] for c in p}

    @staticmethod
    def _elle_fazla_dagit(toplam, p):
        """Elle hedef plan toplamindan buyukse: hedefin tamami plan oraninda 5 dk'lik bloklarla (en buyuk kalan yontemi)
        dagitilir; 5'e tam bolunmeyen artik en buyuk paya eklenir. Toplam = elle hedef."""
        bloklar = payla(toplam // YUVARLAMA_DK, p)
        sonuc = {c: bloklar[c] * YUVARLAMA_DK for c in p}
        artik = toplam - sum(sonuc.values())
        if artik:
            sonuc[max(p, key=lambda c: (sonuc[c], p[c]))] += artik
        return sonuc

    def hedefi_kucult(self, gun, yeni_dk):
        """Gun iptali yerine: gunun hedefini kucultur (en az cekirdek; yalniz kucultur). -> yeni gun hedefi (dk)."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        if gun != self.bugun():
            raise ValueError("Yalnızca bugünün hedefi küçültülebilir.")
        yeni = max(self.cekirdek_dk(), int(yeni_dk))
        mevcut = self.etkin_hedef(gun)
        if yeni >= mevcut:
            return mevcut
        self._kayit_al(gun)
        self.db.conn.execute("UPDATE hedef_gecmisi SET kucultuldu_dk = ? WHERE tarih = ?", (yeni, gun.isoformat()))
        self.db.conn.commit()
        return self.etkin_hedef(gun)

    def gun_hedefi(self, gun=None):
        """Ekranlarin gosterdigi gun hedefi (dk): hedef seridindeki 'hedef_dk' ile ayni kural (uyarlanir/elle modda
        gun hedefi, plan modunda plan toplami). Bugun icin hedef seridiyle ayni yol; gecmis gun icin yazmadan okunur."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        p = self.plan(gun)
        if not self.uyarlanir_mi():
            return self.plan_dk(gun, p)
        if gun == self.bugun():
            return self.etkin_hedef(gun, p)
        return self._gecmis_gun_hedefi(gun, p)

    def cekirdek_tuttu(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        return self.yapilan_dk(gun) >= self._etkin_cekirdek(gun)

    def seri_ozeti(self, gun=None):
        """{'seri': n, 'bugun_tuttu', 'dondurma_kullanildi' (mevcut seride), 'dondurma_tarihi', 'dondurma_hakki_var'}
        Pencere SERI_GERIYE_GUN; seri pencerenin basina kadar kesintisiz uzaniyorsa pencere geriye genisletilir
        (eskiden seri 180 gunde takiliyordu). Ust sinir SERI_EN_FAZLA_GUN (telefon da 3650'de keser)."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        geriye = SERI_GERIYE_GUN
        while True:
            bas = gun - timedelta(days=geriye)
            seri, son_dond, haftalar, kayitlar, kesildi = self._seri_hesapla(bas, gun)
            if kesildi or geriye >= SERI_EN_FAZLA_GUN:
                break
            geriye = min(geriye * 2, SERI_EN_FAZLA_GUN)
        bugun_tuttu = self.gunluk_toplamlar(gun, gun).get(gun, 0) >= self._etkin_cekirdek(gun) * 60
        if gun <= self.bugun():
            self._seri_yaz(kayitlar[-SERI_GERIYE_GUN:], gun)
        return {"seri": seri + (1 if bugun_tuttu else 0), "bugun_tuttu": bugun_tuttu,
                "dondurma_kullanildi": son_dond is not None, "dondurma_tarihi": son_dond.isoformat() if son_dond else None,
                "dondurma_hakki_var": gun.isocalendar()[:2] not in haftalar}

    # ---- arayuz ozeti
    def hedef_ozeti(self, gun=None):
        """Hedef seridi / program sayfasi icin tek sozluk."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        p = self.plan(gun)
        plan_dk = self.plan_dk(gun, p)
        k = self._kayit_al(gun, p)
        gun_hedefi = self.etkin_hedef(gun, p)
        uyar = self.uyarlanir_mi()
        hedef = gun_hedefi if uyar else plan_dk
        biten = self.yapilan_dk(gun)                 # yalniz biten oturumlar (olaylar, seri, borc bunu kullanir)
        canli = self.canli_dk(gun)                   # calisan oturumun o ana kadarki net suresi
        yapilan = biten + canli                      # gorunen ilerleme (serit, kalan metinleri)
        cek = self.cekirdek_dk()
        s = self.seri_ozeti(gun)
        return {"tarih": gun.isoformat(), "mod": self.mod(), "hedef_dk": hedef, "etkin_dk": gun_hedefi,
                "elle_dk": self.elle_dk(), "hesaplanan_dk": k["etkin_dk"], "kucultuldu_dk": k["kucultuldu_dk"], "plan_dk": plan_dk,
                "plan_var": bool(p), "cekirdek_dk": cek, "yapilan_dk": yapilan, "biten_dk": biten, "canli_dk": canli,
                "cekirdek_tuttu": yapilan >= self._etkin_cekirdek(gun, gun_hedefi if uyar else plan_dk), "tamam": hedef > 0 and yapilan >= hedef,
                "yuzde": ilerleme_yuzdesi(yapilan, hedef),
                "kucultulebilir": uyar and gun_hedefi > cek, **s}
