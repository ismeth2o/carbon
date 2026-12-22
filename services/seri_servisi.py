"""Koc onerileri Paket B (2026-12-03): derse bagli program / video serisi takibi (Qt'siz).

Seri: ad, istege bagli link, birim ('gun' | 'video'), toplam, baslangic, son tamamlanan. Oturum bitince "Gün N bitti mi?"
tek tikla isaretlenir (son_tamamlanan + 1). Ilerleme (14/20) ve siradaki video basligi koca veri olarak gider; ad ve link
serbest metindir: koca yalniz `kisisel_notlar` izniyle.

YouTube oynatma listesi: link verilirse basliklar ve sayi GENEL RSS beslemesinden cekilir
(https://www.youtube.com/feeds/videos.xml?playlist_id=<ID>). Kurallar (altyazi.py deseni):
- Yalniz urllib; istek URL'si dogrulanmis liste kimliginden kurulur (kullanicinin metninden degil); yalniz https ve
  www.youtube.com; yonlendirme yalniz YouTube'a; 6 sn zaman asimi; 2 MB boyut siniri; DOCTYPE/ENTITY iceren XML reddedilir.
- API anahtari yok. Besleme en fazla son ~15 videoyu verir: sayi kesin degilse kullanici toplami elle duzeltir.
- Hata olursa istisna disari cikmaz: {"durum": "hata", "mesaj"} doner; elle giris yeterli.
"""
import re
import urllib.error
import urllib.request
from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit
from xml.etree import ElementTree

from database.ekler.calisma_verisi import SEMA
from core.gun import tr_simdi_metin

BIRIMLER = (("gun", "Gün"), ("video", "Video"))
AD_UZUNLUK = 80
LINK_UZUNLUK = 300
BASLIK_UZUNLUK = 120
TOPLAM_UST = 1000
EN_FAZLA_OGE = 200

ISTEK_ZAMAN_ASIMI_SN = 6
MAX_BAYT = 2_000_000
YOUTUBE_HOSTLARI = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"})
ISTEK_HOSTLARI = frozenset({"www.youtube.com", "youtube.com"})
_LISTE_RE = re.compile(r"[A-Za-z0-9_-]{10,64}")          # fullmatch ile
_VIDEO_RE = re.compile(r"[A-Za-z0-9_-]{11}")                # fullmatch ile
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"


class ListeHatasi(Exception):
    pass


def _tek_satir(metin, n):
    return " ".join(str(metin or "").split())[:n]


# ---------------------------------------------------------------- oynatma listesi
def liste_kimligi(url):
    """YouTube oynatma listesi linki -> liste kimligi ya da None (yalniz http/https, YouTube alan adlari, @ yok)."""
    try:
        p = urlsplit(str(url or "").strip())
        p.port
    except (ValueError, TypeError):
        return None
    if p.scheme.lower() not in ("http", "https") or "@" in p.netloc:
        return None
    if (p.hostname or "").lower().rstrip(".") not in YOUTUBE_HOSTLARI:
        return None
    aday = (parse_qs(p.query).get("list") or [None])[0]
    return aday if aday and _LISTE_RE.fullmatch(aday) else None


def besleme_adresi(kimlik):
    if not kimlik or not _LISTE_RE.fullmatch(kimlik):
        raise ListeHatasi("geçersiz liste kimliği")
    return "https://www.youtube.com/feeds/videos.xml?" + urlencode({"playlist_id": kimlik})


