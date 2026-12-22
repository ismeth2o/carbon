"""Programin saf (veritabansiz) hesaplari: tarih, etkin plan, ilerleme, mola kilidi, plan dogrulama."""
import math
from datetime import date, datetime, timedelta

from core.gun import ilerleme_yuzdesi
from services.program_sabitleri import (
    GUN_ADLARI, GUNLUK_AZAMI_DK, VARSAYILAN_SEVIYE, YUKSEK_EK_ORAN, ISARET_DERS_ID, AY_ADLARI, M_ITIBAREN_BUGUN)


# ----------------------------------------------------------------------------- saf fonksiyonlar
def tarih_coz(t):
    """'2026-11-09' | date | datetime -> date"""
    if isinstance(t, datetime):
        return t.date()
    if isinstance(t, date):
        return t
    return date.fromisoformat(str(t)[:10])


def pazartesi_bul(t):
    d = tarih_coz(t)
    return d - timedelta(days=d.weekday())


def hafta_gunleri(pazartesi):
    p = pazartesi_bul(pazartesi)
    return [p + timedelta(days=i) for i in range(7)]


def etkin_plan_hesapla(tarih, sablon_satirlari, istisna_satirlari, gecerli_dersler=None):
    """Tarih icin {ders_id: hedef_dk} (yalniz hedef>0).

    sablon_satirlari: (gun, ders_id, hedef_dk, gecerli_baslangic) ; istisna_satirlari: (tarih, ders_id, hedef_dk)
    gecerli_dersler: verilirse yalniz bu ders id'leri sayilir (arsivlenmis/silinmis ders kilidi takmasin).
    """
    d = tarih_coz(tarih)
    iso = d.isoformat()
    istisnalar = [r for r in istisna_satirlari if str(r[0])[:10] == iso]
    if istisnalar:
        ham = {r[1]: r[2] for r in istisnalar}
    else:
        surumler = {str(r[3])[:10] for r in sablon_satirlari if str(r[3])[:10] <= iso}
        if not surumler:
            return {}
        surum = max(surumler)
        ham = {r[1]: r[2] for r in sablon_satirlari if str(r[3])[:10] == surum and r[0] == d.weekday()}
    return {cid: dk for cid, dk in ham.items()
            if cid != ISARET_DERS_ID and dk > 0 and (gecerli_dersler is None or cid in gecerli_dersler)}


def ilerleme_hesapla(plan, calisma_sn, iptal=False, borc=None):
    """plan: {ders_id: hedef_dk}; calisma_sn: {ders_id: saniye}; borc: {ders_id: saniye} (dunden devreden, o gunun hedefine eklenir).

    Yuzde/kalan: ders basina SINIRLI sayilir (bir dersteki fazla calisma baska dersin acigini kapatmaz).
    Borc yalniz planli gunde uygulanir; ders basina hedef = plan * 60 + borc. Plani olmayan bir ders (dun vardi, bugun yok)
    borcu varsa hedefi yalniz borctur. Genel (derssiz, None) borc ders bazli hesaba girmez.
    """
    borc = {c: int(s) for c, s in (borc or {}).items() if c is not None and s and s > 0} if plan else {}
    dersler, hedef_toplam, sayilan, kalan, borc_toplam = [], 0, 0, 0, 0
    for cid in list(plan) + [c for c in borc if c not in plan]:
        dk = plan.get(cid, 0)
        b = borc.get(cid, 0)
        hedef = dk * 60 + b
        yapilan = int(calisma_sn.get(cid, 0) or 0)
        k = max(0, hedef - yapilan)
        dersler.append({"ders_id": cid, "hedef_dk": dk, "borc_sn": b, "hedef_sn": hedef, "yapilan_sn": yapilan,
                        "kalan_sn": k, "tamam": yapilan >= hedef})
        hedef_toplam += hedef
        sayilan += min(yapilan, hedef)
        kalan += k
        borc_toplam += b
    return {
        "dersler": dersler, "plan_var": bool(plan), "iptal": bool(iptal),
        "hedef_sn": hedef_toplam, "sayilan_sn": sayilan, "kalan_sn": kalan, "borc_sn": borc_toplam,
        "yuzde": ilerleme_yuzdesi(sayilan, hedef_toplam),
        "tamam": bool(plan) and all(x["tamam"] for x in dersler),
    }


