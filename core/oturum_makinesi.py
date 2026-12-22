"""Oturum durum makinesi (Qt'siz, saf Python; DB'ye dokunmaz).

Ana sayfadaki calisma/mola/ihtiyac molasi/asim mantiginin tek yeri. Her olay metodu durumu gunceller ve uygulanacak
YAN ETKI listesi dondurur; yan etkileri services/mola_asim_servisi.MolaAsimServisi uygular (DB, servis cagrilari)
ve arayuz etkilerini (etiket, sayac, dugmeler, mesaj) sayfaya iletir.

ZAMAN (P1): sureler SAATE dayanir, tik saymaz.
- Mola / ihtiyac molasi: kalan = bitis_ts - simdi;  asim = simdi - bitis_ts (mola suresi dolduktan sonra).
- Calisma suresi: calisirken gecen gercek zaman birikir (her olay/yenilemede senkron).
- Saat enjekte edilir (saat() -> aware datetime); testler sahte saat kullanir. yenile() yalniz ekrani tazeler ve
  suresi dolan molayi algilar; uyku/donma sonrasi ilk yenilemede sure dogru olur (uyku da gercek zamandir).
- tik(sn): YALNIZ testler icin - 'sn saniye gecmis gibi' sanal zaman (_tik_toplam) ekler ve yeniler. Uygulama
  zamanlayicisi yenile() kullanir. Sanal zaman ile saat geri alma duzeltmesi (_geri_duzeltme) ayri tutulur; simdi()
  ikisini ekler (kaydirma, salt okunur toplam).
  Uygulama zamanlayicisi tik() degil yenile() kullanir.

SAAT GERI ALMA: duvar saati monotonik saatin gerisine duserse (Windows saati geri alindi) fark
_geri_duzeltme'ye eklenir; simdi() geri gitmez (mola uzamaz, asim/ceza silinmez). Uyku bunu yapamaz (monotonik gercek
sureden fazla saymaz). Saat sonra ileri alinirsa once bu duzeltme geri alinir (uyku sayilmaz). geri_yukle de ayni
kurali izler: acilistaki saat son canli andan gerideyse en az o an kabul edilir. Ileri sicrama ve uyku davranisi
(askiya alma) degismez.

Kalicilik: kalici_kayit() aktif_durum satirini (dict) uretir; geri_yukle() kapanip acilinca kaldigi yerden surdurur.

TEK PARCA UST SINIRI: Durdur'a basmayi unutup bilgisayardan kalkan kullanicinin gecesi calisma ve mola
odulu sayilmasin diye kesintisiz sayilan calisma azami_parca() saniyesine (varsayilan 4 saat, work.azami_parca_dk; 0
kapatir) ulasinca oturum o anda duraklatilir ("Devam" surdurur, o ana kadarki sure tam sayilir). Bos kalma (klavye/fare)
denetimi BILEREK yok: kagittan calisan kullanicinin bilgisayari uzun sure girdi almaz, yanlis duraklatma gercek calismayi
siler. Kamera acikken kisi yoklugu zaten kamera olayiyla duraklatir.

Yan etki uygulama kurallari (eski kodun try/except yapisinin birebir karsiligi):
- Liste sirayla uygulanir; bir etki hata verirse hata yukari cikar (kalanlar uygulanmaz).
- Grup(etkiler, ...) bir try blogudur: hata olursa grubun kalani atlanir; log/hata_durumu/mesaj uygulanir.
- DurumAyarla: eski kodda bir servis cagrisindan SONRA yapilan durum degisikligi (cagri basarisizsa yapilmaz).
- BakiyeOku / IhtiyacHakkiOku / IhtiyacKaydet / CalismaSuresiOku: servisten deger okur, devam(deger) ile surer.
"""
import time

# Bolunmus modullerin adlari burada yeniden disa acilir (om.Grup, om.BOS, om.OturumDurumu ... eskisi gibi calisir).
from core.oturum_durumu import *  # noqa: F401,F403
from core.oturum_durumu import _TOLERANS  # noqa: F401
from core.oturum_etkileri import *  # noqa: F401,F403
from core.oturum_kaliciligi import Kalicilik, _ceza_listesi  # noqa: F401
from core.oturum_zamani import ZamanTabani, _yerel_saat, uygulama_monotonu  # noqa: F401


