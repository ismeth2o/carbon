"""Biten calisma oturumlarinin TEK sorgusu ("net gun toplami"): hedef / borc / kilit okuyucusu, istatistik, grafik ve
takvim ayni kurali kullanir.

Kural:
- Yalniz biten oturumlar (net_seconds IS NOT NULL); calisan oturum ayrica (ProgramServisi.canli_sn) eklenir.
- Oturum TUMUYLE basladigi mantiksal gune sayilir (core.gun; gun basindan once baslayan onceki gune). Gun basini
  kesintisiz asan oturum bolunmez (kasitli kural); duraklatilip gun basindan sonra surdurulen oturum zaten
  WorkService tarafindan iki oturuma bolunur.
- "Yanlislikla basladi" (oturum_meta.yoksay = 1) oturumlar hicbir toplama girmez. Gunluk sayfasi onlari listede
  gosterir (silinebilsin) ama toplamaz.
- dersli=True: silinmis derslerin oturumlari (courses satiri yok) gosterim sorgularinda gorunmez.
"""
from core.gun import mantiksal_aralik, ts_mantiksal_gun


def yoksay_kosulu(conn, takma="w"):
    """yoksay=1 oturumlarini disarida birakan (join, where) SQL parcalari. oturum_meta tablosu/yoksay kolonu yoksa
    ('', '') -> tum oturumlar sayilir."""
    try:
        kolonlar = {r[1] for r in conn.execute("PRAGMA table_info(oturum_meta)").fetchall()}
    except Exception:
        kolonlar = set()
    if "yoksay" not in kolonlar or "session_id" not in kolonlar:
        return "", ""
    return (f" LEFT JOIN oturum_meta ym ON ym.session_id = {takma}.id", " AND COALESCE(ym.yoksay, 0) = 0")


def bitmis_oturumlar_aralik(conn, bas_iso, bit_iso, dersli=True, pozitif=False):
    """[bas_iso, bit_iso) araliginda BASLAYAN biten, yoksayilmamis oturumlar (sqlite satirlari; started_at sirali).
    Alanlar: id, course_id, started_at, ended_at, net_seconds (+ dersli ise course_name, course_color).
    pozitif=True: net_seconds > 0 olanlar."""
    katil, kosul = yoksay_kosulu(conn, "ws")
    ders = " JOIN courses c ON c.id = ws.course_id" if dersli else ""
    alanlar = "ws.id, ws.course_id, ws.started_at, ws.ended_at, ws.net_seconds"
    if dersli:
        alanlar += ", c.name AS course_name, c.color AS course_color"
    ek = " AND ws.net_seconds > 0" if pozitif else ""
    return conn.execute(
        f"SELECT {alanlar} FROM work_sessions ws{ders}{katil} WHERE ws.net_seconds IS NOT NULL{ek} "
        f"AND ws.started_at >= ? AND ws.started_at < ?{kosul} ORDER BY ws.started_at, ws.id", (bas_iso, bit_iso)).fetchall()


def bitmis_oturumlar(conn, bas_gun, bit_gun, settings=None, dersli=True, pozitif=False):
    """bas_gun..bit_gun (dahil) mantiksal gunlerinde baslayan biten, yoksayilmamis oturumlar."""
    b, s = mantiksal_aralik(bas_gun, bit_gun, settings)
    return bitmis_oturumlar_aralik(conn, b, s, dersli=dersli, pozitif=pozitif)


def gun_ders_toplamlari(conn, gun, settings=None, dersli=False):
    """Mantiksal gun -> {ders_id: net saniye} (biten, yoksayilmamis oturumlar)."""
    sonuc = {}
    for r in bitmis_oturumlar(conn, gun, gun, settings, dersli=dersli):
        sonuc[r["course_id"]] = sonuc.get(r["course_id"], 0) + int(r["net_seconds"] or 0)
    return sonuc


def gunlere_dagit(satirlar, settings=None):
    """satirlar -> {'YYYY-MM-DD': net saniye} (oturum basladigi mantiksal gune)."""
    sonuc = {}
    for r in satirlar:
        g = ts_mantiksal_gun(r["started_at"], settings)
        if g:
            sonuc[g] = sonuc.get(g, 0) + int(r["net_seconds"] or 0)
    return sonuc
