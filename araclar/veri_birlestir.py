"""Iki derslik.db'yi birlestirir: CIKTI = KOPYA'nin tam kopyasi + ANA'da olup KOPYA'da olmayan kullanici kayitlari.

Kullanim:  python araclar/veri_birlestir.py ANA KOPYA CIKTI [--ayrilma 2026-12-04T00:11:57+03:00]

Kurallar
- ANA ve KOPYA yalniz `?mode=ro` ile acilir; hicbirine yazilmaz. CIKTI var olan bir dosya olamaz (uzerine yazilmaz).
  CIKTI once `CIKTI.yarim` adiyla sqlite3 yedekleme API'siyle KOPYA'dan kopyalanir (WAL icindekiler dahil), is bitince
  yeniden adlandirilir: yarida kalan calisma CIKTI adinda yarim bir dosya birakmaz.
- Eslestirme id ile DEGIL icerikle (tablo basina dogal anahtar, KURALLAR) yapilir. Anahtari KOPYA'da olan ANA satiri
  eklenmez (icerik farkliysa KOPYA kazanir, "cakisma" sayilir). Yeni satirlara yeni id verilir; yabanci anahtarlar
  (timeline_events.session_id, oturum_meta.session_id, ders_id/course_id ...) yeni id'lere eslenir.
- Ayrilma ani: verilmezse her iki DB'de de bulunan (eslesen) olay satirlarinin en gec zamani. ANA'da bu andan ONCEKI ama
  KOPYA'da olmayan satir KOPYA'da sonradan silinmis sayilir ve geri getirilmez (rapora yazilir).
- Ayarlar (app_settings) ve anlik durum (aktif_durum) yalniz KOPYA'dan.
- Yalniz artan taniklar (saat_yuksek_su): anahtar basina iki taraftan buyuk deger (guvenlik G11-3).
- Turetilmis tablolar: debts 'deficit:<gun>' ve seri_kaydi, ANA'dan eklenen calismanin ilk mantiksal gunu ve sonrasi icin
  CIKTI'dan silinir; uygulama acilista yeniden hesaplar (DebtService.carry_over_missing, son 7 gun;
  HedefServisi.seri_ozeti). ANA'nin deficit/baslangic satirlari alinmaz. hedef_gecmisi o gunun hedef fotografidir
  (yeniden hesaplanmaz): yalniz KOPYA'da olmayan tarihler eklenir. gun_ozeti / hafta_ozeti kullanici kaydidir: eksik
  tarih eklenir, cakismada KOPYA kalir.
- KURALLAR'da olmayan tablo birlestirilmez; fark sayisi uyari olarak yazilir.
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KOPYA_KALIR = "kopya"          # yalniz KOPYA (ayar/anlik durum)
TURETILMIS = "turetilmis"      # uygulama yeniden hesaplar
EKLE = "ekle"                  # dogal anahtarla eksikleri ekle
EN_BUYUK = "en_buyuk"          # anahtar basina iki taraftan BUYUK deger (yalniz artan taniklar; guvenlik G11-3)
ATLA = "atla"

# tablo -> kural. anahtar: dogal anahtar kolonlari; zaman: ayrilma filtresi kolonu; fk: kolon -> ust tablo
KURALLAR = {
    "app_settings": {"tur": KOPYA_KALIR},
    "aktif_durum": {"tur": KOPYA_KALIR},
    "sqlite_sequence": {"tur": ATLA},
    "seri_kaydi": {"tur": TURETILMIS},
    "courses": {"tur": EKLE, "anahtar": ("name",)},
    "course_settings": {"tur": EKLE, "anahtar": ("course_id", "effective_from"), "fk": {"course_id": "courses"}},
    "work_sessions": {"tur": EKLE, "anahtar": ("course_id", "started_at"), "zaman": "started_at",
                      "fk": {"course_id": "courses"}},
    "timeline_events": {"tur": EKLE, "anahtar": ("session_id", "start_ts", "event_type"), "zaman": "start_ts",
                        "fk": {"session_id": "work_sessions", "course_id": "courses"}},
    "break_movements": {"tur": EKLE, "anahtar": ("ts", "reason", "amount_seconds"), "zaman": "ts",
                        "fk": {"course_id": "courses"}},
    "camera_events": {"tur": EKLE, "anahtar": ("ts", "event_type", "message"), "zaman": "ts",
                      "fk": {"course_id": "courses"}},
    "notifications": {"tur": EKLE, "anahtar": ("notif_type", "created_at", "title"), "zaman": "created_at"},
    "oturum_meta": {"tur": EKLE, "anahtar": ("session_id",), "zaman": "olusturma_ts",
                    "fk": {"session_id": "work_sessions"}},
    "oturum_notu": {"tur": EKLE, "anahtar": ("session_id",), "zaman": "olusturma_ts",
                    "fk": {"session_id": "work_sessions"}},
    "oturum_sonuc_ek": {"tur": EKLE, "anahtar": ("session_id",), "zaman": "olusturma_ts",
                        "fk": {"session_id": "work_sessions"}},
    "ek_oyun_engelleyici_oyun_engel_kaydi": {"tur": EKLE, "anahtar": ("zaman", "exe", "pid", "eylem"), "zaman": "zaman"},
    "daily_notes": {"tur": EKLE, "anahtar": ("date",), "zaman": "updated_at"},
    "daily_tasks": {"tur": EKLE, "anahtar": ("log_date", "title", "created_at"), "zaman": "created_at",
                    "fk": {"subject_id": "courses"}},
    "gun_ozeti": {"tur": EKLE, "anahtar": ("tarih",), "zaman": "olusturma_ts"},
    "hafta_ozeti": {"tur": EKLE, "anahtar": ("hafta_baslangic",), "zaman": "ts"},
    "hedef_gecmisi": {"tur": EKLE, "anahtar": ("tarih",)},
    "hedef_elle_gun": {"tur": EKLE, "anahtar": ("tarih",)},
    "need_breaks": {"tur": EKLE, "anahtar": ("ts", "course_id"), "zaman": "ts", "fk": {"course_id": "courses"}},
    "penalties": {"tur": EKLE, "anahtar": ("course_id", "created_at", "ts", "seconds", "reason"), "zaman": "created_at",
                  "fk": {"course_id": "courses"}},
    "debts": {"tur": EKLE, "anahtar": ("course_id", "reason", "created_at"), "zaman": "created_at",
              "fk": {"course_id": "courses"}},
    "activities": {"tur": EKLE, "anahtar": ("course_id", "started_at", "name"), "zaman": "started_at",
                   "fk": {"course_id": "courses"}},
    "notes": {"tur": EKLE, "anahtar": ("course_id", "title", "created_at"), "zaman": "created_at",
              "fk": {"course_id": "courses"}},
    "schedules": {"tur": EKLE, "anahtar": ("course_id", "day_of_week", "start_time", "end_time"),
                  "fk": {"course_id": "courses"}},
    "program_sablon": {"tur": EKLE, "anahtar": ("gecerli_baslangic", "gun", "ders_id"), "zaman": "olusturma_zamani",
                       "fk": {"ders_id": "courses"}},
    "program_istisna": {"tur": EKLE, "anahtar": ("tarih", "ders_id"), "zaman": "zaman", "fk": {"ders_id": "courses"}},
    "program_iptal": {"tur": EKLE, "anahtar": ("tarih",), "zaman": "zaman"},
    # grup: bir gunun bir surumu (tum bloklari) tek parca; KOPYA'da o surum varsa ANA'nin satirlari karistirilmaz
    # (yoksa iki surumun bloklari birlesip cakisan saatler olusurdu).
    "planli_saat": {"tur": EKLE, "anahtar": ("gecerli_baslangic", "gun", "baslangic"), "zaman": "olusturma_zamani",
                    "fk": {"ders_id": "courses"}, "grup": ("gecerli_baslangic", "gun")},
    # saatli engel (2026-12-12): surumler bir butun; KOPYA'da takvim varsa ANA'nin surumleri karistirilmaz
    # (iki takvimin surumleri birlesirse ertelenmis bir azaltma erkene cekilebilir ya da tersi).
    "takvim_engel": {"tur": EKLE, "anahtar": ("kapsam", "gecerli_baslangic"), "zaman": "olusturma_zamani",
                     "grup": ("kapsam",)},
    # saatli engel acil hakki (Asama 3): kullanilan gunler iki taraftan da eklenir (hak yalniz azalir). Ayrilma
    # filtresi YOK (guvenlik G08): kullanici acil kaydini silemez; ayrilmadan once gorunen ANA kaydi "KOPYA'da
    # silinmis" sayilip atlanirsa o gunun hakki geri gelirdi (or. kopya alinirken suren oturumun ended_at'i ayrilmayi
    # acil kullanimindan sonraya iter). Eski kayit eklense de zarari yok (servis 400 kayitta budar).
    "takvim_acil": {"tur": EKLE, "anahtar": ("kapsam", "gun")},
    # saat yuksek su: yalniz artan tanik; KOPYA'nin (eski) degeri ANA'nin gordugu en gec ani geri
    # almasin (guvenlik G11-3: yoksa saat geri + yeniden acilis + kaldirma bugunku pencereyi yine bitirirdi)
    "saat_yuksek_su": {"tur": EN_BUYUK, "anahtar": "anahtar", "deger": "deger"},
    # kapanis izi: durum anlik (KOPYA kalir); engel surerken kapanma kayitlari eklenir
    "kapanis_izi_durum": {"tur": KOPYA_KALIR},
    "kapanis_kaydi": {"tur": EKLE, "anahtar": ("kapanis_an", "acilis_an"), "zaman": "olusturma"},
    "calendar_events": {"tur": EKLE, "anahtar": ("title", "event_date", "start_time")},
    "calendar_notes": {"tur": EKLE, "anahtar": ("note_date", "content"), "zaman": "updated_at"},
    "calendar_todos": {"tur": EKLE, "anahtar": ("todo_date", "title")},
    "deneme": {"tur": EKLE, "anahtar": ("tarih", "tur", "ad", "olusturma_ts"), "zaman": "olusturma_ts"},
    "deneme_ders": {"tur": EKLE, "anahtar": ("deneme_id", "ders"), "fk": {"deneme_id": "deneme"}},
    "ders_serisi": {"tur": EKLE, "anahtar": ("ad", "olusturma_ts"), "zaman": "olusturma_ts", "fk": {"ders_id": "courses"}},
    "ders_serisi_oge": {"tur": EKLE, "anahtar": ("seri_id", "sira"), "fk": {"seri_id": "ders_serisi"}},
    "ek_koc_sohbet": {"tur": EKLE, "anahtar": ("olusturma", "baslik"), "zaman": "olusturma"},
    "ek_koc_mesaj": {"tur": EKLE, "anahtar": ("sohbet_id", "zaman", "rol", "metin"), "zaman": "zaman",
                     "fk": {"sohbet_id": "ek_koc_sohbet"}},
}
# ust tablolar once islenir (id eslemesi cocuklardan once hazir olmali)
SIRA = ("courses", "work_sessions", "deneme", "ders_serisi", "ek_koc_sohbet")

# Ayrilma anini bulmak icin bakilan olay tablolari (her iki DB'de eslesen satirlarin en gec zamani)
AYRILMA_KAYNAKLARI = (("work_sessions", ("started_at", "ended_at")), ("timeline_events", ("start_ts", "end_ts")),
                      ("break_movements", ("ts",)), ("camera_events", ("ts",)), ("notifications", ("created_at",)))
TURETILMIS_BORC_ONEK = ("deficit:", "baslangic:")
YEREL = timezone(timedelta(hours=3))     # core/gun.py YEREL_OFFSET ile ayni


class BirlestirmeHatasi(Exception):
    pass


# ---------------------------------------------------------------- yardimcilar
def zaman_coz(deger):
    """Metin zaman damgasi -> aware datetime | None.
    '...+03:00' oldugu gibi; 'YYYY-MM-DD HH:MM:SS' (sqlite datetime('now')) UTC; 'YYYY-MM-DDTHH:MM:SS' yerel;
    'YYYY-MM-DD' yerel gece yarisi."""
    if deger is None:
        return None
    s = str(deger).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        return dt
    if len(s) > 10 and s[10] == " ":
        return dt.replace(tzinfo=timezone.utc)
    return dt.replace(tzinfo=YEREL)


def _ro(yol):
    yol = Path(yol)
    if not yol.is_file():
        raise BirlestirmeHatasi(f"Veritabani bulunamadi: {yol}")
    # as_uri `#`, `?`, `%` karakterlerini kodlar; f"file:{yol}" kesilip yanlis yerde bos DB acar (09-B4)
    return sqlite3.connect(yol.resolve().as_uri() + "?mode=ro", uri=True)


def _ozet(conn):
    """{tablo: satir sayisi} (kopya dogrulamasi icin)."""
    return {t: conn.execute(f"SELECT COUNT(*) FROM {_q(t)}").fetchone()[0] for t in _tablolar(conn)}


def _tablolar(conn):
    return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]


def _kolonlar(conn, tablo):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{tablo}")')]


def _id_kolonu(conn, tablo):
    """Tek kolonlu INTEGER PRIMARY KEY (rowid takma adi) ise kolon adi, yoksa None."""
    pk = [(r[1], (r[2] or "").upper()) for r in conn.execute(f'PRAGMA table_info("{tablo}")') if r[5]]
    if len(pk) == 1 and pk[0][1] == "INTEGER":
        return pk[0][0]
    return None


def _q(ad):
    return '"' + ad.replace('"', '""') + '"'


def _ayar(conn, anahtar, varsayilan):
    try:
        r = conn.execute("SELECT value FROM app_settings WHERE key=?", (anahtar,)).fetchone()
    except sqlite3.Error:
        return varsayilan
    if not r or r[0] is None:
        return varsayilan
    try:
        return json.loads(r[0])
    except (TypeError, ValueError):
        return r[0]


def mantiksal_gun(ts, gun_saati):
    """core/gun.ts_mantiksal_gun ile ayni: metindeki yerel saat - gun_saati."""
    try:
        dt = datetime.fromisoformat(str(ts))
    except (TypeError, ValueError):
        return None
    return (dt.replace(tzinfo=None) - timedelta(hours=gun_saati)).date()


# ---------------------------------------------------------------- birlestirme
class _Birlestirici:
    def __init__(self, ana, cikti, ayrilma):
        self.ana = ana
        self.out = cikti
        self.ayrilma = ayrilma
        self.esleme = {}          # tablo -> {ana_id: cikti_id}
        self.yeni_idler = {}      # tablo -> {ana_id} (bu calismada eklenen ust satirlar)
        self.rapor = {}
        self._ana_id_onbellek = {}

    def _ana_idler(self, tablo):
        if tablo not in self._ana_id_onbellek:
            idk = _id_kolonu(self.ana, tablo) if tablo in _tablolar(self.ana) else None
            self._ana_id_onbellek[tablo] = (
                {r[0] for r in self.ana.execute(f"SELECT {_q(idk)} FROM {_q(tablo)}")} if idk else set())
        return self._ana_id_onbellek[tablo]

    def _satirlar(self, conn, tablo, kolonlar):
        return conn.execute(f"SELECT {', '.join(_q(c) for c in kolonlar)} FROM {_q(tablo)}").fetchall()

    def _esle_fk(self, kural, satir):
        """FK kolonlarini CIKTI id'lerine cevirir. -> (yeni_satir, eksik_ust, ust_yeni_mi)"""
        satir = dict(satir)
        eksik, yeni_ust = [], False
        for kol, ust in (kural.get("fk") or {}).items():
            v = satir.get(kol)
            if v is None or kol not in satir:
                continue
            harita = self.esleme.get(ust, {})
            if v in harita:
                satir[kol] = harita[v]
                yeni_ust = yeni_ust or v in self.yeni_idler.get(ust, set())
            elif ust == "courses" and v == 0:
                continue                       # break_movements.course_id = 0: ders degil, genel mola defteri
            elif not isinstance(v, int) or isinstance(v, bool):
                continue                       # id degil (or. eski kamera surumunden camera_events.course_id'de mesaj): oldugu gibi
            elif v not in self._ana_idler(ust):
                continue                       # ANA'da da ustu yok (silinmis ders): yetim deger oldugu gibi kalir
            else:
                eksik.append(f"{kol}={v}")
        return satir, eksik, yeni_ust

    def tablo(self, tablo, kural):
        r = {"eklenen": 0, "eslesen": 0, "cakisma": 0, "silinmis_sayildi": 0, "ustu_yok": 0}
        self.rapor[tablo] = r
        kol_a = _kolonlar(self.ana, tablo)
        kol_o = _kolonlar(self.out, tablo)
        ortak = [c for c in kol_a if c in kol_o]
        idk = _id_kolonu(self.out, tablo)
        if idk in kural["anahtar"] or idk in (kural.get("fk") or {}):
            idk = None                                         # PK veri tasir (or. oturum_meta.session_id): id gibi degil
        anahtar = [c for c in kural["anahtar"] if c in ortak]
        if len(anahtar) != len(kural["anahtar"]):
            raise BirlestirmeHatasi(f"{tablo}: anahtar kolonlari eksik ({kural['anahtar']})")
        veri_kol = [c for c in ortak if c != idk]
        fk = kural.get("fk") or {}
        # CIKTI'daki (KOPYA) anahtarlar -> (id, tum satir)
        okunan = veri_kol + ([idk] if idk else [])
        mevcut = {}
        for row in self._satirlar(self.out, tablo, okunan):
            d = dict(zip(okunan, row))
            mevcut.setdefault(tuple(d[c] for c in anahtar), d)
        self.esleme.setdefault(tablo, {})
        self.yeni_idler.setdefault(tablo, set())
        grup = [c for c in kural.get("grup") or () if c in ortak]
        kopya_gruplari = {tuple(d[c] for c in grup) for d in mevcut.values()} if grup else set()
        zaman_kol = kural.get("zaman") if kural.get("zaman") in ortak else None
        okunan_a = veri_kol + ([idk] if idk else [])
        for row in self._satirlar(self.ana, tablo, okunan_a):
            d = dict(zip(okunan_a, row))
            ana_id = d.pop(idk) if idk else None
            if tablo == "debts" and str(d.get("reason") or "").startswith(TURETILMIS_BORC_ONEK):
                continue                                       # turetilmis borc: uygulama yeniden hesaplar
            d, eksik, yeni_ust = self._esle_fk(kural, d)
            if eksik:
                r["ustu_yok"] += 1
                continue
            k = tuple(d[c] for c in anahtar)
            if k in mevcut:
                r["eslesen"] += 1
                m = mevcut[k]
                if any(m.get(c) != d.get(c) for c in veri_kol):
                    r["cakisma"] += 1                          # KOPYA kazanir
                if idk:
                    self.esleme[tablo][ana_id] = m[idk]
                continue
            if grup and tuple(d[c] for c in grup) in kopya_gruplari:
                r["cakisma"] += 1                              # ayni surum KOPYA'da var: KOPYA kazanir (butun olarak)
                continue
            if self.ayrilma is not None and zaman_kol and not yeni_ust:
                z = zaman_coz(d.get(zaman_kol))
                if z is not None and z < self.ayrilma:
                    r["silinmis_sayildi"] += 1                 # KOPYA'da sonradan silinmis: geri getirilmez
                    continue
            kolonlar = list(d)
            cur = self.out.execute(
                f"INSERT INTO {_q(tablo)} ({', '.join(_q(c) for c in kolonlar)}) VALUES ({', '.join('?' * len(kolonlar))})",
                [d[c] for c in kolonlar])
            r["eklenen"] += 1
            mevcut[k] = dict(d, **({idk: cur.lastrowid} if idk else {}))
            if idk:
                self.esleme[tablo][ana_id] = cur.lastrowid
                self.yeni_idler[tablo].add(ana_id)
        return r


    def en_buyuk(self, tablo, kural):
        """Anahtar basina iki taraftan buyuk tamsayi deger (ANA'nin degeri buyukse satir onunla yazilir)."""
        r = {"eklenen": 0, "eslesen": 0, "buyutulen": 0, "gecersiz": 0}
        self.rapor[tablo] = r
        ak, dk = kural["anahtar"], kural["deger"]
        kol_a = _kolonlar(self.ana, tablo)
        ortak = [c for c in kol_a if c in _kolonlar(self.out, tablo)]
        if ak not in ortak or dk not in ortak:
            raise BirlestirmeHatasi(f"{tablo}: kolonlar eksik ({ak}, {dk})")
        mevcut = {}
        for a, d in self._satirlar(self.out, tablo, [ak, dk]):
            mevcut[a] = d
        for row in self._satirlar(self.ana, tablo, ortak):
            d = dict(zip(ortak, row))
            v = d[dk]
            if not isinstance(v, int) or isinstance(v, bool):
                r["gecersiz"] += 1
                continue
            m = mevcut.get(d[ak])
            if d[ak] in mevcut and isinstance(m, int) and not isinstance(m, bool) and m >= v:
                r["eslesen"] += 1
                continue
            if d[ak] in mevcut:
                self.out.execute(f"DELETE FROM {_q(tablo)} WHERE {_q(ak)} = ?", (d[ak],))
                r["buyutulen"] += 1
            else:
                r["eklenen"] += 1
            self.out.execute(f"INSERT INTO {_q(tablo)} ({', '.join(_q(c) for c in ortak)}) VALUES "
                             f"({', '.join('?' * len(ortak))})", [d[c] for c in ortak])
            mevcut[d[ak]] = v
        return r


