"""Telefon olay kaydi (tur 7, 06-B1 kokunun PC tarafi). Qt'siz; protokole ve telefona dokunmaz.

Telefonda "Verileri temizle" / kaldir-kur engeli sessizce siler ve PC bunu gormez. Saglik nabzi protokole
eklenene dek PC'nin kendi gorebildigi iki iz tutulur:
- yeniden_eslesti: daha once eslesmis bir PC'de eslestirme yeniden onaylandi (telefonun uygulama verisi silinmis
  ya da uygulama yeniden kurulmus olabilir).
- sessiz: ders ya da saatli engel surerken telefondan ESIK_SN'den (20 dk) uzun esitleme gelmedi. Aralik acik kalir;
  esitleme gelince ya da engel bitince kapanir.
- engel_kirildi: telefon engel etkinken kirildigini bildirdi (POST /v2/engel-olaylari; engel_olaylari.py):
  "bugün · Telefonda engel 14:05'te kapandı (VPN kesildi)." Telefon saatine dayanir; cok eski / gelecekteki an gosterilmez.
Metinler notr (Asama 3 fikir 6, prototip dili: "Telefon 18:10–18:35 bağlantısızdı; engel telefonda sürdü."): telefon
evde olmayabilir; suclama yok. Kayitlar eklenti ayarinda (eklenti.telefon_esitleme.olaylar),
en cok EN_FAZLA olay. Koc'a baglanmaz (hassas alan).
"""
import json
import time
from datetime import datetime, timedelta

from core.gun import TR

AYAR_OLAYLAR = "olaylar"
AYAR_ESLESME_GORULDU = "eslesme_goruldu"
EN_FAZLA = 20
ESIK_SN = 20 * 60
YENIDEN_ESLESTI = "yeniden_eslesti"
SESSIZ = "sessiz"
ENGEL_KIRILDI = "engel_kirildi"
# Telefonun bildirdigi kirilma turu -> kart metni (notr, suclamasiz; "kim yapti" denmez)
ENGEL_OLAY_METNI = {"zorla_durdurma": "uygulama durduruldu", "vpn_kesildi": "VPN kesildi",
                    "ozel_dns": "Özel DNS açıldı", "vpn_izni_yok": "VPN izni kalktı"}
ENGEL_GOSTERIM_GERI_SN = 62 * 86400                # telefon defteri 60 gun saklar
ENGEL_GOSTERIM_ILERI_SN = 600                      # telefon saati biraz ileride olabilir
NEDEN_DERS, NEDEN_SAATLI = "ders", "saatli"
_NEDEN_METNI = {NEDEN_DERS: "ders", NEDEN_SAATLI: "saatli engel"}
_TZ = TR                                         # PC yerel saat dilimi (tek kaynak: core/gun.py)
_AYLAR = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
M_YENIDEN = "Telefon yeniden eşleşti — uygulama verisi silinmiş ya da yeniden kurulmuş olabilir."
# Sessizlik izi icin son /v2/engel cevabi (Denetleyici yazar). Aradaki bir aktarici yalniz /v2/engel'i
# dusurup /v2/durum'u gecirirse her 2xx izi sifirlamasin. 503 = PC site engeli kapali (mesru, muhurlu cevap).
AYAR_SON_ENGEL = "son_engel"
ENGEL_YOLU = "/v2/engel"
_YOK = object()


def engel_cevabi_mi(yol, durum):
    """Bu cevap sessizlik izi icin 'telefon engeli aldi' sayilir mi."""
    return yol == ENGEL_YOLU and isinstance(durum, int) and (200 <= durum < 300 or durum == 503)


def sessizlik_esitlemesi(get, son_esitleme):
    """get(k, varsayilan): ayar okuyucu. Anahtar hic yazilmamissa (guncelleme oncesi eslesme) son_esitleme."""
    try:
        v = get(AYAR_SON_ENGEL, _YOK)
    except Exception:                                # noqa: BLE001
        return son_esitleme
    return son_esitleme if v is _YOK else v


def _epoch(deger):
    """ISO metin | sayi | None -> epoch sn | None."""
    if deger is None or deger == "":
        return None
    if isinstance(deger, (int, float)) and not isinstance(deger, bool):
        return int(deger)
    try:
        dt = datetime.fromisoformat(str(deger))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_TZ)
    return int(dt.timestamp())


