"""Oturum durumu: modlar, sabitler/metinler, bicim yardimcilari ve OturumDurumu (Qt'siz, saf veri + kural).

core/oturum_makinesi.OturumMakinesi bu durumu olaylarla degistirir. Geriye uyum: tum adlar core.oturum_makinesi
uzerinden de erisilir (om.BOS, om.sure_yaz, om.OturumDurumu ...).
"""
from dataclasses import dataclass, field
from typing import Any, Optional

# ----------------------------------------------------------------------------- modlar
BOS = "BOS"
CALISMA = "CALISMA"
DURAKLAMA = "DURAKLAMA"
MOLA = "MOLA"
IHTIYAC = "IHTIYAC"
ASIM = "ASIM"

IHTIYAC_SURE_SN = 300          # ihtiyac molasi 5 dk
IHTIYAC_GUNLUK_HAK = 2         # varsayilan (break.need_break_daily_quota)
KAPALI_ASIM_UST_SINIR_DK = 15  # varsayilan (break.kapali_asim_ust_sinir_dk)
DEVAM_IPUCU = "çalışmaya dönmek için Devam'a bas"
DURAKLATILDI_METNI = "Oturum duraklatıldı, devam?"
ONCEKI_OTURUM_KAYDEDILDI_METNI = "Önceki oturum son çalışma anında kaydedildi · yeniden başlamak için Başlat"
ASKIYA_ALMA_ESIK_SN = 60      # iki yenileme arasi bundan uzunsa bilgisayar uyudu/dondu sayilir (zamanlayici 1 sn)
UYKU_METNI = "Bilgisayar uykudaydı, oturum duraklatıldı"
IHTIYAC_BITTI_METNI = "İhtiyaç molası bitti — " + DEVAM_IPUCU
KAMERA_TELEFON_METNI = "Telefon algılandı · durduruldu"
KAMERA_KISI_METNI = "Kişi yok · durduruldu"
ALGILAMA_PAYI_SN = 1          # mola bitisi en gec bu kadar gec algilanirsa asim bitis aninda degil algilamada baslar
_TOLERANS = 1e-6              # kayan nokta saat farklari (sinirda 0.9999999 -> 1)
SAAT_GERI_TOLERANS_SN = 2     # duvar saati monotonigin bu kadardan fazla gerisine duserse "saat geri alindi"
AZAMI_PARCA_DK = 240          # varsayilan (work.azami_parca_dk; 0 = kapali): bu kadar kesintisiz sayilan calisma duraklatilir
AZAMI_PARCA_METNI = "{sure} ara vermeden sayıldı; oturum duraklatıldı. Hâlâ çalışıyorsan Devam'a bas."


# ----------------------------------------------------------------------------- bicim yardimcilari
def sure_yaz(toplam_sn):
    """Eski _format_time_str: '0 dk', '45 sn', '5 dk', '5 dk 3 sn', '1 sa 2 dk'."""
    if toplam_sn <= 0:
        return "0 dk"
    m, s = divmod(int(toplam_sn), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h} sa {m} dk"
    elif m > 0 and s > 0:
        return f"{m} dk {s} sn"
    elif m > 0:
        return f"{m} dk"
    else:
        return f"{s} sn"


def dk_sn(sn):
    m, s = divmod(int(sn), 60)
    return f"{m:02d}:{s:02d}"


def asim_bitisini_sinirla(bitis, son_canli, simdi, ust_sinir_sn):
    """Uygulama kapali/askidayken biriken asimi sinirlayan TEK kural (geri_yukle ve uyku ayni).
    Acikken (son canli ana kadar) biriken asim aynen, sonrasi (kapali/uykuda) en fazla ust_sinir_sn sayilir.
    -> yeni 'bitis' (asim = simdi - yeni bitis)."""
    acik_asim = max(0.0, son_canli - bitis)
    kapali_asim = max(0.0, simdi - max(bitis, son_canli))
    return simdi - (acik_asim + min(kapali_asim, max(0.0, ust_sinir_sn)))


def geri_donus_metni(bitis_once_sn):
    """Kapanip acilinca: 'Molan X dk önce bitti, dönelim mi?' (destekleyici, suclamayan ton)."""
    dk = int(bitis_once_sn // 60)
    ne_zaman = f"{dk} dk önce" if dk >= 1 else "az önce"
    return f"Molan {ne_zaman} bitti, dönelim mi? Devam ya da Durdur"


# ----------------------------------------------------------------------------- durum
@dataclass
class OturumDurumu:
    aktif_oturum: Optional[dict] = None
    ders_id: Any = None
    gecen_sn: float = 0.0           # gosterilen calisma suresi (saniye, gercek zaman)
    duraklatildi: bool = False
    telefon_duraklatti: bool = False
    kisi_duraklatti: bool = False
    elle_duraklatti: bool = False   # kullanici (ya da uyku/acilis) duraklatti: kamera kendiliginden surdurmez
    mola_modu: bool = False
    ihtiyac_modu: bool = False
    bitis_ts: Optional[float] = None  # mola/ihtiyac bitis ani (epoch sn); ASIM'da mola bitis ani
    planlanan_sn: int = 0
    asim_aktif: bool = False        # mola suresi doldu, Devam/Durdur bekleniyor
    ihtiyac_kaydi: Any = None       # need_breaks satir id'si
    bekleyen_iade: int = 0          # yazilamamis iade (sonraki denemede yazilir)
    geri_mesaj: Optional[str] = None  # kapanip acilinca asimda gosterilen nazik metin
    asim_anahtar_ts: Optional[float] = None  # asimin ASIL mola bitisi (epoch): ceza anahtari; bitis_ts sinirlansa da sabit
    bekleyen_ceza: list = field(default_factory=list)  # yazilamamis asim cezalari [{"ders_id","sn","anahtar"}]

    def asim_suruyor(self):
        """Mola suresi doldu, kullanici henuz Devam/Durdur'a basmadi (asim sayiyor)."""
        return bool(self.asim_aktif)

    @property
    def mod(self):
        if self.ihtiyac_modu:
            return IHTIYAC
        if self.mola_modu:
            return MOLA
        if self.asim_suruyor():
            return ASIM
        if self.aktif_oturum:
            return DURAKLAMA if self.duraklatildi else CALISMA
        return BOS

    def dugmeler(self):
        """Ana dugmelerin etkinligi (eski _update_buttons kurali)."""
        aktif = bool(self.aktif_oturum)
        durak = bool(self.duraklatildi)
        molada = bool(self.ihtiyac_modu or self.mola_modu)
        asim = self.asim_suruyor()
        return {
            "baslat": not molada and not asim,
            "duraklat": aktif and not durak and not molada,
            "devam": (aktif and durak) or molada or asim,
            "durdur": aktif or molada or asim,
            "ihtiyac": not self.mola_modu,
            "molada": molada,
        }


def kamera_etiketi(durum):
    """Kamera bayragi suruyorsa durum metni (kisi yoklugu once), yoksa None."""
    if durum.kisi_duraklatti:
        return KAMERA_KISI_METNI
    if durum.telefon_duraklatti:
        return KAMERA_TELEFON_METNI
    return None
