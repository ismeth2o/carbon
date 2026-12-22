"""Koc onerileri Paket A (2026-12-03): gercekci hedef onerisi, ihmal edilen ders, yarim oturum, soru/dogru, sinav
profili ve deneme netleri (Qt'siz, saf Python + sqlite).

- onerilen_hedef(gun): bugunden ONCEKI 7 mantiksal gunde calisilan (>= 5 dk) gunlerin ortalamasi, 5 dk'ya yuvarlanir,
  [cekirdek hedef, 900] araligina kirpilir. En az 2 aktif gun yoksa None (veri az: oneri yok). Kabul = elle hedef
  (HedefServisi.elle_hedef_ayarla); kullanici kendi degerini de girebilir. "Simdi degil" o gun icin gizler
  (ayar hedef.oneri_gizli_tarih).
- ihmal_edilenler(gun): aktif derslerden son N gundur (ayar hatirlatma.ihmal_gun, varsayilan 3) biten oturumu olmayanlar.
- oturum_sonu_ek_kaydet: yarim kalma nedeni (hazir secenek kodu), cozulen soru ve dogru sayisi (istege bagli).
- ders_performansi: ders bazinda soru, dogru, dogruluk %, saatte soru (yalniz soru girilen oturumlar).
- Sinav profili ayarlari: profil.sinav (YKS), profil.ayt_alani (sayisal/esit_agirlik/sozel/dil/yok).
- Deneme: tarih + tur (TYT/AYT) + ders bazinda dogru/yanlis; net = dogru - yanlis/4 (hesaplanir, saklanmaz).
Yoksayilan (P5 "yanlislikla basladi") oturumlar hicbir hesaba girmez. Hicbir mevcut tabloya yazmaz.
"""
import logging
from datetime import date, datetime, timedelta

from core.gun import mantiksal_aralik, mantiksal_bugun, tr_simdi_metin, ts_mantiksal_gun
from database.ekler.calisma_verisi import SEMA
from services.hedef_servisi import AKTIF_ESIK_DK, ELLE_ALT_DK, ELLE_UST_DK, VARSAYILAN_CEKIRDEK_DK, yoksay_kosulu, yuvarla

_log = logging.getLogger("derstakip.calisma_verisi")

ONERI_GUN = 7
ONERI_MIN_AKTIF_GUN = 2
IHMAL_VARSAYILAN_GUN = 3
IHMAL_ALT_GUN, IHMAL_UST_GUN = 1, 30
IHMAL_GERIYE_GUN = 60
IHMAL_ONERI_DK = 20
MIN_OTURUM_SN = 60
EK_SURE_DK = 15
SORU_UST = 1000

YARIM_NEDENLERI = (("yoruldum", "Yoruldum"), ("dikkat", "Dikkatim dağıldı"), ("zor", "Konu zor geldi"),
                   ("is_cikti", "Başka bir iş çıktı"), ("diger", "Başka bir neden"))
_NEDEN_KODLARI = {k for k, _ in YARIM_NEDENLERI}

SINAVLAR = (("yks", "YKS (TYT + AYT)"), ("yok", "Belirtmek istemiyorum"))
AYT_ALANLARI = (("sayisal", "Sayısal"), ("esit_agirlik", "Eşit ağırlık"), ("sozel", "Sözel"), ("dil", "Dil"),
                ("yok", "Henüz seçmedim"))
# Ders adi -> soru sayisi (dogru + yanlis bunu asamaz)
TYT_DERSLERI = (("Türkçe", 40), ("Sosyal Bilimler", 20), ("Temel Matematik", 40), ("Fen Bilimleri", 20))
AYT_DERSLERI = {
    "sayisal": (("Matematik", 40), ("Fizik", 14), ("Kimya", 13), ("Biyoloji", 13)),
    "esit_agirlik": (("Matematik", 40), ("Türk Dili ve Edebiyatı", 24), ("Tarih-1", 10), ("Coğrafya-1", 6)),
    "sozel": (("Türk Dili ve Edebiyatı", 24), ("Tarih-1", 10), ("Coğrafya-1", 6), ("Tarih-2", 11),
              ("Coğrafya-2", 11), ("Felsefe Grubu", 12), ("Din Kültürü", 6)),
    "dil": (("Yabancı Dil", 80),),
}
DENEME_TURLERI = ("TYT", "AYT")
DENEME_AD_UZUNLUK = 60


