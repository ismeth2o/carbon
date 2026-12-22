"""POST /v2/takvim-engel/acil (esdeger /v2/takvim/acil): telefondan gunluk acil hak (Asama 3, fikir 2; ANA is parcacigi).

Sozlesme docs/ASAMA3_SOZLESME.md 3. Govde YALNIZ {"gun": "YYYY-MM-DD"} (telefonun bugunu). Kurallar ve saat hileleri
services/takvim_engel_servisi.py (acil_kullan); izin durum_api.takvim_acil_kullan'da (takvim_gevsetme_izni: telefon icin
istege bagli program_yazma). Basarida PC site engeli hemen yeniden karar verir ve cevap GET /v2/takvim-engel bicimidir.
"""
import json
import logging

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")


def _govde_gunu(govde):
    """Govde -> gun metni | None (bicim bozuk). Tam olarak {"gun": "YYYY-MM-DD"} ve gecerli bir tarih olmali."""
    from services.takvim_engel_servisi import iso_gun
    try:
        veri = json.loads(govde.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError, AttributeError):
        return None
    if not isinstance(veri, dict) or set(veri) != {"gun"} or iso_gun(veri["gun"]) is None:
        return None
    return veri["gun"]


def takvim_acil_yolu(servis, metot, sorgu, govde):
    """servis: EsitlemeServisi. Donus (durum, nesne)."""
    from services import takvim_engel_servisi as tk
    if sorgu:
        return 400, {"hata": "gecersiz_sorgu"}
    if metot != "POST":
        return 405, {"hata": "metot"}
    gun = _govde_gunu(govde or b"")
    if gun is None:
        return 400, {"hata": "gecersiz_govde"}
    api = servis.api
    if not hasattr(api, "takvim_acil_kullan"):
        return 404, {"hata": "bulunamadi"}
    try:
        sonuc = dict(api.takvim_acil_kullan(gun))
    except PermissionError:
        return 403, {"hata": "izin_yok", "mesaj": tk.M_ACIL_IZIN_YOK}
    except ValueError:
        return 400, {"hata": "gun_uyusmuyor"}
    if not sonuc.get("tamam"):
        return 409, {"hata": tk.HAK_YOK, "mesaj": sonuc.get("mesaj") or tk.M_HAK_YOK}
    motor = servis._motor()                          # PC site engeli hemen yeniden karar versin
    if motor is not None and hasattr(motor, "takvim_degisti"):
        try:
            motor.takvim_degisti()
        except Exception as e:                       # noqa: BLE001
            _log.warning("engel yeniden değerlendirilemedi: %s", e)
    return servis.takvim()
