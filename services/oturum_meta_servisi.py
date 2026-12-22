"""P4: oturum basi niyet kaydi (oturum_meta). P5 oturum_sonu_kaydet'i doldurur.

Ayar `oturum.niyet_sor` (gunluk kullanim 2026-12-12, "Enter ile geç"): uc deger. Eski kayitli degerler anlamini korur:
True = "Sor (boş gelsin)", False = "Sorma"; yeni "dolu" = "Dolu gelsin" (yeni kurulumda varsayilan): pencere dersin son
niyetiyle (konu + eger-o zaman) dolu gelir, Enter tek basista baslatir. Niyet verisi her modda (Sorma haric) kaydedilir.
"""
from database.ekler.gun_ozeti import SEMA as _GUN_OZETI_SEMA
from database.ekler.oturum_meta import SEMA

from contextlib import nullcontext as _bos_baglam

NIYET_AYARI = "oturum.niyet_sor"
NIYET_SOR = "sor"
NIYET_SORMA = "sorma"
NIYET_DOLU = "dolu"
NIYET_SECENEKLERI = ((NIYET_DOLU, "Dolu gelsin (Enter ile başla)"), (NIYET_SOR, "Sor (boş gelsin)"),
                     (NIYET_SORMA, "Sorma"))
NIYET_VARSAYILAN = NIYET_DOLU


def niyet_modu(deger):
    """Ayar degeri -> "sor" | "sorma" | "dolu". Eski bool/metin degerler: False/"false"/"0"/"sorma" -> sorma;
    "dolu" -> dolu; tanimsiz (None) -> varsayilan (dolu); geri kalan her sey (True dahil) -> sor."""
    if deger is None:
        return NIYET_VARSAYILAN
    if deger is False:
        return NIYET_SORMA
    metin = str(deger).strip().lower()
    if metin in ("false", "0", NIYET_SORMA):
        return NIYET_SORMA
    if metin == NIYET_DOLU:
        return NIYET_DOLU
    return NIYET_SOR


def niyet_ayar_degeri(mod):
    """Ayarlar sayfasindan yazilacak deger: sor -> True, sorma -> False, dolu -> "dolu" (eski kod okuyabilsin)."""
    return {NIYET_SOR: True, NIYET_SORMA: False}.get(mod, NIYET_DOLU)


