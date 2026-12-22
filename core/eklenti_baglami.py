"""Eklentiye kur() ile verilen baglam: ayar ad alani, olay yolu, servis kaydi, kayit ve geri alma."""
import logging
import re

from core.eklenti_sema import tablo_oneki, ad_baskasinin_mi, sema_dogrula, _ad_dogrula

_log = logging.getLogger("derstakip.eklenti")


_AYAR_ANAHTAR_RE = re.compile(r"^[A-Za-z0-9_]+(\.[A-Za-z0-9_]+)*$")


class EklentiAyarlari:
    """Eklentiye ozel ayar ad alani: eklenti.<kimlik>.<anahtar>. Ham ayar nesnesine erisim YOKTUR (kapanis icinde
    tutulur); anahtar yalniz harf/rakam/_ ve noktalardan olusabilir, boylece baska ad alanina cikilamaz. Izin onay kaydi
    (eklentiler.<kimlik>.*) bu ad alaninin disindadir."""
    __slots__ = ("onek", "get", "set")

    def __init__(self, ayarlar, kimlik):
        onek = f"eklenti.{kimlik}."

        def anahtar_dogrula(anahtar):
            if not isinstance(anahtar, str) or not _AYAR_ANAHTAR_RE.fullmatch(anahtar):
                raise ValueError(f"geçersiz ayar anahtarı: {anahtar!r}")
            return onek + anahtar

        def get(anahtar, varsayilan=None):
            tam = anahtar_dogrula(anahtar)
            return ayarlar.get(tam, varsayilan) if ayarlar is not None else varsayilan

        def set(anahtar, deger):                       # noqa: A001
            tam = anahtar_dogrula(anahtar)
            if ayarlar is not None:
                ayarlar.set(tam, deger)
        self.onek, self.get, self.set = onek, get, set


class EklentiOlayYolu:
    """Olay yolu cephesi: abonelikler eklentinin adiyla (sahip) kaydedilir."""

    def __init__(self, yol, kimlik):
        self._yol = yol
        self._kimlik = kimlik

    def abone_ol(self, olay, fonksiyon):
        return self._yol.abone_ol(olay, fonksiyon, sahip=self._kimlik)

    def abonelikten_cik(self, olay, fonksiyon):
        self._yol.abonelikten_cik(olay, fonksiyon)

    def yayinla(self, olay, yuk=None):
        return self._yol.yayinla(olay, yuk)


class ServisKaydi:
    """Eklentilerin birbirine/cekirdege sundugu servisler (ad -> nesne)."""

    def __init__(self):
        self._s = {}

    def kaydet(self, ad, nesne):
        self._s[str(ad)] = nesne
        return nesne

    def al(self, ad, varsayilan=None):
        return self._s.get(str(ad), varsayilan)

    def kaldir(self, ad):
        self._s.pop(str(ad), None)

    def adlar(self):
        return sorted(self._s)


def _guvenli_yaz(metin):
    """print + log; konsol kodlamasi / kapali stdout hatasi yuklemeyi etkilemez."""
    try:
        print(metin)
    except BaseException:                            # noqa: BLE001
        pass
    try:
        _log.error("%s", metin)
    except BaseException:                            # noqa: BLE001
        pass