class OlayKaydi:
    """ayarlar: baglam.ayarlar (get/set). saat: () -> epoch sn."""

    def __init__(self, ayarlar, saat=time.time):
        self.ayarlar = ayarlar
        self.saat = saat
        self._engel_bas = None                       # bu calismada engelin basladigi an (bellekte)

    # ---- ayar
    def _get(self, k, v=None):
        try:
            return self.ayarlar.get(k, v)
        except Exception:                            # noqa: BLE001
            return v

    def _set(self, k, v):
        try:
            self.ayarlar.set(k, v)
        except Exception:                            # noqa: BLE001
            pass

    def olaylar(self):
        """Eskiden yeniye [{tur, an, ...}] (bozuk girdiler atlanir)."""
        v = self._get(AYAR_OLAYLAR, [])
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = []
        if not isinstance(v, list):
            return []
        return [o for o in v if isinstance(o, dict) and o.get("tur") in (YENIDEN_ESLESTI, SESSIZ, ENGEL_KIRILDI)
                and isinstance(o.get("an"), int) and not isinstance(o.get("an"), bool)
                and (o["tur"] != ENGEL_KIRILDI or o.get("olay") in ENGEL_OLAY_METNI)]

    def _yaz(self, liste):
        self._set(AYAR_OLAYLAR, liste[-EN_FAZLA:])

    def son(self, n=3):
        """En yeni once son n olay."""
        return list(reversed(self.olaylar()))[:n]

    # ---- eslesme
    def esli_goruldu(self):
        """Acilista zaten esliyse: sonraki onay "yeniden eslesme" sayilsin."""
        if not self._get(AYAR_ESLESME_GORULDU):
            self._set(AYAR_ESLESME_GORULDU, True)

    def eslesti(self):
        """Eslestirme onaylandi. Daha once eslesme gorulduyse olay yazilir. Donus: olay | None."""
        olay = None
        if self._get(AYAR_ESLESME_GORULDU):
            olay = {"tur": YENIDEN_ESLESTI, "an": int(self.saat())}
            self._yaz(self.olaylar() + [olay])
        self._set(AYAR_ESLESME_GORULDU, True)
        return olay

    # ---- telefonun bildirdigi engel kirilmalari
    def engel_kirildi(self, olaylar):
        """olaylar: [{tur, an: epoch sn, neden}] (servis dogrulamis, yeni alinmis). Gosterim penceresindekiler
        (son ENGEL_GOSTERIM_GERI_SN .. simdi + ENGEL_GOSTERIM_ILERI_SN) eklenir, liste ana gore siralanir.
        Donus: eklenen sayi."""
        simdi = int(self.saat())
        yeni = [{"tur": ENGEL_KIRILDI, "an": int(o["an"]), "olay": o["tur"], "neden": o.get("neden")}
                for o in olaylar or ()
                if o.get("tur") in ENGEL_OLAY_METNI and isinstance(o.get("an"), int)
                and simdi - ENGEL_GOSTERIM_GERI_SN <= o["an"] <= simdi + ENGEL_GOSTERIM_ILERI_SN]
        if not yeni:
            return 0
        self._yaz(sorted(self.olaylar() + yeni, key=lambda o: o["an"]))
        return len(yeni)

    # ---- sessizlik
    def denetle(self, esli, son_esitleme, nedenler):
        """~2 sn'de bir (Denetleyici.denetle). esli: bool; son_esitleme: ISO | epoch | None; nedenler: suren engel
        nedenleri (NEDEN_DERS / NEDEN_SAATLI). Yalniz durum degisince yazar. Donus: degisti mi."""
        simdi = int(self.saat())
        nedenler = sorted({n for n in (nedenler or ()) if n in _NEDEN_METNI})
        son = _epoch(son_esitleme)
        liste = self.olaylar()
        acik = next((o for o in reversed(liste) if o["tur"] == SESSIZ and o.get("bit") is None), None)
        if acik is not None:
            if son is not None and son > acik["an"]:
                acik["bit"] = son                    # esitleme geldi
            elif not nedenler or not esli:
                acik["bit"] = simdi                  # engel bitti / eslesme kaldirildi
            else:
                if set(nedenler) - set(acik.get("nedenler") or ()):
                    acik["nedenler"] = sorted(set(acik.get("nedenler") or ()) | set(nedenler))
                    self._yaz(liste)
                    return True
                return False
            self._yaz(liste)
            if not nedenler:
                self._engel_bas = None
            return True
        if not nedenler or not esli:
            self._engel_bas = None
            return False
        if self._engel_bas is None:
            self._engel_bas = simdi
        taban = max(son or 0, self._engel_bas)
        if simdi - taban <= ESIK_SN:
            return False
        liste.append({"tur": SESSIZ, "an": int(taban), "bit": None, "nedenler": nedenler})
        self._yaz(liste)
        return True


def _gun_saat(an, simdi):
    dt = datetime.fromtimestamp(int(an), _TZ)
    bugun = datetime.fromtimestamp(int(simdi), _TZ).date()
    if dt.date() == bugun:
        gun = "bugün"
    elif dt.date() == bugun - timedelta(days=1):
        gun = "dün"
    else:
        gun = f"{dt.day} {_AYLAR[dt.month - 1]}"
    return gun, f"{dt:%H:%M}"


