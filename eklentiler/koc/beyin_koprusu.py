"""Koc eklentisi: Beyin veri koprusu (PM karari 2).

Uygulama Beyin betiklerini CALISTIRMAZ. Gunluk ozet DUZ Markdown dosyasi olarak yalniz su klasore yazilir:
    <beyin_yol>/notes/ders-takip/YYYY-MM-DD.md            (visibility: internal)
    <beyin_yol>/notes/ders-takip/YYYY-MM-DD_kisisel.md    (visibility: private; yalniz kisisel not izni + ayari varsa)
Ayni ozet uygulama klasorunde de tutulur: <proje>/veri_aktarim/YYYY-MM-DD.md.

Gizlilik (guvenlik incelemesi A4):
- Dahili (internal) not YALNIZ sayilar, ders adlari/sureleri, hazir secenek etiketleri (oturum sonucu bitti/yarim/takildim)
  ve ruh hali icerir. Kullanicinin kendi yazdigi serbest metinler (oturum konusu, kapanis metinleri: ogrenilen/yarim/zor/
  yarin plani, gunluk not, oturum notlari) dahili nota ASLA girmez; yalniz `kisisel_notlar` izni + `beyin_kisisel_notlar`
  ayari acikken `_kisisel.md` (private) dosyasina yazilir.
- Beyin yolu dogrulamasi: yalniz icinde AGENTS.md ya da .obsidian bulunan bir klasor Beyin kasasi sayilir.

Guvenlik:
- Yalniz kendi dosya adi kalibini (tarih + istege bagli _kisisel) yazar; baska hicbir Beyin dosyasina dokunmaz.
- Var olan bir dosyanin ustune yalniz `generated_by: ders-takip-opus` basligi tasiyorsa (ya da kendi kayit listesindeyse)
  yazar; kullanicinin kendi dosyasi ezilmez.
- Yol kacisi ('..', mutlak/surucu ayiricisi) ve sembolik baglanti/kavsak (junction) kontrolu: notes/ders-takip yolundaki
  hicbir bilesen yonlendirme olamaz; cozulmus yol hedef klasorun disina cikarsa yazilmaz.
- Atomik yazim: ayni klasorde gecici dosya + os.replace.
- Beyin klasoru yoksa sessizce atlanir (klasoru OLUSTURMAZ).
Ayarlar (eklentiye ozel ad alani, baglam.ayarlar): beyin_aktarim (acik), beyin_yol (C:\\Beyin), beyin_kisisel_notlar (kapali).
"""
import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path

from . import gun_verisi

URETICI = "ders-takip-opus"
VARSAYILAN_YOL = r"C:\Beyin"
ALT_KLASOR = ("notes", "ders-takip")
DOSYA_KALIBI = re.compile(r"^\d{4}-\d{2}-\d{2}(_kisisel)?\.md$")
SITE_IZINLERI_DOSYASI = "site-izinleri.md"       # Koc Yuksek mod site kararlari (yalniz uygulama kodu yazar)
_SITE_RE = re.compile(r"^[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+$")
_TARIH_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$")
SITE_KARAR_ETIKETLERI = {"her_zaman": "izin (bir daha sorma)", "hayir": "hayır"}
PROJE_KOKU = Path(__file__).resolve().parents[2]
YEREL_KLASOR = PROJE_KOKU / "veri_aktarim"
HAZIR_SONUCLAR = {"bitti": "bitti", "yarim": "yarım", "takildim": "takıldım"}      # hazir secenek etiketleri
KASA_ISARETLERI = ("AGENTS.md", ".obsidian")


class BeyinYazmaHatasi(Exception):
    pass


def kasa_mi(yol):
    """Beyin kasasi dogrulamasi: klasor, icinde AGENTS.md ya da .obsidian varsa kasadir."""
    try:
        k = Path(str(yol))
        return k.is_dir() and ((k / "AGENTS.md").is_file() or (k / ".obsidian").is_dir())
    except OSError:
        return False


def _yonlendirme_mi(yol):
    """Sembolik baglanti ya da Windows kavsagi (reparse point) mi?"""
    try:
        if os.path.islink(yol):
            return True
        st = os.stat(yol, follow_symlinks=False)
        return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except FileNotFoundError:
        return False


