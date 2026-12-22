"""Windows sistem araclarinin (tasklist, taskkill) tam yolu.

Yalin ad ("taskkill") ile cagrilinca Windows once uygulamanin ve calisma klasorunun icine bakar; oraya ayni adla
birakilmis bir program bizim yerimize calisabilir. Bu yuzden Windows'ta %SystemRoot%\\System32 altindaki tam yol
kullanilir. Windows disinda (testler) yalin ad doner.
"""
import os
import ntpath

_IZINLI = {"tasklist", "taskkill"}


def sistem_araci(ad, isletim=None, ortam=None):
    if ad not in _IZINLI:
        raise ValueError(f"bilinmeyen sistem aracı: {ad}")
    if (isletim or os.name) != "nt":
        return ad
    kok = (ortam if ortam is not None else os.environ).get("SystemRoot", "").strip()
    if not kok or not ntpath.isabs(kok) or kok.startswith("\\\\"):
        kok = r"C:\Windows"
    return ntpath.join(kok, "System32", ad + ".exe")
