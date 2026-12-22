"""Site engeli: alan adi dogrulama, hazir gruplar ve hosts satirlari icin genisletme (Qt'siz, test edilebilir).

Kurallar (sik):
- Yalniz ASCII harf/rakam/tire etiketleri (Turkce karakterli alan adlari IDNA ile xn-- bicimine cevrilir), en az iki etiket,
  etiket 1-63, toplam <= 253, etiket tire ile baslayip bitemez, son etiket (TLD) harf ya da xn-- olmali.
- IP adresi, localhost, joker (*), kullanici adi/parola (@), bosluk reddedilir. Kullanici "https://www.youtube.com/x"
  yapistirirsa sema, yol ve port atilir.
- KORUMALI_SONEKLER: Windows/guvenlik altyapisi; bu alanlar ve tum alt alanlari engellenemez (yardimci da ayni listeyi
  uygular: yardimci/opus_site_yardimci.ps1).
- PAYLASILAN_ALTYAPI: bircok uygulamanin ortak altyapisi (WhatsApp, Google ...); kendisi (ve www.) eklenemez. Bunlarin
  belirli, tek uygulamaya ait alt alanlari (or. youtubei.googleapis.com) eklenebilir.
"""
import re

ETIKET_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
TLD_RE = re.compile(r"^(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})$")
EN_FAZLA_ALAN = 600            # yardimci da ayni siniri uygular (genisletilmis toplam)
EN_FAZLA_SITE_ALANI = 40       # tek bir site girdisinde en fazla alan adi

# Liste ve kural SOZLESMESI: docs/SITE_ENGELI_ALANLAR.md (yardimci ps1 birebir ayni, sira dahil; test denetler)
KORUMALI_SONEKLER = (
    "localhost", "local",
    "microsoft.com", "windows.com", "windows.net", "windowsupdate.com", "msftncsi.com", "msftconnecttest.com",
    "live.com", "microsoftonline.com", "office.com", "office.net", "azure.com", "msecnd.net", "azureedge.net",
    "azurefd.net", "msedge.net", "msauth.net", "msftauth.net", "msocsp.com", "trafficmanager.net", "s-microsoft.com",
    "aka.ms",
    "digicert.com", "verisign.com", "letsencrypt.org", "lencr.org", "globalsign.com", "sectigo.com", "usertrust.com",
    "comodoca.com", "pki.goog", "entrust.net", "identrust.com", "amazontrust.com", "ssl.com", "certum.pl",
    "accounts.google.com", "mozilla.org", "mozilla.net", "mozilla.com",
    "avast.com", "avg.com", "kaspersky.com", "kaspersky-labs.com", "eset.com", "bitdefender.com", "bitdefender.net",
    "norton.com", "symantec.com", "mcafee.com", "malwarebytes.com", "sophos.com", "trendmicro.com",
    # SURUM 2
    "avcdn.net", "e5.sk", "sophosupd.com", "sophosxl.net", "mwbsys.com", "avira.com", "f-secure.com", "drweb.com",
    "webroot.com", "godaddy.com", "starfieldtech.com", "symcd.com", "symcb.com", "kamusm.gov.tr",
    "brave.com", "opera.com", "pool.ntp.org",
)
# Kendisi VE tum alt alanlari varsayilan red; yalniz IZINLI_ALT_ALANLAR (tam eslesme) istisna.
PAYLASILAN_ALTYAPI = (
    "google.com", "googleapis.com", "gstatic.com", "googlevideo.com", "googleusercontent.com", "ggpht.com",
    "gvt1.com", "gvt2.com",
    "fbcdn.net", "facebook.net", "whatsapp.com", "whatsapp.net",
    "akamaihd.net", "akamaized.net", "akamai.net", "akamaiedge.net", "cloudflare.com", "cloudflare.net",
    "cloudfront.net", "amazonaws.com", "fastly.net", "fastlylb.net", "edgekey.net", "edgesuite.net", "jsdelivr.net",
    "apple.com", "icloud.com", "github.com", "githubusercontent.com",
    "bytedance.com", "byteoversea.com", "ibytedtos.com",
)
# Yalniz hazir gruplarin gercekten gerektirdigi, tek uygulamaya ait alt alanlar.
IZINLI_ALT_ALANLAR = ("youtubei.googleapis.com", "youtube.googleapis.com", "yt3.ggpht.com")

