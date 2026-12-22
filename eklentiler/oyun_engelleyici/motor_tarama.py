"""Oyun engelleyici motoru: hedef / sahte sistem / oyun klasoru sureclerini tarama ve bekleyenleri kapatma."""
import logging

from . import surecler as sr
from .motor_sabitleri import GORUNEN_ADLAR, TEKRAR_SN, RED_SINIRI, EYLEM_KAPATILDI, EYLEM_KAPATILAMADI, gorunen_ad

_log = logging.getLogger("derstakip.eklenti.oyun_engelleyici")


class SurecTarama:
    """EngelMotoru'na karistirilir: tarama ve kapatma."""

    # ------------------------------------------------------------------ tarama / kapatma
    def _hedef_mi(self, pid, exe, hedefler):
        return exe in hedefler and not sr.korumali_mi(exe) and int(pid) != self.kendi_pid and int(pid) > 4

    def _red_gunu_denetle(self):
        gun = self.bugun()
        if self._red_gun != gun:                     # yeni gun: isaretler ve sayaclar sifirlanir
            self._red_gun = gun
            self._red_sayac.clear()
            self._kapatilamiyor.clear()

    def kapatilamiyor_mi(self, exe, pid=None):
        """Bu surec (pid verilirse) ya da bu adla calisan isaretli bir surec 3 kez erisim reddi verdi mi? Isaret PID'e
        baglidir: ayni program yeni (normal) bir surecle acilirsa yine engellenir."""
        self._red_gunu_denetle()
        exe = sr.ad_normalize(exe)
        if pid is not None:
            return self._kapatilamiyor.get(pid) == exe
        return exe in self._kapatilamiyor.values()

    def bilgi_al(self):
        """Kullaniciya BIR KEZ bildirilecek 'kapatilamiyor' programlarinin gorunen adlari (okununca temizlenir)."""
        b, self._bilgi_bekleyen = self._bilgi_bekleyen, []
        return b

    def _sahte_listesi(self):
        """[(pid, exe)]: korumali sistem adi tasiyip Windows klasoru disindan calisanlar (saglayici destekliyorsa)."""
        f = getattr(self.surecler, "sahte_sistem_surecleri", None)
        if f is None or getattr(self.surecler, "kapat_sahte", None) is None:
            return []
        try:
            return [(int(p), sr.ad_normalize(e)) for p, e in (f() or [])]
        except Exception as e:                       # noqa: BLE001
            _log.warning("sahte sistem adı taraması yapılamadı: %s", e)
            return []

    def _klasor_listesi(self):
        """[(pid, exe)]: bilinen oyun kutuphanelerinin altindan calisanlar (saglayici destekliyorsa). Eslesme exe adina
        dayanmaz: yeniden adlandirilmis kopya ya da baslatici kapandiktan sonra calisan oyun da yakalanir."""
        f = getattr(self.surecler, "oyun_klasoru_surecleri", None)
        if f is None or getattr(self.surecler, "kapat_klasor", None) is None:
            return []
        try:
            return [(int(p), sr.ad_normalize(e)) for p, e in (f() or [])]
        except Exception as e:                       # noqa: BLE001
            _log.warning("oyun klasörü taraması yapılamadı: %s", e)
            return []

    def _klasor_hedef_mi(self, pid, exe):
        return not sr.korumali_mi(exe) and int(pid) != self.kendi_pid and int(pid) > 4

    def _sahte_hedef_mi(self, pid, exe):
        return exe in sr.SISTEM_KONUMLU and int(pid) != self.kendi_pid and int(pid) > 4

    def tara(self):
        """Engel aktifse hedef surecleri (ve sahte sistem adli surecleri) bulur, uyari bekleyenlerine ekler.
        Donus: yeni eklenen [(pid, exe)]. Engel aktif degilse surec listesine HIC bakilmaz."""
        if not self.engel_aktif() or self.surecler is None:
            return []
        hedefler = set(self.hedefler())
        simdi = self._saat()
        gorulen, yeni, calisan = set(), [], set()
        adaylar = []
        if hedefler:
            adaylar += [(pid, sr.ad_normalize(exe), "ad")
                        for pid, exe in self.surecler.listele(adlar=frozenset(hedefler))]
        adaylar += [(pid, exe, "sahte") for pid, exe in self._sahte_listesi()]
        adlilar = {pid for pid, _e, _t in adaylar}
        adaylar += [(pid, exe, "klasor") for pid, exe in self._klasor_listesi() if pid not in adlilar]
        for pid, exe, tur in adaylar:
            calisan.add((pid, exe))
            uygun = (self._sahte_hedef_mi(pid, exe) if tur == "sahte" else
                     self._klasor_hedef_mi(pid, exe) if tur == "klasor" else self._hedef_mi(pid, exe, hedefler))
            if not uygun or self.kapatilamiyor_mi(exe, pid):
                continue
            gorulen.add(pid)
            son = self._son_deneme.get(pid)
            if pid in self.bekleyen or (son is not None and simdi - son < TEKRAR_SN):
                continue
            self.bekleyen[pid] = exe
            (self._sahte.add if tur == "sahte" else self._sahte.discard)(pid)
            (self._klasor.add if tur == "klasor" else self._klasor.discard)(pid)
            yeni.append((pid, exe))
        for pid in [p for p in self.bekleyen if p not in gorulen]:
            del self.bekleyen[pid]                   # kendiliginden kapandi
        self._sahte &= set(self.bekleyen)
        self._klasor &= set(self.bekleyen)
        for pid in [p for p, t in self._son_deneme.items() if simdi - t >= TEKRAR_SN * 4]:
            del self._son_deneme[pid]
        for pid in [p for p, e in self._kapatilamiyor.items() if (p, e) not in calisan]:
            del self._kapatilamiyor[pid]             # surec kapandi: PID baska programa gecebilir, isaret dusulur
        for pid in [p for p, (e, _) in self._red_sayac.items() if (p, e) not in calisan]:
            del self._red_sayac[pid]
        return yeni

    def bekleyen_adlar(self):
        adlar = []
        for pid, exe in self.bekleyen.items():
            g = (f"{exe} ({sr.SAHTE_ETIKET})" if pid in self._sahte else
                 f"{exe} ({sr.KLASOR_ETIKET})" if pid in self._klasor and exe not in GORUNEN_ADLAR else gorunen_ad(exe))
            if g not in adlar:
                adlar.append(g)
        return adlar

    def bekleyenleri_kapat(self):
        """Uyari suresi dolunca: bekleyenleri (hala ayni adla calisiyorlarsa) kapatir. Donus: [(pid, exe, sonuc)]."""
        if not self.engel_aktif() or self.surecler is None:
            self.bekleyen.clear()
            return []
        if not self.bekleyen:
            return []
        hedefler = set(self.hedefler())
        sahteler = {pid for pid in self._sahte if pid in self.bekleyen}
        klasorler = {pid for pid in self._klasor if pid in self.bekleyen} - sahteler
        normal_adlar = {exe for pid, exe in self.bekleyen.items() if pid not in sahteler and pid not in klasorler}
        guncel = ({pid: sr.ad_normalize(exe) for pid, exe in self.surecler.listele(adlar=frozenset(normal_adlar))}
                  if normal_adlar else {})
        simdi = self._saat()
        sonuclar, ozet, redler = [], {}, {}
        for pid, exe in list(self.bekleyen.items()):
            sahte = pid in sahteler
            if self.kapatilamiyor_mi(exe, pid):
                continue
            klasor = pid in klasorler
            if sahte:
                if not self._sahte_hedef_mi(pid, exe):
                    continue
            elif klasor:
                if not self._klasor_hedef_mi(pid, exe):
                    continue
            elif guncel.get(pid) != exe or not self._hedef_mi(pid, exe, hedefler):
                continue                             # kapanmis, PID baska programa gecmis ya da artik hedef degil
            try:
                # sahte / klasor: yol kapatma aninda ayni tutamacta yeniden dogrulanir; uymazsa YOK doner
                r = (self.surecler.kapat_sahte(pid, exe) if sahte else
                     self.surecler.kapat_klasor(pid, exe) if klasor else self.surecler.kapat(pid, exe))
            except Exception as e:                   # noqa: BLE001
                _log.error("kapatma hatası (%s, %s): %s", exe, pid, e)
                r = sr.HATA
            if r in (sr.ERISIM_REDDI, sr.HATA):
                self._son_deneme[pid] = simdi
            if r == sr.ERISIM_REDDI:
                redler[pid] = exe
            sonuclar.append((pid, exe, r))
            if r == sr.KAPATILDI:
                ozet.setdefault((exe, EYLEM_KAPATILDI), pid)
            elif r != sr.YOK:
                ozet.setdefault((exe, EYLEM_KAPATILAMADI), pid)
        gun = self.bugun()
        for (exe, eylem), pid in ozet.items():      # her program icin tek kayit (Steam'in onlarca alt sureci olabilir)
            self._kaydet(exe, pid, eylem)
        for pid, exe in sorted(redler.items()):     # surec basina en fazla 3 red; sonra o PID "kapatilamiyor"
            onceki = self._red_sayac.get(pid)
            n = (onceki[1] if onceki and onceki[0] == exe else 0) + 1
            self._red_sayac[pid] = (exe, n)
            if n >= RED_SINIRI and self._kapatilamiyor.get(pid) != exe:
                self._kapatilamiyor[pid] = exe
                if (gun, exe) not in self._bildirilen:
                    self._bildirilen.add((gun, exe))
                    self._bilgi_bekleyen.append(f"{exe} ({sr.SAHTE_ETIKET})" if pid in sahteler else gorunen_ad(exe))
        self.bekleyen.clear()
        self._sahte.clear()
        self._klasor.clear()
        return sonuclar