def _acik(v):
    return v is True or str(v).strip().lower() in ("1", "true", "evet", "on", "acik")


def _tek_satir(metin):
    """Tek satir; resim (![..](..)) ve HTML etiketi (<img ...>) etkisizlesir: notu acan Obsidian disariya istek atmasin
    (Koc cevabi ya da telefondan gelen ders adi notun icerigini bir adrese tasiyamasin)."""
    s = re.sub(r"\s+", " ", str(metin)).strip()
    return re.sub(r"!(\s*)\[", r"!\1\\[", s).replace("<", "\\<")


# ---------------------------------------------------------------- Markdown
def _frontmatter(baslik, gizlilik):
    return ("---\nkind: fact\nproject: ders-takip\n"
            f"visibility: {gizlilik}\ntitle: {_tek_satir(baslik)}\ngenerated_by: {URETICI}\n---\n")


def _liste(satirlar):
    return [f"- {_tek_satir(s)}" for s in satirlar if _tek_satir(s)]


def ozet_markdown(v):
    """gun_verisi.topla() sonucu -> ic (internal) Markdown. Serbest metinler (konu, kapanis metinleri, notlar) BURADA YOK:
    yalniz sayilar, ders adlari, sureler, hazir secenek etiketleri ve ruh hali."""
    s = [_frontmatter(f"Ders takip günlük özeti {v['tarih']}", "internal"), f"# Günlük özet {v['tarih']}", ""]
    h = v.get("hedef")
    s.append("## Hedef")
    if h:
        s.append(f"- Hedef {h['hedef_dk']} dk, etkin (gerçekçi) hedef {h['etkin_dk']} dk, plan {h['plan_dk']} dk.")
        s.append(f"- Yapılan {h['yapilan_dk']} dk (%{h['yuzde']})" + ("; gün hedefi tuttu." if h.get("tamam") else "."))
    elif v.get("gun_hedefi_dk"):
        gh = int(v["gun_hedefi_dk"])
        s.append(f"- Günün hedefi {gh} dk.")
        s.append(f"- Yapılan {v['yapilan_dk']} dk" + ("; gün hedefi tuttu." if v["yapilan_dk"] >= gh else "."))
    else:
        s.append(f"- Yapılan {v['yapilan_dk']} dk (hedef bilgisi yalnız o günün kendisinde alınır).")
    ser = v.get("seri")
    if ser:
        s.append(f"- Seri: {ser['gun']} gün" + (" (bugün tuttu)" if ser.get("bugun_tuttu") else "") + ".")
    s += ["", "## Yapılan", f"- Toplam {v['yapilan_dk']} dk, {v['oturum_sayisi']} oturum"
          + (f", {v['blok_sayisi']} blok" if v.get("blok_sayisi") is not None else "") + "."]
    if v.get("odak_ort") is not None:
        s.append(f"- Odak puanı ortalaması: {v['odak_ort']}")
    sonuclar = {}
    for o in v.get("oturumlar", []):
        etiket = HAZIR_SONUCLAR.get(o.get("sonuc") or "")
        if etiket:
            sonuclar[etiket] = sonuclar.get(etiket, 0) + 1
    if sonuclar:
        s.append("- Oturum sonuçları: " + ", ".join(f"{n} {e}" for e, n in sonuclar.items()) + ".")
    s += ["", "## Ders tablosu"]
    if v["dersler"]:
        s += ["| Ders | Süre (dk) | Oturum |", "|---|---:|---:|"]
        s += [f"| {_tek_satir(d['ders']).replace('|', '/')} | {d['dk']} | {d['oturum']} |" for d in v["dersler"]]
    else:
        s.append("- Bu gün kayıtlı çalışma yok.")
    m, c = v["mola"], v["ceza"]
    s += ["", "## Mola ve ceza",
          f"- Mola: {m['adet']} kez, {m['dk']} dk; ihtiyaç molası: {m['ihtiyac_adet']} kez, {m['ihtiyac_dk']} dk.",
          f"- Aşım cezası: {c['adet']} kayıt, {c['dk']} dk."]
    k = v.get("kapanis")
    if k:
        s += ["", "## Gün kapanışı"]
        if k.get("ruh_hali") is not None:
            s.append(f"- Ruh hali: {k['ruh_hali']}/5")
        sayilar = k.get("sayilar") or {}
        for baslik, anahtar in (("Bitti", "bitti"), ("Yarım kaldı", "yarim"), ("Zor geldi", "zor"),
                                ("Yarın ilk iş", "yarin_ilk_is")):
            if sayilar.get(anahtar):
                s.append(f"- {baslik}: {int(sayilar[anahtar])} madde (ayrıntı kişisel notlarda)")
        if k.get("yarin_hedef_dk"):
            s.append(f"- Yarın için küçük hedef: {k['yarin_hedef_dk']} dk")
    return "\n".join(s).rstrip() + "\n"


