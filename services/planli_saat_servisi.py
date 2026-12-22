"""Planli saatler: haftanin gunlerine ders + saat araligi bloklari (orn. Pazartesi 15:00-16:00 Matematik). Qt'siz.

Tablo database/ekler/planli_saat.py (yalniz ekleme). Bloklar gune gore SURUMLUDUR (program_sablon kalibi):
  - "Bu gunden itibaren" kaydi: tarih T'nin haftanin gunu icin T tarihli yeni surum yazar. T'den onceki gunler
    (gecmis) eski surumle kalir; T'den SONRAKI bir tarihte zaten yazilmis surum varsa o tarihten itibaren o gecerlidir.
  - Ayni tarihli surum yeniden yazilirsa yerine gecer (yalniz bu tablonun kendi satirlari silinir).
  - Bos surum isareti: ders_id = 0 (o tarihten itibaren o gun blok yok).
Saatler duvar saatidir ve takvim gununun icindedir (00:00-23:59; gece yarisini asan blok yok). Mantiksal gun (04:00)
yalniz "bugun" ve "gecmis gun" kararinda kullanilir: gecmis gunler degistirilemez.

Saf fonksiyonlar (birim testli): dakika, saat_yaz, bloklari_dogrula, etkin_bloklar_hesapla, siradaki_blok.
"""
import re
from datetime import date, datetime, timedelta

from core.gun import tr_simdi, tr_simdi_metin

from services.program_servisi import GUN_ADLARI, tarih_coz
from core.sure_bicimi import sure_dk

EN_KISA_DK = 5                 # bir blok en az 5 dk
EN_UZUN_DK = 12 * 60           # bir blok en cok 12 saat
GUNLUK_EN_FAZLA_BLOK = 12      # bir gunde en cok 12 blok
ISARET_DERS_ID = 0             # bos surum isareti (gercek ders id'leri 1'den baslar)
_SAAT_RE = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")   # yalniz ASCII rakam (\d Unicode rakami da kabul eder)

M_GECMIS_GUN = "Geçmiş günlerin saatleri değiştirilemez."
M_COK_BLOK = f"Bir güne en çok {GUNLUK_EN_FAZLA_BLOK} saat bloğu eklenebilir."
M_BILINMEYEN_DERS = "Bu ders artık listede yok; başka bir ders seçebilirsin."


def saat_gecerli_mi(metin):
    return isinstance(metin, str) and _SAAT_RE.fullmatch(metin) is not None


def dakika(metin):
    """'SS:DD' -> gun icindeki dakika. Gecersizse ValueError."""
    if not saat_gecerli_mi(metin):
        raise ValueError("Saat SS:DD biçiminde olmalı (ör. 15:00).")
    s, d = metin.split(":")
    return int(s) * 60 + int(d)


def saat_yaz(dk):
    dk = int(dk)
    return f"{dk // 60:02d}:{dk % 60:02d}"


def sure_yaz(dk):
    return sure_dk(dk)               # core/sure_bicimi (tek kaynak)


def bloklari_dogrula(bloklar, gecerli_dersler=None):
    """bloklar: [(ders_id, 'SS:DD', 'SS:DD'), ...] -> baslangica gore sirali yeni liste. Gecersizse ValueError
    (Turkce, kullaniciya gosterilebilir). Kurallar: en cok GUNLUK_EN_FAZLA_BLOK blok; saat bicimi; bitis > baslangic;
    sure EN_KISA_DK..EN_UZUN_DK; ayni gunde bloklar cakismaz (uc uca eklenebilir: 15:00-16:00 ve 16:00-17:00)."""
    bloklar = list(bloklar)
    if len(bloklar) > GUNLUK_EN_FAZLA_BLOK:
        raise ValueError(M_COK_BLOK)
    sonuc = []
    for cid, bas, bit in bloklar:
        if isinstance(cid, bool) or not isinstance(cid, int) or cid < 1:
            raise ValueError("Geçersiz ders.")
        if gecerli_dersler is not None and cid not in gecerli_dersler:
            raise ValueError(M_BILINMEYEN_DERS)
        b, e = dakika(bas), dakika(bit)
        if e <= b:
            raise ValueError(f"{bas}–{bit}: bitiş saati başlangıçtan sonra olmalı.")
        if e - b < EN_KISA_DK:
            raise ValueError(f"{bas}–{bit}: bir blok en az {EN_KISA_DK} dakika olmalı.")
        if e - b > EN_UZUN_DK:
            raise ValueError(f"{bas}–{bit}: bir blok en çok {EN_UZUN_DK // 60} saat olabilir.")
        sonuc.append((cid, saat_yaz(b), saat_yaz(e)))
    sonuc.sort(key=lambda x: (x[1], x[2]))
    for onceki, sonraki in zip(sonuc, sonuc[1:]):
        if sonraki[1] < onceki[2]:
            raise ValueError(f"{onceki[1]}–{onceki[2]} ile {sonraki[1]}–{sonraki[2]} çakışıyor; "
                             f"birini kaydırman yeterli.")
    return sonuc