def seviye_kilit_hesapla(ilerleme, seviye=VARSAYILAN_SEVIYE):
    """-> (kilitli, uyari, kalan_sn)
    Orta (ve bilinmeyen): planli, iptal edilmemis gunde herhangi bir hedef eksikse kilitli; kalan = hedeflere kalan.
    Dusuk (hafif): hic kilitlenmez; Orta'da kilitlenecek durumda uyari=True.
    Yuksek (siki): her dersin hedefi * (1 + YUKSEK_EK_ORAN) tamamlanmadan kilitli; kalan buna gore."""
    if not ilerleme["plan_var"] or ilerleme["iptal"]:
        return False, False, 0
    if seviye == "siki":
        kalan = 0
        for d in ilerleme["dersler"]:
            # %20 yalniz plan hedefine biner; devreden borc ustune binmez (esik = plan*1.2 + borc)
            esik = math.ceil(d["hedef_dk"] * 60 * (1 + YUKSEK_EK_ORAN)) + d.get("borc_sn", 0)
            kalan += max(0, esik - d["yapilan_sn"])
        return kalan > 0, False, kalan
    eksik = not ilerleme["tamam"]
    if seviye == "hafif":
        return False, eksik, ilerleme["kalan_sn"] if eksik else 0
    return eksik, False, ilerleme["kalan_sn"] if eksik else 0


def mola_kilitli_mi_hesapla(ilerleme, seviye=VARSAYILAN_SEVIYE):
    return seviye_kilit_hesapla(ilerleme, seviye)[0]


def _gun_ay(iso):
    d = tarih_coz(iso)
    return f"{d.day} {AY_ADLARI[d.month - 1]}"


def itibaren_bildirimi(sonuc):
    """itibaren_kaydet sonucundan kullaniciya gosterilecek metin; soylenecek bir sey yoksa "" (sessiz basari)."""
    parcalar = []
    if sonuc.get("bugun_sabitlendi"):
        parcalar.append(M_ITIBAREN_BUGUN)
    if sonuc.get("sonraki_surum"):
        parcalar.append(f"{_gun_ay(sonuc['sonraki_surum'])} haftas\u0131ndan itibaren daha \u00f6nce kaydetti\u011fin program "
                        "ge\u00e7erli kal\u0131r; o haftay\u0131 da de\u011fi\u015ftirmek istersen orada d\u00fczenleyebilirsin.")
    ozel = sonuc.get("ozel_gunler") or []
    if ozel:
        haftalar = sorted({pazartesi_bul(t) for t in ozel})
        adlar = ", ".join(_gun_ay(h) for h in haftalar[:3]) + (" ve di\u011ferleri" if len(haftalar) > 3 else "")
        parcalar.append(f"\u0130leride ayr\u0131ca planlad\u0131\u011f\u0131n hafta ({adlar} haftas\u0131) kendi plan\u0131yla kal\u0131r.")
    return "\n\n".join(parcalar)


def plan_dogrula(hedefler):
    """hedefler: {(gun, ders_id): dk}. Gecersizse ValueError (Turkce mesaj)."""
    gunluk = {}
    for (gun, cid), dk in hedefler.items():
        if not isinstance(gun, int) or not 0 <= gun <= 6:
            raise ValueError(f"Ge\u00e7ersiz g\u00fcn: {gun}")
        if not isinstance(dk, int) or isinstance(dk, bool) or dk < 0:
            raise ValueError("Dakika 0 veya daha b\u00fcy\u00fck bir tam say\u0131 olmal\u0131.")
        gunluk[gun] = gunluk.get(gun, 0) + dk
    for gun, toplam in gunluk.items():
        if toplam > GUNLUK_AZAMI_DK:
            raise ValueError(f"{GUN_ADLARI[gun]} g\u00fcn\u00fc toplam\u0131 24 saati a\u015famaz ({toplam} dk).")
    return True


def dusuruyor_mu(eski_plan, yeni_plan):
    """Yeni plan, eski planin herhangi bir dersinin hedefini dusuruyor veya kaldiriyor mu? (arttirmak/ders eklemek dusurmek degildir)"""
    return any(yeni_plan.get(cid, 0) < dk for cid, dk in eski_plan.items())