# Hosts joker desteklemez: her alan icin bu yaygin alt alanlar da yazilir.
YAYGIN_ON_EKLER = ("www.", "m.", "mobile.")
# PC SINIRI (telefonla fark): telefonda (Wi-Fi DNS, dns_sunucu.alanda_mi) bir alan TUM alt alanlariyla engellenir;
# bilgisayarda (hosts) yalniz genislet()'in urettigi adlar. Bilinen populer sitelerin engeli atlatmakta en cok
# kullanilan alt alanlari bu yuzden ayrica yazilir. Listede olmayan alt alan PC'de ayrica eklenmelidir; arayuz
# (site satirinin ipucu, ekleme notu) ve docs/KULLANIM.md "Engellerin sinirlari" bunu soyler.
BILINEN_ALT_ALANLAR = {
    "reddit.com": ("old.", "new.", "i.", "np.", "amp.", "out.", "sh."),
    "facebook.com": ("web.", "mbasic.", "touch.", "l.", "lm.", "business.", "free.", "d."),
    "twitch.tv": ("clips.", "player.", "dashboard."),
    "discord.com": ("canary.", "ptb."),
    "wikipedia.org": ("tr.", "en."),
    "linkedin.com": ("tr.",),
    "pinterest.com": ("tr.",),
    "quora.com": ("tr.",),
    "tumblr.com": ("api.",),
}

# Cok parcali uzantilar (ornek.com.tr, ornek.co.uk): ulke uzantisinin (iki harfli TLD) altindaki bu ikinci duzey
# etiketler kayit uzantisidir; "ornek.com.tr" uc etiketli olsa da KOK alandir (www./m./mobile. onun icin uretilir).
# Paket/internet yok: yaygin olanlarin elle derlenmis listesi (Turkiye uzantilari tam).
IKINCI_DUZEY_GENEL = frozenset(("com", "net", "org", "edu", "gov", "mil", "co", "ac"))
IKINCI_DUZEY_ULKE = {          # ulkeye ozel olanlar (genel listede "web" yok: web.de gercek bir sitedir)
    "tr": frozenset(("gen", "web", "bel", "pol", "tsk", "k12", "av", "dr", "biz", "info", "name", "tv", "kep", "bbs",
                     "nc", "tel")),
    "uk": frozenset(("ltd", "plc", "me", "sch", "nhs", "police")),
    "jp": frozenset(("or", "ne", "go", "ad", "ed", "gr", "lg")),
    "kr": frozenset(("or", "ne", "go", "re", "pe")),
    "au": frozenset(("id", "asn")),
    "nz": frozenset(("govt", "school", "geek", "kiwi")),
    "br": frozenset(("art", "blog", "eco", "ind", "inf")),
    "mx": frozenset(("gob",)),
    "ar": frozenset(("gob", "int")),
    "in": frozenset(("gen", "firm", "ind", "res", "nic")),
    "fr": frozenset(("gouv",)),
}


def kayit_uzantisi_mi(alan):
    """'com.tr', 'co.uk', 'tr' gibi: kendisi kayit uzantisi (bir sitenin adi degil)."""
    e = alan.split(".")
    if len(e) == 1:
        return True
    return len(e) == 2 and len(e[1]) == 2 and (e[0] in IKINCI_DUZEY_GENEL or e[0] in IKINCI_DUZEY_ULKE.get(e[1], ()))


def kok_alan(alan):
    """Kayitli (kok) alan: 'www.ornek.com.tr' -> 'ornek.com.tr', 'a.b.youtube.com' -> 'youtube.com'.
    Alan kendisi bir kayit uzantisiysa None."""
    e = alan.split(".")
    if kayit_uzantisi_mi(alan):
        return None
    n = 3 if kayit_uzantisi_mi(".".join(e[-2:])) else 2
    return ".".join(e[-n:])


