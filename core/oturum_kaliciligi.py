"""Oturum makinesinin KALICILIGI (Qt'siz): aktif_durum satirini uretir (kalici_kayit) ve uygulama acilisinda kaldigi
yerden surdurur (geri_yukle). OturumMakinesi'ne karisim olarak eklenir; olay metotlari ve zaman tabani oradadir.
"""
import json

from core.oturum_durumu import *  # noqa: F401,F403
from core.oturum_etkileri import *  # noqa: F401,F403


def _ceza_listesi(metin):
    """aktif_durum.bekleyen_ceza (JSON) -> [{"ders_id", "sn", "anahtar"[, "an"]}]; bozuk/bos -> []."""
    if not metin:
        return []
    try:
        v = json.loads(metin) if isinstance(metin, str) else metin
    except (TypeError, ValueError):
        return []
    sonuc = []
    for c in v if isinstance(v, list) else []:
        try:
            if isinstance(c, dict) and c.get("ders_id") is not None and int(c.get("sn") or 0) > 0:
                kayit = {"ders_id": c["ders_id"], "sn": int(c["sn"]), "anahtar": c.get("anahtar")}
                if isinstance(c.get("an"), str):
                    kayit["an"] = c["an"]
                sonuc.append(kayit)
        except (TypeError, ValueError):
            continue
    return sonuc


