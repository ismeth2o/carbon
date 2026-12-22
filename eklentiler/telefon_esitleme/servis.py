"""Telefon esitleme: uc noktalarin is mantigi (Qt'siz; ANA is parcaciginda calisir, imza zaten dogrulanmistir).

isle(metot, yol, govde) -> (durum, nesne). Uc noktalar (sozlesme v2):
  GET  /v2/durum        pc_adi, simdi, ders_aktif, bugun, dersler, mola_bakiye_sn (durum_api'den); seri {gun, bugun_tuttu},
                        mola {bitis, sure_sn} | null, koc {durum, eksik_dk} (okunamazsa null),
                        mola_kurali {"<ders_id>": [calisma_dk, mola_dk, carpan]} | null (telefon tahmini)
  GET  /v2/engel        site_engeli paylasim_ozeti() aynen + {etkin, neden, bitis}; site engeli yoksa 503
  POST /v2/oturumlar    {oturumlar: [{uuid, ders_id, basladi, bitti, net_sn, araliklar: [[b, e], ...]}]}
                        Istege bagli mola_sn: telefonda mola hakkindan kullanilan sn; durum_api.dis_mola_dus
                        ile bakiyeden uuid basina BIR kez duser (izin_yok ve ic_hata disindaki her sonucta: yeni alinan,
                        daha once alinan, tekrar ve diger redler; gecersizse yalniz yok sayilir, oturum yine islenir).
                        -> {alinan, reddedilen}. Oturumlar tek tek islenir: beklenmeyen hata yalniz o oturumu GECICI
                        "ic_hata" nedeniyle reddeder (telefon kuyrukta tutar). Yazilan her oturum PC'de calisilmis gibi sayilir (mola odulu, borc
                        devri: durum_api); sonra ana sayfa tazelenir ve PC'de oturum yoksa `oturum_bitti` yayinlanir
                        (yuk + kaynak="telefon"). Oturum sonu sorulari ACILMAZ (Qt oturum sinyali kullanilmaz).
  POST /v2/elle-engel   {islem: baslat, sure_dk: null|25|50} | {islem: durdur} -> {tamam, mesaj, engel}
  POST /v2/dersler      telefonda eklenen ders: {ad, renk: "#RRGGBB"|null, [hedef_dk: 1..600, tarih:
                        "YYYY-MM-DD" birlikte]} (baska anahtar yok) -> 200 {tamam:
                        true, ders: {id, ad, renk}, yeni}. durum_api.dis_ders_ekle: ayni adli ders varsa o (rengi
                        degismez), yoksa olusturulur. Ad gecersiz 400 {hata: gecersiz_ad}; cok ders 409 {hata: cok_ders};
                        izin yok 403 {hata: izin_yok}; bicim 400 {hata: gecersiz_govde}. Yalniz esli telefon (denetleyici).
  GET  /v2/gecmis?bas=YYYY-MM-DD&adet=N   ders gecmisi (docs/sozlesme-esitleme.md §9):
                        veri burada (ANA is parcacigi) durum_api.gecmis_gunleri ile toplanir; JSON + zlib + 60 KiB
                        siniri (gerekirse gun sayisi azaltilir, `sonraki` ona gore) ISTEK is parcaciginda GecmisGovdesi
                        .govde_uret() ile (ag._isle cagirir). Govde JSON degil, zlib(JSON) baytlaridir.
  GET  /v2/program?hafta=YYYY-MM-DD   haftalik program (salt okunur; hafta verilmezse bu hafta):
                        durum_api.program_haftasi -> services/program_uzak.hafta_ozeti nesnesi.
  POST /v2/program      {islem: hafta|bugun|iptal, ...} -> {tamam, kod, mesaj, onay_gerekli, hafta}. PC Program
                        sayfasinin kurallari (services/program_uzak.duzenle); YALNIZ isteğe bagli `program_yazma`
                        izniyle (yoksa tamam=false, kod=izin_yok). Bicim hatasi 400 {hata: gecersiz_govde, mesaj}.
  GET  /v2/takvim-engel saatli engel (services/takvim_engel_servisi.telefon_nesnesi): {surum, simdi, ofset_dk,
                        surumler: [{gecerli, pencereler: [[gun, bas_dk, bit_dk]]}], imza, gevsetme_izni, kurallar}.
  POST /v2/takvim-engel {pencereler: [[gun, bas_dk, bit_dk], ...], imza: 16 hex} (baska anahtar yok) -> {tamam, kod,
                        mesaj, gecerli, takvim}. kod: hemen | ertelendi | degisiklik_yok | izin_yok | degisti | kural.
                        Ekleme/uzatma `oturum_yazma` ile hemen; kaldirma/kisaltma yalniz istege bagli `program_yazma`
                        izniyle ve her zaman ERTELENIR (yarindan itibaren). imza tutmazsa degisti (yazilmaz).
                        Bicim hatasi 400 {hata: gecersiz_govde}.
                        Asama 3: GET cevabinda istege bagli acil {kalan: 0|1, gun: "YYYY-MM-DD"|null}.
  POST /v2/takvim-engel/acil  (esdeger: /v2/takvim/acil; docs/ASAMA3_SOZLESME.md 3) {gun: "YYYY-MM-DD"} (baska anahtar
                        yok): gunluk acil hak (PC + telefon toplami gunde 1). Basari 200 = GET /v2/takvim-engel bicimi.
                        Bicim 400 {hata: gecersiz_govde}; gun PC bugunu degil 400 {hata: gun_uyusmuyor}; izin (program_yazma)
                        yok 403 {hata: izin_yok, mesaj}; hak yok 409 {hata: hak_yok, mesaj}.
  POST /v2/durtuler     Asama 3 fikir 4 (haftalik ayna): {gunler: [{tarih, saatler: [24], derse_donen}]} (en cok 8 gun)
                        -> {tamam: true, gun: n}; hata 400 {hata: gecersiz}. Dogrulama ve depo
                        services/durtu_ayna_servisi.py (ayni tarih ustune yazilir). durtu_ayna verilmezse 404.
  POST /v2/engel-olaylari  telefondaki engel kirilmalari: {olaylar: [{kimlik, tur, an, neden}]}
                        (en cok 50) -> {tamam: true, alinan: [kimlik]}; kimlikle idempotent (ek tablo). Bicim 400
                        {hata: gecersiz_govde}. Yeni olaylar telefon kartinin olay seridinde gosterilir. Bkz. engel_olaylari.py.
"""
import json
import logging
import re
from datetime import datetime