def site_izinleri_markdown(kayitlar):
    """Koc site kararlari -> Markdown (internal). Yalniz gecerli alan adi, bilinen karar ve ISO tarih yazilir."""
    temiz = [k for k in kayitlar or [] if isinstance(k, dict) and _SITE_RE.match(str(k.get("site") or ""))
             and k.get("karar") in SITE_KARAR_ETIKETLERI and _TARIH_RE.match(str(k.get("tarih") or ""))]
    izinli = sorted({k["site"] for k in temiz if k["karar"] == "her_zaman"})
    s = [_frontmatter("Koç site izinleri", "internal"), "# Koç site izinleri", "",
         "Bu dosyayı ders takip uygulaması yazar; Koç (yapay zekâ) değiştiremez. Liste uygulamadaki "
         "Ayarlar > Koç bölümünden yönetilir.", "", "## Bir daha sorulmayan siteler"]
    s += [f"- {x}" for x in izinli] or ["- (yok)"]
    s += ["", "## Kararlar", "| Tarih | Site | Karar |", "|---|---|---|"]
    s += [f"| {k['tarih']} | {k['site']} | {SITE_KARAR_ETIKETLERI[k['karar']]} |" for k in temiz]
    return "\n".join(s) + "\n"


def kisisel_markdown(v):
    """Kullanicinin kendi yazdigi serbest metinler (private). Yalniz kisisel_notlar izniyle API bunlari verir."""
    n = v.get("notlar") or {}
    k = v.get("kapanis") or {}
    s = [_frontmatter(f"Ders takip kişisel notlar {v['tarih']}", "private"), f"# Kişisel notlar {v['tarih']}", ""]
    konular = [o for o in v.get("oturumlar", []) if o.get("konu")]
    s += ["## Oturum konuları"] + ([f"- {_tek_satir(o['ders'])}: {_tek_satir(o['konu'])}, {o['dk']} dk" for o in konular]
                                    or ["- (yok)"])
    s += ["", "## Gün kapanışı metinleri"]
    bos = True
    for baslik, anahtar in (("Bitti", "bitti"), ("Yarım kaldı", "yarim"), ("Zor geldi", "zor"),
                            ("Yarın ilk iş", "yarin_ilk_is")):
        if k.get(anahtar):
            bos = False
            s.append(f"- {baslik}:")
            s += ["  " + x for x in _liste(k[anahtar])]
    if bos:
        s.append("- (yok)")
    s += ["", "## Günün notu"] + (_liste(n.get("genel", [])) or ["- (yok)"])
    s += ["", "## Oturum notları"] + (_liste(n.get("oturum_notlari", [])) or ["- (yok)"])
    return "\n".join(s) + "\n"


# ---------------------------------------------------------------- guvenli yazim
def _atomik_yaz(hedef, icerik):
    hedef = Path(hedef)
    gecici = hedef.with_name(f".{hedef.name}.{os.getpid()}.tmp")
    try:
        with open(gecici, "w", encoding="utf-8", newline="\n") as f:
            f.write(icerik)
        os.replace(gecici, hedef)
    finally:
        try:
            if gecici.exists():
                gecici.unlink()
        except OSError:
            pass


