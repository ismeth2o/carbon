"""Koc saglayicilari: istek govdesi / basliklari uretimi ve yanit ayristirma (ag kullanmaz)."""
import json
from pathlib import Path

from .saglayici_sabitleri import (
    API_PROMPT_DOSYASI, OPENAI, ANTHROPIC, OLLAMA, ADLAR, MAX_MODEL_SAYISI, ANTHROPIC_SURUM, EN_FAZLA_CEVAP_TOKEN,
    MAX_GECMIS_TUR, MAX_GECMIS_KARAKTER, _MODEL_RE, AYAR_YOK, ADRES_HATASI, ANAHTAR_RED, BULUNAMADI, YOGUN,
    ULASILAMADI, ZAMAN, BOZUK, MODEL_SECILMEDI)
from .saglayici_ayar import anahtar_gerekir, SaglayiciHatasi, adres_dogrula, model_dogrula, anahtar_dogrula


def sistem_istemi(dosya=API_PROMPT_DOSYASI):
    try:
        return Path(dosya).read_text(encoding="utf-8")
    except OSError:
        return "Sen bir ders takip uygulamasının çalışma koçusun. Türkçe, kısa ve destekleyici konuş."


def mesajlar_olustur(gecmis, istem):
    """Onceki turlar (kirpilmis) + bu turun tam istemi (veri blogu + mesaj)."""
    m = []
    for rol, metin in list(gecmis)[-2 * MAX_GECMIS_TUR:]:
        if rol in ("user", "assistant") and metin:
            m.append({"role": rol, "content": str(metin)[:MAX_GECMIS_KARAKTER]})
    m.append({"role": "user", "content": str(istem)})
    return m


def _basliklar(ayar, anahtar):
    """Ortak basliklar + kimlik. Anahtar gerekiyorsa dogrulanir; yerel OpenAI uyumlu sunucuda istege bagli."""
    b = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "Carbon-Koc/1"}
    k = None
    if anahtar_gerekir(ayar):
        k = anahtar_dogrula(anahtar)
    elif ayar.tur == OPENAI and anahtar:
        try:
            k = anahtar_dogrula(anahtar)
        except SaglayiciHatasi:
            k = None
    if ayar.tur == OPENAI and k:
        b["Authorization"] = "Bearer " + k
    elif ayar.tur == ANTHROPIC:
        b["x-api-key"] = k
        b["anthropic-version"] = ANTHROPIC_SURUM
    return b


def istek_olustur(ayar, anahtar, sistem, mesajlar):
    """(url, basliklar, govde_bayt). Dogrulama burada: adres, model, (gerekiyorsa) anahtar."""
    if not ayar.harici_mi:
        raise SaglayiciHatasi(AYAR_YOK)
    taban = adres_dogrula(ayar.tur, ayar.adres)
    if not str(ayar.model or "").strip():
        raise SaglayiciHatasi(MODEL_SECILMEDI)
    model = model_dogrula(ayar.model)
    basliklar = _basliklar(ayar, anahtar)
    if ayar.tur == OPENAI:
        url = taban + "/chat/completions"
        govde = {"model": model, "messages": [{"role": "system", "content": sistem}] + mesajlar}
    elif ayar.tur == ANTHROPIC:
        url = taban + "/v1/messages"
        govde = {"model": model, "max_tokens": EN_FAZLA_CEVAP_TOKEN, "system": sistem, "messages": mesajlar}
    else:
        url = taban + "/api/chat"
        govde = {"model": model, "stream": False, "messages": [{"role": "system", "content": sistem}] + mesajlar}
    return url, basliklar, json.dumps(govde, ensure_ascii=False).encode("utf-8")


def yanit_coz(tur, veri):
    """Saglayici JSON'undan yalniz metin; bicim beklenmedikse SaglayiciHatasi(BOZUK)."""
    try:
        if tur == OPENAI:
            metin = veri["choices"][0]["message"]["content"]
        elif tur == ANTHROPIC:
            metin = "".join(p.get("text", "") for p in veri["content"] if isinstance(p, dict) and p.get("type") == "text")
        else:
            metin = veri["message"]["content"]
    except (KeyError, IndexError, TypeError, AttributeError):
        raise SaglayiciHatasi(BOZUK) from None
    if not isinstance(metin, str) or not metin.strip():
        raise SaglayiciHatasi(BOZUK)
    return metin.strip()


def durum_kodu_hatasi(kod):
    if kod in (401, 403):
        return ANAHTAR_RED
    if kod == 404:
        return BULUNAMADI
    if kod in (408, 504):
        return ZAMAN
    if kod in (429, 503, 529):
        return YOGUN
    if 300 <= kod < 400:
        return ADRES_HATASI                        # yonlendirme izlenmez
    return ULASILAMADI


def gonderim_onizlemesi(ayar, sistem, istem):
    """Kullaniciya gosterilecek metin: nereye, hangi modelle, tam olarak ne gidiyor (anahtar hic gosterilmez)."""
    try:
        hedef = adres_dogrula(ayar.tur, ayar.adres)
    except SaglayiciHatasi:
        hedef = "(adres geçersiz: gönderim yapılmaz)"
    return (f"Sağlayıcı: {ADLAR.get(ayar.tur, ayar.tur)}\nAdres: {hedef}\nModel: {ayar.model or '(seçilmedi)'}\n"
            f"API anahtarı: gönderilir ama burada gösterilmez.\n"
            f"Ayrıca: bu sohbette yazdığın önceki mesajlar ve Koç'un yanıtları (en fazla {MAX_GECMIS_TUR} tur).\n\n"
            f"--- Sistem istemi (Koç'un görevi) ---\n{sistem}\n\n--- Her mesajla giden veri ---\n{istem}")


def _model_listesi_coz(tur, veri):
    try:
        if tur == OLLAMA:
            adlar = [m.get("name") or m.get("model") for m in veri["models"]]
        else:
            adlar = [m.get("id") for m in veri["data"]]
    except (KeyError, TypeError, AttributeError):
        raise SaglayiciHatasi(BOZUK) from None
    temiz = sorted({a for a in adlar if isinstance(a, str) and _MODEL_RE.match(a)}, key=str.lower)
    return temiz[:MAX_MODEL_SAYISI]
