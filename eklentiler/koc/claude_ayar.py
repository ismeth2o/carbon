"""Koc: claude ayar dosyasi (izin kurallari, kanca) uretimi, birebir dogrulanmasi ve yazimi."""
import json
import os
import re
import sys
from pathlib import Path

from .koc_temel import (
    AYAR_DOSYASI, VARSAYILAN_BEYIN, COMPANION_KLASORU, ek_klasor_gecerli, DERSLIK_DB, WEB_ARACLARI, VARSAYILAN_MODEL,
    CHROME_MCP_KURALI, KANCA_BETIGI, KANCA_ESLESTIRICI, KANCA_ZAMAN_ASIMI_SN, SABIT_DENY)
from .web_kapsami import _DOMAIN_KURALI_RE, model_dogrula, host_gecerli_mi, WebKapsami


def posix_yol(yol):
    """Izin kurali yolu (belgeye gore Windows yolu POSIX bicimine cevrilir): C:\\Beyin\\x -> //c/Beyin/x."""
    p = str(yol).replace("\\", "/")
    m = re.match(r"^([A-Za-z]):/(.*)$", p)
    return f"//{m.group(1).lower()}/{m.group(2)}" if m else p


def kanca_ayari(port, python=None):
    """Yuksek modun TEK kancasi: her mcp__ aracindan once kapi_kancasi.py (exec bicimi, kabuk yok, -I yalitik).
    Belirtec komut satirinda/ayar dosyasinda YOKTUR: claude surecinin ortamindaki KANCA_BELIRTEC_ORTAMI degiskeniyle
    kancaya gecer (komut satiri surec listesinde ve Windows surec denetim kayitlarinda gorunur)."""
    return {"PreToolUse": [{"matcher": KANCA_ESLESTIRICI, "hooks": [{
        "type": "command", "command": str(python or sys.executable),
        "args": ["-I", str(KANCA_BETIGI), "--port", str(int(port))],
        "timeout": KANCA_ZAMAN_ASIMI_SN, "onFailure": "block"}]}]}


def kanca_dogrula(hooks):
    """Kanca ayari birebir beklenen yapida mi? Degilse ValueError (baska olay/komut/betik eklenemez)."""
    try:
        if set(hooks) != {"PreToolUse"} or len(hooks["PreToolUse"]) != 1:
            raise ValueError
        giris = hooks["PreToolUse"][0]
        if set(giris) != {"matcher", "hooks"} or giris["matcher"] != KANCA_ESLESTIRICI or len(giris["hooks"]) != 1:
            raise ValueError
        h = giris["hooks"][0]
        if set(h) != {"type", "command", "args", "timeout", "onFailure"} or h["type"] != "command":
            raise ValueError
        if h["onFailure"] != "block" or not isinstance(h["timeout"], int) or not 1 <= h["timeout"] <= 600:
            raise ValueError
        komut = str(h["command"])
        if not os.path.isabs(komut) or not re.fullmatch(r"pythonw?(\d+(\.\d+)?)?(\.exe)?",
                                                         os.path.basename(komut).lower()):
            raise ValueError
        a = h["args"]
        if (not isinstance(a, list) or len(a) != 4 or a[0] != "-I" or a[2] != "--port"
                or os.path.normcase(os.path.abspath(a[1])) != os.path.normcase(str(KANCA_BETIGI))
                or not str(a[3]).isdigit() or not 0 < int(a[3]) < 65536):
            raise ValueError
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise ValueError("ayar: kanca yapısı beklenenden farklı") from None
    return True