# ----------------------------------------------------------------------------- makine
class OturumMakinesi(ZamanTabani, Kalicilik):
    """Olaylar (baslat, duraklat, mola_kullan, kamera ...) ve sure dolumlari. Zaman tabani core/oturum_zamani,
    kalicilik (kalici_kayit / geri_yukle) core/oturum_kaliciligi."""
    def __init__(self, durum=None, servis_var=None, saat=None, ust_sinir=None, monoton=None, azami_parca=None):
        """saat() -> aware datetime (varsayilan: sistem saati). servis_var() -> bool.
        ust_sinir() -> saniye: uygulama kapaliyken/askidayken biriken asimin ust siniri (varsayilan 15 dk).
        monoton() -> sn | None: saat geri alma denetimi icin (verilmezse: saat de verilmediyse time.monotonic,
        verildiyse denetim kapali; None donerse o an denetlenmez).
        azami_parca() -> sn: kesintisiz calisma ust siniri (0/None: kapali). Verilmezse MolaAsimServisi ayardan baglar;
        o da yoksa kapali."""
        self.durum = durum if durum is not None else OturumDurumu()
        self._servis_var = servis_var or (lambda: True)
        self._saat = saat or _yerel_saat
        self._ust_sinir = ust_sinir or (lambda: KAPALI_ASIM_UST_SINIR_DK * 60)
        self._son_senkron = None
        self._son_senkron_m = None      # son senkrondaki monotonik (+tik kaydirmasi): sayac duvar saatinden hizli artmasin
        self._tik_toplam = 0.0          # tik(sn) ile eklenen sanal saniyeler (monotonik karsiligi)
        self._test_sicramasi = 0.0      # testlerin kaydirma'ya dogrudan ekledigi (monotoniksiz) sure
        self._son_yenileme = None       # son yenile() ani: buyuk bosluk = askiya alma (uyku/donma)
        self._son_yenileme_m = None     # ayni anin monotonigi: boslugun saat oynamasindan etkilenmeyen gercek suresi
        self._ihtiyac_boslukta_bitti = False   # ihtiyac molasi uyku/donma boslugunda doldu (yalniz Devam surdurur)
        if monoton is None and saat is None:
            monoton = time.monotonic
        self._monoton = monoton
        self._son_gozlem = None         # (duvar, monotonik): saat geri alma denetimi
        self._geri_duzeltme = 0.0       # saat geri alindigi icin simdi()'ye eklenen duzeltme (ileri alinca geri verilir)
        self.saat_geri_alindi = 0       # bu surecte algilanan geri alma sayisi (bilgi)
        self.azami_parca = azami_parca  # () -> sn | None
        self._parca_sn = 0.0            # su anki kesintisiz calisma parcasi (sn)

    @property
    def servis_var(self):
        return bool(self._servis_var())

    def _calisiyor(self):
        d = self.durum
        return bool(d.aktif_oturum and self.servis_var and not d.duraklatildi
                    and not d.mola_modu and not d.ihtiyac_modu)

    # ---- ortak parcalar ------------------------------------------------------
    def bos_alt_yazi(self):
        return "Başlamaya hazır" if self.durum.ders_id else "Ders seçilmedi"

    def asim_goster(self):
        d = self.durum
        asim = self.asim_sn()
        metin = d.geri_mesaj or f"Mola süresi doldu · Aşım {sure_yaz(asim)} — {DEVAM_IPUCU}"
        return [ZamanGuncelle(dk_sn(asim)), EtiketGuncelle(metin)]

    def iade(self):
        """Normal molada (bakiyeden dusulmus) kullanilmayan sure + bekleyen iade. Ihtiyac molasi iade edilmez."""
        d = self.durum
        bekleyen = d.bekleyen_iade
        if d.mola_modu and not d.ihtiyac_modu:
            bekleyen += self.kalan_sn()
        if bekleyen <= 0 or not self.servis_var:
            return []
        d.bekleyen_iade = bekleyen          # IadeYaz basarili olunca sifirlanir
        if d.mola_modu:
            d.bitis_ts = None               # kalan iade edildi (kalan = 0)
        etkiler = [IadeYaz(bekleyen)]
        if d.ders_id:
            etkiler.append(BakiyeGoster(d.ders_id))
        return etkiler

    def bekleyen_cezalar(self):
        """Daha once yazilamamis asim cezalarinin yeniden denemesi (anahtar ayni: ikinci kez cezalandirmaz)."""
        if not self.servis_var:
            return []
        return [CezaYaz(c["ders_id"], int(c["sn"]), anahtar=c.get("anahtar"), an=c.get("an"))
                for c in list(self.durum.bekleyen_ceza)]

    def asim_cezasi(self):
        """Asim icin mevcut ceza kurali (once bekleyen cezalar yeniden denenir); asimi kapatir."""
        d = self.durum
        asim = self.asim_sn()
        etkiler = self.bekleyen_cezalar()
        if asim > 0 and d.ders_id and self.servis_var:
            # Anahtar ASIL mola bitisine baglidir: yeniden acilista / uykuda asim_bitisini_sinirla bitis_ts'i degistirse
            # de ayni asim ikinci kez cezalanmaz.
            asil = d.asim_anahtar_ts if d.asim_anahtar_ts is not None else d.bitis_ts
            anahtar = f"asim:{d.ders_id}:{int(round(asil * 1000))}" if asil is not None else None
            etkiler.append(CezaYaz(d.ders_id, asim, anahtar=anahtar))
        if d.asim_aktif:
            d.bitis_ts = None
        d.asim_aktif = False
        d.asim_anahtar_ts = None
        d.geri_mesaj = None
        return etkiler

    def ihtiyac_kapat(self):
        """Erken biten ihtiyac molasinda need_breaks.used_seconds = gercek kullanilan sure."""
        d = self.durum
        kayit, d.ihtiyac_kaydi = d.ihtiyac_kaydi, None
        if kayit and d.ihtiyac_modu and self.servis_var:
            return [Grup([IhtiyacKapat(kayit, IHTIYAC_SURE_SN - self.kalan_sn())], log="[need_break_kapat]")]
        return []

    def _modlari_kapat(self, duraklatma=True):
        d = self.durum
        d.mola_modu = False
        d.ihtiyac_modu = False
        d.bitis_ts = None
        d.planlanan_sn = 0
        d.asim_aktif = False
        d.asim_anahtar_ts = None
        d.geri_mesaj = None
        self._ihtiyac_boslukta_bitti = False
        if duraklatma:
            d.duraklatildi = False
            d.elle_duraklatti = False

    # ---- zaman olaylari --------------------------------------------------------
    def _mola_yuzdesi(self, kalan):
        """Mola / ihtiyac molasi halkasi: kalan surenin PLANLANAN sureye orani (0-100). Planlanan yoksa 5 dk (eski
        davranis). Eskiden hep 300 sn'ye bolunuyordu: 5 dk'dan uzun molada halka son 5 dk'ya dek dolu kaliyordu."""
        pay = self.durum.planlanan_sn if self.durum.planlanan_sn and self.durum.planlanan_sn > 0 else IHTIYAC_SURE_SN
        return max(0, min(100, int((kalan / pay) * 100)))

    def _askiya_alma_isle(self):
        """Son yenilemeden bu yana ASKIYA_ALMA_ESIK_SN'den uzun bosluk = bilgisayar uykusu/donma (uygulama acik).
        - Calisiyorsa: bosluk calisma sayilmaz; oturum son canli anda duraklatilmis kabul edilir.
        - Mola bosluktayken bittiyse / asim suruyorsa: boslukta biriken asim kapali-asim ust siniriyla sinirlanir
          (geri_yukle ile ayni kural: asim_bitisini_sinirla)."""
        # Bosluk yalniz GERCEK saatle olculur: tik(sn) kaydirmasi 'canliyken gecen sure'dir, uyku degildir.
        self._saat_denetle()
        gercek = self._saat().timestamp()
        if self._son_yenileme is None or gercek - self._son_yenileme <= ASKIYA_ALMA_ESIK_SN:
            return []
        t = self.simdi()
        son = t - (gercek - self._son_yenileme)
        m = self._ham_monoton()
        once = m - self._son_yenileme_m if None not in (m, self._son_yenileme_m) else gercek - self._son_yenileme
        d = self.durum
        e = []
        if self._calisiyor():
            self._calisma_senkron(t=son)              # son canli ana kadar calisma; bosluk sayilmaz
            d.duraklatildi = True
            d.elle_duraklatti = True                  # uykudan donunce yalniz Devam surdurur (kamera/durum degil)
            e += [Grup([OturumuDuraklatAt(d.aktif_oturum["id"], son, once=max(0.0, once))], log="[Uyku] oturum duraklatilamadi:"),
                  EtiketGuncelle(UYKU_METNI), DugmeleriGuncelle()]
        elif d.ihtiyac_modu and d.bitis_ts is not None and d.bitis_ts <= t:
            self._ihtiyac_boslukta_bitti = True       # _sure_dolanlari_isle bitirir; uykudan donunce yalniz Devam
        elif d.bitis_ts is not None and (d.asim_aktif or (d.mola_modu and d.bitis_ts <= t)):
            asil_bitis = d.bitis_ts
            if d.asim_anahtar_ts is None:
                d.asim_anahtar_ts = asil_bitis           # ceza anahtari sinirlamadan ONCEKI bitise bagli kalir
            d.bitis_ts = asim_bitisini_sinirla(asil_bitis, son, t, self._ust_sinir())
            d.geri_mesaj = geri_donus_metni(t - asil_bitis)   # 'Molan X dk önce bitti, dönelim mi?'
        self._son_senkron = t
        self._son_senkron_m = self._senkron_monotonu()
        self._son_yenileme = gercek                   # bosluk islendi (ikinci kez sinirlanmasin)
        self._son_yenileme_m = m
        return e

    def _sure_dolanlari_isle(self):
        """Suresi dolan ihtiyac molasini bitirir / suresi dolan molayi asima cevirir. -> (etkiler, asim_basladi)"""
        e = self._askiya_alma_isle()
        self._calisma_senkron()
        d = self.durum
        if d.ihtiyac_modu and d.bitis_ts is not None and self.kalan_sn() <= 0:
            e += [ZamanGuncelle(dk_sn(0)), IlerlemeGuncelle(0), EtiketGuncelle("IHTIYAC MOLASI BITTI")]
            d.ihtiyac_kaydi = None      # tam 5 dk kullanildi (kayit zaten 300 sn)
            boslukta = self._ihtiyac_boslukta_bitti
            self._modlari_kapat()       # ihtiyac molasi bitti -> ceza YOK
            if d.aktif_oturum:
                # Calisma KENDILIGINDEN SURMEZ (acilis ve uyku yollariyla ayni kural): kullanici masaya donmediyse
                # yoklugu calisma sayilmasin. Yalniz varligin kaniti surdurur: Devam'a basmak ya da (kamera
                # duraklattiysa) kameranin kisiyi yeniden gormesi. Uyku/donma boslugunda bittiyse yalniz Devam.
                d.duraklatildi = True
                kamera = kamera_etiketi(d)
                if kamera and not boslukta:
                    e.append(EtiketGuncelle(kamera))
                else:
                    d.elle_duraklatti = True
                    e.append(EtiketGuncelle(UYKU_METNI if boslukta else IHTIYAC_BITTI_METNI))
            e += [DugmeleriGuncelle(), Log("[Mola] Ihtiyac molasi bitti, ceza YOK (Devam bekleniyor)")]
            return e, False
        if d.mola_modu and d.bitis_ts is not None and self.kalan_sn() <= 0:
            # Sure doldu: asim mola bitis aninda baslar. Calisma OTOMATIK surdurulmez (oturum duraklatilmis kalir):
            # asim suresi hem ceza hem calisma olarak cift sayilmasin. Devam'a basinca calisma surer, asim durur.
            e += [ZamanGuncelle(dk_sn(0)), IlerlemeGuncelle(0)]
            if self.simdi() - d.bitis_ts <= ALGILAMA_PAYI_SN + _TOLERANS:
                d.bitis_ts = self.simdi()   # zamanlayici gecikmesi (<= 1 sn) asima sayilmaz (eski 'bitiren tik' kurali)
            d.mola_modu = False
            d.asim_aktif = True
            if d.asim_anahtar_ts is None:   # uyku boslugunda bittiyse _askiya_alma_isle asil bitisi zaten yazdi
                d.asim_anahtar_ts = d.bitis_ts
            e += self.asim_goster()
            e += [Log("[Mola] Mola bitti, asim sayaci basladi (Devam bekleniyor)"), DugmeleriGuncelle()]
            return e, True
        return e, False

    def yakala(self):
        """Olay oncesi: arada (uyku, donma) suresi dolan mola/ihtiyac molasini isler."""
        return self._sure_dolanlari_isle()[0]

    def _azami_parca_sn(self):
        try:
            return max(0.0, float(self.azami_parca() or 0)) if self.azami_parca is not None else 0.0
        except Exception:                            # noqa: BLE001
            return 0.0

    def _azami_parca_isle(self):
        """Kesintisiz calisma azami parcaya ulastiysa oturumu siniri astigi anda duraklatir (fazlasi sayilmaz)."""
        azami = self._azami_parca_sn()
        d = self.durum
        if azami <= 0 or not self._calisiyor() or self._parca_sn < azami:
            return []
        fazla = self._parca_sn - azami
        an = self.simdi() - fazla
        d.gecen_sn = max(0.0, d.gecen_sn - fazla)
        self._parca_sn = 0.0
        d.duraklatildi = True
        d.elle_duraklatti = True                      # yalniz Devam surdurur (kamera/durum degil)
        metin = AZAMI_PARCA_METNI.format(sure=sure_yaz(int(azami)))
        return [Grup([OturumuDuraklatAt(d.aktif_oturum["id"], an, once=fazla)], log="[AzamiParca] oturum duraklatilamadi:"),
                EtiketGuncelle(metin), DugmeleriGuncelle(), Log(f"[AzamiParca] {int(azami)} sn kesintisiz: duraklatildi")]

    def yenile(self):
        """Zamanlayici: ekrani tazeler; suresi dolan molayi algilar. Sayim saate dayalidir."""
        e, asim_basladi = self._sure_dolanlari_isle()
        self._son_yenileme = self._saat().timestamp()
        self._son_yenileme_m = self._ham_monoton()
        e += self._azami_parca_isle()
        if e:
            return e
        d = self.durum
        if d.ihtiyac_modu and d.bitis_ts is not None:
            kalan = self.kalan_sn()
            e += [ZamanGuncelle(dk_sn(kalan)), IlerlemeGuncelle(self._mola_yuzdesi(kalan))]
        elif d.mola_modu and d.bitis_ts is not None:
            kalan = self.kalan_sn()
            e += [ZamanGuncelle(dk_sn(kalan)), IlerlemeGuncelle(self._mola_yuzdesi(kalan))]
        elif d.aktif_oturum and self.servis_var and not d.duraklatildi:
            g = int(d.gecen_sn)
            e += [ZamanGuncelle(dk_sn(g)), IlerlemeGuncelle(min(100, int((g / 3600) * 100)))]
        if d.asim_suruyor() and not asim_basladi:
            e += self.asim_goster()
        return e

    def tik(self, sn=1):
        """YALNIZ testler: 'sn saniye gecti' (sanal zaman) + yenile. Uygulama zamanlayicisi bunu kullanmaz."""
        self._tik_toplam += max(0, sn)
        return self.yenile()

    # ---- kullanici olaylari -------------------------------------------------
    def baslatma_engeli(self, ders_id, ders_gecerli):
        """Baslat'a basilinca (oturum kaydi acilmadan ONCE) engel: None = baslatilabilir;
        'molada' (mola/ihtiyac/asim suruyor), 'ayni_ders' (bu derste oturum zaten suruyor: cift tik yeni oturum
        acmasin), 'ders_yok' (secili ders silinmis / pasif)."""
        d = self.durum
        if not d.dugmeler()["baslat"] or d.mola_modu or d.ihtiyac_modu or d.asim_suruyor():
            return "molada"
        if d.aktif_oturum and d.aktif_oturum.get("course_id") == ders_id:
            return "ayni_ders"
        if not ders_gecerli:
            return "ders_yok"
        return None

    def baslat(self, oturum):
        """Servis yeni oturumu baslatti (work.start sonucu)."""
        self._calisma_senkron()
        d = self.durum
        d.aktif_oturum = oturum
        return [CalisiyorEtiketi(d.ders_id), DurumAyarla({"gecen_sn": 0.0, "duraklatildi": False,
                                                         "telefon_duraklatti": False, "kisi_duraklatti": False,
                                                         "elle_duraklatti": False}),
                DugmeleriGuncelle(), Sinyal("oturum_basladi", oturum)]

    def duraklat(self):
        # Uykudan donulup zamanlayicidan once basildiysa bosluk once islenir: uyku suresi calisma sayilmaz.
        e = self._askiya_alma_isle()
        self._calisma_senkron()
        d = self.durum
        if not (d.aktif_oturum and self.servis_var):
            return e
        if e and d.duraklatildi:
            return e                        # bosluk oturumu son canli anda zaten duraklatti (yalniz Devam surdurur)
        # Elle duraklatma kamera bayraklarini devralir: telefon/kisi geri gelince oturum KENDILIGINDEN surmez.
        return e + [Grup([WorkPause(d.aktif_oturum["id"]),
                      DurumAyarla({"duraklatildi": True, "elle_duraklatti": True,
                                   "telefon_duraklatti": False, "kisi_duraklatti": False}), DugmeleriGuncelle()],
                     mesaj=("uyari", "Uyarı", "Duraklatılamadı:\n{e}"))]

    def devam(self):
        """Devam: mola/asim varsa bitir (iade + ceza), kamera bayraklarini temizle, oturumu surdur."""
        if not self.servis_var:
            return []
        d = self.durum
        e = self.yakala()
        if d.mola_modu or d.ihtiyac_modu or d.asim_suruyor():
            e += self.ihtiyac_kapat()
            e += self.iade()
            e += self.asim_cezasi()
            self._modlari_kapat(duraklatma=False)
            e += [ZamanGuncelle("00:00"), IlerlemeGuncelle(0), Log("[Devam] Mola modu kapatildi")]
        d.telefon_duraklatti = False
        d.kisi_duraklatti = False
        d.elle_duraklatti = False
        if d.aktif_oturum:
            e += [WorkResume(d.aktif_oturum["id"]), CalisiyorEtiketi(d.aktif_oturum.get("course_id"))]
        e += [DurumAyarla({"duraklatildi": False}), DugmeleriGuncelle(), Log("[Devam] Oturum devam ediyor")]
        return [Grup(e, mesaj=("uyari", "Uyarı", "Devam ettirilemedi:\n{e}"))]

    def durdur(self):
        """Durdur: suren ihtiyac molasini / molayi (asim dahil) kapatir ve ders oturumunu BITIRIR (oturum sonu akisi).

        Mola, asim ya da ihtiyac molasi surerken Durdur = iade + (asimda) tek ceza + oturumu son calisma aninda (mola
        baslangicinda) bitir. Calisma kendiliginden SURMEZ (satir 'Calisma KENDILIGINDEN SURMEZ' kurali ve
        docs/KULLANIM.md "Durdur ve degerlendirme"): molayi bitirip derse donmenin yolu Devam'dir. Oturum yoksa (ders
        secili, oturumsuz mola) yalniz mola kapanir."""
        d = self.durum
        e = self.yakala() if self.servis_var else []
        if d.ihtiyac_modu:
            e += [Log("[Durdur] Ihtiyac molasi durduruluyor")] + self.ihtiyac_kapat()
            self._modlari_kapat()
            e += [ZamanGuncelle("00:00"), IlerlemeGuncelle(0), EtiketGuncelle("Ihtiyac molasi durduruldu")]
            if d.aktif_oturum and self.servis_var:
                return e + self._oturumu_bitir(son_calisma_aninda=True)
            return e + [DugmeleriGuncelle(), OzetGuncelle()]
        if not self.servis_var:
            return e
        if d.mola_modu or d.asim_suruyor():
            e += self.iade() + self.asim_cezasi()
            self._modlari_kapat()
            e += [ZamanGuncelle("00:00"), IlerlemeGuncelle(0), EtiketGuncelle("MOLA BITTI"),
                  Log("[Mola] Mola durduruldu")]
            if d.aktif_oturum:
                return e + self._oturumu_bitir(son_calisma_aninda=True)
            return e + [BakiyeGoster(d.ders_id), DugmeleriGuncelle(), OzetGuncelle()]
        if d.aktif_oturum:
            return e + self._oturumu_bitir()
        return e

    def _oturumu_bitir(self, son_calisma_aninda=False):
        """Ders oturumunu bitiren ortak grup (Durdur). son_calisma_aninda: oturum su an degil, son calisma aninda
        (acik kesinti olayinin basinda) biter; mola/asim/ihtiyac suresi zaten kesinti oldugundan net degismez."""
        d = self.durum
        o = d.aktif_oturum
        cid = o.get("course_id")
        return [Grup([WorkStop(o["id"], son_calisma_aninda=son_calisma_aninda),
                      DurumAyarla({"aktif_oturum": None, "gecen_sn": 0.0, "duraklatildi": False,
                                   "telefon_duraklatti": False, "kisi_duraklatti": False,
                                   "elle_duraklatti": False}),
                      ZamanGuncelle("00:00"), IlerlemeGuncelle(0), EtiketGuncelle("Oturum tamamlandı"),
                      BakiyeGoster(cid), DersleriYenile(), OzetGuncelle(), DugmeleriGuncelle(),
                      Log("[Ders] Oturum durduruldu"), Sinyal("oturum_bitti", o)],
                     mesaj=("kritik", "Hata", "Durdurulamadı:\n{e}"))]

    def mola_kullan(self):
        """Mola Kullan (program kilidi kontrolu sayfada yapilir). Tum bakiye kullanilir.

        Calisiyorsa ONCE oturum duraklatilir (WorkPause): acik calisma parcasi kapanir ve kazandirdigi mola odulu
        bakiyeye yazilir; bakiye ANCAK ondan sonra okunur (yoksa kesintisiz 60 dk calisan 'bakiye yok' gorurdu).
        Bakiye yine 0 ise calisma geri surdurulur (Mola'ya basmak oturumu duraklatmis birakmaz)."""
        d = self.durum
        e = self.yakala() if self.servis_var else []
        if d.ihtiyac_modu or d.mola_modu:
            return e                        # modlar cakismasin, iade kaybolmasin
        if not d.ders_id or not self.servis_var:
            return e + [Mesaj("uyari", "Uyarı", "Önce ders seçin.")]
        g = self.iade()                     # bekleyen (yazilamamis) iade varsa once dene
        asim_vardi = d.asim_suruyor()
        g += self.asim_cezasi()             # onceki molanin asimi cezasiz silinmesin
        calisiyordu = self._calisiyor()
        hata_durumu = {"mola_modu": False, "bitis_ts": None, "planlanan_sn": 0}
        if calisiyordu:
            # Parca kapanir + odul yazilir. Mola baslayamazsa oturum duraklatilmis kalir (kayitla ayni; Devam surdurur).
            # Durum ONCE: duraklatma yazilamazsa servis onu bekletir (yokluk calisma sayilmaz).
            g += [DurumAyarla({"duraklatildi": True}), WorkPause(d.aktif_oturum["id"])]
            hata_durumu.update({"duraklatildi": True, "elle_duraklatti": True})
        g.append(BakiyeOku(lambda bakiye: self._mola_bakiyeyle(bakiye, asim_vardi, calisiyordu)))
        return e + [Grup(g, hata_durumu=hata_durumu, mesaj=("kritik", "Hata", "Mola başlatılamadı:\n{e}"))]

    def _mola_bakiyeyle(self, bakiye, asim_vardi, calisiyordu=False):
        d = self.durum
        if bakiye <= 0:
            e = []
            if calisiyordu and d.aktif_oturum:   # bakiye yok: Mola'dan once suren calisma kaldigi yerden surer
                e += [WorkResume(d.aktif_oturum["id"]), DurumAyarla({"duraklatildi": False}), DugmeleriGuncelle()]
            if asim_vardi:                  # ceza yazildi; etiket "Asim..." metninde takili kalmasin
                e += [ZamanGuncelle("00:00"),
                      EtiketGuncelle(f"Mola süresi dolmuştu · ceza yazıldı — {DEVAM_IPUCU}"),
                      DugmeleriGuncelle()]
            return e + [Mesaj("uyari", "Uyarı", f"Mola bakiyeniz yok ({bakiye} sn).")]
        # Durum ONCE ayarlanir: MolaDus bakiyeyi duserken mola durumunu (aktif_durum) ayni islemde yazar. MolaDus
        # basarisizsa mola_kullan grubunun hata_durumu molayi geri alir (bedava mola yok).
        e = [DurumAyarla({"mola_modu": True, "bitis_ts": self.simdi() + bakiye,
                          "planlanan_sn": bakiye, "asim_aktif": False}), MolaDus(bakiye)]
        if d.aktif_oturum and not calisiyordu:
            e += [DurumAyarla({"duraklatildi": True}), WorkPause(d.aktif_oturum["id"])]
        return e + [EtiketGuncelle(f"MOLA: {bakiye // 60} dk"),
                    Log(f"[Mola] {bakiye} sn mola kullanildi, {bakiye} sn kaldi"),
                    BakiyeGoster(d.ders_id), DugmeleriGuncelle()]

    def ihtiyac_kullan(self):
        """Ihtiyac molasi: 5 dk, ceza yok, bakiyeden dusulmez; gunluk hak (varsayilan 2)."""
        d = self.durum
        e = self.yakala() if self.servis_var else []
        if not d.ders_id or not self.servis_var:
            return e + [Mesaj("uyari", "Uyarı", "Önce ders seçin.")]
        if d.ihtiyac_modu:
            return e                        # zaten ihtiyac molasinda: ikinci hak harcanmasin
        if d.mola_modu:
            return e + [Mesaj("bilgi", "Mola sürüyor", "Mola sürüyor; ihtiyaç molası mola bitince kullanılabilir.")]
        return e + [Grup([IhtiyacHakkiOku(self._ihtiyac_hakkiyla)],
                         hata_durumu={"ihtiyac_modu": False, "bitis_ts": None},
                         mesaj=("kritik", "Hata", "İhtiyaç molası başlatılamadı:\n{e}"))]

    def _ihtiyac_hakkiyla(self, kullanilan, hak):
        if kullanilan >= hak:
            return [Mesaj("uyari", "Uyarı",
                          f"Bugünkü {hak} ihtiyaç molası hakkın doldu.\nHak, gün başlangıcında yenilenir.")]
        return [IhtiyacKaydet(self.durum.ders_id, IHTIYAC_SURE_SN,
                              lambda kayit: self._ihtiyac_basladi(kayit, hak - kullanilan - 1))]

    def _ihtiyac_basladi(self, kayit, kalan_hak):
        self._calisma_senkron()
        d = self.durum
        d.ihtiyac_kaydi = kayit
        e = self.asim_cezasi()              # onceki molanin asimi cezasiz silinmesin
        d.ihtiyac_modu = True
        d.mola_modu = False
        d.bitis_ts = self.simdi() + IHTIYAC_SURE_SN
        d.planlanan_sn = IHTIYAC_SURE_SN
        d.duraklatildi = True
        e += [ZamanGuncelle(dk_sn(IHTIYAC_SURE_SN)), IlerlemeGuncelle(100)]
        if d.aktif_oturum:
            e.append(Grup([WorkPause(d.aktif_oturum["id"])], log="[Mola] work.pause hatasi:"))
        return e + [EtiketGuncelle(f"IHTIYAC MOLASI (5 dk) · kalan hak: {kalan_hak}"),
                    Log(f"[Mola] Ihtiyac molasi basladi. _need_break_mode=True, "
                        f"_break_remaining={IHTIYAC_SURE_SN}, _paused=True"),
                    DugmeleriGuncelle()]

    def sifirla(self):
        """Yan paneldeki 'Sifirla': suren mola / asim / ihtiyac molasini kapatir (iade + asim cezasi) ve derse doner.

        Oturum KAYDINI degistirmez: net sure zaman cizelgesinden hesaplanir. Bu yuzden calisan ya da duraklatilmis bir
        oturumun sayaci sifirlanmaz (ekran ile kayit ayrismasin; yeniden acilista sayac eski toplamina sicramasin) ve
        duraklatilmis oturum KENDILIGINDEN surmez (yoklukta calisma sayilmasin): onu yalniz Devam surdurur."""
        d = self.durum
        e = self.yakala() if self.servis_var else []
        molada = d.mola_modu or d.ihtiyac_modu or d.asim_suruyor()
        e += self.ihtiyac_kapat() + self.iade() + self.asim_cezasi()   # Temizle asim cezasindan kacis olmasin
        if not molada:
            if not d.aktif_oturum:
                self.gecen_ayarla(0.0)
                e += [ZamanGuncelle("00:00"), IlerlemeGuncelle(0)]
            return e + [DugmeleriGuncelle()]
        self._modlari_kapat()
        e += [ZamanGuncelle("00:00"), IlerlemeGuncelle(0)]
        if d.aktif_oturum:
            e.append(Grup([WorkResume(d.aktif_oturum["id"]), CalisiyorEtiketi(d.aktif_oturum.get("course_id"))],
                          log="[Sifirla] resume hatasi:"))
        else:
            self.gecen_ayarla(0.0)
        return e + [DugmeleriGuncelle(), Log("[Mola] Durduruldu, normal moda donuldu")]

    def gun_sifirlandi(self, silinen=None):
        """Bugunun (mantiksal gun) oturumlari silindikten sonra (ust 'Sifirla'). silinen: silinen ya da kapatilan
        oturum id'leri (MolaAsimServisi.bugunu_sil donusu); None = hepsi. Makine yalniz bunlardan biri olan aktif
        oturumu birakir: kayitta hala acik bir oturum varken makine onu unutursa Baslat kilitlenir."""
        self._calisma_senkron()
        d = self.durum
        if d.aktif_oturum and (silinen is None or d.aktif_oturum.get("id") in set(silinen)):
            d.aktif_oturum = None
            d.duraklatildi = False
            d.elle_duraklatti = False
            d.gecen_sn = 0.0
        return [ZamanGuncelle("00:00"), IlerlemeGuncelle(0), EtiketGuncelle(self.bos_alt_yazi()),
                DersleriYenile(), OzetGuncelle(), DugmeleriGuncelle(),
                Mesaj("bilgi", "Başarılı", "Bugünkü veriler sıfırlandı.")]

    def kamera(self, olay, asim_otomatik_donus=False):
        """Kamera olayi: phone_seen/phone_gone/person_lost/person_seen. Asim surerken calismayi surdurmez;
        asim_otomatik_donus (camera.asim_otomatik_donus) aciksa asimda person_seen mevcut Devam yolunu calistirir.
        Uykudan donulup zamanlayicidan once geldiyse bosluk once islenir (uyku calisma sayilmaz)."""
        return self._askiya_alma_isle() + self._kamera_olayi(olay, asim_otomatik_donus)

    def _kamera_olayi(self, olay, asim_otomatik_donus):
        self._calisma_senkron()
        d = self.durum
        e = []
        if olay == "person_seen" and asim_otomatik_donus and d.asim_suruyor() and not d.ihtiyac_modu:
            return self.devam()             # asim cezasi devam() icinde tek sefer yazilir
        molada = d.asim_suruyor() or d.mola_modu or d.ihtiyac_modu
        if olay in ("phone_seen", "person_lost"):
            if (d.aktif_oturum and d.duraklatildi and not molada
                    and not (d.telefon_duraklatti or d.kisi_duraklatti)):
                # Zaten elle (ya da uyku / acilista) duraklatilmis: kamera bu duraklatmayi devralmaz, geri gelince
                # oturumu KENDILIGINDEN surdurmez (yalniz Devam).
                d.elle_duraklatti = True
                return [Grup([DugmeleriGuncelle()], log="[handle_event]")]
        if olay == "phone_seen":
            d.duraklatildi = True
            d.telefon_duraklatti = True
            if d.aktif_oturum:
                e += [WorkPause(d.aktif_oturum["id"]), EtiketGuncelle(KAMERA_TELEFON_METNI)]
        elif olay == "person_lost":
            d.duraklatildi = True
            d.kisi_duraklatti = True
            if d.aktif_oturum:
                e += [WorkPause(d.aktif_oturum["id"]), EtiketGuncelle(KAMERA_KISI_METNI)]
        elif olay in ("phone_gone", "person_seen"):
            bayrak = "telefon_duraklatti" if olay == "phone_gone" else "kisi_duraklatti"
            if not getattr(d, bayrak):
                return []
            setattr(d, bayrak, False)
            if molada:
                return []                   # asim/mola/ihtiyac molasi: calisma yalniz Devam'la (ya da mola bitince) surer
            kalan = kamera_etiketi(d)
            if kalan or d.elle_duraklatti:
                # Diger bayrak suruyor (telefon gitti ama kisi yok / kisi geldi ama telefon elde) ya da elle duraklatildi
                e = [EtiketGuncelle(kalan)] if kalan and d.aktif_oturum else []
                return [Grup(e + [DugmeleriGuncelle()], log="[handle_event]")]
            d.duraklatildi = False
            if d.aktif_oturum:
                e += [WorkResume(d.aktif_oturum["id"]), CalisiyorEtiketi(d.aktif_oturum.get("course_id"))]
        return [Grup(e + [DugmeleriGuncelle()], log="[handle_event]")]