def ayrilma_bul(ana, kopya):
    """Iki DB'de de bulunan (icerikce eslesen) olay satirlarinin en gec zamani; yoksa None."""
    en_gec = None
    for tablo, zaman_kollari in AYRILMA_KAYNAKLARI:
        if tablo not in _tablolar(ana) or tablo not in _tablolar(kopya):
            continue
        kural = KURALLAR[tablo]
        anahtar = list(kural["anahtar"])
        if "session_id" in anahtar:                     # id'ler DB'ler arasinda farkli: zamanla eslestir
            anahtar.remove("session_id")
        kol = anahtar + [c for c in zaman_kollari if c not in anahtar]
        a = {tuple(r[:len(anahtar)]): r[len(anahtar):] for r in ana.execute(
            f"SELECT {', '.join(_q(c) for c in kol)} FROM {_q(tablo)}")}
        for r in kopya.execute(f"SELECT {', '.join(_q(c) for c in kol)} FROM {_q(tablo)}"):
            k = tuple(r[:len(anahtar)])
            if k not in a:
                continue
            for z in list(a[k]) + list(r[len(anahtar):]) + list(k):
                t = zaman_coz(z) if isinstance(z, str) and len(z) >= 19 else None
                if t is not None and (en_gec is None or t > en_gec):
                    en_gec = t
    return en_gec


