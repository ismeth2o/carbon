"""Kapanis izi. Qt'siz.

Uygulama kapaninca (Cikis, Gorev Yoneticisi, cokme) PC engelleri de kalkar. Bunu engellemiyoruz, gorunur kiliyoruz:
- Acilista durum `temiz=False` yazilir; ~60 sn'de bir `son_canli` ve suren engeller (oyun / site / saatli / ders)
  guncellenir; normal cikista `temiz=True` ve cikis anindaki engeller yazilir.
- Sonraki acilista onceki kapanista engel suruyorsa (temiz ya da degil) kapali kalinan sure `kapanis_kaydi`na eklenir
  (en cok EN_FAZLA_KAYIT satir) ve suclamayan tek satirlik bir metin uretilir.
Tablolar: database/ekler/kapanis_izi.py. Koc'a baglanmaz (hassas alan, kullanici onayi gerekir).
"""
import json
import time
from datetime import datetime, timedelta

from core.gun import TR
from database.ekler.kapanis_izi import SEMA

EN_FAZLA_KAYIT = 50
CANLI_ARALIK_MS = 60000
NASIL_CIKIS = "cikis"
NASIL_BEKLENMEDIK = "beklenmedik"
ENGEL_TURLERI = ("oyun", "site", "saatli", "ders")
_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım",
          "Aralık")
# site_engeli neden kaynagi -> engel turu (model.KAYNAK_DERS / KAYNAK_TAKVIM; digerleri "site")
_SITE_KAYNAK = {"ders": "ders", "takvim": "saatli"}


def _engel_listesi(engeller):
    return sorted({str(e) for e in (engeller or ()) if str(e) in ENGEL_TURLERI})


def _json_liste(metin):
    try:
        v = json.loads(metin or "[]")
    except (TypeError, ValueError):
        return []
    return _engel_listesi(v if isinstance(v, list) else [])


class KapanisIzi:
    """db: database.db.Database (conn). saat: () -> epoch sn (testte sahte saat)."""

    def __init__(self, db, saat=None):
        self.db = db
        self.saat = saat or time.time
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA)
        self.db.conn.commit()

    def simdi(self):
        return int(self.saat())

    def _durum(self):
        return self.db.conn.execute(
            "SELECT temiz, acilis_an, son_canli, engeller FROM kapanis_izi_durum WHERE id = 1").fetchone()

    def _durum_yaz(self, temiz, acilis_an, son_canli, engeller):
        c = self.db.conn
        c.execute("INSERT INTO kapanis_izi_durum(id, temiz, acilis_an, son_canli, engeller) VALUES (1, ?, ?, ?, ?) "
                  "ON CONFLICT(id) DO UPDATE SET temiz = excluded.temiz, acilis_an = excluded.acilis_an, "
                  "son_canli = excluded.son_canli, engeller = excluded.engeller",
                  (1 if temiz else 0, int(acilis_an), int(son_canli), json.dumps(_engel_listesi(engeller))))
        c.commit()

    def acilis(self, engeller=()):
        """Onceki kapanisi degerlendirir, sonra bu calismayi baslatir (temiz=False). Donus: eklenen kayit | None."""
        simdi = self.simdi()
        onceki = self._durum()
        kayit = None
        if onceki is not None:
            temiz, _acilis, son_canli, eng = onceki
            eng = _json_liste(eng)
            if eng:
                kayit = {"kapanis_an": int(son_canli), "acilis_an": simdi,
                         "kapali_sn": max(0, simdi - int(son_canli)),   # saat geri alindiysa 0
                         "engeller": eng, "nasil": NASIL_CIKIS if temiz else NASIL_BEKLENMEDIK}
                self._kayit_ekle(kayit)
        self._durum_yaz(False, simdi, simdi, engeller)
        return kayit

    def canli(self, engeller=()):
        """~60 sn'de bir: uygulama calisiyor + suren engeller."""
        r = self._durum()
        acilis = r[1] if r is not None else self.simdi()
        self._durum_yaz(False, acilis, self.simdi(), engeller)

    def cikis(self, engeller=()):
        """Normal cikis: temiz=True; cikis anindaki engeller saklanir (engel surerken Cikis da iz birakir)."""
        r = self._durum()
        acilis = r[1] if r is not None else self.simdi()
        self._durum_yaz(True, acilis, self.simdi(), engeller)

    def _kayit_ekle(self, k):
        c = self.db.conn
        olusturma = datetime.fromtimestamp(k["acilis_an"], tz=TR).isoformat()
        c.execute("INSERT INTO kapanis_kaydi(kapanis_an, acilis_an, kapali_sn, engeller, nasil, olusturma) "
                  "VALUES (?, ?, ?, ?, ?, ?)",
                  (k["kapanis_an"], k["acilis_an"], k["kapali_sn"], json.dumps(k["engeller"]), k["nasil"], olusturma))
        c.execute("DELETE FROM kapanis_kaydi WHERE id NOT IN "
                  "(SELECT id FROM kapanis_kaydi ORDER BY id DESC LIMIT ?)", (EN_FAZLA_KAYIT,))
        c.commit()

    def kayitlar(self, limit=EN_FAZLA_KAYIT):
        """En yeni once: [{kapanis_an, acilis_an, kapali_sn, engeller, nasil}]."""
        satirlar = self.db.conn.execute(
            "SELECT kapanis_an, acilis_an, kapali_sn, engeller, nasil FROM kapanis_kaydi ORDER BY id DESC LIMIT ?",
            (int(limit),)).fetchall()
        return [{"kapanis_an": a, "acilis_an": b, "kapali_sn": s, "engeller": _json_liste(e), "nasil": n}
                for a, b, s, e, n in satirlar]


