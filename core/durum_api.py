"""Durum API (P10): eklentilerin okuyabilecegi salt okunur, kararli "durum ozeti".

Eklentiler (asistan, uygulama engelleyici ...) ic tablolara degil bu API'ye baglanir. Anahtar seti SABITTIR: her alan her
zaman bulunur; veri okunamazsa degeri None olur (hata disari sizmaz). Yeni alan eklenirse SURUM artar; mevcut alanlar
kaldirilmaz ve anlamlari degismez.

Yetki modeli:
- Cekirdegin kurdugu kok nesnenin izin kumesi yoktur (None); eklentilere HER ZAMAN `izinli(...)` ile daraltilmis gorunum verilir.
- `izinli(izinler)` yalniz KESISIM dondurur: mevcut kumeyi daraltabilir, GENISLETEMEZ.
- Ham servis konteyneri ozeldir (`_services`); eklentiye acilmaz. Eklentilerin ihtiyaci olan veriler bu sinifin
  salt okunur metotlaridir (ozet, gun_ozeti_detay, donem_ozeti, kapanis_izi ...).
- Kisisel / serbest metin alanlari (gunluk notlar, oturum notlari, oturum konusu, kapanis metinleri) YALNIZ
  `kisisel_notlar` izniyle doner; izin yoksa ya yoktur ya da yalniz sayidir.

ozet() ust anahtarlari (ANAHTARLAR):
  surum         int
  tarih         mantiksal bugun (ISO)
  hedef         {hedef_dk, etkin_dk, plan_dk, yapilan_dk, kalan_dk, yuzde, cekirdek_dk, cekirdek_tuttu, tamam, mod}
  seviye        "hafif" | "orta" | "siki"
  kilit         {kilitli, uyari, sebep, kalan_sn}
  mod           "bos" | "calisma" | "duraklama" | "mola" | "ihtiyac" | "asim"
  aktif_ders    {id, ad} | None
  niyet         {konu, hedef_dk, eger_ise} | None       (aktif oturumun niyeti; konu serbest metin: izin gerekir, yoksa "")
  seri          {gun, bugun_tuttu, dondurma_kullanildi}
  son_7_gun     {gun_sayisi, toplam_dk, aktif_gun, ortalama_dk, gunler: [{tarih, dk}]}
  son_14_gun    ayni bicim
  ders_dengesi  [{ders_id, ad, yuzde, plan_pay, gercek_pay}]  (plana gore en geride kalandan basa)
  son_kapanis   {tarih, ruh_hali, kotu_gun, yarin_hedef_dk, notlar} | None
                notlar: None; yalniz `kisisel_notlar` izni onayli eklentiye
                {ogrenilen, yarim_kalan, zorluk, yarin_plani, genel} metinleri.

Ek salt okunur metotlar: bugun(), izin_var(ad), gun_ozeti_detay(tarih), donem_ozeti(gun_sayisi), kapanis_izi(),
dersler(), bugun_detay(), aktif_oturum(), mola_bakiye_sn() (telefon esitleme, 2026-12-06), gecmis_gunleri() (telefon
ders gecmisi, 2026-12-07; PC Istatistik servisleriyle ayni sayilar), telefon_seri() / mola_durumu() / koc_durumu()
(/v2/durum seri, mola, koc alanlari; gunluk kullanim 2026-12-12).
Tek yazma metodu: dis_oturum_ekle(...) YALNIZ `oturum_yazma` izniyle (dogrulamali; cakisan sure bir kez sayilir;
mola odulu + gecmis gun borc devri PC'deki gibi); ekrani_tazele() ana sayfayi tazeler (ayni izin).
dis_ders_ekle(ad, renk) (2026-12-16): telefonda eklenen dersi bulur ya da olusturur; ayni `oturum_yazma` izniyle.
Program (telefon, 2026-12-11): program_haftasi(hafta) salt okunur; program_duzenle(veri) YALNIZ `program_yazma` izniyle,
PC Program sayfasinin kurallariyla (services/program_uzak.py), yalniz ProgramServisi metotlariyla yazar.
Planli saatler (2026-12-11): program_haftasi gunlerde `saatler` (+ `yapilan`) dondurur; program_duzenle {islem: saat}
ayni `program_yazma` izniyle yalniz PlanliSaatServisi metoduyla yazar. siradaki_blok() salt okunur.
"""
import logging
from datetime import datetime, timedelta, timezone

_log = logging.getLogger("derstakip.durum_api")

