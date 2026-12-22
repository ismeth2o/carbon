"""Saat ileri alinmisken yazilmis (gelecek tarihli) oturumlarin onarimi.

Uygulama saat ileri alinmis hâlde acilip calisilirsa oturumlar gelecekteki bir gune yazilir; saat duzeltilince o calisma
"yarinin" hedefini, kilidini ve serisini onceden doldurur (borc kayitlari zaten DebtService._ileri_saat_kayitlarini_temizle
ile onariliyor). Acilista baslangici simdiden GELECEK_TOLERANS_SN'den fazla ileride olan BITMIS oturumlar
"yanlislikla basladi" (oturum_meta.yoksay = 1) isaretlenir: hicbir toplama (hedef, borc, kilit, seri, istatistik)
girmez ve mola odulu geri alinir (OturumMetaServisi.oturum_sonu_kaydet ile ayni yol). Kullaniciya bildirim yazilir;
oturum Gunluk sayfasinda gorunur kalir (silinmez). Saat yeniden ileri alinsa da ayni oturum her acilista yeniden
denetlenir (isaret kaldirilsa bile tarih gelecekte kaldikca yeniden konur).
"""
import logging
from datetime import datetime, timedelta

_log = logging.getLogger("derstakip.calisma")

GELECEK_TOLERANS_SN = 120           # kucuk (NTP) saat duzeltmeleri oturumu isaretlemez
BILDIRIM_BASLIGI = "Saat ileriyken kaydedilen çalışma sayılmadı"
BILDIRIM_METNI = ("Bilgisayarın saati ileri alınmışken {n} oturum gelecekteki bir güne kaydedilmiş. Bu oturumlar "
                  "hedefe, seriye ve istatistiğe sayılmadı; Günlük sayfasında görebilirsin.")


def _dt(metin):
    try:
        return datetime.fromisoformat(str(metin))
    except (TypeError, ValueError):
        return None


def gelecek_oturumlar(conn, simdi, tolerans_sn=GELECEK_TOLERANS_SN):
    """Baslangici simdi + tolerans'tan ileride olan, bitmis ve yoksayilmamis oturum id'leri."""
    esik = simdi + timedelta(seconds=tolerans_sn)
    on_suzgec = (simdi - timedelta(days=1)).date().isoformat()     # metin karsilastirmasi icin genis on suzgec
    try:
        satirlar = conn.execute(
            "SELECT w.id, w.started_at, COALESCE(m.yoksay, 0) FROM work_sessions w "
            "LEFT JOIN oturum_meta m ON m.session_id = w.id "
            "WHERE w.ended_at IS NOT NULL AND w.started_at > ?", (on_suzgec,)).fetchall()
    except Exception:                                   # oturum_meta yok (el yapimi DB)
        return []
    sonuc = []
    for sid, bas, yoksay in satirlar:
        d = _dt(bas)
        if d is None or yoksay:
            continue
        try:
            ileride = d > esik if (d.tzinfo is None) == (esik.tzinfo is None) else \
                d.replace(tzinfo=None) > esik.replace(tzinfo=None)
        except TypeError:
            continue
        if ileride:
            sonuc.append(int(sid))
    return sonuc


def gelecek_oturumlari_onar(services):
    """Acilista cagrilir. -> isaretlenen oturum id listesi. Hata disari firlatmaz."""
    try:
        sids = gelecek_oturumlar(services.db.conn, services.clock.now())
        if not sids:
            return []
        for sid in sids:
            services.oturum_meta.oturum_sonu_kaydet(sid, yoksay=1)
        _log.warning("saat ilerideyken yazilmis %d oturum yoksayildi: %s", len(sids), sids)
        bildirim = getattr(services, "notifications", None)
        if bildirim is not None:
            from services.notification_service import CAT_SYSTEM
            bildirim.create("gelecek_oturum", CAT_SYSTEM, BILDIRIM_BASLIGI, BILDIRIM_METNI.format(n=len(sids)),
                            ref_id=f"gelecek:{sids[0]}", is_important=True)
        return sids
    except Exception:
        _log.exception("gelecek tarihli oturumlar onarilamadi")
        return []