def sure_metni(sn):
    dk = int(sn) // 60
    if dk < 1:
        return "1 dk'dan az"
    if dk < 60:
        return f"{dk} dk"
    sa, dk = divmod(dk, 60)
    if sa < 24:
        return f"{sa} sa {dk} dk" if dk else f"{sa} sa"
    gun, sa = divmod(sa, 24)
    return f"{gun} gün {sa} sa" if sa else f"{gun} gün"


def gun_metni(an, simdi):
    """Takvim gunu +03'e gore (OS saat dilimi degisse de; uygulamanin tum zamanlari gibi)."""
    a = datetime.fromtimestamp(int(an), TR).date()
    b = datetime.fromtimestamp(int(simdi), TR).date()
    if a == b:
        return "bugün"
    if a == b - timedelta(days=1):
        return "dün"
    return f"{a.day} {_AYLAR[a.month - 1]}"


def kapanis_metni(kayit, simdi=None):
    """Suclamayan tek satir: "Uygulama engel sürerken kapandı (dün 21:40) ve 35 dk kapalı kaldı." """
    simdi = int(time.time()) if simdi is None else int(simdi)
    an = int(kayit["kapanis_an"])
    saat = datetime.fromtimestamp(an, TR).strftime("%H:%M")
    return (f"Uygulama engel sürerken kapandı ({gun_metni(an, simdi)} {saat}) ve "
            f"{sure_metni(kayit['kapali_sn'])} kapalı kaldı.")


def engelleri_topla(servis_al):
    """Suren PC engelleri. servis_al(ad) -> eklenti servisi | None (EklentiYukleyici.servisler.al).
    oyun_engelleyici: EngelDenetleyici (.motor.engel_aktif()); site_engeli: SiteEngelMotoru (.engel_aktif(),
    .nedenler()). Okunamayan engel atlanir (iz tutma uygulamayi bozmasin)."""
    sonuc = set()
    try:
        oyun = servis_al("oyun_engelleyici")
        motor = getattr(oyun, "motor", None)
        if motor is not None and motor.engel_aktif():
            sonuc.add("oyun")
    except Exception:                                # noqa: BLE001
        pass
    try:
        site = servis_al("site_engeli")
        if site is not None and site.engel_aktif():
            turler = {_SITE_KAYNAK.get(str(n.get("kaynak")), "site") for n in (site.nedenler() or ())}
            sonuc |= turler or {"site"}
    except Exception:                                # noqa: BLE001
        pass
    return sorted(sonuc)
