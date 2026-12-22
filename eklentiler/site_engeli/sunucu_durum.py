"""Site engeli sunucusu: durum ve bekleme metinleri, saatli / elle engel sorgulari ve elle baslatma."""
import logging
import time

from . import istemci as ist
from . import model as md
from .sunucu_metinleri import SINIR_UYARISI, BEKLEME_METNI, ELLE_BEKLEME_METNI, _PC_DURUM, ELLE_RED, saat_eki

_log = logging.getLogger("derstakip.eklenti.site_engeli")


class EngelDurumu:
    """ListeSunucusu'na karistirilir: durum, takvim ve elle engel."""

    def bekleme_metni(self):
        """Bekleyen azaltma metni: yalniz ders nedeni varsa "Ders bitince...", dersten bagimsiz engel suruyorsa
        "Engel bitince..." (azaltma o zaman gecerli olur)."""
        kalici = [n for n in self.motor.nedenler() if n["kaynak"] != md.KAYNAK_DERS]
        return ELLE_BEKLEME_METNI if kalici else BEKLEME_METNI

    def kapatma_dugmesi_gorunur(self):
        """"Bu ders için engeli kapat…" yalniz ders engeli devredeyken (elle engelin kendi durdur dugmesi var)."""
        return self.motor.kapatma_turu() is not None

    def _yardimci(self):
        f = getattr(self.motor.istemci, "yardimci_durumu", None)
        if f is None:                                # sahte/eski istemci: yalniz kurulum bilgisi
            return {"kod": ist.TAMAM if self.motor.kurulu_mu() else ist.KURULU_DEGIL, "aktif": None, "bitis": None,
                    "alan_sayisi": 0, "hata": None}
        try:
            return f()
        except Exception:                            # noqa: BLE001
            return {"kod": ist.YANIT_YOK, "aktif": None, "bitis": None, "alan_sayisi": 0, "hata": None}

    def durum_metni(self):
        """Durum, motorun kararina VE yardimcinin gercek yanitina (durum.json) dayanir."""
        m = self.motor
        y = self._yardimci()
        kod = y["kod"]
        satirlar = []
        engel = m.engel_aktif()
        ders = m.ders_engeli_istenir()
        if kod == ist.KURULU_DEGIL:
            satirlar.append("Bilgisayarda engel için küçük yardımcı henüz kurulmadı; liste hazır, kurulunca çalışır.")
            satirlar.append(("Şu an: ders sürüyor; yardımcı kurulunca bu sırada siteler engellenecek." if ders
                             else "Şu an: engel başlatıldı; yardımcı kurulunca siteler engellenecek.") if engel
                            else f"Şu an: engel yok. {m.neden}")
        elif kod == ist.BEKLENIYOR:
            satirlar.append("Yardımcıya iletildi, birkaç saniye içinde uygulanacak." if engel
                            else f"Şu an: engel kaldırılıyor. {m.neden}")
        elif kod == ist.YANIT_YOK:
            satirlar.append("Yardımcı şu an yanıt vermiyor; bilgisayar yeni açıldıysa biraz sürebilir. Sürerse "
                            "yardımcının yeniden kurulması gerekebilir.")
            if engel:
                satirlar.append("Bu yüzden siteler şu an engellenmemiş olabilir.")
        elif kod == ist.REDDETTI:
            satirlar.append("Yardımcı son isteği uygulayamadı; bir sonraki denemede yeniden gönderilecek.")
            satirlar.append(f"Ayrıntı: {y['hata']}")
        else:
            if engel and y["aktif"] is not False:
                hhmm = time.strftime('%H:%M', time.localtime(y['bitis'])) if y["bitis"] else ""
                ek = f" ({y['alan_sayisi']} alan adı" + (f", {hhmm}{saat_eki(hhmm)} kadar, "
                                                        f"{'ders' if ders else 'engel'} sürdükçe uzar)"
                                                        if y["bitis"] else ")")
                satirlar.append(f"Şu an: {self._suren()}, bilgisayar için seçili siteler engelli"
                                + (ek if y["aktif"] else "") + ".")
            elif engel:
                satirlar.append(f"Şu an: {self._suren()} ama yardımcı engeli henüz uygulamadı; yeniden denenecek.")
            else:
                satirlar.append(f"Şu an: engel yok. {m.neden}")
            if kod == ist.HATA:
                satirlar.append(f"Yardımcının son notu: {y['hata']}")
        hata = getattr(m.istemci, "son_hata", None)
        if hata and kod != ist.KURULU_DEGIL:
            satirlar.append(f"{hata} Bir sonraki denemede yeniden gönderilecek.")
        if m.bekleyen_azaltma_var_mi():
            satirlar.append(f"Azalttığın siteler için: {self.bekleme_metni()}.")
        if m.sinir_asildi():
            satirlar.append(SINIR_UYARISI)
        return "\n".join(satirlar)

    def takvim_penceresi(self):
        """Suren saatli engel {"bas": "SS:DD", "bit": "SS:DD"} | None."""
        f = getattr(self.motor, "takvim_penceresi", None)
        p = f() if f is not None else None
        if p is None:
            return None
        from services.takvim_engel_servisi import saat_yaz
        return {"bas": saat_yaz(p["bas"]), "bit": saat_yaz(p["bit"])}

    def takvim_metni(self):
        """Saatli engel durum satiri ('Saatli engel: 17:00–19:00 arası açık' / '... 17:00'de açılacak') | ''."""
        if self.takvim is None:
            return ""
        try:
            return self.takvim.durum_metni()
        except Exception as e:                       # noqa: BLE001
            _log.warning("saatli engel durumu okunamadı: %s", e)
            return ""

    def _suren(self):
        """durum_metni icin: "ders sürüyor" | "saatli engel sürüyor (19:00'a kadar)" | "engel sürüyor (21:40'a kadar)" |
        "engel sürüyor (sen kapatana kadar)"."""
        if self.motor.ders_engeli_istenir():
            return "ders sürüyor"
        t = self.takvim_penceresi()
        if t is not None:
            return f"saatli engel sürüyor ({t['bit']}{saat_eki(t['bit'])} kadar)"
        e = self.elle_durum()
        if e["bitis"]:
            return f"engel sürüyor ({e['bitis']}{saat_eki(e['bitis'])} kadar)"
        return "engel sürüyor (sen kapatana kadar)"

    # ---- dersten bagimsiz (elle) engel
    def _elle_engeli(self):
        """Baslatmayi engelleyen durumun kodu (ELLE_RED anahtari) ya da None. "zaten" burada degil (uzatma serbest)."""
        if self._yardimci()["kod"] == ist.KURULU_DEGIL:
            return "kurulu_degil"
        if not self.motor.acik():
            return "kullanilmiyor"
        if not self.motor.liste.pc_alanlari():
            return "liste_bos"
        if self.motor.oturum_aktif:                  # ders engeli acik ya da bu ders icin kapatildi: blok gizli
            return "ders"
        if self._pc_kodu() == "sorun":
            return "sorun"
        return None

    def elle_baslatilabilir(self):
        """Kaydiriciyi gostermeden/etkinlestirmeden once: (True, "") | (False, tek satir Turkce neden)."""
        kod = self._elle_engeli()
        if kod is None and self.motor.elle_neden() is not None:
            kod = "zaten"
        return (False, ELLE_RED[kod]) if kod else (True, "")

    def elle_baslat(self, sure_dk=None):
        """Kaydirarak baslat: sure_dk None = suresiz, yoksa dakika. (True, "") | (False, Turkce neden).
        Ders surerken baslatilmaz (elle engel dersten once basladiysa ders boyunca birlikte surer). Suren elle engel
        yalniz uzatilabilir."""
        kod = self._elle_engeli()
        if kod:
            return False, ELLE_RED[kod]
        ok, kod = self.motor.elle_baslat(sure_dk)
        if not ok:
            return False, ELLE_RED.get(kod, ELLE_RED["gecersiz_sure"])
        self._bildir()
        return True, ""

    def elle_durum(self):
        """{"aktif": bool, "kaynak": "elle"|None, "bitis": "HH:MM"|None, "kalan_dk": int|None}.
        Suresiz elle engelde bitis/kalan_dk None. kalan_dk yukari yuvarlanir (son dakikada 1)."""
        n = self.motor.elle_neden()
        if n is None:
            return {"aktif": False, "kaynak": None, "bitis": None, "kalan_dk": None}
        if n["bitis"] is None:
            return {"aktif": True, "kaynak": n["kaynak"], "bitis": None, "kalan_dk": None}
        kalan = max(0, n["bitis"] - int(self.motor._saat()))
        return {"aktif": True, "kaynak": n["kaynak"], "bitis": time.strftime("%H:%M", time.localtime(n["bitis"])),
                "kalan_dk": -(-kalan // 60)}

    def nedenler(self):
        """Suren engel nedenleri [{"kaynak", "bitis": epoch sn|None}] (motor.nedenler)."""
        return self.motor.nedenler()

    def kapatma_turu(self):
        """30 sn + onay akisi: yalniz ders engeli varken "ders", yoksa None. Elle engel elle_durdur() ile hemen durur."""
        return self.motor.kapatma_turu()

    def elle_durdur(self):
        """Elle baslatilan engeli tek tikla HEMEN durdurur (30 sn yok). Ders engeli suruyorsa o aynen kalir."""
        if self.motor.elle_durdur():
            self._bildir()

    # ---- yeni tasarim (cihaz kartlari, grup satirlari, rozet)
    def uygulanamadi_metni(self):
        """G15 K05: PC kartinda notr iz satiri ('' = yok)."""
        f = getattr(self.motor, "uygulanamadi_metni", None)
        try:
            return f() if f is not None else ""
        except Exception:                            # noqa: BLE001
            return ""

    def _pc_kodu(self):
        y = self._yardimci()
        if y["kod"] != ist.KURULU_DEGIL and getattr(self.motor.istemci, "son_hata", None):
            return "sorun"
        return _PC_DURUM.get(y["kod"], "sorun")
