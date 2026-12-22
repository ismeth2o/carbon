"""Programin (sabit haftalik plan) telefondan okunmasi ve duzenlenmesi: PC Program sayfasinin KURALLARININ AYNISI.

Kurallar ui/pages/program_dialoglari.py'deki akislardan birebir alinmistir; yazma YALNIZ ProgramServisi metotlariyla
yapilir (dogrudan SQL yok):
  - "Programi duzenle" (programi_duzenle_ac): gecmis hafta duzenlenmez; ders yoksa duzenlenmez; kapsam "itibaren"
    (bu hafta: bu_haftadan_itibaren_guvenli_kaydet -> bugunu dusurecekse bugun eski planla sabitlenir; gelecek hafta:
    sablon_kaydet) ya da "sadece" (bu hafta: bugunun hedefi dusuyorsa ONAY gerekir, sonra sadece_bu_hafta_kaydet(bugun);
    gelecek hafta: sadece_bu_hafta_kaydet(hafta)).
  - "Bugunu duzenle" (bugunu_duzenle_ac): YALNIZ bugun; dusurme ONAY ister; gun_istisnasi_kaydet.
  - "Bugunu iptal et" (bugunu_iptal_et_ac): YALNIZ bugun; plan yoksa / zaten iptalse yapilmaz; sebep listeden, ONAY
    zorunlu; GERI ALINAMAZ (telefonda da geri alma yok).
  - Gunluk toplam 24 saati asamaz, dakika 0..GUNLUK_AZAMI_DK (plan_dogrula / PlanDuzenleDialog spin araligi).
Ek (yalniz daha siki): `imza` ile telefonun gordugu hafta PC'deki haliyle ayni degilse yazilmaz (arada PC'de degisiklik).

Telefonda cevrimdisi yapilan degisiklik (2026-12-16, "en yeni kazanir"): istege bagli `zaman` (degisikligin telefondaki
guvenli saatle epoch saniyesi). imza tutmazsa: istek zaten uygulanmissa (ayni sonuc PC'de varsa) tamam doner ve
yazilmaz; degilse telefonun degisikligi PC'nin o haftadaki SON degisikliginden (son_degisiklik) yeni ya da ayni anda
yapildiysa PC kurallariyla (gecmis gun/hafta, plan, onay) uygulanir; PC daha yeniyse kod=pc_yeni ile reddedilir.
`zaman` PC saatinden ileride olamaz (ileri saat PC'nin simdisine cekilir). Kurallar gevsemez: yalniz imza sirasi.

Planli saatler (2026-12-11, services/planli_saat_servisi.py): GET cevabinda her gunde istege bagli `saatler`
([{ders_id, bas, bit}]) ve `yapilan` ([{ders_id, dk}], yalniz bugun ve gecmis gunler; plan/yapilan ozeti), ustte
`saat_kurallari` ({en_kisa_dk, en_uzun_dk, en_fazla_blok}; yoksa PC saat duzenlemeyi desteklemiyor; saatler bu sefer
okunamadiysa kurallar yerine `saatler_okunamadi: true` gelir ve telefon eldeki saatleri korur). Yazma
{islem: "saat", tarih, bloklar: [[ders_id, "SS:DD", "SS:DD"], ...], imza}: o gunun haftanin gunu icin bloklar BU TARIHTEN
ITIBAREN (her hafta) gecerli olur; gecmis gun reddedilir; ayni `program_yazma` izni. Bicim hatasi 400, kural reddi
kod=saat. `imza` bloklari da kapsar (yalniz haftada blok varsa: bloksuz haftanin imzasi eskisiyle ayni kalir).

hafta_ozeti(...) -> dict (GET /v2/program cevabi); duzenle(...) -> dict {tamam, kod, mesaj, onay_gerekli, hafta}.
Bicim hatasi (bilinmeyen anahtar, tur, aralik, bilinmeyen ders) BicimHatasi (ValueError) firlatir.
"""
import hashlib
import json
import re
import logging
import time
from datetime import date, datetime, timedelta