def _turetilmisleri_temizle(out, eklenen_oturumlar, rapor):
    """ANA'dan eklenen calismanin ilk mantiksal gunu ve sonrasi icin borc (deficit) ve seri kayitlarini siler;
    uygulama acilista yeniden hesaplar."""
    gun_saati = _ayar(out, "general.day_start_hour", 4)
    try:
        gun_saati = min(23, max(0, int(gun_saati)))
    except (TypeError, ValueError):
        gun_saati = 4
    gunler = [g for g in (mantiksal_gun(ts, gun_saati) for ts in eklenen_oturumlar) if g is not None]
    sonuc = {"ilk_gun": None, "silinen_borc": 0, "silinen_seri": 0}
    rapor["_turetilmis"] = sonuc
    if not gunler:
        return
    ilk = min(gunler)
    sonuc["ilk_gun"] = ilk.isoformat()
    silinecek = [rid for rid, reason in out.execute("SELECT id, reason FROM debts WHERE reason LIKE 'deficit:%'")
                 if str(reason)[len("deficit:"):][:10] >= ilk.isoformat()]
    out.executemany("DELETE FROM debts WHERE id=?", [(i,) for i in silinecek])
    sonuc["silinen_borc"] = len(silinecek)
    if "seri_kaydi" in _tablolar(out):
        sonuc["silinen_seri"] = out.execute("DELETE FROM seri_kaydi WHERE tarih >= ?", (ilk.isoformat(),)).rowcount