class EklentiBaglami:
    """kur(baglam) icin tek giris noktasi. Yapilan her kayit geri alinabilir (kur hatasinda otomatik geri alinir)."""

    def __init__(self, bilgi, yol, durum_api, servisler, ayarlar, db=None, verilen_izinler=None, diger_kimlikler=()):
        """verilen_izinler: kullanicinin onayladigi izinler (zorunlu + onayli isteğe bagli); verilmezse zorunlu izinler.
        diger_kimlikler: yukleyicinin bildigi diger eklentiler (tablo ad alani cakismasi denetimi icin)."""
        self.ad = bilgi.kimlik
        self.izinler = tuple(sorted(bilgi.izinler if verilen_izinler is None else verilen_izinler))
        self.olay_yolu = EklentiOlayYolu(yol, bilgi.kimlik)
        self.durum_api = durum_api
        self.servisler = servisler
        self.ayarlar = EklentiAyarlari(ayarlar, bilgi.kimlik)
        self.log = logging.getLogger(f"derstakip.eklenti.{bilgi.kimlik}")
        self._db = db
        self._geri_al = []
        self._tablolar = set()                   # ek_sema_kaydet ile bu eklentinin olusturdugu tablolar
        self._diger = frozenset(str(k) for k in (diger_kimlikler or ()) if str(k) != bilgi.kimlik)

    def izin_var(self, ad):
        """Kullanici bu izni onayladi mi? (Eklenti kodu izni bununla sorgular.)"""
        return ad in self.izinler

    # ---- kayitlar
    def ayar_bolumu_kaydet(self, anahtar, baslik, fabrika, sira=500):
        from ui import ayar_bolumleri as ab
        anahtar = f"{self.ad}.{anahtar}"
        b = ab.ayar_bolumu_kaydet(anahtar, baslik, fabrika, sira)
        self._geri_al.append(lambda: ab.AYAR_BOLUMLERI.__setitem__(
            slice(None), [x for x in ab.AYAR_BOLUMLERI if x.anahtar != anahtar]))
        return b

    def kenar_sayfasi_kaydet(self, ad, fabrika, sira=500):
        from ui import kenar_sayfalari as ks
        k = ks.kenar_sayfasi_kaydet(ad, fabrika, sira, sahip=self.ad)
        self._geri_al.append(lambda: ks.kenar_sayfasi_kaldir(ad))
        return k

    def _yuva(self, liste_adi, fabrika, sira):
        from ui.pages.ana import yuvalar as yv
        liste = getattr(yv, liste_adi)
        k = yv._kaydet(liste, fabrika, sira)
        self._geri_al.append(lambda: liste.remove(k) if k in liste else None)
        return k

    def ust_yuva_kaydet(self, fabrika, sira=100):
        return self._yuva("UST_YUVA", fabrika, sira)

    def yan_yuva_kaydet(self, fabrika, sira=100):
        return self._yuva("YAN_YUVA", fabrika, sira)

    def kilit_saglayici_kaydet(self, saglayici):
        from core import kilit_saglayicilari as kl
        kl.saglayici_kaydet(saglayici, sahip=self.ad)

        def kaldir():
            try:                                       # aktif kisitlama acik kalmasin (E2)
                saglayici.devre_disi_birak()
            except Exception as e:                     # noqa: BLE001
                self.log.warning("sağlayıcı bırakılamadı: %s", e)
            kl.saglayici_kaldir(saglayici)
        self._geri_al.append(kaldir)
        return saglayici

    def servis_kaydet(self, ad, nesne):
        self.servisler.kaydet(ad, nesne)
        self._geri_al.append(lambda: self.servisler.kaldir(ad))
        return nesne

    def ek_sema_kaydet(self, sema):
        """Sema SQL'i ayristirilip dogrulanir (bkz. sema_dogrula): yalniz `CREATE TABLE/INDEX IF NOT EXISTS`, tablo ve
        indeks adlari `ek_<kimlik>_` onekli. Gecerliyse database/ekler kaydina eklenir (kur hatasinda geri alinir) ve
        veritabanina hemen uygulanir. Gecersizse ValueError/TypeError (hicbir sey kaydedilmez/calistirilmaz)."""
        from database import ekler
        ifadeler, tablolar = sema_dogrula(sema, self.ad, self._diger)
        yeni = sema not in ekler.EK_SEMALAR
        ekler.ek_sema_kaydet(sema)
        if yeni:
            self._geri_al.append(lambda: ekler.EK_SEMALAR.remove(sema) if sema in ekler.EK_SEMALAR else None)
        self._tablolar.update(tablolar)
        if self._db is not None:
            for ifade in ifadeler:
                self._db.conn.execute(ifade)
            self._db.conn.commit()
        return sema

    def _kendi_tablosu(self, tablo):
        tablo = _ad_dogrula(tablo)
        if (not tablo.lower().startswith(tablo_oneki(self.ad)) or tablo.lower() not in self._tablolar
                or ad_baskasinin_mi(tablo, self.ad, self._diger)):
            raise PermissionError(f"'{tablo}' bu eklentinin ek_sema_kaydet ile oluşturduğu {tablo_oneki(self.ad)}* "
                                  f"önekli bir tablo değil")
        return tablo

    def ek_satir_ekle(self, tablo, satir):
        """Yalniz bu eklentinin kendi tablosuna (ek_sema_kaydet ile olusturdugu) parametreli INSERT.
        Veritabani yoksa (testler) None doner. Donus: yeni satirin rowid'i."""
        tablo = self._kendi_tablosu(tablo)
        if self._db is None:
            return None
        kolonlar = [_ad_dogrula(k) for k in satir]
        sql = (f'INSERT INTO "{tablo}" ({", ".join(chr(34) + k + chr(34) for k in kolonlar)}) '
               f'VALUES ({", ".join("?" for _ in kolonlar)})')
        cur = self._db.conn.execute(sql, [satir[k] for k in kolonlar])
        self._db.conn.commit()
        return cur.lastrowid

    def ek_satirlar(self, tablo, kosul=None, limit=200):
        """Yalniz kendi tablosundan okur. kosul: {kolon: deger} (esitlik, AND). En yeniden eskiye, en fazla limit satir."""
        tablo = self._kendi_tablosu(tablo)
        if self._db is None:
            return []
        kosul = dict(kosul or {})
        where = " AND ".join(f'"{_ad_dogrula(k)}" = ?' for k in kosul)
        sql = f'SELECT * FROM "{tablo}"' + (f" WHERE {where}" if where else "") + " ORDER BY rowid DESC LIMIT ?"
        cur = self._db.conn.execute(sql, [*kosul.values(), max(1, int(limit))])
        adlar = [d[0] for d in cur.description]
        return [dict(zip(adlar, r)) for r in cur.fetchall()]

    def ek_satir_sil(self, tablo, kosul=None, hepsi=False):
        """Yalniz kendi tablosundan parametreli DELETE. kosul: {kolon: deger} (esitlik, AND). Kosulsuz (tablonun tum
        satirlari) silme YALNIZ acik `hepsi=True` ile; kosul bos ve hepsi=False ise ValueError (yanlislikla toplu silme
        olmasin). kosul ile hepsi=True birlikte verilemez. Donus: silinen satir sayisi (veritabani yoksa 0)."""
        tablo = self._kendi_tablosu(tablo)
        kosul = dict(kosul or {})
        if not kosul and hepsi is not True:
            raise ValueError("koşulsuz silme için hepsi=True gerekli")
        if kosul and hepsi:
            raise ValueError("koşul ve hepsi=True birlikte verilemez")
        if self._db is None:
            return 0
        where = " AND ".join(f'"{_ad_dogrula(k)}" = ?' for k in kosul)
        cur = self._db.conn.execute(f'DELETE FROM "{tablo}"' + (f" WHERE {where}" if where else ""), list(kosul.values()))
        self._db.conn.commit()
        return cur.rowcount

    def temizlik_kaydet(self, fonksiyon):
        """Eklenti kaldirilirken (kur hatasi / kaldir_hepsi / kapanis) cagrilacak temizlik (zamanlayici durdurma vb.)."""
        self._geri_al.append(fonksiyon)
        return fonksiyon

    def geri_al(self):
        """Hic istisna disari sizmaz (SystemExit/KeyboardInterrupt firlatan temizlik fonksiyonu dahil): hatali bir
        eklentinin geri alinmasi yukleme zincirini kirmaz."""
        try:
            self.olay_yolu._yol.sahibin_aboneliklerini_kaldir(self.ad)
        except BaseException as e:                   # noqa: BLE001
            _guvenli_yaz(f"[Eklenti] {self.ad}: abonelikler kaldırılamadı: {type(e).__name__}")
        geri, self._geri_al = list(self._geri_al), []
        for fn in reversed(geri):
            try:
                fn()
            except BaseException as e:               # noqa: BLE001
                _guvenli_yaz(f"[Eklenti] {self.ad}: kayıt geri alınamadı: {type(e).__name__}: {e}")