from core.gun import TR as _TZ                # PC yerel saat dilimi (tek kaynak: core/gun.py)
from eklentiler.telefon_esitleme.sorgu_ve_gecmis import (  # noqa: F401  (eski import yollari korunur)
    GECMIS_SURUM, GECMIS_EN_FAZLA_GUN, GECMIS_EN_BUYUK, _TARIH_RE, _ADET_RE, _kaydir, oturum_kaydir, program_sorgusu,
    gecmis_sorgusu, GecmisGovdesi)

_log = logging.getLogger("derstakip.eklenti.telefon_esitleme")

TABLO = "ek_telefon_esitleme_oturum"
SEMA = (f"CREATE TABLE IF NOT EXISTS {TABLO} (uuid TEXT PRIMARY KEY, session_id INTEGER, alindi TEXT NOT NULL)")
EN_FAZLA_OTURUM = 50                       # tek istekte
EN_FAZLA_ARALIK = 500                      # tek istekte toplam calisma araligi
ELLE_SURELER = (None, 25, 50)
_UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
IC_HATA = "ic_hata"                        # beklenmeyen PC hatasi: GECICI (telefon kuyrukta tutar, yeniden dener)
RED_NEDENLERI = ("gecersiz", "ders", "ders_yok", "zaman", "sure", "gelecek", "eski", "tekrar", "izin_yok", IC_HATA)
_YOLLAR = {"/v2/durum": "GET", "/v2/engel": "GET", "/v2/oturumlar": "POST", "/v2/elle-engel": "POST",
           "/v2/dersler": "POST"}
