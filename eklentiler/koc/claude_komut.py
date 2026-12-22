"""Koc: claude komut satiri, ortam degiskenleri ve calisma klasoru kurallari (olustur + dogrula)."""
import json
import os
import re
from pathlib import Path

from .koc_temel import (
    AYAR_DOSYASI, PROMPT_DOSYASI, COMPANION_KLASORU, ek_klasor_gecerli, MAX_TUR, WEB_MAX_TUR, IZINLI_ARACLAR,
    YASAKLI_ARACLAR, MODELLER, VARSAYILAN_MODEL, YUKSEK_MAX_TUR, YASAKLI_BAYRAKLAR, IZINLI_MODLAR,
    DENETLENEN_BAYRAKLAR, ORTAM_EKLERI, ORTAM_IZINLI, YANIT_SEMASI, CwdHatasi)
from .web_kapsami import _DOMAIN_KURALI_RE, host_gecerli_mi, WebKapsami
from .claude_bul import bayrak_destegi
from .claude_ayar import ayari_dogrula


def komut_olustur(exe, destek=None, beyin_klasorleri=None, session_id=None, ayar_dosyasi=AYAR_DOSYASI,
                  prompt_dosyasi=PROMPT_DOSYASI, kapsam=None, ek_klasor=COMPANION_KLASORU):
    """beyin_klasorleri: --add-dir ile verilecek klasor listesi (beyin_alt_klasorleri sonucu; kasanin kendisi DEGIL).
    kapsam: WebKapsami (None = Sonnet, link yok). Web izin kurallari ayar dosyasindadir (ayar_icerigi)."""
    destek = destek or bayrak_destegi(None)
    kapsam = kapsam or WebKapsami()
    a = [str(exe), "-p", "--output-format", "json"]
    if destek.get("model", True):
        a += ["--model", kapsam.model]
    if destek.get("max_turns", True):
        tur = YUKSEK_MAX_TUR if kapsam.chrome else (WEB_MAX_TUR if kapsam.fetch or kapsam.search else MAX_TUR)
        a += ["--max-turns", str(tur)]
    a += ["--permission-mode", destek.get("mod", "default")]
    if destek.get("tools", True):
        a += ["--tools", ",".join(kapsam.araclar())]
    a += ["--disallowedTools", ",".join(kapsam.yasakli_araclar()), "--settings", str(ayar_dosyasi)]
    if destek.get("strict_mcp", True):
        a += ["--strict-mcp-config"]
    if kapsam.chrome:
        a += ["--chrome"]
    elif destek.get("chrome"):
        a += ["--no-chrome"]
    if destek.get("permission_prompts"):
        a += ["--permission-prompts", "none"]
    if beyin_klasorleri:
        a += ["--add-dir", *[str(k) for k in beyin_klasorleri]]
    if destek.get("prompt_dosyasi", True):
        a += ["--append-system-prompt-file", str(prompt_dosyasi)]
    else:
        a += ["--append-system-prompt", Path(prompt_dosyasi).read_text(encoding="utf-8")]
    if destek.get("json_schema", True):
        a += ["--json-schema", json.dumps(YANIT_SEMASI, ensure_ascii=False, separators=(",", ":"))]
    if session_id:
        a += ["--resume", str(session_id)]
    komutu_dogrula(a, ek_klasor=ek_klasor)
    return a


def _deger(args, bayrak):
    i = args.index(bayrak) + 1
    if i >= len(args):
        raise ValueError(f"{bayrak} için değer yok")
    return str(args[i])