from services.program_servisi import (
    GUN_ADLARI, GUNLUK_AZAMI_DK, IPTAL_SEBEPLERI, M_IPTAL_SAAT_GERIDE, M_ITIBAREN_BUGUN, dusuruyor_mu, hafta_gunleri,
    itibaren_bildirimi, pazartesi_bul, plan_dogrula,
)
from services.planli_saat_servisi import (
    EN_KISA_DK, EN_UZUN_DK, GUNLUK_EN_FAZLA_BLOK, M_GECMIS_GUN, bloklari_dogrula, saat_gecerli_mi,
)

_log = logging.getLogger("derstakip.program_uzak")

SURUM = 1
KAPSAMLAR = ("itibaren", "sadece")
ILERI_EN_COK_HAFTA = 104                 # bu haftadan en cok bu kadar ileri hafta okunur/duzenlenir
GERI_EN_COK_HAFTA = 104                  # en cok bu kadar eski hafta okunur (salt okunur)
EN_FAZLA_DERS = 200                      # istekte gun basina ders kalemi
EN_FAZLA_KALEM = 7 * EN_FAZLA_DERS       # haftalik istekte toplam kalem
_TARIH_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_IMZA_RE = re.compile(r"[0-9a-f]{16}")

ALANLAR = {
    "hafta": ({"islem", "hafta", "kapsam", "hedefler", "imza"}, {"onay", "zaman"}),
    "bugun": ({"islem", "tarih", "plan", "imza"}, {"onay", "zaman"}),
    "iptal": ({"islem", "tarih", "sebep", "imza"}, {"onay", "zaman"}),
    "saat": ({"islem", "tarih", "bloklar", "imza"}, {"onay", "zaman"}),
}
ZAMAN_EN_COK = 2 ** 40                   # epoch saniye ust siniri (bicim)

# Turkce mesajlar (PC'deki metinlerle ayni; telefonda aynen gosterilir)
M_GECMIS_HAFTA = "Geçmiş haftalar değiştirilemez."
M_DERS_YOK = "Önce ders ekle."
M_UZAK = "Bu kadar ileri bir hafta henüz düzenlenemez."
M_SADECE_BUGUN = "Telefondan yalnızca bugünün planı ayrıca düzenlenebilir."
M_SADECE_BUGUN_IPTAL = "Yalnızca bugün iptal edilebilir."
M_IPTAL_YOK = "Bugün için iptal edilecek bir program yok."
M_DUSURME = ("Bugünün hedeflerini düşürüyorsun. Bu değişiklik kaydedilir ve mola kilidini açabilir. "
             "Devam edilsin mi?")
M_SABITLENDI = M_ITIBAREN_BUGUN       # PC ile ayni metin (tek kaynak)
M_DEGISTI = "Program bu arada bilgisayarda değişmiş; güncel hâli yüklendi. Değişikliğini yeniden yapabilirsin."
M_IZIN_YOK = ("Programı telefondan düzenleme izni kapalı. Bilgisayarda Ayarlar › Eklentiler › Telefon bölümünden "
              "açıp uygulamayı yeniden başlatabilirsin.")
M_PC_YENI = ("Bilgisayarda bu haftanın programı telefondaki değişiklikten sonra değişmiş. En yeni olan bilgisayardaki "
             "hâli kullanıldı.")
M_ZATEN = "Bu değişiklik bilgisayarda zaten vardı."
M_KAYDEDILDI = "Program kaydedildi."
M_IPTAL_EDILDI = "Bugün iptal edildi."
M_SAAT_KAYDEDILDI = "Saatler kaydedildi."
M_SAAT_DESTEK_YOK = "Bu bilgisayardaki Carbon planlı saatleri henüz desteklemiyor."
M_SAAT_OKUNAMADI = "Planlı saatler bilgisayarda şu an okunamadı; birazdan yeniden dene."


class BicimHatasi(ValueError):
    """Istek bicimi gecersiz (400). str(e) Turkce, telefonda gosterilebilir."""


def iptal_onay_metni(sebep):
    return f"Bugün iptal edilecek ve mola kilidi açılacak.\nSebep: {sebep}\nBu kayıt geri alınamaz."