def _tarih(d):
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return date.fromisoformat(str(d)[:10])


def net_hesapla(dogru, yanlis):
    """YKS neti: dogru - yanlis / 4 (iki ondalik)."""
    return round(int(dogru or 0) - int(yanlis or 0) / 4.0, 2)


def _sayi(deger, alt, ust, ad):
    if deger is None or deger == "":
        return None
    try:
        if isinstance(deger, bool):
            raise ValueError
        n = int(str(deger).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{ad}: tam sayı olmalı.")
    if not alt <= n <= ust:
        raise ValueError(f"{ad}: {alt} ile {ust} arasında olmalı.")
    return n


class CalismaVerisiServisi:
    def __init__(self, db, settings=None, clock=None, courses=None, hedef=None):
        """hedef: HedefServisi (gun toplamlari + elle hedef icin; verilmezse programsiz bir tane kurulur)."""
        self.db = db
        self.settings = settings
        self.clock = clock
        self.courses = courses
        self._hedef = hedef
        self.tablo_hazirla()

    @classmethod
    def servislerden(cls, services, hedef=None):
        return cls(services.db, getattr(services, "settings", None), getattr(services, "clock", None),
                   getattr(services, "courses", None), hedef)

    def tablo_hazirla(self):
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA)
        self.db.conn.commit()

    @property
    def hedef(self):
        if self._hedef is None:
            from services.hedef_servisi import HedefServisi
            self._hedef = HedefServisi(self.db, self.settings, clock=self.clock)
        return self._hedef

    def _ayar(self, k, v):
        try:
            x = self.settings.get(k, v) if self.settings is not None else v
        except Exception:                                  # noqa: BLE001
            return v
        return v if x is None else x

    def _simdi(self):
        if self.clock is not None:
            return self.clock.now_iso()
        return tr_simdi_metin()

    def bugun(self):
        if self._hedef is not None:
            return self._hedef.bugun()
        return mantiksal_bugun(self.clock, self.settings)

    # ------------------------------------------------------------ 1. gercekci gunluk hedef onerisi
    def onerilen_hedef(self, gun=None):
        """{onerilen_dk, ortalama_dk, aktif_gun, gun_sayisi, gerekce} ya da None (en az 2 calisilan gun gerekir)."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        toplamlar = self.hedef.gunluk_toplamlar(gun - timedelta(days=ONERI_GUN), gun - timedelta(days=1))
        aktif = [sn / 60.0 for sn in toplamlar.values() if sn / 60.0 >= AKTIF_ESIK_DK]
        if len(aktif) < ONERI_MIN_AKTIF_GUN:
            return None
        ort = sum(aktif) / len(aktif)
        try:
            cek = int(self._ayar("hedef.cekirdek_dk", VARSAYILAN_CEKIRDEK_DK))
        except (TypeError, ValueError):
            cek = VARSAYILAN_CEKIRDEK_DK
        dk = int(min(ELLE_UST_DK, max(ELLE_ALT_DK, cek, yuvarla(ort))))
        return {"onerilen_dk": dk, "ortalama_dk": int(round(ort)), "aktif_gun": len(aktif), "gun_sayisi": ONERI_GUN,
                "gerekce": f"Son {ONERI_GUN} günde çalıştığın {len(aktif)} günün ortalaması {int(round(ort))} dk."}

    def oneri_gosterilsin_mi(self, mevcut_hedef_dk, gun=None):
        """Oneri var, bugun gizlenmemis ve mevcut hedeften en az 10 dk farkliysa oneri sozlugu; yoksa None."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        if str(self._ayar("hedef.oneri_gizli_tarih", "")) == gun.isoformat():
            return None
        o = self.onerilen_hedef(gun)
        if o is None or abs(int(o["onerilen_dk"]) - int(mevcut_hedef_dk or 0)) < 10:
            return None
        return o

    def oneriyi_gizle(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        if self.settings is not None:
            self.settings.set("hedef.oneri_gizli_tarih", gun.isoformat())

    def oneriyi_kabul_et(self, dk=None, gun=None):
        """dk verilmezse onerilen deger. Elle hedef olarak kaydedilir (mevcut elle hedef ozelligi). -> yeni hedef."""
        if dk is None:
            o = self.onerilen_hedef(gun)
            if o is None:
                raise ValueError("Şu an önerilecek bir hedef yok.")
            dk = o["onerilen_dk"]
        sonuc = self.hedef.elle_hedef_ayarla(dk)
        self.oneriyi_gizle(gun)
        return sonuc

    # ------------------------------------------------------------ 2. ihmal edilen ders
    def ihmal_esigi(self):
        try:
            n = int(self._ayar("hatirlatma.ihmal_gun", IHMAL_VARSAYILAN_GUN))
        except (TypeError, ValueError):
            return IHMAL_VARSAYILAN_GUN
        return min(IHMAL_UST_GUN, max(IHMAL_ALT_GUN, n))

    def _dersler(self):
        if self.courses is not None:
            return [dict(c) for c in self.courses.list_active()]
        return self.db.fetch_all("SELECT * FROM courses WHERE COALESCE(is_archived,0)=0 ORDER BY id")

    def son_calisma_gunleri(self, gun=None):
        """{ders_id: son calisilan mantiksal gun (date)} (son 60 gun, bugun dahil, >= 60 sn, yoksay haric)."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        bas, bit = mantiksal_aralik(gun - timedelta(days=IHMAL_GERIYE_GUN), gun, self.settings)
        katil, kosul = yoksay_kosulu(self.db.conn)
        sonuc = {}
        for cid, ts in self.db.conn.execute(
                f"SELECT w.course_id, w.started_at FROM work_sessions w{katil} WHERE w.net_seconds >= ? "
                f"AND w.started_at >= ? AND w.started_at < ?{kosul}", (MIN_OTURUM_SN, bas, bit)).fetchall():
            g = ts_mantiksal_gun(ts, self.settings)
            if g:
                d = date.fromisoformat(g)
                if cid not in sonuc or d > sonuc[cid]:
                    sonuc[cid] = d
        return sonuc

    def ihmal_edilenler(self, gun=None, esik=None):
        """[{ders_id, ad, gun (None = son 60 gunde hic), son_tarih}] en uzun aradan basa."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        esik = self.ihmal_esigi() if esik is None else int(esik)
        son = self.son_calisma_gunleri(gun)
        liste = []
        for c in self._dersler():
            d = son.get(c["id"])
            fark = None if d is None else (gun - d).days
            if fark is None or fark >= esik:
                liste.append({"ders_id": c["id"], "ad": c["name"], "gun": fark,
                              "son_tarih": d.isoformat() if d else None})
        liste.sort(key=lambda x: (-(x["gun"] if x["gun"] is not None else 10 ** 6), x["ders_id"]))
        return liste

    @staticmethod
    def ihmal_metni(kayit):
        ad = kayit["ad"]
        if kayit["gun"] is None:
            return f"{ad} bir süredir sırada bekliyor. {IHMAL_ONERI_DK} dakikalık kısa bir oturum iyi bir başlangıç olur."
        return (f"{ad} için {kayit['gun']} gündür oturum yok. {IHMAL_ONERI_DK} dakikalık kısa bir oturumla "
                f"tazelemeye ne dersin?")

    def ihmal_onerisi(self, gun=None, haric=()):
        """En uzun suredir calisilmayan ders icin {ders_id, ad, gun, sure_dk, metin} ya da None."""
        haric = set(haric or ())
        for k in self.ihmal_edilenler(gun):
            if k["ders_id"] not in haric:
                return {**k, "sure_dk": IHMAL_ONERI_DK, "metin": self.ihmal_metni(k)}
        return None

    # ------------------------------------------------------------ 3-4. yarim oturum + soru/dogru
    @staticmethod
    def yarim_mi(net_sn, hedef_dk):
        """Hedef suresi verilmis ve ona ulasilmadan bitirilmis oturum."""
        try:
            return bool(hedef_dk) and int(net_sn or 0) < int(hedef_dk) * 60
        except (TypeError, ValueError):
            return False

    def oturum_sonu_ek_kaydet(self, session_id, yarim_neden=None, soru=None, dogru=None):
        """Istege bagli alanlar; None olana dokunmaz. Gecersiz deger -> ValueError (hicbir sey yazilmaz)."""
        if yarim_neden is not None and yarim_neden not in _NEDEN_KODLARI:
            raise ValueError("Bilinmeyen neden seçimi.")
        soru = _sayi(soru, 0, SORU_UST, "Soru sayısı")
        dogru = _sayi(dogru, 0, SORU_UST, "Doğru sayısı")
        if dogru is not None and soru is None:
            raise ValueError("Doğru sayısı için soru sayısı da gerekli.")
        if soru is not None and dogru is not None and dogru > soru:
            raise ValueError("Doğru sayısı soru sayısından büyük olamaz.")
        alanlar, deger = [], []
        for ad, v in (("yarim_neden", yarim_neden), ("soru", soru), ("dogru", dogru)):
            if v is not None:
                alanlar.append(f"{ad}=?")
                deger.append(v)
        with self.db.cursor() as cur:
            cur.execute("INSERT OR IGNORE INTO oturum_sonuc_ek(session_id, olusturma_ts) VALUES(?,?)",
                        (int(session_id), self._simdi()))
            if alanlar:
                cur.execute("UPDATE oturum_sonuc_ek SET " + ", ".join(alanlar) + " WHERE session_id=?",
                            (*deger, int(session_id)))
        return self.oturum_ek(session_id)

    def oturum_ek(self, session_id):
        return self.db.fetch_one("SELECT * FROM oturum_sonuc_ek WHERE session_id=?", (int(session_id),))

    def ders_performansi(self, gun_sayisi=30, gun=None):
        """[{ders_id, ad, oturum, soru, dogru, dogruluk_yuzde, dk, saatte_soru}] (yalniz soru girilen oturumlar)."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        n = max(1, min(60, int(gun_sayisi)))
        bas, bit = mantiksal_aralik(gun - timedelta(days=n - 1), gun, self.settings)
        katil, kosul = yoksay_kosulu(self.db.conn)
        satirlar = self.db.conn.execute(
            f"SELECT w.course_id, c.name, COUNT(*), SUM(e.soru), SUM(COALESCE(e.dogru, 0)), "
            f"SUM(CASE WHEN e.dogru IS NOT NULL THEN e.soru ELSE 0 END), SUM(COALESCE(w.net_seconds, 0)) "
            f"FROM oturum_sonuc_ek e JOIN work_sessions w ON w.id = e.session_id "
            f"LEFT JOIN courses c ON c.id = w.course_id{katil} "
            f"WHERE e.soru IS NOT NULL AND e.soru > 0 AND w.started_at >= ? AND w.started_at < ?{kosul} "
            f"GROUP BY w.course_id ORDER BY w.course_id", (bas, bit)).fetchall()
        sonuc = []
        for cid, ad, oturum, soru, dogru, dogrulu_soru, sn in satirlar:
            dk = int(sn or 0) // 60
            sonuc.append({"ders_id": cid, "ad": ad or "?", "oturum": int(oturum), "soru": int(soru or 0),
                          "dogru": int(dogru or 0),
                          "dogruluk_yuzde": int(round(100.0 * dogru / dogrulu_soru)) if dogrulu_soru else None,
                          "dk": dk, "saatte_soru": round(soru * 60.0 / dk, 1) if dk > 0 else None})
        return sonuc

    # ------------------------------------------------------------ 6. sinav profili + deneme
    def profil(self):
        sinav = str(self._ayar("profil.sinav", "yks"))
        alan = str(self._ayar("profil.ayt_alani", "yok"))
        return {"sinav": sinav if sinav in {k for k, _ in SINAVLAR} else "yks",
                "ayt_alani": alan if alan in {k for k, _ in AYT_ALANLARI} else "yok"}

    def profil_kaydet(self, sinav=None, ayt_alani=None):
        if sinav is not None and sinav not in {k for k, _ in SINAVLAR}:
            raise ValueError("Bilinmeyen sınav seçimi.")
        if ayt_alani is not None and ayt_alani not in {k for k, _ in AYT_ALANLARI}:
            raise ValueError("Bilinmeyen AYT alanı.")
        if self.settings is None:
            raise ValueError("Ayarlar yok.")
        if sinav is not None:
            self.settings.set("profil.sinav", sinav)
        if ayt_alani is not None:
            self.settings.set("profil.ayt_alani", ayt_alani)
        return self.profil()

    def deneme_dersleri(self, tur, ayt_alani=None):
        """Turun ders listesi [(ad, soru_sayisi)]. AYT icin alan (verilmezse profildeki; 'yok' ise sayisal)."""
        tur = str(tur).upper()
        if tur == "TYT":
            return list(TYT_DERSLERI)
        if tur == "AYT":
            alan = ayt_alani or self.profil()["ayt_alani"]
            return list(AYT_DERSLERI.get(alan, AYT_DERSLERI["sayisal"]))
        raise ValueError("Deneme türü TYT ya da AYT olmalı.")

    def deneme_ekle(self, tarih, tur, dersler, ad=None, ayt_alani=None):
        """dersler: {ders_adi: (dogru, yanlis)}. Bilinmeyen ders, negatif sayi ya da dogru+yanlis > soru -> ValueError.
        -> deneme ozeti (bkz. deneme)."""
        from core.ayar_dogrulama import tarih_dogrula
        t = tarih_dogrula(tarih.isoformat() if isinstance(tarih, date) else tarih, "Deneme tarihi")
        if not t:
            raise ValueError("Deneme tarihi gerekli.")
        tur = str(tur).upper()
        izinli = dict(self.deneme_dersleri(tur, ayt_alani))
        temiz = {}
        for ders, (d, y) in dict(dersler or {}).items():
            if ders not in izinli:
                raise ValueError(f"{ders}: bu deneme türünde böyle bir ders yok.")
            d = _sayi(d, 0, izinli[ders], f"{ders} doğru") or 0
            y = _sayi(y, 0, izinli[ders], f"{ders} yanlış") or 0
            if d + y > izinli[ders]:
                raise ValueError(f"{ders}: doğru + yanlış en fazla {izinli[ders]} olabilir.")
            temiz[ders] = (d, y)
        if not any(d or y for d, y in temiz.values()):
            raise ValueError("En az bir derste doğru ya da yanlış sayısı gir.")
        ad = (str(ad).strip()[:DENEME_AD_UZUNLUK] if ad else "") or None
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO deneme(tarih, tur, ad, olusturma_ts) VALUES(?,?,?,?)", (t, tur, ad, self._simdi()))
            did = cur.lastrowid
            cur.executemany("INSERT INTO deneme_ders(deneme_id, ders, dogru, yanlis) VALUES(?,?,?,?)",
                            [(did, k, d, y) for k, (d, y) in temiz.items()])
        return self.deneme(did)

    def deneme(self, deneme_id):
        r = self.db.fetch_one("SELECT * FROM deneme WHERE id=?", (int(deneme_id),))
        if not r:
            return None
        dersler = [{"ders": x["ders"], "dogru": int(x["dogru"]), "yanlis": int(x["yanlis"]),
                    "net": net_hesapla(x["dogru"], x["yanlis"])}
                   for x in self.db.fetch_all("SELECT ders, dogru, yanlis FROM deneme_ders WHERE deneme_id=?",
                                              (int(deneme_id),))]
        sira = {ad: i for i, (ad, _) in enumerate(TYT_DERSLERI + sum(AYT_DERSLERI.values(), ()))}
        dersler.sort(key=lambda x: sira.get(x["ders"], 999))
        return {"id": r["id"], "tarih": r["tarih"], "tur": r["tur"], "ad": r["ad"], "dersler": dersler,
                "toplam_net": round(sum(x["net"] for x in dersler), 2)}

    def denemeler(self, limit=20, tur=None):
        """En yeniden eskiye deneme ozetleri."""
        sql = "SELECT id FROM deneme" + (" WHERE tur=?" if tur else "") + " ORDER BY tarih DESC, id DESC LIMIT ?"
        p = ((str(tur).upper(),) if tur else ()) + (max(1, int(limit)),)
        return [self.deneme(r["id"]) for r in self.db.fetch_all(sql, p)]

    def deneme_sil(self, deneme_id):
        """Kullanicinin kendi girdigi denemeyi siler (yalniz deneme ve deneme_ders satirlari)."""
        with self.db.cursor() as cur:
            cur.execute("DELETE FROM deneme_ders WHERE deneme_id=?", (int(deneme_id),))
            cur.execute("DELETE FROM deneme WHERE id=?", (int(deneme_id),))

    def deneme_ozeti(self, n=5, adlarla=False):
        """Koc icin son n deneme: [{tarih, tur, toplam_net, dersler:[{ders, net, dogru, yanlis}]}] + tur bazinda
        degisim (son - onceki). Deneme adi serbest metindir: yalniz adlarla=True ise eklenir."""
        liste = self.denemeler(n)
        cikti = []
        for d in liste:
            x = {"tarih": d["tarih"], "tur": d["tur"], "toplam_net": d["toplam_net"],
                 "dersler": [{"ders": k["ders"], "net": k["net"], "dogru": k["dogru"], "yanlis": k["yanlis"]}
                             for k in d["dersler"]]}
            if adlarla and d.get("ad"):
                x["ad"] = d["ad"]
            cikti.append(x)
        degisim = {}
        for tur in DENEME_TURLERI:
            netler = [d["toplam_net"] for d in liste if d["tur"] == tur]
            if len(netler) >= 2:
                degisim[tur] = round(netler[0] - netler[1], 2)
        return {"son_denemeler": cikti, "net_degisimi": degisim}

    # ------------------------------------------------------------ koc / durum_api icin tek ozet
    def koc_ozeti(self, mevcut_hedef_dk=None, kisisel=False):
        """Sayilar ve ders adlari; serbest metin (deneme adi) yalniz kisisel=True ile."""
        def guvenli(fn, varsayilan=None):
            try:
                return fn()
            except Exception as e:                         # noqa: BLE001 - ozet bozulmasin
                _log.warning("[CalismaVerisi] %s okunamadi: %s", getattr(fn, '__name__', 'alan'), e, exc_info=True)
                return varsayilan
        oneri = guvenli(self.onerilen_hedef)
        return {"onerilen_hedef": oneri,
                "ihmal_edilen_dersler": guvenli(lambda: [{k: v for k, v in x.items() if k != "son_tarih"}
                                                         for x in self.ihmal_edilenler()], []),
                "ihmal_esigi_gun": self.ihmal_esigi(),
                "ders_performansi_30_gun": guvenli(self.ders_performansi, []),
                "sinav_profili": guvenli(self.profil),
                "denemeler": guvenli(lambda: self.deneme_ozeti(5, adlarla=kisisel)),
                "seriler": guvenli(lambda: self._seriler(kisisel), [])}

    def _seriler(self, kisisel):
        from services.seri_servisi import SeriServisi
        adlar = {c["id"]: c["name"] for c in self._dersler()}
        return SeriServisi(self.db, self.clock).koc_ozeti(kisisel=kisisel, ders_adi=adlar.get)