# Telefon ice aktarma ayri modulde; adlar geriye uyum icin buradan da erisilir.
from core.durum_api_telefon import (  # noqa: E402,F401
    DIS_DERS_AD_EN_UZUN, DIS_DERS_EN_FAZLA, DIS_EN_ESKI_GUN, DIS_EN_FAZLA_ARALIK, DIS_EN_UZUN_NET_SN, DIS_EN_UZUN_SN,
    DIS_TEKRAR_PAYI_SN,
    DIS_GELECEK_TOLERANS_SN, MOLA_UST_SN, OTURUM_YAZMA, TelefonIceAktarma, _YEREL_TZ, _RENK_RE, _birlesim, _kilit,
    _zaman_coz, bosluklara_yerlestir, dis_ders_adi_temizle)
from core.durum_api_sabitler import (  # noqa: F401
    SURUM, ANAHTARLAR, HEDEF_ANAHTARLARI, KILIT_ANAHTARLARI, SERI_ANAHTARLARI, DONEM_ANAHTARLARI, KAPANIS_ANAHTARLARI,
    NOT_ANAHTARLARI, KISISEL_NOTLAR, PROGRAM_YAZMA, SITE_ENGELLEME, EN_FAZLA_GUN, GECMIS_EN_FAZLA_GUN, SERI_UST_GUN,
    _AKTIF_DURUM, _MODLAR)
from core.durum_api_metin import (  # noqa: F401
    _NOT_ALANLARI, _KAPANIS_ALANLARI, _guvenli, _satirlar, KOC_AYRACI, KOC_KAPANIS, KOC_CEVABI_ETIKETI,
    _genel_not_satirlari, _tarih_metni)
from core.durum_api_takvim import _ApiSaati, TakvimEngelApi  # noqa: F401
from core.durum_api_gun import GunAyrintisiApi
from core.durum_api_canli import TelefonDurumApi
from core.durum_api_gecmis import GecmisApi