class Kalicilik:
    def kalici_kayit(self):
        """aktif_durum satiri (dict; zamanlar epoch sn) ya da None (BOS ve bekleyen iade yok -> satir silinir)."""
        d = self.durum
        mod = d.mod
        if mod == BOS and not d.bekleyen_iade and not d.bekleyen_ceza:
            return None
        return {"mod": mod, "ders_id": d.ders_id, "oturum_id": (d.aktif_oturum or {}).get("id"),
                "bitis_ts": d.bitis_ts, "planlanan_sn": d.planlanan_sn, "ihtiyac_kaydi": d.ihtiyac_kaydi,
                "bekleyen_iade": d.bekleyen_iade,
                "asim_anahtar_ts": d.asim_anahtar_ts if d.asim_aktif else None,
                "bekleyen_ceza": json.dumps(d.bekleyen_ceza, sort_keys=True) if d.bekleyen_ceza else None}

    def geri_yukle(self, kayit, calisan_oturum, ust_sinir_sn=None):
        """Uygulama acilisi. kayit: aktif_durum (dict, zamanlar epoch) | None; calisan_oturum: work.get_active().

        - Mola suruyorsa kaldigi yerden devam; kapaliyken bittiyse ASIM + nazik mesaj. Kapaliyken biriken asim
          ust_sinir_sn ile sinirlanir (uygulama acikken birikmis asim aynen sayilir).
        - Ihtiyac molasi suruyorsa devam; kapaliyken bittiyse cezasiz biter, oturum duraklatilmis kalir.
        - Calisirken kapandiysa: acik 'work' olayi son canli anda kapatilir (kapali sure calisma sayilmaz),
          oturum duraklatilmis acilir: 'Oturum duraklatıldı, devam?'

        Calisma olayinin kapanis ani makinenin (geri alma duzeltmeli) saatinden DEGIL, onceki surecin kayitlarindan
        gelir: min(guncelleme_ts, calisma_siniri_ts). calisma_siniri_ts olay baslangici + monotonik gecen suredir;
        saat kapanmadan once ileri kaydirildiysa guncelleme_ts gelecekte kalir ama calisma bu siniri asmaz.
        WorkService.duraklat_at ayrica simdiyle ve azami parcayla kirpar.
        """
        d = self.durum
        self._saat_denetle()
        t = self.simdi()
        son_kayit = (kayit or {}).get("guncelleme_ts")
        calisma_siniri = (kayit or {}).get("calisma_siniri_ts")
        if son_kayit is not None and t < son_kayit:
            # Saat kapaliyken geri alinmis: en az son canli an kabul edilir (mola uzamaz, asim silinmez).
            fark = son_kayit - t
            self._geri_duzeltme += fark
            self.saat_geri_alindi += 1
            t = self.simdi()
        if ust_sinir_sn is None:
            ust_sinir_sn = self._ust_sinir()
        self._son_senkron = t
        self._son_senkron_m = self._senkron_monotonu()
        self._son_yenileme = None
        e = []
        if calisan_oturum:
            d.aktif_oturum = calisan_oturum
            d.ders_id = calisan_oturum.get("course_id")
        mod = (kayit or {}).get("mod")
        if kayit:
            d.bekleyen_iade = int(kayit.get("bekleyen_iade") or 0)
            d.bekleyen_ceza = _ceza_listesi(kayit.get("bekleyen_ceza"))
            if kayit.get("oturum_id") and calisan_oturum and kayit.get("oturum_id") != calisan_oturum.get("id"):
                mod = BOS                    # kayit baska (bitmis) bir oturuma ait: yalniz bekleyen iade alinir
            if kayit.get("ders_id") and not calisan_oturum and mod not in (None, BOS):
                d.ders_id = kayit.get("ders_id")   # molanin dersi (asim cezasi bu derse yazilir)
        son = (kayit or {}).get("guncelleme_ts") or t
        son = min(son, t)
        bitis = (kayit or {}).get("bitis_ts")
        etiket = None
        molada = False

        if mod in (MOLA, ASIM) and bitis is not None:
            molada = True
            if mod == MOLA and bitis > t:
                d.mola_modu = True
                d.bitis_ts = bitis
                d.planlanan_sn = int(kayit.get("planlanan_sn") or 0)
                kalan = self.kalan_sn()
                e += [ZamanGuncelle(dk_sn(kalan)), IlerlemeGuncelle(self._mola_yuzdesi(kalan))]
                etiket = f"MOLA: {kalan // 60} dk"
            else:
                d.asim_aktif = True                                     # acikken birikmis tam, kapaliyken sinirli
                asil = kayit.get("asim_anahtar_ts") if mod == ASIM else None
                d.asim_anahtar_ts = asil if asil is not None else bitis     # ceza anahtari: ASIL mola bitisi
                d.bitis_ts = asim_bitisini_sinirla(bitis, son, t, ust_sinir_sn)
                d.geri_mesaj = geri_donus_metni(t - bitis)
                e += self.asim_goster()
        elif mod == IHTIYAC and bitis is not None:
            if bitis > t:
                molada = True
                d.ihtiyac_modu = True
                d.bitis_ts = bitis
                d.planlanan_sn = IHTIYAC_SURE_SN
                d.ihtiyac_kaydi = kayit.get("ihtiyac_kaydi")
                kalan = self.kalan_sn()
                e += [ZamanGuncelle(dk_sn(kalan)), IlerlemeGuncelle(self._mola_yuzdesi(kalan))]
                etiket = "İhtiyaç molası sürüyor"
            # bittiyse: ceza yok, kayit zaten tam sure; oturum asagida duraklatilmis acilir

        if d.aktif_oturum:
            sid = d.aktif_oturum["id"]
            # Gecerli kayit yoksa (yazilamadi / baska oturuma ait) son canli an bilinmez: ts=None -> servis yedek
            # canlilik izini (kapanis_izi_durum.son_canli, ~60 sn'de bir) kullanir; o da yoksa olay baslangicinda kapatir.
            kapanis = None
            if mod not in (None, BOS):
                kapanis = son_kayit if son_kayit is not None else son
                if calisma_siniri is not None:
                    kapanis = min(kapanis, calisma_siniri)
            e.append(Grup([OturumuDuraklatAt(sid, kapanis)], log="[GeriYukle] oturum duraklatilamadi:"))
            d.duraklatildi = True
            if not molada:
                d.elle_duraklatti = True     # acilista duraklatilan oturumu yalniz Devam surdurur (kamera/durum degil)
            e.append(Grup([CalismaSuresiOku(sid, lambda sn: [DurumAyarla({"gecen_sn": float(sn or 0)})])],
                          log="[GeriYukle] sure okunamadi:"))
            if not molada:
                etiket = DURAKLATILDI_METNI
        if (etiket is None and not d.asim_aktif and not d.aktif_oturum and kayit and kayit.get("oturum_id")
                and (kayit or {}).get("mod") in (CALISMA, DURAKLAMA)):
            etiket = ONCEKI_OTURUM_KAYDEDILDI_METNI     # gun basi gecti: bakim oturumu son canli anda kapatti
        if etiket is None and not d.asim_aktif:
            etiket = self.bos_alt_yazi()
        if etiket is not None:
            e.append(EtiketGuncelle(etiket))
        if d.ders_id:
            e.append(BakiyeGoster(d.ders_id))
        return self.bekleyen_cezalar() + e + [DugmeleriGuncelle()]