HEDEF_TELEFON, HEDEF_PC, HEDEF_IKISI = "telefon", "pc", "ikisi"
HEDEFLER = (HEDEF_TELEFON, HEDEF_PC, HEDEF_IKISI)
HEDEF_ADLARI = {HEDEF_TELEFON: "Telefon", HEDEF_PC: "Bilgisayar", HEDEF_IKISI: "İkisi"}

# Elle derlenmis cekirdek listeler. Paylasilan altyapi (fbcdn.net, googlevideo.com, gstatic.com ...) BILEREK yok:
# WhatsApp/Google gibi baska hizmetleri bozar.
HAZIR_GRUPLAR = {
    "youtube": {
        "ad": "YouTube", "hedef": HEDEF_TELEFON,
        "alanlar": ("youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com", "youtubei.googleapis.com",
                    "youtube.googleapis.com", "ytimg.com", "i.ytimg.com", "s.ytimg.com", "yt3.ggpht.com"),
    },
    "instagram": {
        "ad": "Instagram", "hedef": HEDEF_IKISI,
        "alanlar": ("instagram.com", "i.instagram.com", "graph.instagram.com", "l.instagram.com", "help.instagram.com",
                    "cdninstagram.com", "scontent.cdninstagram.com", "static.cdninstagram.com", "instagr.am", "ig.me"),
    },
    "x": {
        "ad": "X / Twitter", "hedef": HEDEF_IKISI,
        "alanlar": ("x.com", "twitter.com", "api.x.com", "api.twitter.com", "t.co", "twimg.com", "abs.twimg.com",
                    "pbs.twimg.com", "video.twimg.com", "ton.twimg.com", "tweetdeck.com", "pro.x.com"),
    },
    "tiktok": {
        "ad": "TikTok", "hedef": HEDEF_IKISI,
        "alanlar": ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com", "tiktokv.com", "tiktokcdn.com", "tiktokcdn-us.com",
                    "tiktokw.us", "tiktokv.us", "musical.ly"),
    },
}

def _sonek_mi(alan, sonek):
    return alan == sonek or alan.endswith("." + sonek)


def korumali_mi(alan):
    return any(_sonek_mi(alan, s) for s in KORUMALI_SONEKLER)


def paylasilan_mi(alan):
    if alan in IZINLI_ALT_ALANLAR:
        return False
    return any(_sonek_mi(alan, s) for s in PAYLASILAN_ALTYAPI)


def _ip_gibi(metin):
    return bool(re.fullmatch(r"[0-9.]+", metin)) or ":" in metin


def normalize(metin):
    """Yapistirilan adresten ana makine adini cikarir (sema, yol, sorgu, port, sondaki nokta atilir).
    Donus: kucuk harfli ad ya da None (bicim acikca bozuksa)."""
    if not isinstance(metin, str):
        return None
    m = metin.strip()
    if not m or len(m) > 300 or any(c.isspace() for c in m):
        return None
    m = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", m)
    m = re.split(r"[/?#]", m, maxsplit=1)[0]
    if "@" in m or "*" in m or "\\" in m:
        return None
    if m.startswith("["):                      # [::1]:80 gibi IPv6
        return None
    if m.count(":") == 1:
        m, port = m.split(":")
        if not port.isdigit():
            return None
    # Turkce klavye: CapsLock'ta "I" -> "İ" yazilir; str.lower "i̇" (birlesik nokta) uretir ve IDNA ile baska bir
    # alana (xn--...) donerdi. "İ" duz "i" sayilir.
    m = m.replace("İ", "i").strip(".").lower()      # ".ornek.com." / "ornek.com." -> "ornek.com"
    if not m:
        return None
    if not m.isascii():
        try:
            m = m.encode("idna").decode("ascii")
        except UnicodeError:
            return None
    return m