class DurumAPI(TelefonIceAktarma, TakvimEngelApi, GunAyrintisiApi, TelefonDurumApi, GecmisApi):
    def __init__(self, services, ana_sayfa=None, program=None, izinler=None):
        """services: ServiceContainer (OZEL, eklentiye acilmaz); ana_sayfa: () -> MainPage | None (canli oturum durumu
        icin); program: () -> ProgramServisi | None (verilmezse servislerden kurulur).
        izinler: None = kok (yalniz cekirdek); aksi halde (daraltilmis) izin kumesi."""
        self._services = services
        self._ana = ana_sayfa or (lambda: None)
        self._program_f = program
        self._program = None
        self._saatler = None
        self._takvim = None
        self._izinler = None if izinler is None else frozenset(izinler)

    # ---- izinler
    @property
    def izinler(self):
        return frozenset(self._izinler or ())

    def izin_var(self, ad):
        return ad in self.izinler

    def izinli(self, izinler):
        """Ayni kaynaklara bakan, izin kumesi KESISIMLE daraltilmis yeni gorunum (genisletemez)."""
        istenen = frozenset(izinler or ())
        yeni = istenen if self._izinler is None else (self._izinler & istenen)
        g = DurumAPI(self._services, self._ana, self._program_f, yeni)
        g._program = self._program
        g._saatler = self._saatler
        g._takvim = self._takvim
        return g

    # ---- kaynaklar
    def _prg(self):
        if self._program_f is not None:
            p = self._program_f()
            if p is not None:
                return p
        if self._program is None:
            from services.program_servisi import ProgramServisi
            self._program = ProgramServisi.servislerden(self._services)
        return self._program

    def _saat_servisi(self):
        """PlanliSaatServisi (tembel; izinli gorunumlerle paylasilir)."""
        if self._saatler is None:
            from services.planli_saat_servisi import PlanliSaatServisi
            self._saatler = PlanliSaatServisi.servislerden(self._services)
        return self._saatler

    def siradaki_blok(self):
        """Simdi suren ya da bugun/yarin ilk planli saat blogu {ders_id, baslangic, bitis, dk, tarih, suruyor} | None."""
        return _guvenli(lambda: self._saat_servisi().siradaki())

    def _hedef_servisi(self):
        return self._prg().hedef

    def _bugun(self):
        from core.gun import servis_bugunu
        return servis_bugunu(self._services)

    def bugun(self):
        """Mantiksal bugun (date)."""
        return self._bugun()

    def _sorgu(self, sql, p=(), varsayilan=None):
        try:
            return self._services.db.fetch_all(sql, p)
        except Exception as e:                   # noqa: BLE001 - eksik tablo vb. ozeti bozmasin
            _log.warning(f"sorgu okunamadi: {e}")
            return varsayilan if varsayilan is not None else []

    # ---- alanlar
    def hedef(self):
        o = self._hedef_servisi().hedef_ozeti()
        hedef = int(o.get("hedef_dk") or 0)
        yapilan = int(o.get("yapilan_dk") or 0)
        return {"hedef_dk": hedef, "etkin_dk": int(o.get("etkin_dk") or 0), "plan_dk": int(o.get("plan_dk") or 0),
                "yapilan_dk": yapilan, "kalan_dk": max(0, hedef - yapilan), "yuzde": int(o.get("yuzde") or 0),
                "cekirdek_dk": int(o.get("cekirdek_dk") or 0), "cekirdek_tuttu": bool(o.get("cekirdek_tuttu")),
                "tamam": bool(o.get("tamam")), "mod": o.get("mod")}

    def seviye(self):
        return self._prg().seviye()

    def kilit(self):
        k = self._prg().kilit_ozeti(seviye=self.seviye())
        return {"kilitli": bool(k.get("kilitli")), "uyari": bool(k.get("uyari")), "sebep": k.get("sebep") or "",
                "kalan_sn": int(k.get("kalan_sn") or 0)}

    def _durum(self):
        sayfa = self._ana()
        makine = getattr(sayfa, "_makine", None) if sayfa is not None else None
        return makine.durum if makine is not None else None

    def mod(self):
        d = self._durum()
        return _MODLAR.get(d.mod, "bos") if d is not None else "bos"

    def aktif_ders(self):
        d = self._durum()
        if d is None or not d.aktif_oturum:
            return None
        cid = d.aktif_oturum.get("course_id", d.ders_id)
        c = self._services.courses.get(cid) if cid else None
        return {"id": cid, "ad": c["name"] if c else None}

    def niyet(self):
        d = self._durum()
        if d is None or not d.aktif_oturum:
            return None
        meta = getattr(self._services, "oturum_meta", None)
        m = meta.get(d.aktif_oturum.get("id")) if meta is not None else None
        if not m:
            return None
        izin = self.izin_var(KISISEL_NOTLAR)
        konu = (m.get("konu") or "") if izin else ""      # serbest metin: izin gerekir
        eger = m.get("eger_ise") if izin else None        # "kendi" alanina yazilan serbest metin olabilir: izin gerekir
        return {"konu": konu, "hedef_dk": m.get("hedef_dk"), "eger_ise": eger}

    def seri(self):
        s = self._hedef_servisi().seri_ozeti()
        return {"gun": int(s.get("seri") or 0), "bugun_tuttu": bool(s.get("bugun_tuttu")),
                "dondurma_kullanildi": bool(s.get("dondurma_kullanildi"))}

    def donem(self, gun_sayisi):
        """Son gun_sayisi mantiksal gun (bugun dahil); yoksay=1 oturumlar sayilmaz (hedef servisiyle ayni olcu)."""
        bugun = self._bugun()
        bas = bugun - timedelta(days=gun_sayisi - 1)
        toplamlar = self._hedef_servisi().gunluk_toplamlar(bas, bugun)
        gunler = [{"tarih": (bas + timedelta(days=i)).isoformat(),
                   "dk": int(toplamlar.get(bas + timedelta(days=i), 0)) // 60} for i in range(gun_sayisi)]
        aktif = [g for g in gunler if g["dk"] > 0]
        toplam = sum(g["dk"] for g in gunler)
        return {"gun_sayisi": gun_sayisi, "toplam_dk": toplam, "aktif_gun": len(aktif),
                "ortalama_dk": int(round(toplam / len(aktif))) if aktif else 0, "gunler": gunler}

    def donem_ozeti(self, gun_sayisi=7):
        """donem() + ders bazli toplam dk. gun_sayisi 1..60 araligina kirpilir."""
        n = max(1, min(EN_FAZLA_GUN, int(gun_sayisi)))
        sonuc = self.donem(n)
        dersler = []
        try:
            from core.gun import mantiksal_aralik
            bugun = self._bugun()
            bas, bit = mantiksal_aralik(bugun - timedelta(days=n - 1), bugun, getattr(self._services, "settings", None))
            for r in self._sorgu(
                    "SELECT c.name AS ders, SUM(COALESCE(w.net_seconds,0)) AS s FROM work_sessions w "
                    "LEFT JOIN courses c ON c.id=w.course_id LEFT JOIN oturum_meta m ON m.session_id=w.id "
                    "WHERE w.started_at >= ? AND w.started_at < ? AND COALESCE(m.yoksay,0)=0 "
                    "GROUP BY c.id ORDER BY s DESC", (bas, bit)):
                dersler.append({"ders": r["ders"] or "?", "dk": int(r["s"] or 0) // 60})
        except Exception as e:                   # noqa: BLE001
            _log.warning(f"donem dersleri okunamadi: {e}")
        sonuc["dersler"] = dersler
        return sonuc

    def ders_dengesi(self):
        from services.denge_servisi import DengeServisi
        return [{"ders_id": s["ders_id"], "ad": s["ad"], "yuzde": s["yuzde"], "plan_pay": round(s["plan_pay"], 3),
                 "gercek_pay": round(s["gercek_pay"], 3)} for s in DengeServisi.servislerden(self._services).siralama()]

    # ---- koc onerileri (2026-12-03): ayri metot; ozet() anahtar seti degismez
    def calisma_verisi(self):
        """Salt okunur ek veri: onerilen_hedef, ihmal_edilen_dersler, ihmal_esigi_gun, ders_performansi_30_gun,
        sinav_profili, denemeler, seriler. Yalniz sayilar ve ders adlari; serbest metin (deneme adi, seri adi/linki)
        yalniz `kisisel_notlar` izniyle. Okunamazsa None."""
        def topla():
            from services.calisma_verisi_servisi import CalismaVerisiServisi
            cv = CalismaVerisiServisi.servislerden(self._services, hedef=self._hedef_servisi())
            return cv.koc_ozeti(kisisel=self.izin_var(KISISEL_NOTLAR))
        return _guvenli(topla)

    # ---- telefon esitleme (2026-12-06): ayri metotlar; ozet() anahtar seti degismez
    def _simdi(self):
        clock = getattr(self._services, "clock", None)
        dt = clock.now() if clock is not None else datetime.now(_YEREL_TZ)
        return (dt if dt.tzinfo is not None else dt.replace(tzinfo=_YEREL_TZ)).astimezone(_YEREL_TZ)

    # ---- telefon program ekrani (2026-12-11): haftalik program okuma/duzenleme (kurallar services/program_uzak.py)
    def program_haftasi(self, hafta=None):
        """Bir haftanin programi (salt okunur; services.program_uzak.hafta_ozeti). hafta: 'YYYY-MM-DD' | None (bu hafta).
        Bicim/aralik hatasi: ValueError (program_uzak.BicimHatasi)."""
        from services import program_uzak as pu
        h = None if hafta is None else pu.tarih_coz_kati(hafta, "hafta")
        return pu.hafta_ozeti(self._prg(), self.dersler(), h, duzenleme_izni=self.izin_var(PROGRAM_YAZMA),
                              saatler=self._saat_servisi())

    def program_duzenle(self, veri):
        """Telefonun program duzenlemesi: PC Program sayfasinin kurallariyla, YALNIZ ProgramServisi metotlariyla yazar.
        YALNIZ `program_yazma` izniyle (yoksa PermissionError). Bicim hatasi: ValueError (BicimHatasi). Basariyla
        yazilinca ana sayfanin hedef seridi ve mola kilidi tazelenir. Donus: {tamam, kod, mesaj, onay_gerekli}."""
        if not self.izin_var(PROGRAM_YAZMA):
            raise PermissionError("program_yazma izni yok")
        from services import program_uzak as pu
        sonuc = pu.duzenle(self._prg(), self.dersler(), veri, saatler=self._saat_servisi())
        if sonuc.get("tamam"):
            self._program_tazele()
        return sonuc

    def _program_tazele(self):
        """Program degisince ana sayfa: hedef seridi (+ hedef olaylari) ve mola kilidi (KILIT_DEGISTI orada yayinlanir).
        Program sayfasi gorunurken kendi 30 sn zamanlayicisiyla tazelenir."""
        ana = self._ana()
        if ana is None:
            return False
        for ad, fn in (("hedef", lambda: ana.hedef_yenile()), ("kilit", lambda: _kilit(ana))):
            try:
                fn()
            except Exception as e:                   # noqa: BLE001
                _log.warning(f"{ad} tazelenemedi: {e}")
        return True

    # ---- tek ozet
    def ozet(self):
        return {
            "surum": SURUM,
            "tarih": _guvenli(lambda: self._bugun().isoformat()),
            "hedef": _guvenli(self.hedef),
            "seviye": _guvenli(self.seviye),
            "kilit": _guvenli(self.kilit),
            "mod": _guvenli(self.mod, "bos"),
            "aktif_ders": _guvenli(self.aktif_ders),
            "niyet": _guvenli(self.niyet),
            "seri": _guvenli(self.seri),
            "son_7_gun": _guvenli(lambda: self.donem(7)),
            "son_14_gun": _guvenli(lambda: self.donem(14)),
            "ders_dengesi": _guvenli(self.ders_dengesi, []),
            "son_kapanis": _guvenli(self.son_kapanis),
        }
