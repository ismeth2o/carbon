"""claude -p sureclerini bayt duzeyinde calistirma (zaman asimi, iptal, surec agacini oldurme) ve ciktiyi Yanit'a
ayristirma (claude_istemci'den ayrildi)."""
import json
import os
import re
import subprocess
import threading
import time

from core.sistem_araci import sistem_araci

from .oneri_kutusu import oneri_temizle
from .koc_temel import GIRIS_YOK, CIKTI_BOZUK, DIGER, HATA_METINLERI, ZamanAsimiHatasi, IptalHatasi, Yanit

# ---------------------------------------------------------------- bayt duzeyi calistirici
def _agaci_oldur(p):
    try:
        if os.name == "nt":
            subprocess.run([sistem_araci("taskkill"), "/PID", str(p.pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        p.kill()
    except Exception:                            # noqa: BLE001
        pass
    try:
        p.wait(timeout=5)
    except Exception:                            # noqa: BLE001
        pass


def _akisi_oku(akis, hedef):
    try:
        hedef.append(akis.read())
    except (OSError, ValueError):
        pass


def _girdiyi_yaz(akis, veri):
    """stdin'e AYRI is parcaciginda yazilir: alt surec okumazsa (boru dolu) yazma bloklanir ama ana dongu iptal ve
    zaman asimini denetlemeye devam eder (Windows'ta communicate(input=..) yazmayi zaman asimsiz yapar)."""
    try:
        akis.write(veri)
    except (OSError, ValueError):
        pass
    finally:
        try:
            akis.close()
        except (OSError, ValueError):
            pass


YOKLAMA_SN = 0.05                               # iptal / zaman asimi denetim araligi


def varsayilan_calistirici(args, girdi, cwd, ortam, zaman_asimi, iptal=None):
    """(returncode, stdout, stderr). Zaman asimi -> ZamanAsimiHatasi; iptal.is_set() -> IptalHatasi (surec oldurulur).
    stdin yazimi ve stdout/stderr okumasi ayri is parcaciklarinda: hicbir boru islemi iptali geciktirmez."""
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(cwd),
                         env=ortam, shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    bitis = time.monotonic() + zaman_asimi
    out, err = [], []
    isler = [threading.Thread(target=_girdiyi_yaz, args=(p.stdin, girdi.encode("utf-8")), daemon=True),
             threading.Thread(target=_akisi_oku, args=(p.stdout, out), daemon=True),
             threading.Thread(target=_akisi_oku, args=(p.stderr, err), daemon=True)]
    for t in isler:
        t.start()
    while p.poll() is None:
        if iptal is not None and iptal.is_set():
            _agaci_oldur(p)
            raise IptalHatasi()
        if time.monotonic() >= bitis:
            _agaci_oldur(p)
            raise ZamanAsimiHatasi()
        time.sleep(YOKLAMA_SN)
    for t in isler[1:]:
        t.join(timeout=5)                       # surec bitti: borular kapanir, okuyucular hemen biter
    return (p.returncode, (out[0] if out else b"").decode("utf-8", "replace"),
            (err[0] if err else b"").decode("utf-8", "replace"))


# ---------------------------------------------------------------- yanit ayristirma
def _json_bul(metin):
    """Metindeki ilk dengeli {...} JSON nesnesini (kod citleri/onsoz olsa da) dict olarak dondurur; yoksa None."""
    if not metin:
        return None
    t = metin.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t)
    try:
        v = json.loads(t)
        return v if isinstance(v, dict) else None
    except ValueError:
        pass
    bas = t.find("{")
    while bas != -1:
        derin, ic_metin, kacis = 0, False, False
        for i in range(bas, len(t)):
            c = t[i]
            if ic_metin:
                if kacis:
                    kacis = False
                elif c == "\\":
                    kacis = True
                elif c == '"':
                    ic_metin = False
            elif c == '"':
                ic_metin = True
            elif c == "{":
                derin += 1
            elif c == "}":
                derin -= 1
                if derin == 0:
                    try:
                        v = json.loads(t[bas:i + 1])
                        if isinstance(v, dict):
                            return v
                    except ValueError:
                        pass
                    break
        bas = t.find("{", bas + 1)
    return None


def yaniti_ayristir(yapi_ya_da_metin):
    """Modelin yaniti (dict ya da metin) -> (yanit_metni, oneri|None, json_mu). Bozuk JSON -> duz metin, oneri yok."""
    v = yapi_ya_da_metin if isinstance(yapi_ya_da_metin, dict) else _json_bul(str(yapi_ya_da_metin or ""))
    if isinstance(v, dict) and isinstance(v.get("yanit"), str):
        return v["yanit"].strip(), oneri_temizle(v.get("oneri")), True
    return str(yapi_ya_da_metin if not isinstance(yapi_ya_da_metin, dict) else "").strip(), None, False


def _hata_turu(metin):
    m = (metin or "").lower()
    if any(k in m for k in ("not logged in", "please run /login", "/login", "invalid api key", "authentication",
                            "unauthorized", "oauth", "401")):
        return GIRIS_YOK
    return DIGER


def cikti_coz(stdout, stderr="", returncode=0):
    """`--output-format json` ciktisi -> Yanit."""
    obj = None
    try:
        obj = json.loads(stdout) if (stdout or "").strip() else None
    except ValueError:
        obj = None
    if isinstance(obj, list):                    # bazi surumler olay listesi doner: sonuc ogesini al
        obj = next((o for o in reversed(obj) if isinstance(o, dict) and o.get("type") == "result"), None)
    if not isinstance(obj, dict):
        if returncode == 0 and (stdout or "").strip():          # JSON degil ama metin var: duz metin say
            return Yanit(yanit=_kisalt(stdout.strip()))
        kod = _hata_turu(f"{stdout}\n{stderr}")
        if kod == DIGER and returncode == 0:
            kod = CIKTI_BOZUK
        return Yanit(durum="hata", hata_kodu=kod, hata_mesaji=HATA_METINLERI[kod], ek={"stderr": (stderr or "")[-300:]})
    sid = obj.get("session_id") if isinstance(obj.get("session_id"), str) else None
    sonuc_metni = obj.get("result") if isinstance(obj.get("result"), str) else ""
    if obj.get("is_error") or str(obj.get("subtype", "")).startswith("error"):
        kod = _hata_turu(f"{sonuc_metni}\n{stderr}")
        if obj.get("subtype") == "error_max_turns":
            return Yanit(durum="hata", hata_kodu=DIGER, session_id=sid,
                         hata_mesaji="Koç bu soruda çok uzun düşündü. Soruyu biraz daha kısa sorar mısın?")
        return Yanit(durum="hata", hata_kodu=kod, session_id=sid, hata_mesaji=HATA_METINLERI[kod],
                     ek={"ayrinti": sonuc_metni[:300]})
    yapi = obj.get("structured_output")
    yanit, oneri, json_mu = yaniti_ayristir(yapi if isinstance(yapi, dict) else sonuc_metni)
    if not yanit and not json_mu:
        yanit = sonuc_metni.strip()
    if not yanit:
        return Yanit(durum="hata", hata_kodu=CIKTI_BOZUK, hata_mesaji=HATA_METINLERI[CIKTI_BOZUK], session_id=sid)
    return Yanit(yanit=_kisalt(yanit), oneri=oneri, session_id=sid, ham_json_mu=json_mu)


YANIT_EN_COK = 20_000                       # API yolundaki sinirla ayni (saglayici.MAX_GOSTERIM_KARAKTER)


def _kisalt(metin):
    if len(metin) > YANIT_EN_COK:
        return metin[:YANIT_EN_COK] + "\n\n(Yanıtın devamı çok uzun olduğu için kısaltıldı.)"
    return metin