def _ayni_dosya(a, b):
    try:
        return Path(a).exists() and Path(b).exists() and os.path.samefile(a, b)
    except OSError:
        return False


def birlestir(ana_yol, kopya_yol, cikti_yol, ayrilma=None):
    """CIKTI'yi uretir. -> rapor sozlugu. ANA/KOPYA'ya yazmaz; CIKTI varsa hata verir."""
    ana_yol, kopya_yol, cikti_yol = Path(ana_yol), Path(kopya_yol), Path(cikti_yol)
    if cikti_yol.exists():
        raise BirlestirmeHatasi(f"CIKTI zaten var, uzerine yazilmaz: {cikti_yol}")
    yarim = cikti_yol.with_name(cikti_yol.name + ".yarim")
    if yarim.exists():
        raise BirlestirmeHatasi(f"Onceki yarim calisma dosyasi var, once onu kaldirin: {yarim}")
    for kaynak in (ana_yol, kopya_yol):
        if cikti_yol.resolve() == kaynak.resolve() or _ayni_dosya(cikti_yol, kaynak):
            raise BirlestirmeHatasi("CIKTI, ANA ya da KOPYA ile ayni dosya olamaz")
    if _ayni_dosya(ana_yol, kopya_yol) or ana_yol.resolve() == kopya_yol.resolve():
        raise BirlestirmeHatasi("ANA ve KOPYA ayni dosya")
    cikti_yol.parent.mkdir(parents=True, exist_ok=True)

    ana = _ro(ana_yol)
    kopya = _ro(kopya_yol)
    try:
        if ayrilma is None:
            ayrilma = ayrilma_bul(ana, kopya)
        elif isinstance(ayrilma, str):
            ayrilma = zaman_coz(ayrilma)
            if ayrilma is None:
                raise BirlestirmeHatasi("--ayrilma okunamadi (ornek: 2026-12-04T00:11:57+03:00)")
        out = sqlite3.connect(str(yarim))
        try:
            kopya.backup(out)
            if _ozet(kopya) != _ozet(out):
                raise BirlestirmeHatasi("KOPYA'nin kopyasi kaynakla uyusmuyor (tablo/satir sayisi)")
        finally:
            out.close()
    except BaseException:
        ana.close()
        try:
            yarim.unlink()                                     # bu calismanin olusturdugu yarim dosya
        except OSError:
            pass
        raise
    finally:
        kopya.close()

    out = sqlite3.connect(str(yarim), isolation_level=None)
    rapor = {"ayrilma": ayrilma.isoformat() if ayrilma else None, "tablolar": {}, "uyarilar": []}
    try:
        out.execute("PRAGMA foreign_keys = OFF")
        out.execute("BEGIN")
        tablolar_a = _tablolar(ana)
        tablolar_o = set(_tablolar(out))
        b = _Birlestirici(ana, out, ayrilma)
        sirali = [t for t in SIRA if t in tablolar_a] + [t for t in tablolar_a if t not in SIRA]
        for t in sirali:
            kural = KURALLAR.get(t)
            if t not in tablolar_o:
                rapor["uyarilar"].append(f"{t}: KOPYA'da yok, birlestirilmedi")
                continue
            if kural is None:
                n_a = ana.execute(f"SELECT COUNT(*) FROM {_q(t)}").fetchone()[0]
                n_o = out.execute(f"SELECT COUNT(*) FROM {_q(t)}").fetchone()[0]
                rapor["uyarilar"].append(f"{t}: kurali yok, birlestirilmedi (ANA {n_a} / KOPYA {n_o} satir)")
                continue
            if kural["tur"] == EN_BUYUK:
                b.en_buyuk(t, kural)
                continue
            if kural["tur"] != EKLE:
                rapor["tablolar"][t] = {"politika": kural["tur"]}
                continue
            b.tablo(t, kural)
        rapor["tablolar"].update(b.rapor)
        yeni_idler = [b.esleme["work_sessions"][a] for a in b.yeni_idler.get("work_sessions", ())]
        yeni_oturum = [out.execute("SELECT started_at FROM work_sessions WHERE id=?", (i,)).fetchone()[0]
                       for i in yeni_idler]
        _turetilmisleri_temizle(out, yeni_oturum, rapor)
        out.execute("COMMIT")
        sonuc = out.execute("PRAGMA integrity_check").fetchone()[0]
        fk_hatalari = out.execute("PRAGMA foreign_key_check").fetchall()
        rapor["integrity_check"] = sonuc
        rapor["foreign_key_check"] = len(fk_hatalari)
        if sonuc != "ok":
            raise BirlestirmeHatasi(f"integrity_check: {sonuc}")
        out.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except Exception:
        try:
            out.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        out.close()
        ana.close()
        try:
            yarim.unlink()                                     # bu calismanin olusturdugu yarim dosya
        except OSError:
            pass
        raise
    out.close()
    ana.close()
    os.replace(yarim, cikti_yol)
    rapor["cikti"] = str(cikti_yol)
    return rapor


