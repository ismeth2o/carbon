"""Koc eklentisi: sohbet gecmisi (kullanici istegi 2026-12-03).

- Veri YALNIZ uygulamanin kendi veritabaninda, eklentinin `ek_koc_*` tablolarinda durur (baglam.ek_sema_kaydet /
  ek_satir_ekle / ek_satirlar / ek_satir_sil). Beyin'e yazilmaz, ayri dosya acilmaz.
- Koc (claude -p) bu veriyi OKUYAMAZ: derslik.db (ve -wal/-shm/-journal) koc_ayar.json deny kurallarinda; ayrica cwd
  `eklentiler/koc/calisma/` disindaki okumalar engelli (blockReadsOutsideWorkingDirectories). Koc gecmisi yalniz
  `--resume <session_id>` ile, Claude Code'un kendi oturum kaydindan gorur.
- Her mesaja o turun modu (dusuk/yuksek) ve kisisel not okuma izni yazilir. Devam ederken (--resume) kisisel izin
  daralmissa ya da daha once Dusuk modda gecen sohbet simdi Yuksek moddaysa devam_engeli() bunu soyler; sayfa o zaman
  --resume vermez, yeni oturum acar (eski oturum baglaminda kisisel icerik/izin disi veri tasinmasin).
- Sohbet basligi kullanicinin ilk mesajinin ilk 60 karakteridir (yalniz yerel listede gorunur).
- Silme gercek DELETE'tir (sohbet + mesajlari). Claude Code'un ~/.claude/projects altindaki kendi kaydini SILMEZ
  (sayfadaki Hakkinda metni bunu soyler).
"""
import re
from datetime import datetime

SEMA = """
CREATE TABLE IF NOT EXISTS ek_koc_sohbet(
    id INTEGER PRIMARY KEY,
    baslik TEXT,
    olusturma TEXT
);
CREATE TABLE IF NOT EXISTS ek_koc_mesaj(
    id INTEGER PRIMARY KEY,
    sohbet_id INTEGER NOT NULL,
    rol TEXT NOT NULL,
    metin TEXT NOT NULL,
    session_id TEXT,
    zaman TEXT,
    mod TEXT,
    kisisel INTEGER
);
"""
SOHBET, MESAJ = "ek_koc_sohbet", "ek_koc_mesaj"
ROLLER = ("kullanici", "koc")
BASLIK_UZUNLUK = 60
METIN_UZUNLUK = 20_000
EN_FAZLA_SOHBET = 200
EN_FAZLA_MESAJ = 2000
_SID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,63}")         # fullmatch ile: sondaki satir sonu kabul edilmez
MODLAR = ("dusuk", "yuksek")


def session_gecerli_mi(sid):
    """--resume'a verilecek kimlik: yalniz harf/rakam/-/_ (8-64); bayrak ya da yol gibi deger kabul edilmez."""
    return isinstance(sid, str) and _SID_RE.fullmatch(sid) is not None


def devam_engeli(onceki, mod, kisisel):
    """onceki: oturum_izni() sonucu. -> None (devam edilebilir) | "kisisel" (kisisel izin daraldi) | "mod" (Dusuk'te
    gecen oturum simdi Yuksek'te). Bilinmeyen eski kayit en genis izinle sayilir (temkinli)."""
    if onceki.get("kisisel", True) and not kisisel:
        return "kisisel"
    if onceki.get("dusuk", True) and mod == "yuksek":
        return "mod"
    return None


class SohbetGecmisi:
    def __init__(self, baglam, saat=None):
        """baglam: eklenti baglami (ek_sema_kaydet/ek_satir_ekle/ek_satirlar/ek_satir_sil)."""
        self.b = baglam
        self._saat = saat or (lambda: datetime.now().isoformat(timespec="seconds"))
        self.b.ek_sema_kaydet(SEMA)

    def yeni(self, ilk_mesaj):
        baslik = " ".join(str(ilk_mesaj or "").split())[:BASLIK_UZUNLUK] or "Sohbet"
        return self.b.ek_satir_ekle(SOHBET, {"baslik": baslik, "olusturma": self._saat()})

    def mesaj_ekle(self, sohbet_id, rol, metin, session_id=None, mod=None, kisisel=None):
        """mod: o turun modu (dusuk/yuksek), kisisel: o turda kisisel not okuma izni (bool). Bilinmiyorsa None."""
        if rol not in ROLLER or sohbet_id is None:
            raise ValueError("geçersiz mesaj")
        sid = session_id if session_gecerli_mi(session_id) else None
        return self.b.ek_satir_ekle(MESAJ, {"sohbet_id": int(sohbet_id), "rol": rol,
                                            "metin": str(metin)[:METIN_UZUNLUK], "session_id": sid,
                                            "zaman": self._saat(), "mod": mod if mod in MODLAR else None,
                                            "kisisel": None if kisisel is None else int(bool(kisisel))})

    def sohbetler(self):
        """En yeniden eskiye [{id, baslik, olusturma, mesaj_sayisi}] (mesaji olmayanlar dahil degil)."""
        sonuc = []
        for s in self.b.ek_satirlar(SOHBET, limit=EN_FAZLA_SOHBET):
            n = len(self.b.ek_satirlar(MESAJ, {"sohbet_id": s["id"]}, limit=EN_FAZLA_MESAJ))
            if n:
                sonuc.append({**s, "mesaj_sayisi": n})
        return sonuc

    def mesajlar(self, sohbet_id):
        """Eskiden yeniye [{rol, metin, session_id, zaman}]."""
        return list(reversed(self.b.ek_satirlar(MESAJ, {"sohbet_id": int(sohbet_id)}, limit=EN_FAZLA_MESAJ)))

    def son_session(self, sohbet_id):
        """Devam icin en son gecerli session_id (yoksa None)."""
        for m in reversed(self.mesajlar(sohbet_id)):
            if session_gecerli_mi(m.get("session_id")):
                return m["session_id"]
        return None

    def oturum_izni(self, sohbet_id):
        """Sohbetin koc turlarinda kullanilan en genis izin: {"dusuk": Dusuk modda tur var mi, "kisisel": kisisel izin
        acik tur var mi}. Bilgisi olmayan (None) tur her ikisini de True sayar. --resume tum sohbet baglamini tasidigi
        icin tum koc turlari birlikte degerlendirilir."""
        dusuk = kisisel = False
        for m in self.mesajlar(sohbet_id):
            if m.get("rol") != "koc":
                continue
            dusuk = dusuk or m.get("mod") != "yuksek"
            kisisel = kisisel or m.get("kisisel") is None or bool(m.get("kisisel"))
        return {"dusuk": dusuk, "kisisel": kisisel}

    def sil(self, sohbet_id):
        self.b.ek_satir_sil(MESAJ, {"sohbet_id": int(sohbet_id)})
        return self.b.ek_satir_sil(SOHBET, {"id": int(sohbet_id)})

    def tumunu_sil(self):
        self.b.ek_satir_sil(MESAJ, hepsi=True)
        return self.b.ek_satir_sil(SOHBET, hepsi=True)