def alan_adi_dogrula(metin):
    """(True, normal_ad) | (False, kullaniciya gosterilecek mesaj)."""
    ham = metin.strip() if isinstance(metin, str) else ""
    if not ham:
        return False, "Bir alan adı yaz (ör. ornek.com)."
    ad = normalize(ham)
    if ad is None:
        return False, f"“{ham[:60]}” geçerli bir alan adı değil."
    if _ip_gibi(ad):
        return False, "IP adresi eklenemez; alan adı yaz (ör. ornek.com)."
    if len(ad) > 253:
        return False, "Alan adı çok uzun."
    etiketler = ad.split(".")
    if len(etiketler) < 2 or not all(ETIKET_RE.match(e) for e in etiketler) or not TLD_RE.match(etiketler[-1]):
        return False, f"“{ham[:60]}” geçerli bir alan adı değil."
    if kayit_uzantisi_mi(ad):
        return False, f"“{ad}” bir alan adı uzantısı; sitenin tam adını yaz (ör. ornek.{ad})."
    if korumali_mi(ad):
        return False, f"{ad} Windows ya da güvenlik için gerekli; engellenemez."
    if paylasilan_mi(ad):
        return False, (f"{ad} birçok uygulamanın ortak altyapısı (ör. WhatsApp, Google); engellemek başka şeyleri de "
                       "bozar. Daha belirli bir alan adı dene.")
    return True, ad


def alanlari_ayristir(metin):
    """Virgul/bosluk/satir ile ayrilmis alanlar -> (gecerli_liste, hata_mesajlari). Tekrarlar atilir, sira korunur."""
    parcalar = [p for p in re.split(r"[,;\s]+", metin or "") if p]
    gecerli, hatalar = [], []
    for p in parcalar:
        ok, sonuc = alan_adi_dogrula(p)
        if not ok:
            hatalar.append(sonuc)
        elif sonuc not in gecerli:
            gecerli.append(sonuc)
    if len(gecerli) > EN_FAZLA_SITE_ALANI:
        hatalar.append(f"Bir sitede en fazla {EN_FAZLA_SITE_ALANI} alan adı olabilir.")
        gecerli = gecerli[:EN_FAZLA_SITE_ALANI]
    return gecerli, hatalar


def genislet(alanlar, sinir=EN_FAZLA_ALAN):
    """Hosts icin alan listesi: her alan + yaygin alt alanlari (www., m., mobile.). Gecersiz/korumali olanlar atilir.
    Sira korunur, tekrar yok, toplam `sinir` ile sinirli (None: sinirsiz; yalniz sayim/uyari icin)."""
    sonuc = []

    def ekle(a):
        if a not in sonuc and (sinir is None or len(sonuc) < sinir):
            ok, normal = alan_adi_dogrula(a)
            if ok and normal == a:
                sonuc.append(a)

    for alan in alanlar:
        ok, a = alan_adi_dogrula(alan)
        if not ok:
            continue
        ekle(a)
        # Yalniz kok alan (ornek.com, ornek.com.tr, ornek.co.uk) ya da onun www.'su icin alt alan uret.
        kok = a[4:] if a.startswith("www.") else a
        if (a.startswith("www.") and not kayit_uzantisi_mi(kok)) or kok_alan(kok) == kok:
            ekle(kok)
            for on in YAYGIN_ON_EKLER + BILINEN_ALT_ALANLAR.get(kok, ()):
                ekle(on + kok)
    return sonuc


def pc_kapsam_notu(alanlar):
    """Site satirinin ipucu: bilgisayarda engellenen adlar ve telefonla farki. Bos/gecersiz liste -> ""."""
    pc = genislet(alanlar, sinir=None)
    if not pc:
        return ""
    return ("Bilgisayarda engellenen adlar: " + ", ".join(pc) + ".\n"
            "Telefonda (Wi-Fi) bu adresler tüm alt alanlarıyla engellenir; bilgisayarda listede olmayan bir alt "
            f"alanı (ör. baska.{pc[0]}) ayrıca eklemelisin.")


def ekleme_notu(alanlar):
    """Site eklendikten sonra kisa not: bilgisayarda yalniz yazilan adlarin engellendigini hatirlatir."""
    pc = genislet(alanlar, sinir=None)
    if not pc:
        return ""
    return (f"Eklendi. Bilgisayarda {len(pc)} ad engellenir (liste: satırın üstüne gel); başka bir alt alanı "
            f"(ör. baska.{pc[0]}) bilgisayarda ayrıca ekle.")


def hedef_pc_mi(hedef):
    return hedef in (HEDEF_PC, HEDEF_IKISI)


def hedef_telefon_mu(hedef):
    return hedef in (HEDEF_TELEFON, HEDEF_IKISI)