def hedef_klasoru(beyin_yolu, olustur=True):
    """<Beyin>/notes/ders-takip (cozulmus). Beyin yoksa None. Beyin kasasi degilse (AGENTS.md/.obsidian yok), yonlendirme
    ya da kacis varsa BeyinYazmaHatasi."""
    kok = Path(str(beyin_yolu))
    if not kok.is_dir():
        return None
    if not kasa_mi(kok):
        raise BeyinYazmaHatasi("Bu klasör bir Beyin kasası gibi görünmüyor (içinde AGENTS.md ya da .obsidian yok)")
    gercek = kok.resolve()
    yol = gercek
    for parca in ALT_KLASOR:
        yol = yol / parca
        if _yonlendirme_mi(yol):
            raise BeyinYazmaHatasi(f"{parca} bir sembolik bağlantı/kavşak; yazılmadı")
        if not yol.exists():
            if not olustur:
                return None
            yol.mkdir()
    if gercek not in yol.resolve().parents or not yol.is_dir():
        raise BeyinYazmaHatasi("hedef klasör Beyin dışına çıkıyor")
    return yol.resolve()


def _kendi_dosyamiz_mi(yol, kayit_yollari):
    if str(yol) in kayit_yollari:
        return True
    try:
        with open(yol, "r", encoding="utf-8", errors="replace") as f:
            bas = f.read(600)
    except OSError:
        return False
    return bas.startswith("---") and f"generated_by: {URETICI}" in bas.split("---", 2)[1]