def komutu_dogrula(args, ayar=None, ek_klasor=COMPANION_KLASORU):
    """Son savunma: yasakli bayrak/mod/arac ya da moda uymayan web araci varsa ValueError (komut hic calistirilmaz).
    Sonnet (--model yoksa da Sonnet sayilir): WebSearch acik olamaz ve --disallowedTools'ta olmali; WebFetch yalniz
    ayar dosyasindaki alan adi kurallariyla (ayar verildiyse capraz denetlenir). ayar: koc_ayar.json icerigi (istege bagli)."""
    args = [str(x) for x in args]
    for b in YASAKLI_BAYRAKLAR:
        if b in args:
            raise ValueError(f"yasaklı bayrak: {b}")
    for a in args:
        for b in DENETLENEN_BAYRAKLAR + YASAKLI_BAYRAKLAR:
            if a.startswith(b + "="):
                raise ValueError(f"'{b}=' biçimi yasak: {a}")
    for b in DENETLENEN_BAYRAKLAR:
        if b != "--add-dir" and args.count(b) > 1:
            raise ValueError(f"bayrak birden çok kez verilemez: {b}")
    model = VARSAYILAN_MODEL
    if "--model" in args:
        model = _deger(args, "--model")
        if model not in MODELLER:
            raise ValueError("model yalnız sonnet/opus olabilir")
    if "--permission-mode" in args and _deger(args, "--permission-mode") not in IZINLI_MODLAR:
        raise ValueError("izin kipi yalnız default/manual olabilir")
    if "--settings" not in args or _deger(args, "--settings").lstrip().startswith("{"):
        raise ValueError("ayarlar yalnız üretilen ayar dosyasıyla verilebilir")
    for bayrak in ("--allowedTools", "--allowed-tools"):
        if bayrak in args:                       # kapsamsiz (parantezsiz) izin = disk genelinde okuma: yasak
            for oge in re.split(r"[,\s]+", _deger(args, bayrak)):
                if oge and "(" not in oge:
                    raise ValueError(f"kapsamsız izin kuralı yasak: {oge}")
                if oge.startswith("WebSearch") or (oge.startswith("WebFetch") and (
                        not _DOMAIN_KURALI_RE.match(oge) or not host_gecerli_mi(_DOMAIN_KURALI_RE.match(oge).group(1)))):
                    raise ValueError(f"web izni komut satırından verilemez: {oge}")
    izinli = set(IZINLI_ARACLAR) | {"WebFetch"} | ({"WebSearch"} if model == "opus" else set())
    araclar = set(_deger(args, "--tools").split(",")) if "--tools" in args else None
    if araclar is not None and araclar - izinli:
        raise ValueError("yerleşik araç listesi yalnız Read,Grep,Glob (ve moda göre web araçları) olabilir")
    if "--disallowedTools" not in args:
        raise ValueError("yasaklı araç listesi yok")
    yasak = set(_deger(args, "--disallowedTools").split(","))
    web_acik = not {"WebFetch", "WebSearch"} <= yasak
    if ayar is not None:                         # ayarda izin (allow) yoksa web fiilen kapali (deny kazanir)
        web_acik = web_acik and bool(((ayar.get("permissions") or {}) if isinstance(ayar, dict) else {}).get("allow"))
    if "--chrome" in args:                       # Chrome yalniz Yuksek modda (Opus) ve kapi kancasiyla
        if model != "opus" or "--no-chrome" in args:
            raise ValueError("Chrome yalnız Yüksek modda açılabilir")
        if ayar is not None and "hooks" not in ayar:
            raise ValueError("Chrome açıkken kapı kancası zorunlu")
    elif ayar is not None and "hooks" in ayar and not web_acik:
        raise ValueError("kanca yalnız internet açıkken kullanılabilir")
    if ayar is not None and web_acik and "hooks" not in ayar:
        raise ValueError("internet açıkken kapı kancası zorunlu")
    if not set(YASAKLI_ARACLAR) <= yasak:
        raise ValueError("yasaklı araç listesi eksik")
    if model != "opus" and "WebSearch" not in yasak:
        raise ValueError("Sonnet modunda WebSearch yasak olmalı")
    if ayar is not None:
        ayari_dogrula(ayar, model)
        deny = set(ayar["permissions"].get("deny") or ())
        if model != "opus":                     # WebFetch acilacaksa yalniz alan adi kurallariyla
            fetch_acik = "WebFetch" not in yasak and "WebFetch" not in deny
            alanli = any(_DOMAIN_KURALI_RE.match(str(k)) for k in ayar["permissions"].get("allow") or ())
            if fetch_acik and not alanli:
                raise ValueError("Sonnet modunda kısıtsız WebFetch yasak")
    i = 0
    while i < len(args):                         # TUM --add-dir'ler: yalniz Beyin alt klasorleri; kasa/surucu koku olamaz
        if args[i] == "--add-dir":
            i += 1
            while i < len(args) and not args[i].startswith("--"):
                ad = os.path.basename(args[i].rstrip("\\/"))
                if ad != "ders-takip" and (ek_klasor_gecerli(ek_klasor) is None or ad != ek_klasor_gecerli(ek_klasor)):
                    raise ValueError(f"--add-dir yalnız gerekli Beyin alt klasörleri olabilir: {args[i]}")
                i += 1
        else:
            i += 1
    return True


def ortam_olustur(taban=None, web_fetch_kapali=False):
    """Alt surec ortami: YALNIZ izinli degiskenler (ORTAM_IZINLI) + ORTAM_EKLERI. ANTHROPIC_API_KEY ve diger
    CLAUDE_*/ANTHROPIC_* degiskenleri gecmez. web_fetch_kapali: ek katman olarak CLAUDE_CODE_DISABLE_WEB_FETCH=1
    (code.claude.com/docs/en/tools-reference: "Turn WebFetch off")."""
    kaynak = os.environ if taban is None else taban
    e = {k: v for k, v in dict(kaynak).items() if k.upper() in ORTAM_IZINLI}
    e.update(ORTAM_EKLERI)
    if web_fetch_kapali:
        e["CLAUDE_CODE_DISABLE_WEB_FETCH"] = "1"
    return e


def cwd_denetle(cwd, beyin_yolu=None):
    """cwd: uygulamanin kendi bos klasoru. .claude / CLAUDE.md varsa ya da Beyin'in icindeyse CwdHatasi."""
    cwd = Path(cwd)
    cwd.mkdir(parents=True, exist_ok=True)
    for ad in os.listdir(cwd):
        if ad.lower() in (".claude", "claude.md", "claude.local.md"):
            raise CwdHatasi(f"{ad} bulundu")
    if beyin_yolu:
        try:
            g, b = cwd.resolve(), Path(beyin_yolu).resolve()
            if g == b or b in g.parents:
                raise CwdHatasi("çalışma klasörü Beyin içinde")
        except OSError:
            pass
    return cwd