def ayar_icerigi(beyin_yolu=VARSAYILAN_BEYIN, db_yolu=DERSLIK_DB, kapsam=None, kisisel=False, kanca=None,
                 ek_klasor=COMPANION_KLASORU):
    """koc_ayar.json icerigi: hook'lar kapali, varsayilan izin kipi, arac + hassas yol deny kurallari ve calisma
    klasoru disindaki okumalari engelleme. Kural sozdizimi (code.claude.com/docs/en/permissions): `Read(//c/...)` = mutlak
    yol (Windows'ta C:\\x -> //c/x), `Read(~/...)` = ev klasoru; deny kurallari Grep/Glob icin de gecerlidir (en iyi
    cabayla). `WebFetch(domain:host)` = yalniz o host (alt alan adlari dahil degil).
    kapsam: WebKapsami (None = Sonnet, link yok: WebFetch ve WebSearch deny). kisisel: True ise `*_kisisel.md` deny
    kurali KONMAZ (yalniz kisisel_notlar izni + beyin_kisisel_notlar ayari acikken).
    kanca: kapi sunucusunun portu — herhangi bir web araci acikken (kapsam.kapili) ZORUNLU (belirtec ayara yazilmaz,
    ortamla gecer); o zaman hook'lar acilir ve tek
    kanca kapi kancasidir (guvenlik 8). Web kapaliyken verilmez. Chrome kapaliyken tum Chrome araclari deny."""
    kapsam = kapsam or WebKapsami()
    if kapsam.chrome and not kanca:
        raise ValueError("Chrome açıkken kapı kancası zorunlu")
    if kapsam.kapili and not kanca:
        raise ValueError("internet açıkken kapı kancası zorunlu")
    if kanca and not kapsam.kapili:
        raise ValueError("kanca yalnız internet açıkken kullanılabilir")
    deny = list(SABIT_DENY)
    if not kapsam.fetch:
        deny.append("WebFetch")
    if not kapsam.search:
        deny.append("WebSearch")
    if kapsam.chrome:
        from .kapi import yasak_kurallari
        deny += yasak_kurallari()
    else:
        deny.append(CHROME_MCP_KURALI)
    for kok in dict.fromkeys([VARSAYILAN_BEYIN, str(beyin_yolu or VARSAYILAN_BEYIN)]):
        p = posix_yol(kok).rstrip("/")
        pc = f"//C:/{p[4:]}" if re.match(r"^//[a-z]/", p) else p           # belgeyle uyumsuz ihtimale karsi ikinci bicim
        for taban in dict.fromkeys([p, pc]):
            deny.append(f"Read({taban}/.claude/**)")
            if not kisisel:
                deny.append(f"Read({taban}/**/*_kisisel.md)")
            # Gunluk/oturum/konu kayitlari: ek klasorun adi ne olursa olsun kasanin her yerinde kapali
            deny += [f"Read({taban}/**/Journal*)", f"Read({taban}/**/Last-Session*)", f"Read({taban}/**/Threads*)"]
            for ek in dict.fromkeys(x for x in (COMPANION_KLASORU, ek_klasor_gecerli(ek_klasor)) if x):
                deny += [f"Read({taban}/{ek}/Journal*)", f"Read({taban}/{ek}/Last-Session*)", f"Read({taban}/{ek}/Threads*)"]
    if db_yolu:                                                       # uygulamanin kendi veritabani
        d = posix_yol(db_yolu)
        deny += [f"Read({d})", f"Read({d}-wal)", f"Read({d}-shm)", f"Read({d}-journal)"]
    deny = list(dict.fromkeys(deny))
    izin = {"defaultMode": "default"}
    allow = kapsam.izin_kurallari()
    if allow:
        izin["allow"] = allow
    izin["deny"] = deny
    izin["blockReadsOutsideWorkingDirectories"] = True
    if kapsam.kapili:
        return {"disableAllHooks": False, "permissions": izin, "hooks": kanca_ayari(kanca)}
    return {"disableAllHooks": True, "permissions": izin}