GECMIS_YOLU = "/v2/gecmis"                 # sorgulu uc (bas, adet)
PROGRAM_YOLU = "/v2/program"               # GET sorgulu (hafta), POST sorgusuz
TAKVIM_YOLU = "/v2/takvim-engel"           # saatli engel: GET/POST, sorgusuz
TAKVIM_ACIL_YOLLARI = ("/v2/takvim-engel/acil", "/v2/takvim/acil")   # gunluk acil hak: POST, sorgusuz
DURTU_YOLU = "/v2/durtuler"                # haftalik ayna: yalniz POST, sorgusuz
ENGEL_OLAY_YOLU = "/v2/engel-olaylari"     # telefondaki engel kirilmalari: yalniz POST, sorgusuz (engel_olaylari.py)
_IMZA_RE = re.compile(r"[0-9a-f]{16}")
EN_FAZLA_EK_SATIR = 1_000_000              # telefon oturumu eslemesi (t alani icin tum satirlar)
DIS_DERS_HEDEF_EN_COK = 600                  # telefondaki "Hedef (dk)" kutusunun siniri (YeniDersPenceresi)


SAAT_DUZELTME_ESIGI_SN = 2                   # bu kadarlik fark (ag gecikmesi, saniye kesimi) duzeltilmez


def _iso(t=None):
    dt = datetime.now(_TZ) if t is None else datetime.fromtimestamp(t, _TZ)
    return dt.replace(microsecond=0).isoformat()


def _guvenli(fn, varsayilan=None):
    try:
        return fn()
    except Exception as e:                 # noqa: BLE001
        _log.warning("eşitleme verisi okunamadı: %s", e)
        return varsayilan


def _ek_alan(api, ad, *a):
    """DurumAPI'de varsa ad(*a) sonucu, yoksa/hatada None (arguman almayan eski uygulamanin TypeError'i da None)."""
    fn = getattr(api, ad, None)
    return _guvenli(lambda: fn(*a)) if callable(fn) else None


