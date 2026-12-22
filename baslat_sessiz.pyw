"""Konsolsuz baslatici (Windows acilisi icin): proje kokunu sys.path'e ve cwd'ye ayarlar, app.main.calistir()'i cagirir
(acilis hatasi carbon_hata.log'a yazilir). Ice aktarma hatasi (eksik paket, bozuk modul) da ayni kayda yazilir."""
import os
import sys

KOK = os.path.dirname(os.path.abspath(__file__))
os.chdir(KOK)
if KOK not in sys.path:
    sys.path.insert(0, KOK)


def _ice_aktarma_hatasi(hata):
    import traceback
    from datetime import datetime
    try:
        with open(os.path.join(KOK, "carbon_hata.log"), "a", encoding="utf-8") as f:
            f.write(f"\n--- {datetime.now().isoformat(timespec='seconds')} (açılış, içe aktarma) ---\n")
            f.write("".join(traceback.format_exception(type(hata), hata, hata.__traceback__)))
    except OSError:
        pass


if __name__ == "__main__":
    try:
        from app.main import calistir
    except Exception as e:                          # noqa: BLE001
        _ice_aktarma_hatasi(e)
        sys.exit(1)
    calistir()
