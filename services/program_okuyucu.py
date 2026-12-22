"""Ders bazli gunluk calisma okuyuculari: mantiksal gun toplami ve canli oturum eklemeli hali."""
from datetime import date

from core.gun import ts_mantiksal_gun


class _GunBasiAyari:
    """Yalniz general.day_start_hour veren ayar (saat_fonksiyonu ile; ayar degisikligi hemen gecerli)."""
    def __init__(self, saat_fonksiyonu):
        self._f = saat_fonksiyonu

    def get(self, anahtar, varsayilan=None):
        return self._f() if anahtar == "general.day_start_hour" else varsayilan


def mantiksal_okuyucu(db, saat_fonksiyonu):
    """tarih_iso -> {ders_id: net saniye}: URETIMDEKI tek gun toplami (services/calisma_sorgusu): biten, yoksayilmamis
    oturumlar basladiklari mantiksal gune (01:00'deki calisma onceki gune) sayilir. Istatistik, takvim, hedef ve borc
    ayni sorguyu kullanir."""
    from services.calisma_sorgusu import gun_ders_toplamlari
    ayar = _GunBasiAyari(saat_fonksiyonu)

    def oku(tarih_iso):
        return gun_ders_toplamlari(db.conn, date.fromisoformat(str(tarih_iso)[:10]), ayar)
    return oku


def canli_okuyucu(services, ayar):
    """tarih_iso -> {ders_id: net_sn}: calisan oturum (WorkService.get_active) o mantiksal gunde basladiysa timeline'dan
    hesaplanan net calisma suresi (duraklama/mola/asim ayri olay turu oldugu icin dusulur). Oturum yoksa {}."""
    def oku(tarih_iso):
        work = getattr(services, "work", None)
        if work is None:
            return {}
        aktif = work.get_active()
        if not aktif or aktif.get("net_seconds") is not None:
            return {}
        if ts_mantiksal_gun(aktif.get("started_at"), ayar) != str(tarih_iso)[:10]:
            return {}
        sn = int(work.compute_net_seconds(aktif["id"]) or 0)
        return {aktif["course_id"]: sn} if sn > 0 else {}
    return oku
