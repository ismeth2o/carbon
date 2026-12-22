"""Oturum makinesinin YAN ETKI tanimlari (veri siniflari; davranis yok).

core/oturum_makinesi.OturumMakinesi olaylari bu etkilerin listesini dondurur; alan etkilerini
services/mola_asim_servisi.MolaAsimServisi (DB, servisler), arayuz etkilerini ana sayfa uygular. Uygulama kurallari
(sira, Grup = try blogu, DurumAyarla, okuma etkilerinin devam() geri cagrisi) core/oturum_makinesi.py basinda.
Geriye uyum: tum adlar core.oturum_makinesi uzerinden de erisilir (om.Grup, om.WorkStop ...).
"""
from dataclasses import dataclass
from typing import Any, Callable, Optional

# ----------------------------------------------------------------------------- yan etkiler
# Alan (domain) etkileri - MolaAsimServisi uygular
@dataclass
class WorkPause:
    oturum_id: Any


@dataclass
class WorkResume:
    oturum_id: Any


@dataclass
class WorkStop:
    """Oturumu bitirir. son_calisma_aninda=True: su an degil son calisma aninda (mola/asim/ihtiyac surerken Durdur)."""
    oturum_id: Any
    son_calisma_aninda: bool = False


@dataclass
class MolaDus:
    """Genel havuzdan (course_id=0) planli mola dusumu."""
    sn: int


@dataclass
class IadeYaz:
    """Kullanilmayan mola suresi iadesi (break_refund). Basarisizsa durum.bekleyen_iade'de kalir."""
    sn: int


@dataclass
class CezaYaz:
    """Asim cezasi (penalties.apply_unauthorized_break, ref_event_id = anahtar 'asim:<ders>:<asil mola bitisi>'; ayni
    asim ikinci kez cezalandirilmaz). Yazilamazsa durum.bekleyen_ceza'ya eklenir ve sonraki olayda yeniden denenir."""
    ders_id: Any
    sn: int
    anahtar: Optional[str] = None
    an: Optional[str] = None        # asimin cezalandigi ilk deneme ani (ISO); katsayi o anki ders ayarindan okunur


@dataclass
class IhtiyacKapat:
    """need_breaks.used_seconds'i gercek kullanilan sureye ceker."""
    kayit_id: Any
    kullanilan_sn: int


@dataclass
class OturumuDuraklatAt:
    """Kapanista acik kalan 'work' olayini ts (son canli an, epoch) aninda kapatip 'paused' acar:
    uygulama kapaliyken gecen sure calisma sayilmaz. ts=None: son canli an bilinmiyor (servis yedek izi kullanir).
    once: ayni surecteki duraklatma icin 'kac saniye once' (gercek gecen sure). Verilirse ts yerine kullanilir: makinenin
    duzeltilmis saati ile olayin duvar saati, saat geri alindiginda ayri tabandadir; sure ise iki tarafta aynidir."""
    oturum_id: Any
    ts: float
    once: Optional[float] = None


@dataclass
class BakiyeOku:
    devam: Callable


@dataclass
class IhtiyacHakkiOku:
    """devam(bugun_kullanilan, gunluk_hak)"""
    devam: Callable


@dataclass
class IhtiyacKaydet:
    """need_breaks'e kayit (once yazilir; yazilamazsa mola baslamaz). devam(kayit_id)"""
    ders_id: Any
    sn: int
    devam: Callable


@dataclass
class CalismaSuresiOku:
    """devam(net_saniye) - oturumun DB'deki net calisma suresi."""
    oturum_id: Any
    devam: Callable


# Durum / denetim etkileri
@dataclass
class DurumAyarla:
    alanlar: dict


@dataclass
class Grup:
    etkiler: list
    log: Optional[str] = None                 # hata olursa gunluge "{log} {e}" (MolaAsimServisi)
    hata_durumu: Optional[dict] = None        # hata olursa durum alanlari
    mesaj: Optional[tuple] = None             # hata olursa (tur, baslik, sablon) -> sablon.format(e=hata)


@dataclass
class Log:
    metin: str


# Arayuz etkileri - sayfa uygular
@dataclass
class ZamanGuncelle:
    metin: str


@dataclass
class IlerlemeGuncelle:
    yuzde: int


@dataclass
class EtiketGuncelle:
    metin: str


@dataclass
class CalisiyorEtiketi:
    """'Çalışılıyor · <Ders>' (ders adi servisten okunur)."""
    ders_id: Any


@dataclass
class DugmeleriGuncelle:
    pass


@dataclass
class BakiyeGoster:
    ders_id: Any


@dataclass
class OzetGuncelle:
    pass


@dataclass
class DersleriYenile:
    pass


@dataclass
class Mesaj:
    tur: str            # "uyari" | "bilgi" | "kritik"
    baslik: str
    metin: str


@dataclass
class Sinyal:
    ad: str             # "oturum_basladi" | "oturum_bitti"
    veri: Any = None
