"""Koc Yuksek mod: Claude Code PreToolUse kancasi (yalniz Python standart kutuphanesi; `python -I` ile calisir).

Claude Code her MCP araci (mcp__.*) cagrisindan once bu betigi calistirir (ayar: eklentiler/koc/kapi_calisma/
koc_ayar_yuksek.json, `onFailure: "block"`). Betik araci ve girdisini uygulamanin 127.0.0.1'deki kapi sunucusuna
(rastgele port + rastgele belirtec) sorar ve kararini Claude Code'a bildirir. Karari UYGULAMA verir (X1'in takdiri yok).
Her hata (sunucu yok, belirtec yanlis, zaman asimi, bozuk yanit) = deny. Betik baska hicbir sey yapmaz.
Kullanim: python -I kapi_kancasi.py --port <n>   (belirtec: ortam degiskeni CARBON_KOC_KAPI_BELIRTECI)
Belirtec komut satirinda gecmez: komut satiri surec listesinde ve Windows surec denetim kayitlarinda gorunur.
"""
import os
import json
import sys
import urllib.request

ZAMAN_ASIMI_SN = 290                       # kanca ayarindaki timeout (300) icinde kalir
MAX_GIRDI = 1_000_000
ORTAM_ADI = "CARBON_KOC_KAPI_BELIRTECI"


def _cikti(izin, neden):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "allow" if izin else "deny",
                                   "permissionDecisionReason": str(neden)[:500]}}


def _argumanlar(argv, ortam):
    if len(argv) != 2 or argv[0] != "--port":
        raise ValueError("argüman")
    port = int(argv[1])
    belirtec = str(ortam.get(ORTAM_ADI) or "")
    if not 0 < port < 65536 or not belirtec.isascii() or not belirtec.isalnum():
        raise ValueError("argüman")
    return port, belirtec


def varsayilan_gonder(port, belirtec, govde, zaman_asimi=ZAMAN_ASIMI_SN):
    """127.0.0.1'e POST (vekil sunucu KULLANILMAZ) -> sozluk."""
    istek = urllib.request.Request(f"http://127.0.0.1:{port}/karar", data=govde, method="POST",
                                   headers={"Content-Type": "application/json", "X-Koc-Belirtec": belirtec})
    acici = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with acici.open(istek, timeout=zaman_asimi) as y:
        return json.loads(y.read(100_000).decode("utf-8"))


def karar_ver(argv, girdi_metni, gonder=varsayilan_gonder, ortam=None):
    """-> kancanin stdout'una yazilacak sozluk. Hic istisna firlatmaz; her hata (belirtec yok dahil) deny."""
    try:
        port, belirtec = _argumanlar(argv, os.environ if ortam is None else ortam)
        veri = json.loads(girdi_metni[:MAX_GIRDI])
        if not isinstance(veri, dict) or not isinstance(veri.get("tool_name"), str):
            return _cikti(False, "Koç kapısı: araç bilgisi okunamadı.")
        govde = json.dumps({"tool_name": veri["tool_name"], "tool_input": veri.get("tool_input") or {}},
                           ensure_ascii=False).encode("utf-8")
        y = gonder(port, belirtec, govde)
        if not isinstance(y, dict) or not isinstance(y.get("izin"), bool):
            return _cikti(False, "Koç kapısı: karar okunamadı.")
        return _cikti(y["izin"], y.get("neden") or "")
    except Exception:                          # noqa: BLE001 - kapali-basarisiz
        return _cikti(False, "Koç kapısına ulaşılamadı; adım engellendi.")


def main():
    girdi = sys.stdin.buffer.read(MAX_GIRDI + 1).decode("utf-8", "replace")
    sys.stdout.write(json.dumps(karar_ver(sys.argv[1:], girdi)))      # yalniz ASCII: kod sayfasindan bagimsiz
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
