"""Hedefin sabitleri ve saf hesaplari (veritabansiz): yuvarlama, paylastirma, uyarlanir etkin hedef."""
import math
from datetime import date, datetime

import statistics


PENCERE_GUN = 14
AKTIF_ESIK_DK = 5
MIN_AKTIF_GUN = 5
AZ_VERI_KESRI = 0.4
ARTIS_ORANI = 0.10
DUSUS_SINIRI = 0.15          # etkin hedef gunde en fazla %15 duser (taban = son 7 gunun en yuksek etkin hedefi x 0.85)
ARTIS_PENCERE_GUN = 7
YUVARLAMA_DK = 5
SERI_GERIYE_GUN = 180
VARSAYILAN_CEKIRDEK_DK = 30
VARSAYILAN_CARPAN = 1.1
VARSAYILAN_GENEL_HEDEF_DK = 240
ELLE_ALT_DK = 10
ELLE_UST_DK = 900
ELLE_VARSAYILAN_DK = 180
ELLE_ANAHTARLARI = ("hedef.elle_dk", "hedef.mod")   # elle hedefin ertelenebilen ayarlari (core/ayar_gevsetme)


def _tarih(d):
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return date.fromisoformat(str(d)[:10])


def yuvarla(dk, adim=YUVARLAMA_DK):
    """En yakin 'adim' katina (yarim yukari)."""
    return int(math.floor(dk / adim + 0.5)) * adim


def payla(toplam, agirliklar):
    """toplam'i agirliklar ({k: w>0}) oraninda tam sayilara boler; artik en buyuk kesirlere (esitse buyuk agirliga) gider."""
    w_top = sum(agirliklar.values())
    if w_top <= 0 or toplam <= 0:
        return {k: 0 for k in agirliklar}
    ham = {k: toplam * w / w_top for k, w in agirliklar.items()}
    sonuc = {k: int(math.floor(v)) for k, v in ham.items()}
    artik = toplam - sum(sonuc.values())
    for k in sorted(agirliklar, key=lambda k: (-(ham[k] - sonuc[k]), -agirliklar[k]))[:artik]:
        sonuc[k] += 1
    return sonuc


def etkin_hedef_hesapla(gunluk_dk, plan_dk, cekirdek_dk=VARSAYILAN_CEKIRDEK_DK, carpan=VARSAYILAN_CARPAN,
                        onceki_dk=None):
    """Saf hesap. gunluk_dk: penceredeki gunlerin net dakikalari (bos gunler 0 ya da eksik olabilir);
    plan_dk: ust sinir; onceki_dk: kademeli artis referansi (yoksa None). -> sozluk."""
    aktif = [x for x in gunluk_dk if x >= AKTIF_ESIK_DK]
    yeterli = len(aktif) >= MIN_AKTIF_GUN
    medyan = statistics.median(aktif) if aktif else None
    aday = yuvarla(medyan * carpan) if yeterli else yuvarla(plan_dk * AZ_VERI_KESRI)
    sinirlandi = False
    dusus_sinirlandi = False
    if onceki_dk:
        # tavan 5 dk'ya ASAGI yuvarlanir (209 yerine 205): okunur sayi, +%10'u asmaz
        tavan = int(math.floor(onceki_dk * (1 + ARTIS_ORANI) / YUVARLAMA_DK)) * YUVARLAMA_DK
        if aday > tavan:
            aday, sinirlandi = tavan, True
        # taban: gunde en fazla %15 dusus (5 dk'ya YUKARI yuvarlanir ki dusus %15'i asmasin); medyan dalgalanmasini yumusatir
        taban = int(math.ceil(onceki_dk * (1 - DUSUS_SINIRI) / YUVARLAMA_DK)) * YUVARLAMA_DK
        if aday < taban:
            aday, dusus_sinirlandi = taban, True
    etkin = max(cekirdek_dk, aday)
    etkin = min(etkin, plan_dk) if plan_dk > 0 else 0
    return {"etkin_dk": int(etkin), "aday_dk": int(aday), "medyan_dk": medyan, "aktif_gun": len(aktif),
            "yeterli_veri": yeterli, "kademeli_sinir": sinirlandi, "dusus_sinir": dusus_sinirlandi,
            "plan_dk": int(plan_dk)}