# "'den beri" eki: saat okunusunun son sozcugune gore (dakika 00 ise saat okunur; 00:00 "sifir"). Unlu uyumu + sert
# unsuz: bir/iki/yedi/sekiz/yirmi/elli 'den; uc/dort/bes 'ten; kirk 'tan; alti/dokuz/on/otuz/sifir 'dan.
_BIRLER_DEN = {1: "'den", 2: "'den", 3: "'ten", 4: "'ten", 5: "'ten", 6: "'dan", 7: "'den", 8: "'den", 9: "'dan"}
_ONLAR_DEN = {0: "'dan", 1: "'dan", 2: "'den", 3: "'dan", 4: "'tan", 5: "'den"}
BAGLANTISIZ_EN_COK_DK = 90                           # telefon bagi koparsa DERS engelini en cok bu kadar surdurur (fikir 6, A6)


def den_eki(hhmm):
    """'18:10' -> "'dan" ("18:10'dan beri"), '18:00' -> "'den", '00:00' -> "'dan"."""
    sa, dk = (int(x) for x in str(hhmm).split(":"))
    n = dk or sa
    if n % 10:
        return _BIRLER_DEN[n % 10]
    return _ONLAR_DEN.get(n // 10, "'den")


def de_eki(hhmm):
    """Bulunma eki: '14:05' -> "'te" ("14:05'te"), '18:10' -> "'da", '20:00' -> "'de". Ses uyumu den_eki ile ayni."""
    return den_eki(hhmm)[:-1]


def olay_metni(olay, simdi=None):
    """Kart icin tek satir (notr; prototip dili). Sessizlik: "bugün · Telefon 18:10–18:35 bağlantısızdı; engel
    telefonda sürdü." / acikken "bugün · Telefon 18:10'dan beri bağlantısız; engel telefonda sürüyor." Telefon bagi
    koparsa DERS engelini en cok BAGLANTISIZ_EN_COK_DK surdurur; aralik bundan uzunsa metin bunu soyler (yanlis guvence
    yok). Saatli engel telefonda baglantidan bagimsiz surer: o aralikta tavan metni yok."""
    simdi = int(time.time()) if simdi is None else int(simdi)
    gun, saat = _gun_saat(olay["an"], simdi)
    if olay["tur"] == YENIDEN_ESLESTI:
        return f"{gun} {saat} · {M_YENIDEN}"
    if olay["tur"] == ENGEL_KIRILDI:
        return f"{gun} · Telefonda engel {saat}{de_eki(saat)} kapandı ({ENGEL_OLAY_METNI[olay['olay']]})."
    bit = olay.get("bit")
    # 90 dk tavani telefonda yalniz ders engeline uygulanir (A6 BaglantiKorumasi); saatli engel telefonda kendi
    # takvimiyle surer, bu yuzden aralikta saatli engel varsa tavan metni yazilmaz (yanlis "kalkti" izlenimi olmasin)
    nedenler = olay.get("nedenler")
    saatli = isinstance(nedenler, list) and NEDEN_SAATLI in nedenler
    uzun = not saatli and ((simdi if bit is None else int(bit)) - int(olay["an"])) > BAGLANTISIZ_EN_COK_DK * 60
    if bit is None:
        sonu = (f"engel telefonda en çok {BAGLANTISIZ_EN_COK_DK} dk sürer." if uzun
                else "engel telefonda sürüyor.")
        return f"{gun} · Telefon {saat}{den_eki(saat)} beri bağlantısız; {sonu}"
    bgun, bsaat = _gun_saat(bit, simdi)
    aralik = f"{saat}–{bsaat}" if bgun == gun else f"{saat} – {bgun} {bsaat}"
    sonu = f"engel telefonda en çok {BAGLANTISIZ_EN_COK_DK} dk sürdü." if uzun else "engel telefonda sürdü."
    return f"{gun} · Telefon {aralik} bağlantısızdı; {sonu}"


def engel_nedenleri(api):
    """Suren ders / saatli engel (durum_api: aktif_oturum, takvim_engel_simdi). Okunamayan atlanir."""
    sonuc = []
    try:
        if api is not None and api.aktif_oturum():
            sonuc.append(NEDEN_DERS)
    except Exception:                                # noqa: BLE001
        pass
    try:
        if api is not None and hasattr(api, "takvim_engel_simdi") and api.takvim_engel_simdi():
            sonuc.append(NEDEN_SAATLI)
    except Exception:                                # noqa: BLE001
        pass
    return sonuc


def kart_satirlari(kayit, n=3, simdi=None):
    """Telefon karti: son n olay, en yeni once (bos liste: gosterilmez)."""
    try:
        return [olay_metni(o, simdi) for o in kayit.son(n)]
    except Exception:                                # noqa: BLE001
        return []