def etkin_bloklar_hesapla(tarih, satirlar, gecerli_dersler=None):
    """Tarihin bloklari: [{'ders_id', 'baslangic', 'bitis', 'dk'}] (baslangica gore sirali).
    satirlar: (gun, ders_id, baslangic, bitis, gecerli_baslangic). gecerli_dersler verilirse yalniz bu dersler."""
    d = tarih_coz(tarih)
    iso, gun = d.isoformat(), d.weekday()
    gunun = [r for r in satirlar if r[0] == gun and str(r[4])[:10] <= iso]
    if not gunun:
        return []
    surum = max(str(r[4])[:10] for r in gunun)
    sonuc = []
    for r in gunun:
        if str(r[4])[:10] != surum or r[1] == ISARET_DERS_ID:
            continue
        if gecerli_dersler is not None and r[1] not in gecerli_dersler:
            continue
        try:
            b, e = dakika(r[2]), dakika(r[3])
            cid = int(r[1])
        except (TypeError, ValueError):
            continue                              # bozuk satir gosterilmez
        if EN_KISA_DK <= e - b <= EN_UZUN_DK:
            sonuc.append({"ders_id": cid, "baslangic": saat_yaz(b), "bitis": saat_yaz(e), "dk": e - b})
    sonuc.sort(key=lambda x: (x["baslangic"], x["bitis"]))
    # Kurallara uymayan satirlar (or. veri_birlestir ya da elle duzenlenmis DB) telefona/arayuze gitmez: cakisan blok
    # atlanir (once baslayan kalir), gunde en cok GUNLUK_EN_FAZLA_BLOK. Telefon katı cozer; tek bozuk gun haftayi bozmasin.
    temiz = []
    for x in sonuc:
        if len(temiz) >= GUNLUK_EN_FAZLA_BLOK:
            break
        if temiz and x["baslangic"] < temiz[-1]["bitis"]:
            continue
        temiz.append(x)
    return temiz


def siradaki_blok(gunler, simdi):
    """gunler: [(date, [blok, ...]), ...] (takvim gunleri); simdi: datetime (saat dilimsiz yerel). Suren blok varsa o,
    yoksa en yakin baslayacak blok: blok + {'tarih', 'suruyor'}; yoksa None."""
    an = simdi.replace(tzinfo=None, second=0, microsecond=0)
    adaylar = []
    for g, bloklar in gunler:
        for b in bloklar:
            bas = datetime.combine(g, datetime.min.time()) + timedelta(minutes=dakika(b["baslangic"]))
            bit = datetime.combine(g, datetime.min.time()) + timedelta(minutes=dakika(b["bitis"]))
            if bit <= an:
                continue
            adaylar.append((bas, dict(b, tarih=g.isoformat(), suruyor=bas <= an)))
    if not adaylar:
        return None
    return min(adaylar, key=lambda x: x[0])[1]


