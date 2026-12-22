"""Eklenti ad alani kurallari: ek tablo oneki, sema (CREATE TABLE / INDEX) ayristirma ve dogrulama."""
import re


_AD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")              # fullmatch ile: sondaki satir sonu kabul edilmez
_TABLO_IFADE = re.compile(r'^CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+"?([A-Za-z_][A-Za-z0-9_]*)"?\s*\(', re.I | re.S)
_INDEKS_IFADE = re.compile(r'^CREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+"?([A-Za-z_][A-Za-z0-9_]*)"?\s+ON\s+'
                           r'"?([A-Za-z_][A-Za-z0-9_]*)"?\s*\(', re.I | re.S)
_YASAK_SOZCUK = re.compile(r"\b(DROP|ALTER|INSERT|UPDATE|DELETE|ATTACH|DETACH|PRAGMA|SELECT|VACUUM|REPLACE|TRIGGER|VIEW|"
                           r"WITH|REINDEX|ANALYZE|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|TEMP|TEMPORARY|LOAD_EXTENSION)\b", re.I)
_TIRNAKLI = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""")           # soldan saga: iki tur birbirinin icinde sayilmaz
_REFERANS = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|\bREFERENCES\b\s*("[^"]*"|[^\s"'(),;]+)?""", re.I)


_ONALTILIK_BITISIK = re.compile(r"\b0x[0-9a-f]*[g-z_]", re.I)   # 0x1REFERENCES: SQLite ikiye ayirir, \b sinir gormez


def _sabitsiz(sql, adlar=True):
    """Metin sabitlerinin ('..'), adlar=False ise cift tirnakli adlarin da ici bosaltilmis SQL (sozcuk taramasi icin)."""
    return _TIRNAKLI.sub(lambda m: m.group() if adlar and m.group()[0] == '"' else m.group()[0] * 2, sql)


def _referanslar(sql):
    """REFERENCES'in gosterdigi tablo adlari. Taninmayan her yazim ('tablo' tek tirnakla, "" kacisi, ASCII disi ad)
    ValueError: SQLite tek tirnakli adi da tablo adi sayar, atlanirsa baska bir tabloya baglanilabilirdi."""
    adlar = []
    for m in _REFERANS.finditer(sql):
        if m.group()[0] in "'\"":
            continue
        ad = m.group(1) or ""
        ad = ad[1:-1] if ad.startswith('"') else ad
        if _AD_RE.fullmatch(ad) is None or sql[m.end():m.end() + 1] in ("'", '"'):
            raise ValueError("REFERENCES'ten sonra düz bir tablo adı yazılmalı")
        adlar.append(ad)
    return adlar


def tablo_oneki(kimlik):
    """Bir eklentinin tablo/indeks adlarinin ZORUNLU oneki: ek_<kimlik>_ (kucuk harf)."""
    return f"ek_{str(kimlik).lower()}_"


def sema_ifadeleri(sql):
    """Sema metnini yorumlari atarak, tirnaklara saygili sekilde ';' ile ifadelere boler. Bozuksa ValueError."""
    sonuc, cur, i, n, q = [], [], 0, len(sql), None
    while i < n:
        c = sql[i]
        if q:
            cur.append(c)
            if c == q:
                if i + 1 < n and sql[i + 1] == q:
                    cur.append(sql[i + 1])
                    i += 1
                else:
                    q = None
        elif c in "'\"`":
            q = c
            cur.append(c)
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
            continue
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            if j < 0:
                raise ValueError("kapanmamış yorum")
            i = j + 2
            cur.append(" ")
            continue
        elif c == ";":
            sonuc.append("".join(cur).strip())
            cur = []
        else:
            cur.append(c)
        i += 1
    if q:
        raise ValueError("kapanmamış tırnak")
    sonuc.append("".join(cur).strip())
    return [x for x in sonuc if x]


def ad_baskasinin_mi(ad, kimlik, diger_kimlikler=()):
    """`ad` (tablo/indeks), `kimlik`in onekiyle baslasa da DAHA UZUN onekli baska bir eklentinin ad alanina mi dusuyor?
    (ornek: kimlik 'site', ad 'ek_site_engeli_x' ve 'site_engeli' eklentisi var -> True). Donus: o eklentinin kimligi
    ya da None."""
    a, onek = str(ad).lower(), tablo_oneki(kimlik)
    for k in diger_kimlikler or ():
        o = tablo_oneki(k)
        if str(k).lower() != str(kimlik).lower() and len(o) > len(onek) and o.startswith(onek) and a.startswith(o):
            return str(k)
    return None


def sema_dogrula(sql, kimlik, diger_kimlikler=()):
    """Eklenti semasi: yalniz `CREATE TABLE IF NOT EXISTS` / `CREATE [UNIQUE] INDEX IF NOT EXISTS`; tablo ve indeks adlari
    `ek_<kimlik>_` onekli; indeks yalniz kendi onekli tablosuna; REFERENCES yalniz kendi onekli tablolara. DROP/ALTER/
    INSERT/ATTACH/PRAGMA vb. reddedilir. diger_kimlikler: bilinen diger eklentiler; adi onlardan birinin (daha uzun)
    ad alanina dusen tablo/indeks/referans reddedilir. Donus: (ifadeler, tablo_adlari_kucuk_harf). Hata: ValueError."""
    if not isinstance(sql, str):
        raise TypeError("ek şema bir SQL metni olmalı")
    onek = tablo_oneki(kimlik)
    ifadeler = sema_ifadeleri(sql)
    if not ifadeler:
        raise ValueError("boş şema")
    tablolar = []
    for ifade in ifadeler:
        acik = _sabitsiz(ifade)
        if "[" in acik or "`" in acik:
            raise ValueError("desteklenmeyen tırnak türü")
        m = _TABLO_IFADE.match(ifade)
        mi = None if m else _INDEKS_IFADE.match(ifade)
        if not m and not mi:
            raise ValueError("yalnız CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS kabul edilir")
        govde = ifade[(m or mi).end() - 1:]
        sade = _sabitsiz(govde, adlar=False)
        if _ONALTILIK_BITISIK.search(sade):
            raise ValueError("onaltılık sayıya bitişik sözcük olamaz")
        yasak = _YASAK_SOZCUK.search(sade)
        if yasak:
            raise ValueError(f"şemada yasak sözcük: {yasak.group(1).upper()}")
        for ad in ((m.group(1),) if m else (mi.group(1), mi.group(2))):
            if not ad.lower().startswith(onek) or len(ad) <= len(onek):
                raise ValueError(f"'{ad}' adı '{onek}' önekiyle başlamalı")
            sahip = ad_baskasinin_mi(ad, kimlik, diger_kimlikler)
            if sahip:
                raise ValueError(f"'{ad}' adı '{sahip}' eklentisinin ad alanında; başka bir ad seç")
        for ref in _referanslar(govde):
            if not ref.lower().startswith(onek) or ad_baskasinin_mi(ref, kimlik, diger_kimlikler):
                raise ValueError(f"başka tabloya REFERENCES verilemez: {ref}")
        if m:
            tablolar.append(m.group(1).lower())
    return ifadeler, tablolar


def _ad_dogrula(ad):
    if not isinstance(ad, str) or _AD_RE.fullmatch(ad) is None:
        raise ValueError(f"geçersiz tablo/kolon adı: {ad!r}")
    return ad
