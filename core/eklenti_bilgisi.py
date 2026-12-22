"""Eklenti bilgisi: izin aciklamalari, durumlar ve EKLENTI sabitinin kod calistirmadan okunmasi."""
import ast
from dataclasses import dataclass, field
from pathlib import Path


IZIN_ACIKLAMALARI = {
    "surec_izleme": "Açık programların adlarını görür.",
    "surec_kapatma": "Listedeki oyun başlatıcılarını kapatır.",
    "ag_erisimi": "İnternete bağlanabilir (ör. bir yapay zekâ hizmetine istek gönderebilir).",
    "kisisel_notlar": "Günlük kapanış notlarının metnini okuyabilir.",
    "beyin_okuma": "Beyin (not kasası) klasörünü yalnızca okuyabilir.",
    "beyin_yazma": "Beyin klasöründe yalnızca notes/ders-takip/ altına günlük özet dosyası yazabilir.",
    "site_engelleme": "Ders oturumu sürerken seçtiğin siteleri bilgisayarda engellemesi için kurulu yardımcıya istek gönderir.",
    "yerel_ag_sunucusu": "Ev Wi-Fi'ında yalnız eşli telefonunun bağlanabileceği bir sunucu açar.",
    "oturum_yazma": "Telefonda çalıştığın süreleri kayıtlarına ekler.",
    "program_yazma": "Haftalık programını telefondan, bilgisayardaki kurallarla düzenletir.",
}
KAPALI, IZIN_BEKLIYOR, YUKLENDI, HATA, GECERSIZ = "kapali", "izin_bekliyor", "yuklendi", "hata", "gecersiz"
DURUM_METINLERI = {KAPALI: "Kapalı", IZIN_BEKLIYOR: "İzin bekliyor", YUKLENDI: "Etkin", HATA: "Hata",
                   GECERSIZ: "Geçersiz"}


def _acik_mi(v):
    return v is True or str(v).strip().lower() in ("1", "true", "evet", "on", "acik")


@dataclass
class EklentiBilgisi:
    kimlik: str                          # klasor adi
    yol: Path
    ad: str = ""
    surum: str = ""
    aciklama: str = ""
    izinler: list = field(default_factory=list)              # ZORUNLU izinler
    istege_bagli: list = field(default_factory=list)         # tek tek onaylanan isteğe bagli izinler
    durum: str = KAPALI
    hata: str = None
    iz: str = None
    modul: object = None

    def ornek_mi(self):
        return self.kimlik.startswith("_")


def bilgi_oku(init_yolu):
    """__init__.py'deki EKLENTI sabitini KOD CALISTIRMADAN okur. Donus: sozluk; gecersizse ValueError."""
    agac = ast.parse(Path(init_yolu).read_text(encoding="utf-8"), filename=str(init_yolu))
    for dugum in agac.body:
        if isinstance(dugum, ast.Assign) and any(isinstance(h, ast.Name) and h.id == "EKLENTI" for h in dugum.targets):
            veri = ast.literal_eval(dugum.value)
            break
    else:
        raise ValueError("EKLENTI sözlüğü bulunamadı")
    if not isinstance(veri, dict):
        raise ValueError("EKLENTI bir sözlük olmalı")
    eksik = [k for k in ("ad", "surum", "aciklama", "izinler") if k not in veri]
    if eksik:
        raise ValueError(f"EKLENTI eksik alanlar: {', '.join(eksik)}")
    if not isinstance(veri["izinler"], (list, tuple)) or not all(isinstance(i, str) for i in veri["izinler"]):
        raise ValueError("izinler bir metin listesi olmalı")
    ib = veri.get("istege_bagli_izinler", [])
    if not isinstance(ib, (list, tuple)) or not all(isinstance(i, str) for i in ib):
        raise ValueError("istege_bagli_izinler bir metin listesi olmalı")
    if set(ib) & set(veri["izinler"]):
        raise ValueError("bir izin hem zorunlu hem isteğe bağlı olamaz")
    return veri