def _ozet_yaz(rapor):
    print(f"Ayrilma ani: {rapor['ayrilma']}")
    for t, r in sorted(rapor["tablolar"].items()):
        if "politika" in r:
            print(f"  {t:38} {r['politika']}")
        elif any(r.values()):
            print(f"  {t:38} eklenen={r['eklenen']} eslesen={r['eslesen']} cakisma(KOPYA kaldi)={r['cakisma']} "
                  f"silinmis_sayildi={r['silinmis_sayildi']} ustu_yok={r['ustu_yok']}")
    t = rapor.get("_turetilmis") or {}
    if t.get("ilk_gun"):
        print(f"Turetilmis: {t['ilk_gun']} ve sonrasi icin {t['silinen_borc']} borc (deficit) + {t['silinen_seri']} seri "
              "satiri silindi; uygulama acilista yeniden hesaplar.")
    for u in rapor["uyarilar"]:
        print("UYARI:", u)
    print(f"integrity_check={rapor['integrity_check']} foreign_key_check hata={rapor['foreign_key_check']}")
    print("CIKTI:", rapor["cikti"])


def main(argv=None):
    p = argparse.ArgumentParser(description="ANA'daki yeni kullanici kayitlarini KOPYA'nin ustune ekleyip CIKTI uretir.")
    p.add_argument("ana")
    p.add_argument("kopya")
    p.add_argument("cikti")
    p.add_argument("--ayrilma", help="ayrilma ani (ISO); verilmezse otomatik bulunur")
    p.add_argument("--json", action="store_true", help="raporu JSON olarak yaz")
    a = p.parse_args(argv)
    try:
        rapor = birlestir(a.ana, a.kopya, a.cikti, a.ayrilma)
    except BirlestirmeHatasi as e:
        print("HATA:", e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(rapor, ensure_ascii=False, indent=2))
    else:
        _ozet_yaz(rapor)
    return 0


if __name__ == "__main__":
    sys.exit(main())