class PlanliSaatServisi:
    def __init__(self, db, bugun_fonksiyonu=None, ders_listesi=None, simdi_fonksiyonu=None):
        """bugun_fonksiyonu() -> mantiksal bugun; ders_listesi() -> [{'id','name',...}] (etkin dersler);
        simdi_fonksiyonu() -> datetime (yerel duvar saati; siradaki blok icin)."""
        self.db = db
        self._bugun = bugun_fonksiyonu or date.today
        self._ders_listesi = ders_listesi
        self._simdi = simdi_fonksiyonu or datetime.now
        self._tabloyu_hazirla()

    @classmethod
    def servislerden(cls, services):
        from core.gun import mantiksal_bugun
        clock = getattr(services, "clock", None)
        ayar = getattr(services, "settings", None)

        def simdi():
            if clock is not None and hasattr(clock, "now"):
                return clock.now()
            return tr_simdi()
        courses = getattr(services, "courses", None)
        return cls(services.db, bugun_fonksiyonu=lambda: mantiksal_bugun(clock, ayar),
                   ders_listesi=courses.list_active if courses is not None else None, simdi_fonksiyonu=simdi)

    def _tabloyu_hazirla(self):
        from database.ekler.planli_saat import SEMA
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA)
        self.db.conn.commit()

    def bugun(self):
        return tarih_coz(self._bugun())

    def _gecerli_dersler(self):
        if self._ders_listesi is None:
            return None
        try:
            return {int(c["id"]) for c in self._ders_listesi()}
        except Exception:
            return None

    def _satirlar(self, gun=None):
        q = "SELECT gun, ders_id, baslangic, bitis, gecerli_baslangic FROM planli_saat"
        p = ()
        if gun is not None:
            q, p = q + " WHERE gun = ?", (int(gun),)
        return [tuple(r) for r in self.db.conn.execute(q, p)]

    # ---- okuma
    def gun_bloklari(self, tarih):
        return etkin_bloklar_hesapla(tarih, self._satirlar(tarih_coz(tarih).weekday()), self._gecerli_dersler())

    def hafta_bloklari(self, hafta_tarihi):
        """Haftanin 7 gunu (Pazartesi'den) icin blok listeleri."""
        from services.program_servisi import hafta_gunleri
        satirlar, gecerli = self._satirlar(), self._gecerli_dersler()
        return [etkin_bloklar_hesapla(g, satirlar, gecerli) for g in hafta_gunleri(hafta_tarihi)]

    def siradaki(self, simdi=None):
        """Simdi suren ya da bugun/yarin (takvim) ilk baslayacak blok; yoksa None."""
        an = simdi or self._simdi()
        an = an.replace(tzinfo=None) if isinstance(an, datetime) else datetime.combine(tarih_coz(an), datetime.min.time())
        gunler = [(g, self.gun_bloklari(g)) for g in (an.date(), an.date() + timedelta(days=1))]
        return siradaki_blok(gunler, an)

    # ---- yazma
    def gunden_itibaren_kaydet(self, tarih, bloklar, zaman=None):
        """Tarihin haftanin gunu icin bloklari BU TARIHTEN ITIBAREN yazar (bkz. modul belgesi). Gecmis gun (mantiksal
        bugunden once) ValueError. Bloklar bloklari_dogrula ile denetlenir. Degisiklik yoksa yazmaz.
        Doner: True (yazildi) / False (zaten ayniydi)."""
        d = tarih_coz(tarih)
        if d < self.bugun():
            raise ValueError(M_GECMIS_GUN)
        yeni = bloklari_dogrula(bloklar, self._gecerli_dersler())
        eski = [(b["ders_id"], b["baslangic"], b["bitis"]) for b in self.gun_bloklari(d)]
        if eski == yeni:
            return False
        iso, gun = d.isoformat(), d.weekday()
        zaman = zaman or tr_simdi_metin()
        c = self.db.conn
        try:
            c.execute("DELETE FROM planli_saat WHERE gecerli_baslangic = ? AND gun = ?", (iso, gun))
            satirlar = [(gun, cid, bas, bit, iso, zaman) for cid, bas, bit in yeni]
            if not satirlar:
                satirlar = [(gun, ISARET_DERS_ID, "00:00", "00:00", iso, zaman)]
            c.executemany("INSERT INTO planli_saat(gun, ders_id, baslangic, bitis, gecerli_baslangic, olusturma_zamani) "
                          "VALUES (?,?,?,?,?,?)", satirlar)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return True


def gun_adi(tarih):
    return GUN_ADLARI[tarih_coz(tarih).weekday()]


def siradaki_metni(blok, ders_adi, bugun_takvim):
    """Siradaki blogun kisa, nazik metni. blok: siradaki_blok() sonucu (tarih, suruyor); bugun_takvim: takvim bugunu.
    'Şimdi: Matematik · 16:00'e kadar' | 'Sıradaki: Matematik · 15:00' | 'Yarın 09:00: Fizik'."""
    if not blok:
        return ""
    ad = ders_adi or "Ders"
    if blok.get("suruyor"):
        return f"Şimdi: {ad} · {blok['bitis']}'e kadar"
    if str(blok.get("tarih")) != tarih_coz(bugun_takvim).isoformat():
        return f"Yarın {blok['baslangic']}: {ad}"
    return f"Sıradaki: {ad} · {blok['baslangic']}"


def blok_metni(blok, ders_adi):
    """'15:00–16:00 · Matematik (1 sa)'."""
    return f"{blok['baslangic']}–{blok['bitis']} · {ders_adi or 'Ders'} ({sure_yaz(blok['dk'])})"