class EsitlemeServisi:
    """api: durum_api (daraltilmis; oturum_yazma izinli). engel_f: () -> site_engeli motoru | None.
    ek_ekle(tablo, satir) / ek_bul(tablo, kosul, limit): baglam.ek_satir_ekle / baglam.ek_satirlar.
    saat: () -> unix sn."""

    def __init__(self, api, engel_f, ek_ekle, ek_bul, pc_adi="PC", saat=None, yayinla=None, durtu_ayna=None,
                 ek_sil=None):
        """yayinla(olay, yuk): baglam.olay_yolu.yayinla (verilmezse olay yayinlanmaz). durtu_ayna:
        services.durtu_ayna_servisi.DurtuAynaServisi (verilmezse /v2/durtuler 404: eski PC gibi). ek_sil(tablo, kosul):
        baglam.ek_satir_sil (verilmezse ek tablolar budanmaz)."""
        import time
        self.yayinla = yayinla
        self.durtu_ayna = durtu_ayna
        self.api = api
        self.engel_f = engel_f
        self._ek_ekle, self._ek_bul, self._ek_sil = ek_ekle, ek_bul, ek_sil
        self.pc_adi = pc_adi
        self.saat = saat or time.time
        # Telefon oturumlarinin PC kimlikleri (/v2/gecmis "t" alani) bir kez okunur, sonra yazilan her oturumla bellekte
        # guncellenir. Ilk okuma sunucu acilirken yapilir (onbellek_isit): istegin 5 sn'lik kopru suresine girmez.
        self._tel_oturumlari = None
        # Yeni alinan engel kirilmalari ([{tur, an: epoch, neden}]) -> gosterim (Denetleyici baglar).
        self.engel_olay_dinleyici = None

    # ---- yonlendirme
    def isle(self, metot, yol, govde, saat_farki=0):
        """saat_farki: PC saati - istegin dogrulanmis X-Opus-Zaman'i (sn, +-60). Yalniz /v2/oturumlar kullanir (B3)."""
        taban, _ayrac, sorgu = yol.partition("?")
        if taban == GECMIS_YOLU:
            if metot != "GET":
                return 405, {"hata": "metot"}
            if govde:
                return 400, {"hata": "gecersiz_govde"}
            return self.gecmis(sorgu)
        if taban == PROGRAM_YOLU:
            return self._program_yolu(metot, sorgu, govde)
        if taban == TAKVIM_YOLU:
            return self._takvim_yolu(metot, sorgu, govde)
        if taban in TAKVIM_ACIL_YOLLARI:
            from .takvim_acil import takvim_acil_yolu
            return takvim_acil_yolu(self, metot, sorgu, govde)
        if taban == DURTU_YOLU:
            return self._durtu_yolu(metot, sorgu, govde)
        if taban == ENGEL_OLAY_YOLU:
            from .engel_olaylari import engel_olaylari_yolu
            return engel_olaylari_yolu(self, metot, sorgu, govde)
        beklenen = _YOLLAR.get(yol)
        if beklenen is None:
            return 404, {"hata": "bulunamadi"}
        if metot != beklenen:
            return 405, {"hata": "metot"}
        if metot == "GET":
            if govde:
                return 400, {"hata": "gecersiz_govde"}
            return self.durum() if yol == "/v2/durum" else self.engel()
        try:
            veri = json.loads(govde.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return 400, {"hata": "gecersiz_govde"}
        if not isinstance(veri, dict):
            return 400, {"hata": "gecersiz_govde"}
        if yol == "/v2/dersler":
            return self.ders_ekle(veri)
        return self.oturumlar(veri, saat_farki) if yol == "/v2/oturumlar" else self.elle_engel(veri)

    # ---- /v2/program (ANA is parcacigi)
    def _program_yolu(self, metot, sorgu, govde):
        if metot == "GET":
            if govde:
                return 400, {"hata": "gecersiz_govde"}
            gecerli, hafta = program_sorgusu(sorgu)
            if not gecerli:
                return 400, {"hata": "gecersiz_sorgu"}
            return self.program(hafta)
        if metot != "POST":
            return 405, {"hata": "metot"}
        if sorgu:
            return 400, {"hata": "gecersiz_sorgu"}
        try:
            veri = json.loads(govde.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return 400, {"hata": "gecersiz_govde", "mesaj": "İstek okunamadı."}
        return self.program_duzenle(veri)

    def program(self, hafta=None):
        try:
            return 200, self.api.program_haftasi(hafta)
        except ValueError as e:
            return 400, {"hata": "gecersiz_sorgu", "mesaj": str(e)}

    def program_duzenle(self, veri):
        from services.program_uzak import M_IZIN_YOK, istek_haftasi
        try:
            sonuc = dict(self.api.program_duzenle(veri))
        except PermissionError:
            sonuc = {"tamam": False, "kod": "izin_yok", "mesaj": M_IZIN_YOK, "onay_gerekli": False}
        except ValueError as e:
            return 400, {"hata": "gecersiz_govde", "mesaj": str(e)}
        # Cevapta guncel hafta: telefon onbellegini tazeler (red / onay sorusunda da guncel hali gorsun).
        hafta = istek_haftasi(veri, self.api.bugun())
        sonuc["hafta"] = _guvenli(lambda: self.api.program_haftasi(hafta.isoformat()))
        return 200, sonuc

    # ---- /v2/durtuler (ANA is parcacigi; ayar yazimi burada)
    def _durtu_yolu(self, metot, sorgu, govde):
        if self.durtu_ayna is None:
            return 404, {"hata": "bulunamadi"}
        if metot != "POST":
            return 405, {"hata": "metot"}
        if sorgu:
            return 400, {"hata": "gecersiz"}
        return self.durtu_ayna.al(govde)

    # ---- /v2/takvim-engel (ANA is parcacigi)
    def _takvim_yolu(self, metot, sorgu, govde):
        if sorgu:
            return 400, {"hata": "gecersiz_sorgu"}
        if metot == "GET":
            if govde:
                return 400, {"hata": "gecersiz_govde"}
            return self.takvim()
        if metot != "POST":
            return 405, {"hata": "metot"}
        try:
            veri = json.loads(govde.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return 400, {"hata": "gecersiz_govde"}
        if (not isinstance(veri, dict) or set(veri) != {"pencereler", "imza"} or not isinstance(veri["imza"], str)
                or not _IMZA_RE.fullmatch(veri["imza"])):
            return 400, {"hata": "gecersiz_govde"}
        return self.takvim_duzenle(veri["pencereler"], veri["imza"])

    def _takvim_nesnesi(self):
        from services.takvim_engel_servisi import telefon_nesnesi
        return telefon_nesnesi(self.api.takvim_engel_ozeti(), self.api.takvim_gevsetme_izni())

    def takvim(self):
        if not hasattr(self.api, "takvim_engel_ozeti"):
            return 404, {"hata": "bulunamadi"}
        return 200, self._takvim_nesnesi()

    def takvim_duzenle(self, pencereler, imza):
        from services import takvim_engel_servisi as tk
        if not hasattr(self.api, "takvim_engel_duzenle"):
            return 404, {"hata": "bulunamadi"}
        try:
            sonuc = dict(self.api.takvim_engel_duzenle(pencereler, taban_imza=imza))
        except PermissionError:
            sonuc = {"tamam": False, "kod": tk.IZIN_YOK, "mesaj": tk.M_IZIN_YOK, "gecerli": None}
        except ValueError:
            return 400, {"hata": "gecersiz_govde"}
        if sonuc.get("tamam") and sonuc.get("kod") != tk.DEGISIKLIK_YOK:
            motor = self._motor()                   # PC engeli hemen yeniden karar versin (pencere simdi basladiysa)
            if motor is not None and hasattr(motor, "takvim_degisti"):
                _guvenli(motor.takvim_degisti)
        sonuc["takvim"] = _guvenli(self._takvim_nesnesi)
        return 200, sonuc

    # ---- GET /v2/durum
    def durum(self):
        api = self.api
        bugun = _guvenli(api.bugun_detay, {"toplam_sn": 0, "hedef_sn": 0, "dersler": []})
        return 200, {"pc_adi": self.pc_adi, "simdi": _iso(self.saat()),
                     "ders_aktif": _guvenli(api.aktif_oturum),
                     "bugun": bugun,
                     "dersler": _guvenli(api.dersler, []),
                     "mola_bakiye_sn": _guvenli(api.mola_bakiye_sn, 0),
                     # gunluk kullanim: salt okunur ek alanlar; eski API'de/okunamazsa None (telefon eski davranir)
                     "seri": _ek_alan(api, "telefon_seri"),
                     "mola": _ek_alan(api, "mola_durumu"),
                     # koc ayni bugun ozetinden (hedef_ozeti/seri_ozeti tekrar hesaplanmaz; widget cubuguyla ayni dakika)
                     "koc": _ek_alan(api, "koc_durumu", bugun),
                     # ders basina mola kurali {"<id>": [calisma_dk, mola_dk, carpan]} (telefonun tahmini molasi)
                     "mola_kurali": _ek_alan(api, "telefon_mola_kurallari")}

    # ---- GET /v2/gecmis (ANA is parcacigi: yalniz veri toplama; sikistirma istek is parcaciginda)
    def gecmis(self, sorgu=""):
        p = gecmis_sorgusu(sorgu)
        if p is None:
            return 400, {"hata": "gecersiz_sorgu"}
        bas, adet = p
        try:
            veri = self.api.gecmis_gunleri(bas, adet, set(self.telefon_oturumlari()))
        except (ValueError, OverflowError):        # orn. bas=9999-12-31: ertesi gun tarih araligi disi (500 degil)
            return 400, {"hata": "gecersiz_sorgu"}
        return 200, GecmisGovdesi(veri, self.saat())

    def onbellek_isit(self):
        """Sunucu acilirken (ANA is parcacigi, istek disi): ek tablolarin toplu okumasi ve budamasi burada yapilir ki ilk
        /v2/gecmis istegi kopru suresine (5 sn) takilmasin."""
        self.telefon_oturumlari()
        from .engel_olaylari import budama
        budama(self)

    def telefon_oturumlari(self):
        """Telefondan gelen oturumlarin PC kimlikleri (frozenset). Ilk cagrida ek tablodan bir kez okunur."""
        if self._tel_oturumlari is None:
            self._tel_oturumlari = {r.get("session_id") for r in self._ek_bul(TABLO, None, EN_FAZLA_EK_SATIR)} - {None}
        return frozenset(self._tel_oturumlari)

    # ---- GET /v2/engel
    def _motor(self):
        return _guvenli(self.engel_f) if self.engel_f is not None else None

    def engel_ozeti(self):
        motor = self._motor()
        if motor is None:
            return None
        oz = dict(motor.paylasim_ozeti() or {})
        etkin = bool(oz.get("aktif"))
        kaynaklar = [n.get("kaynak") for n in oz.get("nedenler") or [] if isinstance(n, dict)]
        neden = next((k for k in ("ders", "takvim", "elle") if k in kaynaklar), None) if etkin else None
        b = oz.get("bitis_zamani")
        oz.update(etkin=etkin, neden=neden, bitis=_iso(b) if etkin and isinstance(b, (int, float)) else None)
        return oz

    def engel(self):
        oz = self.engel_ozeti()
        if oz is None:
            return 503, {"hata": "site_engeli_kapali"}
        return 200, oz

    # ---- POST /v2/elle-engel
    def elle_engel(self, veri):
        islem = veri.get("islem")
        sure = veri.get("sure_dk")
        if islem not in ("baslat", "durdur") or (islem == "baslat" and (isinstance(sure, bool)
                                                                        or sure not in ELLE_SURELER)):
            return 400, {"hata": "gecersiz_islem"}
        motor = self._motor()
        sunucu = getattr(motor, "sunucu", None) if motor is not None else None
        if sunucu is None:                          # kurallar (ders surerken baslatilmaz vb.) ListeSunucusu'nda
            return 503, {"hata": "site_engeli_kapali"}
        if islem == "baslat":
            ok, mesaj = sunucu.elle_baslat(sure)
        else:                                       # yalniz elle engeli kaldirir; ders engeli aynen surer
            sunucu.elle_durdur()
            ok, mesaj = True, ""
        return 200, {"tamam": bool(ok), "mesaj": mesaj or None, "engel": self.engel_ozeti()}

    # ---- POST /v2/dersler (telefonda eklenen ders)
    def ders_ekle(self, veri):
        if not set(veri) <= {"ad", "renk", "hedef_dk", "tarih"} or not isinstance(veri.get("ad"), str) \
                or not (veri.get("renk") is None or isinstance(veri.get("renk"), str)):
            return 400, {"hata": "gecersiz_govde"}
        hedef, tarih = veri.get("hedef_dk"), veri.get("tarih")
        if ("hedef_dk" in veri) != ("tarih" in veri) or (hedef is not None and (
                isinstance(hedef, bool) or not isinstance(hedef, int) or not 1 <= hedef <= DIS_DERS_HEDEF_EN_COK
                or not isinstance(tarih, str) or not _TARIH_RE.fullmatch(tarih))):
            return 400, {"hata": "gecersiz_govde"}
        try:
            d = self.api.dis_ders_ekle(veri["ad"], veri.get("renk"))
        except PermissionError:
            return 403, {"hata": "izin_yok"}
        except ValueError as e:
            if str(e) == "cok":
                return 409, {"hata": "cok_ders"}
            return 400, {"hata": "gecersiz_ad"}
        if d.get("yeni"):
            _log.info("telefonda eklenen ders bilgisayarda oluşturuldu (id %s)", d["id"])
            _guvenli(lambda: self.api.ekrani_tazele(d["id"]))
        if hedef is not None:                       # telefondaki "Hedef (dk)": yalniz eklendigi gun bugunse, yalniz artirir
            _guvenli(lambda: self.api.dis_ders_hedefi(d["id"], hedef, tarih))
        return 200, {"tamam": True, "ders": {"id": d["id"], "ad": d["ad"], "renk": d.get("renk")},
                     "yeni": bool(d.get("yeni"))}

    # ---- POST /v2/oturumlar
    def oturumlar(self, veri, saat_farki=0):
        """Telefon oturum zamanlarini kendi saatiyle yazar; |saat_farki| > SAAT_DUZELTME_ESIGI_SN ise (telefon saati PC'den
        farkli) tum zamanlar PC saatine kaydirilir (tur 3 B3: cakisma dusumu PC'nin zaman cizelgesiyle yapilir; engel
        olaylarini telefon kendisi cevirir, oturumlari PC tek yerde cevirir). Her oturum AYRI islenir: birinde beklenmeyen hata (or. SQLite "database is locked",
        yan etki kodu) yalniz o oturumu gecici "ic_hata" nedeniyle reddeder; partinin kalani yine denenir, yazilanlarin
        borc devri ve ekran tazelemesi (finally) her durumda calisir. Telefon "ic_hata"yi kalici saymaz: oturum
        kuyrukta kalir, sonraki esitlemede yeniden gider (uuid ve "tekrar" kalkani cift yazimi onler)."""
        liste = veri.get("oturumlar")
        if not isinstance(liste, list) or len(liste) > EN_FAZLA_OTURUM:
            return 400, {"hata": "gecersiz_govde"}
        if sum(len(o["araliklar"]) for o in liste if isinstance(o, dict) and isinstance(o.get("araliklar"), list)) \
                > EN_FAZLA_ARALIK:
            return 400, {"hata": "gecersiz_govde"}         # istek basina toplam calisma araligi siniri
        alinan, reddedilen, gorulen, yazilan, gunler = [], [], set(), [], []
        mola = [False]
        try:
            for o in liste:
                u = o.get("uuid") if isinstance(o, dict) else None
                if not isinstance(u, str) or not _UUID_RE.fullmatch(u.lower()):
                    reddedilen.append({"uuid": u if isinstance(u, str) and len(u) <= 64 else None, "neden": "gecersiz"})
                    continue
                u = u.lower()
                if u in gorulen:
                    continue
                gorulen.add(u)
                if abs(saat_farki) > SAAT_DUZELTME_ESIGI_SN:
                    o = oturum_kaydir(o, saat_farki)
                try:
                    neden = self._oturum_isle(u, o, yazilan, gunler, mola)
                except Exception:                   # noqa: BLE001 - beklenmeyen hata yalniz bu oturumu etkiler
                    _log.exception("telefon oturumu işlenemedi (%s)", u)
                    neden = IC_HATA
                if neden is None:
                    alinan.append(u)
                else:
                    reddedilen.append({"uuid": u, "neden": neden})
        finally:
            if gunler:                              # borc devri: istek sonunda en eski gunden BIR kez
                _guvenli(lambda: self.api.borc_yeniden_hesapla(min(gunler)))
            if yazilan:
                _guvenli(lambda: self._sonrasi(yazilan))
            elif mola[0]:                           # yalniz mola dustu: PC'deki mola gostergesi tazelensin
                _guvenli(self.api.ekrani_tazele)
        return 200, {"alinan": alinan, "reddedilen": reddedilen}

    def _oturum_isle(self, u, o, yazilan, gunler, mola):
        """Tek oturum. Donus: None (alindi / daha once alinmis) ya da red nedeni. Yazilan oturum `yazilan`/`gunler`e
        uuid kaydindan ONCE eklenir: kayit yazilamasa da (oturum zaten yazildi) borc ve ekran tazelenir.

        Mola: dis_mola_dus uuid basina idempotenttir (ref_id), bu yuzden HER yolda (yeni yazilan, daha once
        alinan, "tekrar" ve diger redler) cagrilir. Oturum yazildiktan sonra ve mola dusulmeden once surec kesilirse
        telefonun yeniden gonderimi "alinan"/"tekrar" olur."""
        if self._ek_bul(TABLO, {"uuid": u}, 1):
            mola[0] |= self._mola_dus(u, o)         # daha once alindi: tekrar yazilmaz (mola yarim kaldiysa duser)
            return None
        if not isinstance(o.get("araliklar"), list):
            return "zaman"                          # calisma araliklari zorunlu
        try:
            r = self.api.dis_oturum_ekle(o.get("ders_id"), o.get("basladi"), o.get("bitti"), o.get("net_sn"),
                                         o.get("araliklar"), borc_ertele=True)
        except PermissionError:
            return "izin_yok"
        except ValueError as e:
            kod = str(e)
            mola[0] |= self._mola_dus(u, o)         # mola kullanildi; oturum yazilamasa da duser (tekrar dahil)
            return kod if kod in RED_NEDENLERI else "gecersiz"
        if r.get("gecmis_gun"):
            gunler.append(r["gecmis_gun"])
        if r.get("session_id"):
            yazilan.append({"oturum_id": r["session_id"], "ders_id": o.get("ders_id"),
                            "net_sn": r.get("yazilan_sn", 0), "kaynak": "telefon"})
        if r.get("session_id") and self._tel_oturumlari is not None:
            self._tel_oturumlari.add(r["session_id"])   # gecmis onbellegi (oturum yazildi; kayit yazilamasa da)
        try:
            self._ek_ekle(TABLO, {"uuid": u, "session_id": r.get("session_id"), "alindi": _iso(self.saat())})
        except Exception as e:                      # noqa: BLE001
            # Oturum yazildi; yeniden gonderimde ayni ders+zaman "tekrar" kalkanina takilir (cift yazilmaz).
            _log.warning("telefon oturumu kaydı yazılamadı (%s): %s", u, e)
        mola[0] |= self._mola_dus(u, o)
        return None

    def _mola_dus(self, u, o):
        """Oturumdaki istege bagli mola_sn bakiyeden duser (yoksa / gecersizse / zaten dustuyse False). Hata oturumu
        bozmaz: dusulemeyen mola yalniz kayda yazilir."""
        if "mola_sn" not in o:
            return False
        try:
            return bool(self.api.dis_mola_dus(u, o.get("mola_sn"), o.get("basladi"), o.get("bitti"), o.get("net_sn")))
        except (PermissionError, ValueError) as e:
            _log.info("Telefon molası düşülmedi (%s): %s", u, e)
        except Exception as e:                      # noqa: BLE001
            _log.warning("Telefon molası düşülemedi (%s): %s", u, e)
        return False

    def _pc_bos(self):
        """PC'de oturum YOK mu? Okunamazsa (hata) 'var' sayilir: yanlislikla ders engeli kalkmasin."""
        try:
            return self.api.aktif_oturum() is None and self.api.mod() == "bos"
        except Exception as e:                      # noqa: BLE001
            _log.warning("PC oturum durumu okunamadı: %s", e)
            return False

    def _sonrasi(self, yazilan):
        """Ana sayfa tazelenir; PC'de oturum yoksa her yazilan oturum icin oturum_bitti yayinlanir. PC'de oturum
        surerken yayinlanmaz: site engeli oturum_bitti'de dersin engelini kaldirir (hedef/kilit yine tazelenir)."""
        _guvenli(lambda: self.api.ekrani_tazele(yazilan[-1]["ders_id"]))
        if self.yayinla is None or not self._pc_bos():
            return
        from core import olay_yolu as oy
        for y in yazilan:
            _guvenli(lambda y=y: self.yayinla(oy.OTURUM_BITTI, dict(y)))
