"""Oturuma bagli ek tablolarin (oturum_meta, oturum_notu, oturum_sonuc_ek) temizligi.

Bu tablolar ek sema olarak eklendi (database/ekler, yalniz CREATE IF NOT EXISTS) ve work_sessions'a yabanci anahtarla
bagli degil: oturum silinince satirlari yetim kalir. Oturum (ya da dersi) silinirken bu yardimci cagrilir.
Commit etmez (cagiranin islemine katilir).
"""
OTURUM_EK_TABLOLARI = ("oturum_meta", "oturum_notu", "oturum_sonuc_ek")


def oturum_eklerini_sil(conn, oturum_idleri):
    """Verilen oturum id'lerinin ek satirlarini siler (tablo yoksa atlanir). -> silinen satir sayisi."""
    idler = [int(i) for i in oturum_idleri or () if i is not None]
    if not idler:
        return 0
    var = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    n = 0
    for tablo in OTURUM_EK_TABLOLARI:
        if tablo not in var:
            continue
        for i in range(0, len(idler), 500):                    # SQLite degisken siniri
            parca = idler[i:i + 500]
            n += conn.execute(f"DELETE FROM {tablo} WHERE session_id IN ({','.join('?' * len(parca))})",
                              parca).rowcount
    return n