class OturumMetaServisi:
    def __init__(self, db, courses=None, clock=None, molalar=None):
        """molalar: BreakService; verilirse yoksay degisince oturumun mola odulu geri alinir / yeniden verilir."""
        self.db = db
        self.courses = courses
        self.clock = clock
        self.molalar = molalar
        self.tablo_hazirla()

    def tablo_hazirla(self):
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA, _GUN_OZETI_SEMA)
        self.db.conn.commit()

    def _simdi(self):
        if self.clock is not None:
            return self.clock.now_iso()
        from core.gun import tr_simdi_metin
        return tr_simdi_metin()

    def niyet_kaydet(self, session_id, konu=None, hedef_dk=None, eger_ise=None):
        """Oturum basi niyeti yazar; kayit varsa yalniz niyet alanlarini gunceller (sonuc alanlarina dokunmaz)."""
        konu = (konu or "").strip() or None
        eger_ise = (eger_ise or "").strip() or None
        hedef_dk = int(hedef_dk) if hedef_dk else None
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO oturum_meta(session_id, konu, hedef_dk, eger_ise, olusturma_ts) VALUES(?,?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET konu=excluded.konu, hedef_dk=excluded.hedef_dk, "
                "eger_ise=excluded.eger_ise",
                (int(session_id), konu, hedef_dk, eger_ise, self._simdi()))
        return self.get(session_id)

    def get(self, session_id):
        return self.db.fetch_one("SELECT * FROM oturum_meta WHERE session_id=?", (int(session_id),))

    def son_konular(self, ders_id, n=5):
        """Dersin son n farkli konusu (en yeni basta); yoksayilan ve bos konular alinmaz."""
        rows = self.db.fetch_all(
            "SELECT m.konu AS konu, MAX(m.session_id) AS son FROM oturum_meta m "
            "JOIN work_sessions w ON w.id = m.session_id "
            "WHERE w.course_id=? AND m.konu IS NOT NULL AND m.konu<>'' AND COALESCE(m.yoksay,0)=0 "
            "GROUP BY m.konu ORDER BY son DESC LIMIT ?", (ders_id, int(n)))
        return [r["konu"] for r in rows]

    def son_niyet(self, ders_id):
        """Dersin en son niyeti {konu, eger_ise} (yoksayilan oturumlar haric; ikisi de bossa None)."""
        r = self.db.fetch_one(
            "SELECT m.konu AS konu, m.eger_ise AS eger_ise FROM oturum_meta m "
            "JOIN work_sessions w ON w.id = m.session_id "
            "WHERE w.course_id=? AND COALESCE(m.yoksay,0)=0 "
            "AND ((m.konu IS NOT NULL AND m.konu<>'') OR (m.eger_ise IS NOT NULL AND m.eger_ise<>'')) "
            "ORDER BY m.session_id DESC LIMIT 1", (ders_id,))
        if not r:
            return None
        return {"konu": r["konu"] or "", "eger_ise": r["eger_ise"] or None}

    def ders_varsayilan_sure(self, ders_id, varsayilan=25):
        """Dersin ayarindaki calisma suresi (dk, tam sayi)."""
        try:
            ayar = self.courses.get_settings_at(ders_id)
            dk = int(round(float(ayar.get("work_minutes") or 0)))
            return dk if dk > 0 else varsayilan
        except Exception:
            return varsayilan

    SONUCLAR = ("bitti", "yarim", "takildim")

    def oturum_sonu_kaydet(self, session_id, odak_puani=None, sonuc=None, yoksay=None, not_metni=None):
        """P5: oturum sonu ozeti. None olan alanlara dokunmaz; kayit hic SILINMEZ.
        odak_puani 1-5'e sinirlanir; sonuc beklenen degerler SONUCLAR (bitti/yarim/takildim).
        not_metni ayri tabloya (oturum_notu) yazilir; bos metin mevcut notu silmez.
        yoksay=1 (yanlislikla basladi): oturum hicbir toplama girmez ve mola odulu bakiyeden geri alinir; yoksay=0 ile
        geri verilir. Hepsi tek islemde."""
        alanlar, deger = [], []
        if odak_puani is not None:
            alanlar.append("odak_puani=?"); deger.append(min(5, max(1, int(odak_puani))))
        if sonuc is not None:
            alanlar.append("sonuc=?"); deger.append(str(sonuc))
        if yoksay is not None:
            alanlar.append("yoksay=?"); deger.append(1 if yoksay else 0)
        not_metni = (not_metni or "").strip()[:300]
        islem = getattr(self.db, "islem", None)
        with (islem() if callable(islem) else _bos_baglam()):
            with self.db.cursor() as cur:
                cur.execute("INSERT OR IGNORE INTO oturum_meta(session_id, olusturma_ts) VALUES(?,?)",
                            (int(session_id), self._simdi()))
                if alanlar:
                    cur.execute("UPDATE oturum_meta SET " + ", ".join(alanlar) + " WHERE session_id=?",
                                (*deger, int(session_id)))
                if not_metni:
                    cur.execute("INSERT INTO oturum_notu(session_id, not_metni, olusturma_ts) VALUES(?,?,?) "
                                "ON CONFLICT(session_id) DO UPDATE SET not_metni=excluded.not_metni",
                                (int(session_id), not_metni, self._simdi()))
            if yoksay is not None and self.molalar is not None and hasattr(self.molalar, "oturum_odulunu_ayarla"):
                self.molalar.oturum_odulunu_ayarla(int(session_id), not yoksay)
        return self.get(session_id)

    def oturum_notu(self, session_id):
        r = self.db.fetch_one("SELECT not_metni FROM oturum_notu WHERE session_id=?", (int(session_id),))
        return r["not_metni"] if r else None
