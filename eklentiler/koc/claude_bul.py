"""Koc: claude.exe'yi guvenli yollardan bulma, --help bayrak destegi ve izinli Beyin alt klasorleri."""
import os
import subprocess
from pathlib import Path

from .koc_temel import YEREL_CLAUDE, CLAUDE_EXE_ADI, COMPANION_KLASORU, ek_klasor_gecerli


# ---------------------------------------------------------------- claude.exe ve yardim
def _claude_exe_mi(yol):
    """Mutlak yol + dosya adi TAM olarak claude.exe (buyuk/kucuk harf duyarsiz)."""
    try:
        return bool(yol) and os.path.isabs(str(yol)) and os.path.basename(str(yol)).lower() == CLAUDE_EXE_ADI
    except (TypeError, ValueError):
        return False


def bilinen_claude_yollari(ortam=None):
    """Bilinen tam yollar (sirayla): kullanici yerel kurulumu, sonra %LOCALAPPDATA% altindaki olasi yerler."""
    e = os.environ if ortam is None else ortam
    yollar = [YEREL_CLAUDE]
    profil = e.get("USERPROFILE")
    if profil:
        yollar.append(os.path.join(profil, ".local", "bin", CLAUDE_EXE_ADI))
    yerel = e.get("LOCALAPPDATA")
    if yerel:
        yollar += [os.path.join(yerel, "Programs", "claude", CLAUDE_EXE_ADI),
                   os.path.join(yerel, "Microsoft", "WinGet", "Links", CLAUDE_EXE_ADI)]
    sonuc = []
    for y in yollar:
        if y.lower() not in [x.lower() for x in sonuc]:
            sonuc.append(y)
    return sonuc


def guvenli_which(ad=CLAUDE_EXE_ADI, path=None, var_mi=os.path.isfile):
    """PATH'te yalniz MUTLAK klasorlerde `claude.exe` arar. Calisma klasoru ('.', bos giris, goreli yol) ARANMAZ
    (shutil.which Windows'ta once cwd'ye bakar: orada sahte claude.exe olabilir); yalniz .exe kabul edilir."""
    for d in str(os.environ.get("PATH", "") if path is None else path).split(os.pathsep):
        d = d.strip().strip('"')
        if not d or not os.path.isabs(d):
            continue
        aday = os.path.join(d, ad)
        if var_mi(aday):
            return aday
    return None


def claude_yolu_bul(ayar_yolu=None, which=guvenli_which, var_mi=os.path.isfile, bilinen=None):
    """Sirayla: bilinen tam yollar -> PATH (cwd aranmaz, yalniz .exe) -> ayardaki yol. Hepsi mutlak yol, adi tam olarak
    claude.exe ve var olan bir dosya olmali; yoksa None. Ayardaki claude_yolu da ayni kurala uymak zorundadir."""
    adaylar = list(bilinen_claude_yollari() if bilinen is None else bilinen)
    try:
        adaylar.append(which(CLAUDE_EXE_ADI))
    except Exception:                            # noqa: BLE001
        pass
    adaylar.append(ayar_yolu)
    for aday in adaylar:
        if aday and _claude_exe_mi(aday) and var_mi(str(aday)):
            return str(aday)
    return None


def yardim_oku(exe, zaman_asimi=20):
    """`claude --help` cikisi (yalniz --help calistirilir, prompt gonderilmez). Okunamazsa None."""
    try:
        r = subprocess.run([exe, "--help"], capture_output=True, timeout=zaman_asimi, shell=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def bayrak_destegi(yardim):
    """--help metninden: {'json_schema', 'max_turns', 'prompt_dosyasi', 'mod'}.
    max-turns / append-system-prompt-file bu surumde --help'te gizli olabilir (ikili dosyada var): yardim okunduysa bile
    bunlar varsayilan olarak desteklenir sayilir. mod: 'default' ya da 'manual' (--help'te hangisi listeliyse).
    oturumsuz: --help okunamazsa True (X2 denetcisi oturum saklamasin; tuzak testi bulgu 5). Yalniz X2 kullanir."""
    d = {"json_schema": True, "max_turns": True, "prompt_dosyasi": True, "mod": "default",
         "tools": True, "strict_mcp": True, "permission_prompts": False, "model": True, "chrome": False,
         "oturumsuz": True}
    if not yardim:
        return d
    d["chrome"] = "--chrome" in yardim and "--no-chrome" in yardim
    d["oturumsuz"] = "--no-session-persistence" in yardim
    d["json_schema"] = "--json-schema" in yardim
    d["model"] = "--model" in yardim
    d["tools"] = "--tools" in yardim
    d["strict_mcp"] = "--strict-mcp-config" in yardim
    d["permission_prompts"] = "--permission-prompts" in yardim
    i = yardim.find("--permission-mode")
    parca = yardim[i:i + 500] if i >= 0 else ""
    if '"default"' not in parca and '"manual"' in parca:
        d["mod"] = "manual"
    return d


# ---------------------------------------------------------------- komut ve ortam
def beyin_alt_klasorleri(beyin_yolu, ek_klasor=COMPANION_KLASORU):
    """Beyin kasasindan --add-dir ile verilecek YALNIZ gerekli alt klasorler (var olanlar):
    <Beyin>\\notes\\ders-takip ve <Beyin>\\<ek klasor>. Kasa gecerli degilse (AGENTS.md/.obsidian yok) bos liste."""
    if not beyin_yolu:
        return []
    kok = Path(str(beyin_yolu))
    try:
        if not (kok.is_dir() and ((kok / "AGENTS.md").is_file() or (kok / ".obsidian").is_dir())):
            return []
    except OSError:
        return []
    sonuc = []
    ek = ek_klasor_gecerli(ek_klasor)
    for alt in (kok / "notes" / "ders-takip",) + ((kok / ek,) if ek else ()):
        try:
            if alt.is_dir():
                sonuc.append(str(alt))
        except OSError:
            pass
    return sonuc