def ayari_dogrula(ayar, model=VARSAYILAN_MODEL):
    """Uretilen ayarin son denetimi; uygunsuzsa ValueError. Sonnet'te WebSearch ya da kisitsiz WebFetch izni,
    her modda web disinda bir allow kurali, eksik sabit deny ya da gevsek kip/hook ayari reddedilir.
    Hook'lar YALNIZ web izni (allow) varken ve yalniz birebir kapi kancasiyla acik olabilir; web izni varken kanca
    ZORUNLU (guvenlik 8). Sonnet'te Chrome araclari her zaman deny."""
    model = model_dogrula(model)
    izin = ayar.get("permissions") if isinstance(ayar, dict) else None
    if not isinstance(izin, dict) or set(ayar) - {"disableAllHooks", "permissions", "hooks"}:
        raise ValueError("ayar: hook'lar kapalı olmalı")
    web_izni = bool(izin.get("allow"))
    deny0 = set(izin.get("deny") or ())
    if "hooks" in ayar or ayar.get("disableAllHooks") is not True:
        if ayar.get("disableAllHooks") is not False or "hooks" not in ayar or not web_izni:
            raise ValueError("ayar: hook'lar kapalı olmalı")
        kanca_dogrula(ayar["hooks"])
        from .kapi import yasak_kurallari
        if not (set(yasak_kurallari()) <= deny0 or CHROME_MCP_KURALI in deny0):
            raise ValueError("ayar: yasak Chrome araçları deny listesinde olmalı")
        if model != "opus" and CHROME_MCP_KURALI not in deny0:
            raise ValueError("ayar: Chrome kapalı modda Chrome araçları deny listesinde olmalı")
    elif web_izni:
        raise ValueError("ayar: internet açıkken kapı kancası zorunlu")
    elif CHROME_MCP_KURALI not in deny0:
        raise ValueError("ayar: Chrome kapalı modda Chrome araçları deny listesinde olmalı")
    if izin.get("defaultMode") != "default" or izin.get("blockReadsOutsideWorkingDirectories") is not True:
        raise ValueError("ayar: izin kipi default ve çalışma klasörü dışı okuma kapalı olmalı")
    if set(izin) - {"defaultMode", "allow", "deny", "blockReadsOutsideWorkingDirectories"}:
        raise ValueError("ayar: beklenmeyen izin alanı")
    deny, allow = set(izin.get("deny") or ()), list(izin.get("allow") or ())
    if not set(SABIT_DENY) <= deny:
        raise ValueError("ayar: sabit deny kuralları eksik")
    alan_kurali = False
    for kural in allow:
        m = _DOMAIN_KURALI_RE.match(str(kural))
        if kural in WEB_ARACLARI:
            if model != "opus":
                raise ValueError(f"Sonnet modunda kısıtsız web izni yasak: {kural}")
        elif m:
            if not host_gecerli_mi(m.group(1)):
                raise ValueError(f"geçersiz alan adı kuralı: {kural}")
            alan_kurali = True
        else:
            raise ValueError(f"izin listesinde yalnız web kuralları olabilir: {kural}")
    if model != "opus":
        if "WebSearch" not in deny:
            raise ValueError("Sonnet modunda WebSearch deny kuralı eksik")
        if "WebFetch" not in deny and not alan_kurali:
            raise ValueError("Sonnet modunda kısıtsız WebFetch yasak")
    return True


def ayar_yaz(dosya=AYAR_DOSYASI, beyin_yolu=VARSAYILAN_BEYIN, db_yolu=DERSLIK_DB, kapsam=None, kisisel=False,
             kanca=None, ek_klasor=COMPANION_KLASORU):
    """Ayar dosyasini (atomik) uretir/gunceller; donus: yazilan sozluk."""
    veri = ayar_icerigi(beyin_yolu, db_yolu, kapsam, kisisel, kanca, ek_klasor)
    ayari_dogrula(veri, (kapsam or WebKapsami()).model)
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    gecici = dosya.with_name(f".{dosya.name}.{os.getpid()}.tmp")
    try:
        gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(gecici, dosya)
    finally:
        if gecici.exists():
            try:
                gecici.unlink()
            except OSError:
                pass
    return veri