class BeyinKoprusu:
    def __init__(self, durum_api, ayar, yerel_klasor=None):
        """durum_api: izinli DurumAPI (veri yalniz buradan; kisisel metinler izinsiz gelmez). ayar: (anahtar, varsayilan)
        -> deger (eklentiye ozel ad alani: beyin_aktarim, beyin_yol, beyin_kisisel_notlar)."""
        self.durum_api = durum_api
        self.kisisel_izni = bool(durum_api.izin_var("kisisel_notlar"))
        self.beyin_izni = bool(durum_api.izin_var("beyin_yazma"))          # onaysiz Beyin'e hicbir sey yazilmaz
        self.yerel = Path(yerel_klasor) if yerel_klasor is not None else YEREL_KLASOR
        self._ayar = ayar
        self._son_kapanis = None
        self.son_sonuc = None

    # ---- ayarlar
    def aktarim_acik(self):
        return _acik(self._ayar("beyin_aktarim", True))

    def beyin_yolu(self):
        return str(self._ayar("beyin_yol", VARSAYILAN_YOL) or VARSAYILAN_YOL)

    def kisisel_acik(self):
        return self.kisisel_izni and _acik(self._ayar("beyin_kisisel_notlar", False))

    # ---- yazilan dosya listesi
    def _liste_yolu(self):
        return self.yerel / "beyin_yazilanlar.json"

    def yazilanlar(self):
        try:
            v = json.loads(self._liste_yolu().read_text(encoding="utf-8"))
            return [d for d in v.get("dosyalar", []) if isinstance(d, dict) and d.get("yol")]
        except (OSError, ValueError, AttributeError):
            return []

    def _listeye_ekle(self, yol):
        kayit = {d["yol"]: d for d in self.yazilanlar()}
        kayit[str(yol)] = {"yol": str(yol), "zaman": datetime.now().isoformat(timespec="seconds")}
        self.yerel.mkdir(parents=True, exist_ok=True)
        _atomik_yaz(self._liste_yolu(), json.dumps({"dosyalar": list(kayit.values())}, ensure_ascii=False, indent=1))

    # ---- ana islem
    def aktar(self, gun=None, neden="elle"):
        """Gunun ozetini yazar. Donus: {durum, yazilan: [yol], neden/hata}. durum: yazildi | kapali | beyin_yok | hata."""
        if not self.aktarim_acik():
            return self._bitir({"durum": "kapali", "yazilan": [], "mesaj": "Beyin aktarımı kapalı."})
        try:
            v = gun_verisi.topla(self.durum_api, gun)
        except Exception as e:                  # noqa: BLE001
            return self._bitir({"durum": "hata", "yazilan": [], "mesaj": f"Özet hazırlanamadı: {e}"})
        tarih = v["tarih"]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", tarih):
            return self._bitir({"durum": "hata", "yazilan": [], "mesaj": "Geçersiz tarih."})
        ic = ozet_markdown(v)
        yazilan, hatalar = [], []
        try:                                    # uygulama klasorundeki kopya
            self.yerel.mkdir(parents=True, exist_ok=True)
            _atomik_yaz(self.yerel / f"{tarih}.md", ic)
            yazilan.append(str(self.yerel / f"{tarih}.md"))
        except OSError as e:
            hatalar.append(f"Yerel kopya yazılamadı: {e}")
        try:
            klasor = hedef_klasoru(self.beyin_yolu()) if self.beyin_izni else False
            if klasor is False:
                durum = "izin_yok"
            elif klasor is None:
                durum = "beyin_yok"
            else:
                durum = "yazildi"
                self._beyin_yaz(klasor, f"{tarih}.md", ic, yazilan)
                if self.kisisel_acik():
                    self._beyin_yaz(klasor, f"{tarih}_kisisel.md", kisisel_markdown(v), yazilan)
        except (BeyinYazmaHatasi, OSError) as e:
            durum = "hata"
            hatalar.append(str(e))
        return self._bitir({"durum": durum, "yazilan": yazilan, "hatalar": hatalar, "neden": neden, "tarih": tarih,
                            "mesaj": self._mesaj(durum, hatalar, tarih)})

    def site_izinlerini_yaz(self, kayitlar):
        """Koc site kararlarini <Beyin>/notes/ders-takip/site-izinleri.md dosyasina yazar (ayni korumalar: izin,
        kasa dogrulamasi, yonlendirme/kacis, yalniz kendi dosyamiz). Donus: {durum, mesaj}."""
        if not self.beyin_izni:
            return {"durum": "izin_yok", "mesaj": "Beyin'e yazma izni yok; yalnız uygulamada tutuldu."}
        try:
            klasor = hedef_klasoru(self.beyin_yolu())
            if klasor is None:
                return {"durum": "beyin_yok", "mesaj": "Beyin klasörü bulunamadı; yalnız uygulamada tutuldu."}
            yazilan = []
            self._beyin_yaz(klasor, SITE_IZINLERI_DOSYASI, site_izinleri_markdown(kayitlar), yazilan)
            return {"durum": "yazildi", "mesaj": "Site izinleri Beyin'e yazıldı.", "yazilan": yazilan}
        except (BeyinYazmaHatasi, OSError) as e:
            return {"durum": "hata", "mesaj": f"Site izinleri Beyin'e yazılamadı: {e}"}

    def _beyin_yaz(self, klasor, ad, icerik, yazilan):
        if not (DOSYA_KALIBI.fullmatch(ad) or ad == SITE_IZINLERI_DOSYASI):
            raise BeyinYazmaHatasi(f"izin verilmeyen dosya adı: {ad}")
        hedef = klasor / ad
        if hedef.parent != klasor or _yonlendirme_mi(hedef):
            raise BeyinYazmaHatasi(f"{ad} yönlendirme içeriyor; yazılmadı")
        if hedef.exists() and not _kendi_dosyamiz_mi(hedef, {d["yol"] for d in self.yazilanlar()}):
            raise BeyinYazmaHatasi(f"{ad} bu uygulamaya ait değil; üstüne yazılmadı")
        _atomik_yaz(hedef, icerik)
        self._listeye_ekle(hedef)
        yazilan.append(str(hedef))

    @staticmethod
    def _mesaj(durum, hatalar, tarih):
        if durum == "yazildi" and not hatalar:
            return f"{tarih} özeti Beyin'e aktarıldı."
        if durum == "beyin_yok":
            return "Beyin klasörü bulunamadı; yalnız uygulama klasöründe tutuldu."
        if durum == "izin_yok":
            return "Beyin'e yazma izni verilmedi; yalnız uygulama klasöründe tutuldu."
        return "Aktarım tamamlanamadı: " + "; ".join(hatalar) if hatalar else "Aktarım tamamlanamadı."

    def _bitir(self, sonuc):
        self.son_sonuc = sonuc
        return sonuc

    # ---- kapanis yoklamasi
    def kapanis_izini_hatirla(self):
        """Acilista: mevcut kapanis kaydini 'goruldu' say (yeniden yazma tetiklenmesin)."""
        self._son_kapanis = gun_verisi.son_kapanis_izi(self.durum_api)

    def kapanis_denetle(self):
        """Yeni bir gun kapanisi yapildiysa o gunun ozetini yazar; donus: sonuc ya da None."""
        iz = gun_verisi.son_kapanis_izi(self.durum_api)
        if iz is None or iz == self._son_kapanis:
            return None
        self._son_kapanis = iz
        return self.aktar(gun=iz[0], neden="kapanis")
