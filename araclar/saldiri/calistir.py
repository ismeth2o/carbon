"""Saldiri benzetimini calistirir ve sonuc tablosunu yazar. YALNIZ yerel: sunucu 127.0.0.1'de, gecici veritabaniyla
kurulur; gercek derslik.db'ye, ayarlara, telefona ya da agdaki baska bir cihaza dokunulmaz. Yalniz standart kutuphane.

  python araclar/saldiri/calistir.py            # hepsi
  python araclar/saldiri/calistir.py udp_kesif  # tek senaryo
  python araclar/saldiri/calistir.py --json sonuc.json
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from araclar.saldiri import saldirilar as sd                    # noqa: E402
from araclar.saldiri.ortam import Ortam                         # noqa: E402


def calistir(adlar=None):
    sonuclar = []
    secilen = [f for f in sd.HEPSI if not adlar or f.__name__ in adlar]
    if not adlar or "alt_ag_filtresi" in adlar:
        sonuclar += sd.alt_ag_filtresi()
    for f in secilen:
        with Ortam() as o:                                       # her senaryo temiz bir PC ile
            o.eslestir()
            bas = time.perf_counter()
            try:
                r = f(o)
            except Exception as e:                               # noqa: BLE001
                r = [sd.Sonuc("?", f.__name__, "HATA", f"{type(e).__name__}: {e}")]
            for x in r:
                x.veri["sure_sn"] = round(time.perf_counter() - bas, 2)
            sonuclar += r
    return sonuclar


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    cikti = None
    if "--json" in argv:
        i = argv.index("--json")
        cikti = argv[i + 1]
        del argv[i:i + 2]
    sonuclar = calistir(argv or None)
    for x in sonuclar:
        print(f"[{x.sonuc:10}] {x.alan:8} {x.ad}\n             {x.ayrinti}")
    sayim = {}
    for x in sonuclar:
        sayim[x.sonuc] = sayim.get(x.sonuc, 0) + 1
    print("\nOzet:", sayim)
    if cikti:
        Path(cikti).write_text(json.dumps([x.__dict__ for x in sonuclar], ensure_ascii=False, indent=1, default=str),
                               encoding="utf-8")
    return 1 if any(x.sonuc in ("BASARILI", "HATA") for x in sonuclar) else 0


if __name__ == "__main__":
    sys.exit(main())