class _YalnizYoutube(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urlsplit(newurl)
        if p.scheme != "https" or (p.hostname or "").lower() not in ISTEK_HOSTLARI:
            raise urllib.error.HTTPError(newurl, code, "YouTube dışına yönlendirme reddedildi", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def varsayilan_getir(url, zaman_asimi=ISTEK_ZAMAN_ASIMI_SN, en_fazla=MAX_BAYT):
    p = urlsplit(url)
    if p.scheme != "https" or (p.hostname or "").lower() not in ISTEK_HOSTLARI:
        raise ListeHatasi("izin verilmeyen adres")
    istek = urllib.request.Request(url, headers={"User-Agent": "DersTakip/1.0", "Accept": "application/atom+xml"})
    with urllib.request.build_opener(_YalnizYoutube()).open(istek, timeout=zaman_asimi) as y:
        govde = y.read(en_fazla + 1)
    if len(govde) > en_fazla:
        raise ListeHatasi("yanıt çok büyük")
    return govde


_KODLAMA_RE = re.compile(r"""\s*<\?xml[^>]*?encoding\s*=\s*["']([^"']*)["']""", re.I)


def besleme_ayristir(govde):
    """Atom XML -> {"baslik", "videolar": [{"baslik", "video_id"}]} (eskiden yeniye). DOCTYPE/ENTITY reddedilir.
    Bayt govde ZORUNLU olarak UTF-8 cozulur (BOM kabul); cozulemeyen ya da XML bildiriminde UTF-8 disi kodlama soyleyen
    govde reddedilir (UTF-16 vb. ile DOCTYPE/ENTITY denetiminin atlatilmasi engellenir). Ayristiriciya hep UTF-8 gider."""
    if isinstance(govde, bytes):
        try:
            govde = govde.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ListeHatasi("besleme UTF-8 değil")
    if not isinstance(govde, str) or "\x00" in govde:      # NUL: XML'de gecersiz (BOM'suz UTF-16 belirtisi)
        raise ListeHatasi("besleme UTF-8 değil")
    bildirim = _KODLAMA_RE.match(govde)
    if bildirim and bildirim.group(1).lower().replace("_", "-") not in ("utf-8", "utf8"):
        raise ListeHatasi("besleme UTF-8 değil")
    if "<!doctype" in govde[:4096].lower() or "<!entity" in govde.lower():
        raise ListeHatasi("beklenmeyen XML")
    metin = govde.encode("utf-8")
    try:
        kok = ElementTree.fromstring(metin)
    except ElementTree.ParseError:
        raise ListeHatasi("besleme okunamadı")
    videolar = []
    for e in kok.findall(f"{ATOM}entry")[:EN_FAZLA_OGE]:
        vid = (e.findtext(f"{YT}videoId") or "").strip()
        videolar.append({"baslik": _tek_satir(e.findtext(f"{ATOM}title"), BASLIK_UZUNLUK),
                         "video_id": vid if _VIDEO_RE.fullmatch(vid) else None})
    videolar.reverse()                                  # besleme yeniden eskiye; seri sirasi eskiden yeniye
    return {"baslik": _tek_satir(kok.findtext(f"{ATOM}title"), AD_UZUNLUK), "videolar": videolar}


def listeyi_cek(url, getir=None):
    """-> {"durum": "tamam", "baslik", "videolar", "sayi"} | {"durum": "hata", "mesaj"}. Istisna firlatmaz."""
    kimlik = liste_kimligi(url)
    if kimlik is None:
        return {"durum": "hata", "mesaj": "Bu bir YouTube oynatma listesi linki gibi görünmüyor; bilgileri elle girebilirsin."}
    try:
        veri = besleme_ayristir((getir or varsayilan_getir)(besleme_adresi(kimlik)))
    except Exception:                                   # noqa: BLE001 - ag/XML hatasi: elle giris
        return {"durum": "hata", "mesaj": "Liste bilgileri alınamadı; sayıyı ve adı elle girebilirsin."}
    if not veri["videolar"]:
        return {"durum": "hata", "mesaj": "Listede video bulunamadı; bilgileri elle girebilirsin."}
    return {"durum": "tamam", "baslik": veri["baslik"], "videolar": veri["videolar"], "sayi": len(veri["videolar"])}


# ---------------------------------------------------------------- seri kaydi
class SeriServisi:
    def __init__(self, db, clock=None):
        self.db = db
        self.clock = clock
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, SEMA)
        self.db.conn.commit()

    @classmethod
    def servislerden(cls, services):
        return cls(services.db, getattr(services, "clock", None))

    def _simdi(self):
        if self.clock is not None:
            return self.clock.now_iso()
        return tr_simdi_metin()

    def ekle(self, ad, toplam, ders_id=None, link=None, birim="gun", baslangic=None, son_tamamlanan=0, videolar=()):
        ad = _tek_satir(ad, AD_UZUNLUK)
        if not ad:
            raise ValueError("Seri adı gerekli.")
        if birim not in dict(BIRIMLER):
            raise ValueError("Birim gün ya da video olmalı.")
        try:
            toplam, son = int(toplam), int(son_tamamlanan or 0)
        except (TypeError, ValueError):
            raise ValueError("Toplam ve tamamlanan sayı olmalı.")
        if not 1 <= toplam <= TOPLAM_UST:
            raise ValueError(f"Toplam 1 ile {TOPLAM_UST} arasında olmalı.")
        if not 0 <= son <= toplam:
            raise ValueError("Tamamlanan sayısı toplamı aşamaz.")
        link = (str(link).strip()[:LINK_UZUNLUK] or None) if link else None
        if link and not re.match(r"^https?://", link, re.IGNORECASE):
            raise ValueError("Link http ya da https ile başlamalı.")
        bas = baslangic.isoformat() if isinstance(baslangic, date) else (str(baslangic)[:10] if baslangic else None)
        if bas:
            date.fromisoformat(bas)
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO ders_serisi(ders_id, ad, link, birim, toplam, baslangic, son_tamamlanan, "
                        "olusturma_ts) VALUES(?,?,?,?,?,?,?,?)",
                        (ders_id, ad, link, birim, toplam, bas, son, self._simdi()))
            sid = cur.lastrowid
            cur.executemany("INSERT INTO ders_serisi_oge(seri_id, sira, baslik, video_id) VALUES(?,?,?,?)",
                            [(sid, i + 1, _tek_satir(v.get("baslik"), BASLIK_UZUNLUK), v.get("video_id"))
                             for i, v in enumerate(list(videolar)[:EN_FAZLA_OGE])])
        return self.seri(sid)

    def seri(self, seri_id):
        r = self.db.fetch_one("SELECT * FROM ders_serisi WHERE id=?", (int(seri_id),))
        if not r:
            return None
        r["sonraki"] = None
        if r["son_tamamlanan"] < r["toplam"]:
            o = self.db.fetch_one("SELECT baslik FROM ders_serisi_oge WHERE seri_id=? AND sira=?",
                                  (r["id"], r["son_tamamlanan"] + 1))
            r["sonraki"] = o["baslik"] if o else None
        r["bitti"] = r["son_tamamlanan"] >= r["toplam"]
        return r

    def seriler(self, ders_id=None, yalniz_aktif=True):
        sql, p = "SELECT id FROM ders_serisi WHERE 1=1", []
        if yalniz_aktif:
            sql += " AND aktif=1"
        if ders_id is not None:
            sql += " AND ders_id=?"
            p.append(int(ders_id))
        return [self.seri(r["id"]) for r in self.db.fetch_all(sql + " ORDER BY id", p)]

    def ilerleme_metni(self, s):
        birim = "Gün" if s["birim"] == "gun" else "Video"
        return f"{s['ad']}: {birim} {s['son_tamamlanan']}/{s['toplam']}"

    def soru_metni(self, s):
        n = s["son_tamamlanan"] + 1
        return f"{s['ad']}: {'Gün' if s['birim'] == 'gun' else 'Video'} {n} bitti mi?"

    def tamamla(self, seri_id):
        """Siradaki gunu/videoyu tamamlandi isaretler (toplami asmaz). -> guncel seri."""
        with self.db.cursor() as cur:
            cur.execute("UPDATE ders_serisi SET son_tamamlanan = MIN(toplam, son_tamamlanan + 1), son_tamamlama_ts=? "
                        "WHERE id=? AND aktif=1", (self._simdi(), int(seri_id)))
        return self.seri(seri_id)

    def geri_al(self, seri_id):
        with self.db.cursor() as cur:
            cur.execute("UPDATE ders_serisi SET son_tamamlanan = MAX(0, son_tamamlanan - 1) WHERE id=?", (int(seri_id),))
        return self.seri(seri_id)

    def arsivle(self, seri_id):
        """Listeden kaldirir (aktif=0); kayit silinmez."""
        with self.db.cursor() as cur:
            cur.execute("UPDATE ders_serisi SET aktif=0 WHERE id=?", (int(seri_id),))

    def koc_ozeti(self, kisisel=False, ders_adi=None):
        """[{ders, birim, tamamlanan, toplam, baslangic, (ad, link, sonraki_video: yalniz kisisel)}]. ders_adi(id) -> ad.
        sonraki_video YouTube'dan gelen dis metindir (oynatma listesi basligi); yalniz kisisel=True ile verilir."""
        sonuc = []
        for s in self.seriler():
            x = {"ders": ders_adi(s["ders_id"]) if ders_adi and s["ders_id"] else None, "birim": s["birim"],
                 "tamamlanan": s["son_tamamlanan"], "toplam": s["toplam"], "baslangic": s["baslangic"]}
            if kisisel:
                x["ad"], x["link"], x["sonraki_video"] = s["ad"], s["link"], s["sonraki"]
            sonuc.append(x)
        return sonuc