# ----------------------------------------------------------------------------- okuma
def tarih_coz_kati(metin, ad="tarih"):
    """'YYYY-MM-DD' metni -> date; baska her sey BicimHatasi."""
    if not isinstance(metin, str) or not _TARIH_RE.fullmatch(metin):
        raise BicimHatasi(f"{ad} YYYY-AA-GG biçiminde olmalı.")
    try:
        return date.fromisoformat(metin)
    except ValueError:
        raise BicimHatasi(f"{ad} geçerli bir tarih değil.") from None


def _hafta_sinirda(hafta, bugun):
    bu = pazartesi_bul(bugun)
    return bu - timedelta(weeks=GERI_EN_COK_HAFTA) <= hafta <= bu + timedelta(weeks=ILERI_EN_COK_HAFTA)


def _imza(nesne):
    duz = json.dumps(nesne, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(duz).hexdigest()[:16]


def _yapilan(prg, g, gecerli):
    try:
        cal = prg.gun_calismasi(g) if hasattr(prg, "gun_calismasi") else {}
    except Exception:
        cal = {}
    # Bir gunde en cok 24 saat: bozuk/asiri kayit telefonun kati cozucusunde (en cok 2 gun) haftayi bozmasin.
    # Derssiz calisma (course_id NULL) anahtari None'dir: siralamadan ONCE elenir (None ile int karsilastirilamaz;
    # yoksa butun hafta 500 olur ve telefonda program hic gelmez).
    secili = [(cid, sn) for cid, sn in cal.items() if cid is not None and cid in gecerli and sn and sn >= 60]
    return [{"ders_id": int(cid), "dk": min(int(sn // 60), 24 * 60)} for cid, sn in sorted(secili)]


def hafta_ozeti(prg, dersler, hafta=None, duzenleme_izni=False, saatler=None, yapilan=True):
    """prg: ProgramServisi; dersler: etkin dersler [{id, ad, renk}] (DurumAPI.dersler()); hafta: herhangi bir gun
    (date | 'YYYY-MM-DD' | None = bu hafta). saatler: PlanliSaatServisi | None (verilirse gunlerde `saatler`).
    yapilan: bugun ve gecmis gunlerde ders bazli calisma (imzaya girmez). Donus: telefona gidecek duz nesne."""
    bugun = prg.bugun()
    bu_pzt = pazartesi_bul(bugun)
    h = bu_pzt if hafta is None else pazartesi_bul(hafta)
    if not _hafta_sinirda(h, bugun):
        raise BicimHatasi("Hafta izin verilen aralığın dışında.")
    plan = prg.hafta_plani(h)
    ders_var = bool(dersler)
    gecmis_hafta = h < bu_pzt
    gecerli = {int(d["id"]) for d in dersler}
    # Ek parcalar (planli saatler, iptal sebebi) okunamazsa hafta yine gelir; yalniz o parca eksik kalir
    # (tek bozuk tablo telefonda butun programi "alinamadi" yapmasin).
    try:
        bloklar = saatler.hafta_bloklari(h) if saatler is not None else None
    except Exception:                                   # noqa: BLE001
        _log.warning("program: planli saatler okunamadi", exc_info=True)
        bloklar = None
    gunler = []
    for i, g in enumerate(hafta_gunleri(h)):
        p = plan["planlar"][i]
        try:
            kayit = prg.iptal_kaydi(g) if plan["iptal"][i] else None
        except Exception:                               # noqa: BLE001
            _log.warning("program: iptal kaydi okunamadi", exc_info=True)
            kayit = None
        gunler.append({
            "tarih": g.isoformat(), "gun": i, "ad": GUN_ADLARI[i],
            "plan": [{"ders_id": int(cid), "dk": int(dk)} for cid, dk in p.items()],
            "toplam_dk": int(sum(p.values())),
            "iptal": bool(plan["iptal"][i]), "iptal_sebebi": kayit["sebep"] if kayit else None,
            "gecmis": g < bugun, "bugun": g == bugun,
        })
        if bloklar is not None:
            gunler[-1]["saatler"] = [{"ders_id": int(b["ders_id"]), "bas": b["baslangic"], "bit": b["bitis"]}
                                     for b in bloklar[i] if b["ders_id"] in gecerli]
        if yapilan and g <= bugun:
            gunler[-1]["yapilan"] = _yapilan(prg, g, gecerli)
    bugun_burada = h == bu_pzt
    bugun_plan = gunler[bugun.weekday()] if bugun_burada else None
    imza_nesnesi = {"h": h.isoformat(), "b": bugun.isoformat(), "d": [d["id"] for d in dersler],
                    "g": [[x["plan"], x["iptal"]] for x in gunler]}
    if any(x.get("saatler") for x in gunler):          # bloksuz haftanin imzasi eskisiyle ayni kalir
        imza_nesnesi["s"] = [x.get("saatler") or [] for x in gunler]
    imza = _imza(imza_nesnesi)
    not_ = M_GECMIS_HAFTA if gecmis_hafta else (M_DERS_YOK if not ders_var else None)
    ozet = {
        "surum": SURUM, "hafta": h.isoformat(), "bugun": bugun.isoformat(),
        "dersler": [{"id": int(d["id"]), "ad": d.get("ad") or "", "renk": d.get("renk") or ""} for d in dersler],
        "gunler": gunler,
        "duzenlenebilir": not gecmis_hafta and ders_var,
        "bugun_duzenlenebilir": bugun_burada and ders_var,
        "bugun_iptal_edilebilir": bool(bugun_plan and bugun_plan["plan"] and not bugun_plan["iptal"]),
        "duzenleme_izni": bool(duzenleme_izni),
        "not": not_,
        "kapsamlar": list(KAPSAMLAR), "iptal_sebepleri": list(IPTAL_SEBEPLERI),
        "gunluk_azami_dk": GUNLUK_AZAMI_DK, "imza": imza,
    }
    if bloklar is not None:
        ozet["saat_kurallari"] = {"en_kisa_dk": EN_KISA_DK, "en_uzun_dk": EN_UZUN_DK, "en_fazla_blok": GUNLUK_EN_FAZLA_BLOK}
    elif saatler is not None:
        # Saatler desteklenir ama bu sefer okunamadi: telefon elindeki saatleri silmesin (hatirlatmalar surer).
        ozet["saatler_okunamadi"] = True
    return ozet


# ----------------------------------------------------------------------------- istek dogrulama (bicim)
def _tamsayi(v, alt, ust, ad):
    if isinstance(v, bool) or not isinstance(v, int) or not alt <= v <= ust:
        raise BicimHatasi(f"{ad} {alt}..{ust} arasında bir tam sayı olmalı.")
    return v


def _anahtarlar(veri):
    if not isinstance(veri, dict):
        raise BicimHatasi("İstek gövdesi bir nesne olmalı.")
    islem = veri.get("islem")
    if not isinstance(islem, str) or islem not in ALANLAR:        # liste/nesne: TypeError (500) degil, 400
        raise BicimHatasi("Bilinmeyen işlem.")
    zorunlu, istege = ALANLAR[islem]
    anahtarlar = set(veri)
    if not zorunlu <= anahtarlar:
        raise BicimHatasi("Eksik alan: " + ", ".join(sorted(zorunlu - anahtarlar)) + ".")
    if not anahtarlar <= zorunlu | istege:
        raise BicimHatasi("Bilinmeyen alan: " + ", ".join(sorted(anahtarlar - zorunlu - istege)) + ".")
    if not isinstance(veri["imza"], str) or not _IMZA_RE.fullmatch(veri["imza"]):
        raise BicimHatasi("imza geçersiz.")
    if "onay" in veri and not isinstance(veri["onay"], bool):
        raise BicimHatasi("onay true ya da false olmalı.")
    if "zaman" in veri:
        _tamsayi(veri["zaman"], 1, ZAMAN_EN_COK, "zaman")
    return islem


def _ders_kimligi(v, gecerli):
    cid = _tamsayi(v, 1, 2 ** 31 - 1, "ders_id")
    if cid not in gecerli:
        raise BicimHatasi("Bilinmeyen ya da arşivlenmiş ders.")
    return cid


def hafta_hedefleri_coz(liste, gecerli):
    """[[gun, ders_id, dk], ...] -> {(gun, ders_id): dk}. Tekrarlayan hucre, bilinmeyen ders, aralik disi -> BicimHatasi."""
    if not isinstance(liste, list) or len(liste) > EN_FAZLA_KALEM:
        raise BicimHatasi("hedefler bir liste olmalı (en çok %d kalem)." % EN_FAZLA_KALEM)
    sonuc = {}
    for k in liste:
        if not isinstance(k, list) or len(k) != 3:
            raise BicimHatasi("Her hedef [gün, ders_id, dakika] olmalı.")
        g = _tamsayi(k[0], 0, 6, "gün")
        cid = _ders_kimligi(k[1], gecerli)
        dk = _tamsayi(k[2], 0, GUNLUK_AZAMI_DK, "dakika")
        if (g, cid) in sonuc:
            raise BicimHatasi("Aynı gün ve ders iki kez verilmiş.")
        sonuc[(g, cid)] = dk
    return sonuc


def gun_plani_coz(liste, gecerli):
    """[[ders_id, dk], ...] -> {ders_id: dk}."""
    if not isinstance(liste, list) or len(liste) > EN_FAZLA_DERS:
        raise BicimHatasi("plan bir liste olmalı (en çok %d ders)." % EN_FAZLA_DERS)
    sonuc = {}
    for k in liste:
        if not isinstance(k, list) or len(k) != 2:
            raise BicimHatasi("Her plan kalemi [ders_id, dakika] olmalı.")
        cid = _ders_kimligi(k[0], gecerli)
        dk = _tamsayi(k[1], 0, GUNLUK_AZAMI_DK, "dakika")
        if cid in sonuc:
            raise BicimHatasi("Aynı ders iki kez verilmiş.")
        sonuc[cid] = dk
    return sonuc


def saat_bloklari_coz(liste, gecerli):
    """[[ders_id, 'SS:DD', 'SS:DD'], ...] -> [(ders_id, bas, bit)]. Bicim (liste, sinir, tur, saat bicimi, bilinmeyen ders)
    BicimHatasi; anlam (bitis > baslangic, sure, cakisma) burada DEGIL, duzenle()'de kural reddi olarak denetlenir."""
    if not isinstance(liste, list) or len(liste) > GUNLUK_EN_FAZLA_BLOK:
        raise BicimHatasi("bloklar bir liste olmalı (en çok %d blok)." % GUNLUK_EN_FAZLA_BLOK)
    sonuc = []
    for k in liste:
        if not isinstance(k, list) or len(k) != 3:
            raise BicimHatasi("Her blok [ders_id, \"SS:DD\", \"SS:DD\"] olmalı.")
        cid = _ders_kimligi(k[0], gecerli)
        if not saat_gecerli_mi(k[1]) or not saat_gecerli_mi(k[2]):
            raise BicimHatasi("Saat SS:DD biçiminde olmalı.")
        sonuc.append((cid, k[1], k[2]))
    return sonuc


# ----------------------------------------------------------------------------- cevrimdisi sira ("en yeni kazanir")
def _epoch(metin):
    try:
        return datetime.fromisoformat(str(metin)).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def son_degisiklik(prg, hafta, saatler=None):
    """Haftayi etkileyen en son PC kaydinin zamani (epoch sn; kayit yoksa 0.0). Sablon ve planli saat surumleri (o hafta
    ya da once gecerli olan), haftanin gun planlari ve iptalleri sayilir. Okunamazsa ya da bir zaman cozulemezse
    float('inf'): PC daha yeni sayilir (telefonun cevrimdisi degisikligi PC'dekini ezmez)."""
    h = pazartesi_bul(hafta)
    ilk, son = h.isoformat(), (h + timedelta(days=6)).isoformat()
    sorgular = [
        (prg.db.conn, "SELECT olusturma_zamani FROM program_sablon WHERE substr(gecerli_baslangic, 1, 10) <= ?", (son,)),
        (prg.db.conn, "SELECT zaman FROM program_istisna WHERE tarih BETWEEN ? AND ?", (ilk, son)),
        (prg.db.conn, "SELECT zaman FROM program_iptal WHERE tarih BETWEEN ? AND ?", (ilk, son)),
    ]
    if saatler is not None:
        sorgular.append((saatler.db.conn, "SELECT olusturma_zamani FROM planli_saat "
                                          "WHERE substr(gecerli_baslangic, 1, 10) <= ?", (son,)))
    en_son = 0.0
    try:
        for conn, q, p in sorgular:
            for (z,) in conn.execute(q, p):
                e = _epoch(z)
                if e is None:
                    return float("inf")
                en_son = max(en_son, e)
    except Exception:                                   # noqa: BLE001 - kuskuda PC kazanir
        return float("inf")
    return en_son


def _zaten_uygulandi(prg, islem, veri, bugun, h=None, t=None, yeni=None, bloklar=None, saatler=None):
    """Istegin sonucu PC'de zaten var mi (cevabi kaybolup yeniden gelen cevrimdisi istek ikinci kez islenmesin)."""
    try:
        if islem == "iptal":
            return bool(prg.iptal_mi(t))
        if islem == "bugun":
            return prg.etkin_plan(t) == {cid: dk for cid, dk in yeni.items() if dk > 0}
        if islem == "saat":
            simdi = sorted((int(b["ders_id"]), b["baslangic"], b["bitis"]) for b in saatler.gun_bloklari(t))
            return simdi == sorted(bloklar)
        istenen = {k: dk for k, dk in yeni.items() if dk > 0}
        gunler = hafta_gunleri(h)
        itibaren = veri["kapsam"] == "itibaren"
        # "itibaren"de bugun eski planla sabitlenmis olabilir: yalniz yarindan sonrasi ve sablon karsilastirilir.
        kalan = {i for i, g in enumerate(gunler) if (g > bugun if itibaren else g >= bugun)}
        etkin = {k: dk for k, dk in prg.hafta_hedefleri(h).items() if k[0] in kalan and dk > 0}
        if etkin != {k: dk for k, dk in istenen.items() if k[0] in kalan}:
            return False
        return prg.sablon_hedefleri(max(h, bugun)) == istenen if itibaren else True
    except Exception:                                   # noqa: BLE001 - bilinmiyorsa uygulanmamis say
        return False


def _imza_tutar(prg, dersler, veri, imza_haftasi, saatler):
    return veri["imza"] == hafta_ozeti(prg, dersler, imza_haftasi, saatler=saatler, yapilan=False)["imza"]


def _sira(veri, tutar, zaman_once, zaten, kayit=None):
    """imza denetimi (+ cevrimdisi en yeni kazanir). None: yaz; dict: dondurulecek cevap.
    zaman_once: PC'nin o haftadaki son degisikligi (cagrildiginda hesaplanir). kayit["sira"]: nasil gectigi
    (imza | zaten | zaman); telefon yalniz "imza"da sonraki sira ogelerinin onayini korur (bkz. duzenle)."""
    kayit = {} if kayit is None else kayit
    if tutar:
        kayit["sira"] = "imza"
        return None
    if "zaman" not in veri:
        return _red("degisti", M_DEGISTI)
    if zaten():
        kayit["sira"] = "zaten"
        return _tamam(M_ZATEN)
    zaman = min(float(veri["zaman"]), time.time())     # ileri saat PC'nin simdisine cekilir
    if zaman < zaman_once():
        return _red("pc_yeni", M_PC_YENI)
    kayit["sira"] = "zaman"
    return None


# ----------------------------------------------------------------------------- yazma (PC kurallari)
def _red(kod, mesaj, onay_gerekli=False):
    return {"tamam": False, "kod": kod, "mesaj": mesaj, "onay_gerekli": bool(onay_gerekli)}


def _tamam(mesaj=M_KAYDEDILDI):
    return {"tamam": True, "kod": None, "mesaj": mesaj, "onay_gerekli": False}


def istek_haftasi(veri, bugun):
    """Basarili/basarisiz cevapta telefona donecek hafta (Pazartesi). Bicim gecersizse bu hafta."""
    if isinstance(veri, dict) and veri.get("islem") in ("hafta", "saat"):
        try:
            anahtar = "hafta" if veri.get("islem") == "hafta" else "tarih"
            h = pazartesi_bul(tarih_coz_kati(veri.get(anahtar), anahtar))
            if _hafta_sinirda(h, bugun):
                return h
        except BicimHatasi:
            pass
    return pazartesi_bul(bugun)


def duzenle(prg, dersler, veri, saatler=None):
    """Bkz. _duzenle. Kabul edilen cevaba "sira" eklenir: imza (telefonun gordugu hal tuttu) | zaten | zaman (en yeni
    kazandi). Telefon PC'nin yeni imzasini sonraki sira ogelerine yalniz "imza"da onayla birlikte tasir; digerlerinde
    onay dusurulur (arada PC'de olan degisiklik telefonda gorulmedi: bugunu dusurme yeniden sorulur, tarama 2026-12-17)."""
    kayit = {}
    sonuc = _duzenle(prg, dersler, veri, saatler, kayit)
    if sonuc.get("tamam") and kayit.get("sira"):
        sonuc = {**sonuc, "sira": kayit["sira"]}
    return sonuc


def _duzenle(prg, dersler, veri, saatler, kayit):
    """Telefonun duzenleme istegini PC kurallariyla uygular. Bicim hatasi -> BicimHatasi. Kural reddi -> tamam=False
    (kod: gecmis | uzak | ders_yok | gun | iptal_yok | onay | degisti | pc_yeni | plan | saat | desteklenmiyor).
    saatler: PlanliSaatServisi (islem=saat icin; imza da onunla hesaplanir). Donus: {tamam, kod, mesaj, onay_gerekli}."""
    islem = _anahtarlar(veri)
    gecerli = {int(d["id"]) for d in dersler}
    onay = veri.get("onay") is True
    bugun = prg.bugun()
    bu_pzt = pazartesi_bul(bugun)

    # --- once bicim (yazmadan once tamamen)
    if islem == "hafta":
        h_tarih = tarih_coz_kati(veri["hafta"], "hafta")
        if h_tarih.weekday() != 0:
            raise BicimHatasi("hafta bir Pazartesi olmalı.")
        if veri["kapsam"] not in KAPSAMLAR:
            raise BicimHatasi("kapsam itibaren ya da sadece olmalı.")
        yeni = hafta_hedefleri_coz(veri["hedefler"], gecerli)
        imza_haftasi = h_tarih
    elif islem == "saat":
        t = tarih_coz_kati(veri["tarih"])
        bloklar = saat_bloklari_coz(veri["bloklar"], gecerli)
        imza_haftasi = pazartesi_bul(t)
    else:
        t = tarih_coz_kati(veri["tarih"])
        if islem == "bugun":
            yeni = gun_plani_coz(veri["plan"], gecerli)
        else:
            if not isinstance(veri["sebep"], str) or veri["sebep"] not in IPTAL_SEBEPLERI:
                raise BicimHatasi("Geçersiz iptal sebebi.")
        imza_haftasi = bu_pzt

    # --- kurallar (PC Program sayfasiyla ayni sira)
    if islem == "saat":
        if saatler is None:
            return _red("desteklenmiyor", M_SAAT_DESTEK_YOK)
        if t < bugun:
            return _red("gecmis", M_GECMIS_GUN)
        if t > bu_pzt + timedelta(weeks=ILERI_EN_COK_HAFTA, days=6):
            return _red("uzak", M_UZAK)
        if bloklar and not dersler:
            return _red("ders_yok", M_DERS_YOK)
        try:                                             # okunamazken imza saatleri kapsamaz: PC'dekinin ustune yazilmasin
            saatler.hafta_bloklari(imza_haftasi)
        except Exception:                               # noqa: BLE001
            _log.warning("program: planli saatler okunamadi (yazma)", exc_info=True)
            return _red("saat", M_SAAT_OKUNAMADI)
        r = _sira(veri, _imza_tutar(prg, dersler, veri, imza_haftasi, saatler),
                  lambda: son_degisiklik(prg, imza_haftasi, saatler),
                  lambda: _zaten_uygulandi(prg, islem, veri, bugun, t=t, bloklar=bloklar, saatler=saatler), kayit)
        if r is not None:
            return r
        try:
            bloklari_dogrula(bloklar, gecerli)
            saatler.gunden_itibaren_kaydet(t, bloklar)
        except ValueError as e:
            return _red("saat", str(e))
        except Exception:                               # noqa: BLE001
            _log.warning("program: planli saatler yazilamadi", exc_info=True)
            return _red("saat", "Planlı saatler bilgisayarda şu an kaydedilemedi; birazdan yeniden dene.")
        return _tamam(M_SAAT_KAYDEDILDI)
    if islem == "hafta":
        h = h_tarih
        if h < bu_pzt:
            return _red("gecmis", M_GECMIS_HAFTA)
        if h > bu_pzt + timedelta(weeks=ILERI_EN_COK_HAFTA):
            return _red("uzak", M_UZAK)
    elif t != bugun:
        return _red("gun", M_SADECE_BUGUN if islem == "bugun" else M_SADECE_BUGUN_IPTAL)
    if islem != "iptal" and not dersler:
        return _red("ders_yok", M_DERS_YOK)
    tutar = _imza_tutar(prg, dersler, veri, imza_haftasi, saatler)
    r = _sira(veri, tutar, lambda: son_degisiklik(prg, imza_haftasi, saatler),
              lambda: _zaten_uygulandi(prg, islem, veri, bugun, h=h_tarih if islem == "hafta" else None,
                                       t=None if islem == "hafta" else t, yeni=None if islem == "iptal" else yeni),
              kayit)
    if r is not None:
        return r
    # Telefondaki dusurme onayi, telefonun GORDUGU plan icindir: arada PC'de hafta degistiyse (cevrimdisi sira, en yeni
    # kazanir) onay sayilmaz; PC'nin guncel planina gore dusuruyorsa yeniden sorulur (tarama 2026-12-16).
    if not tutar and islem != "iptal":
        onay = False

    try:
        if islem == "hafta":
            plan_dogrula(yeni)
            suanki = h == bu_pzt
            if veri["kapsam"] == "itibaren":
                # PC ile ayni tek yol: ozel gun planlari yeni plani sessizce golgelemesin; uygulanamayan kisim soylenir.
                return _tamam(itibaren_bildirimi(prg.itibaren_kaydet(yeni, h, bugun)) or M_KAYDEDILDI)
            if suanki:
                eski_bugun = prg.etkin_plan(bugun)
                yeni_bugun = {cid: dk for (g, cid), dk in yeni.items() if g == bugun.weekday() and dk > 0}
                if dusuruyor_mu(eski_bugun, yeni_bugun) and not onay:
                    return _red("onay", M_DUSURME, onay_gerekli=True)
            prg.sadece_bu_hafta_kaydet(yeni, bugun=bugun if suanki else h)
            return _tamam()

        if islem == "bugun":
            yeni = {cid: dk for cid, dk in yeni.items() if dk > 0}
            plan_dogrula({(0, cid): dk for cid, dk in yeni.items()})
            if dusuruyor_mu(prg.etkin_plan(bugun), yeni) and not onay:
                return _red("onay", M_DUSURME, onay_gerekli=True)
            prg.gun_istisnasi_kaydet(bugun, yeni)
            return _tamam()

        # iptal
        if prg.iptal_mi(bugun) or not prg.etkin_plan(bugun):
            return _red("iptal_yok", M_IPTAL_YOK)
        tutarli = getattr(prg, "iptal_saat_tutarli", None)
        if tutarli is not None and not tutarli(bugun):       # saat geri alinip 'dun' iptal edilmesin
            return _red("saat", M_IPTAL_SAAT_GERIDE)
        if not onay:
            return _red("onay", iptal_onay_metni(veri["sebep"]), onay_gerekli=True)
        prg.gunu_iptal_et(bugun, veri["sebep"])
        return _tamam(M_IPTAL_EDILDI)
    except BicimHatasi:
        raise
    except ValueError as e:                      # plan_dogrula / servis kurali (24 saat vb.): PC'deki mesaj aynen
        return _red("plan", str(e))
