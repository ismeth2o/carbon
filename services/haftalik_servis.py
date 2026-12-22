"""P9: "Haftam" servisi (Qt'siz). Son 7 mantiksal gun icin ozet; hafta_ozeti tablosuna yalniz onaylanan hedefi yazar.

Tum sureler biten oturumlardan gelir (canli oturum haric) ve yoksay=1 oturumlar sayilmaz (hedef/seri ile ayni net sure).
Kisisel not metinleri (daily_notes, oturum notu, hafta_ozeti."not") bu servisten CIKMAZ.

ozet(gun=None) -> sozluk:
  gunler: [{tarih, net_dk, hedef_dk}] (eskiden yeniye, son eleman = gun)
  toplam_dk, ders_paylari: [{ders_id, ad, renk, plan_pay, gercek_pay, plan_var}]
  odak: {ortalama, adet, trend ('yukari'|'duz'|'asagi'|None)} | None
  en_verimli_saat: {bas, bit, dk} | None
  seri: {seri, dondurma_kullanilan, dondurma_hakki_var}
  bloklar: {adet, medyan_dk}
  basari: tek destekleyici cumle
  gelecek_hafta: {hafta_baslangic, oneri_dk, ortalama_etkin_dk, onayli_dk}
"""
import logging
import statistics
from datetime import date, datetime, timedelta

from core.gun import mantiksal_aralik, mantiksal_bugun, tr_simdi_metin
from services.hedef_servisi import AKTIF_ESIK_DK, yoksay_kosulu, yuvarla, VARSAYILAN_CEKIRDEK_DK
from database.ekler.hafta_ozeti import SEMA as HAFTA_SEMA
from core.sure_bicimi import sure_dk

_log = logging.getLogger("derstakip.haftam")

GUN_SAYISI = 7
ARTIS_ORANI = 0.10               # gelecek hafta onerisi: son 7 gunun aktif-gun medyanina +%10
HEDEF_ALT_DK = 5
HEDEF_UST_DK = 1440
DERS_FARK_ESIK_DK = 10           # basari cumlesinde dersin gecen haftaya gore en az bu kadar artmasi
ODAK_TREND_ESIK = 0.3
SAAT_PENCERESI = 2               # en verimli aralik 2 saatlik


def _tarih(d):
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    return date.fromisoformat(str(d)[:10])


def pazartesi(d):
    d = _tarih(d)
    return d - timedelta(days=d.weekday())


def sure_metni(dk):
    return sure_dk(dk, yuvarla=True)  # core/sure_bicimi (tek kaynak)


class HaftalikServis:
    def __init__(self, db, settings=None, clock=None, courses=None, program=None, hedef=None, kapanis=None,
                 denge=None):
        self.db = db
        self.settings = settings
        self.clock = clock
        self.courses = courses
        self.program = program
        self.hedef = hedef if hedef is not None else getattr(program, "hedef", None)
        self._kapanis = kapanis
        self._denge = denge
        self._hazir = False

    @classmethod
    def servislerden(cls, services, program=None):
        if program is None:
            try:
                from services.program_servisi import ProgramServisi
                program = ProgramServisi.servislerden(services)
            except Exception as e:
                _log.warning("[Haftam] program servisi kurulamadi: %s", e, exc_info=True)
        return cls(services.db, getattr(services, "settings", None), getattr(services, "clock", None),
                   getattr(services, "courses", None), program)

    # ---------------------------------------------------------------- yardimcilar
    def _hazirla(self):
        if not self._hazir:
            from database.sema_kur import sema_uygula
            sema_uygula(self.db.conn, HAFTA_SEMA)
            self._hazir = True

    def bugun(self):
        return mantiksal_bugun(self.clock, self.settings)

    def _simdi_iso(self):
        return self.clock.now_iso() if self.clock is not None else tr_simdi_metin()

    def _kapanis_servisi(self):
        if self._kapanis is None:
            from services.kapanis_servisi import KapanisServisi
            self._kapanis = KapanisServisi(self.db, self.settings, self.clock, self.courses)
        return self._kapanis

    def _denge_servisi(self):
        if self._denge is None:
            from services.denge_servisi import DengeServisi
            self._denge = DengeServisi(self.db, self.courses, self.settings, self.clock)
        return self._denge

    def _cekirdek_dk(self):
        try:
            return self.hedef.cekirdek_dk()
        except Exception:
            return VARSAYILAN_CEKIRDEK_DK

    def _oturumlar(self, bas_gun, bit_gun):
        """[(course_id, started_at, net_sn, odak_puani)] yoksay=1 haric."""
        bas, bit = mantiksal_aralik(bas_gun, bit_gun, self.settings)
        katil, kosul = yoksay_kosulu(self.db.conn)
        if katil:
            sorgu = (f"SELECT w.course_id, w.started_at, w.net_seconds, ym.odak_puani FROM work_sessions w{katil} "
                     f"WHERE w.net_seconds IS NOT NULL AND w.started_at >= ? AND w.started_at < ?{kosul} "
                     f"ORDER BY w.started_at")
        else:
            sorgu = ("SELECT w.course_id, w.started_at, w.net_seconds, NULL FROM work_sessions w "
                     "WHERE w.net_seconds IS NOT NULL AND w.started_at >= ? AND w.started_at < ? ORDER BY w.started_at")
        return [tuple(r) for r in self.db.conn.execute(sorgu, (bas, bit)).fetchall()]

    # ---------------------------------------------------------------- bilesenler
    def gunler(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        gunler = [gun - timedelta(days=i) for i in range(GUN_SAYISI - 1, -1, -1)]
        toplam = self.hedef.gunluk_toplamlar(gunler[0], gunler[-1]) if self.hedef is not None else {}
        satirlar = []
        for g in gunler:
            try:
                hedef = int(self.hedef.etkin_hedef(g)) if self.hedef is not None else 0
            except Exception as e:
                _log.warning("[Haftam] hedef okunamadi: %s", e, exc_info=True)
                hedef = 0
            satirlar.append({"tarih": g.isoformat(), "net_dk": toplam.get(g, 0) // 60, "hedef_dk": hedef})
        return satirlar

    def ders_paylari(self, gun=None):
        try:
            return [{k: s[k] for k in ("ders_id", "ad", "renk", "plan_pay", "gercek_pay", "plan_var")}
                    for s in self._denge_servisi().siralama(gun)]
        except Exception as e:
            _log.warning("[Haftam] ders paylari okunamadi: %s", e, exc_info=True)
            return []

    def odak(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        puanlar = [int(o[3]) for o in self._oturumlar(gun - timedelta(days=GUN_SAYISI - 1), gun) if o[3]]
        if not puanlar:
            return None
        trend = None
        if len(puanlar) >= 4:
            yari = len(puanlar) // 2
            fark = statistics.mean(puanlar[-yari:]) - statistics.mean(puanlar[:yari])
            trend = "yukari" if fark >= ODAK_TREND_ESIK else "asagi" if fark <= -ODAK_TREND_ESIK else "duz"
        return {"ortalama": round(statistics.mean(puanlar), 1), "adet": len(puanlar), "trend": trend}

    def en_verimli_saat(self, gun=None):
        """Net sureyi saatlere (oturum baslangicindan itibaren duvar saati) dagitir; en yogun 2 saatlik aralik."""
        gun = _tarih(gun) if gun is not None else self.bugun()
        saat = [0.0] * 24
        for _cid, ts, sn, _odak in self._oturumlar(gun - timedelta(days=GUN_SAYISI - 1), gun):
            try:
                t = datetime.fromisoformat(str(ts)).replace(tzinfo=None)
            except ValueError:
                continue
            kalan = int(sn or 0)
            while kalan > 0:
                sonraki = t.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
                parca = min(kalan, int((sonraki - t).total_seconds()) or 1)
                saat[t.hour] += parca
                kalan -= parca
                t = sonraki
        en_iyi, en_i = 0.0, None
        for i in range(24):
            top = sum(saat[(i + k) % 24] for k in range(SAAT_PENCERESI))
            # esitlikte aralik yogun saatle baslasin (14-16 yerine 15-17)
            if top > en_iyi or (top == en_iyi and en_i is not None and saat[i] > saat[en_i]):
                en_iyi, en_i = top, i
        if en_i is None:
            return None
        return {"bas": f"{en_i:02d}:00", "bit": f"{(en_i + SAAT_PENCERESI) % 24:02d}:00", "dk": int(en_iyi // 60)}

    def seri(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        if self.hedef is None:
            return {"seri": 0, "dondurma_kullanilan": 0, "dondurma_hakki_var": True}
        o = self.hedef.seri_ozeti(gun)
        self._hazirla()
        kullanilan = self.db.conn.execute(
            "SELECT COUNT(*) FROM seri_kaydi WHERE donduruldu = 1 AND tarih >= ? AND tarih <= ?",
            ((gun - timedelta(days=GUN_SAYISI - 1)).isoformat(), gun.isoformat())).fetchone()[0]
        return {"seri": int(o["seri"]), "dondurma_kullanilan": int(kullanilan),
                "dondurma_hakki_var": bool(o["dondurma_hakki_var"])}

    def bloklar(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        sureler = []
        try:
            kap = self._kapanis_servisi()
            for i in range(GUN_SAYISI):
                sureler += [b["net_sn"] for b in kap.bloklar(gun - timedelta(days=i))]
        except Exception as e:
            _log.warning("[Haftam] bloklar okunamadi: %s", e, exc_info=True)
        if not sureler:
            return {"adet": 0, "medyan_dk": 0}
        return {"adet": len(sureler), "medyan_dk": int(round(statistics.median(sureler) / 60.0))}

    # ---------------------------------------------------------------- basari cumlesi
    def _ders_dakikalari(self, bas_gun, bit_gun):
        try:
            return {cid: sn / 60.0 for cid, sn in self._denge_servisi()._net_sn(bas_gun, bit_gun).items()}
        except Exception:
            return {}

    def basari_cumlesi(self, gun=None, gunler=None, seri=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        gunler = gunler if gunler is not None else self.gunler(gun)
        toplam = sum(g["net_dk"] for g in gunler)
        bu = self._ders_dakikalari(gun - timedelta(days=GUN_SAYISI - 1), gun)
        onceki = self._ders_dakikalari(gun - timedelta(days=2 * GUN_SAYISI - 1), gun - timedelta(days=GUN_SAYISI))
        onceki_top = sum(onceki.values())
        if onceki_top > 0:                               # gecen haftayla karsilastirma yalniz gecen haftada veri varsa
            adlar = {}
            try:
                adlar = {c["id"]: c["name"] for c in self._denge_servisi()._dersler()}
            except Exception:
                pass
            fark = sorted(((bu.get(c, 0) - onceki.get(c, 0), c) for c in set(bu) | set(onceki)), reverse=True)
            if fark and fark[0][0] >= DERS_FARK_ESIK_DK and fark[0][1] in adlar:
                return f"{adlar[fark[0][1]]} dersine geçen haftadan {sure_metni(fark[0][0])} fazla çalıştın."
            if sum(bu.values()) - onceki_top >= DERS_FARK_ESIK_DK:
                return f"Geçen haftadan {sure_metni(sum(bu.values()) - onceki_top)} fazla çalıştın."
        cekirdek = self._cekirdek_dk()
        tutulan = sum(1 for g in gunler if g["net_dk"] >= cekirdek)
        s = (seri if seri is not None else self.seri(gun))["seri"]
        if s >= 2:
            return f"{s} gündür çekirdek hedefini tutuyorsun; bu düzen değerli."
        if tutulan >= 1:
            return f"Bu hafta {tutulan} gün çekirdek hedefini tuttun; küçük adımlar birikiyor."
        if toplam > 0:
            return f"Bu hafta {sure_metni(toplam)} çalıştın; başlamak da başarıdır."
        return "Yeni bir hafta; küçük bir adımla başlayabiliriz."

    # ---------------------------------------------------------------- gelecek hafta hedefi
    def gelecek_hafta_baslangici(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        return pazartesi(gun) + timedelta(days=7)

    def oneri_hesapla(self, gunler):
        """Gelecek hafta "en fazla gunde X dk" onerisi: gercek calismaya dayanir. Son 7 mantiksal gunun aktif-gun
        (net >= AKTIF_ESIK_DK) medyani x 1,1, 5 dk'ya yuvarli; alt sinir cekirdek hedef, ust sinir o haftanin etkin
        hedef ortalamasi (cekirdek ustun gelir). -> (oneri_dk | None, ortalama_etkin_dk | None). Aktif gun yoksa oneri None."""
        hedefler = [g["hedef_dk"] for g in gunler if g["hedef_dk"] > 0]
        if not hedefler:
            return None, None
        ort = int(round(sum(hedefler) / len(hedefler)))
        aktif = [g["net_dk"] for g in gunler if g["net_dk"] >= AKTIF_ESIK_DK]
        if not aktif:
            return None, ort
        cekirdek = self._cekirdek_dk()
        aday = yuvarla(statistics.median(aktif) * (1 + ARTIS_ORANI))
        oneri = max(cekirdek, min(aday, max(cekirdek, ort)))
        return int(min(oneri, HEDEF_UST_DK)), ort
    def onayli_hedef(self, hafta_baslangic):
        self._hazirla()
        r = self.db.conn.execute("SELECT secilen_hedef_dk FROM hafta_ozeti WHERE hafta_baslangic = ?",
                                 (_tarih(hafta_baslangic).isoformat(),)).fetchone()
        return int(r[0]) if r else None

    def hedef_onayla(self, dk, gun=None):
        """Gelecek hafta icin gunluk hedef ust sinirini kaydeder (ayni hafta tekrar onay degeri gunceller)."""
        try:
            dk = int(dk)
        except (TypeError, ValueError):
            raise ValueError("Hedef tam sayı (dakika) olmalı.")
        alt = max(HEDEF_ALT_DK, self._cekirdek_dk())          # onay alt siniri = cekirdek hedef
        if not alt <= dk <= HEDEF_UST_DK:
            raise ValueError(f"Hedef {alt} ile {HEDEF_UST_DK} dakika arasında olmalı (çekirdek hedefin altına inemez).")
        hafta = self.gelecek_hafta_baslangici(gun).isoformat()
        self._hazirla()
        self.db.conn.execute(
            'INSERT INTO hafta_ozeti(hafta_baslangic, secilen_hedef_dk, "not", ts) VALUES (?,?,NULL,?) '
            'ON CONFLICT(hafta_baslangic) DO UPDATE SET secilen_hedef_dk = excluded.secilen_hedef_dk, ts = excluded.ts',
            (hafta, dk, self._simdi_iso()))
        self.db.conn.commit()
        return dk

    # ---------------------------------------------------------------- ozet
    def ozet(self, gun=None):
        gun = _tarih(gun) if gun is not None else self.bugun()
        gunler = self.gunler(gun)
        seri = self.seri(gun)
        oneri, ort = self.oneri_hesapla(gunler)
        hafta = self.gelecek_hafta_baslangici(gun)
        return {
            "gun": gun.isoformat(),
            "gunler": gunler,
            "toplam_dk": sum(g["net_dk"] for g in gunler),
            "ders_paylari": self.ders_paylari(gun),
            "odak": self.odak(gun),
            "en_verimli_saat": self.en_verimli_saat(gun),
            "seri": seri,
            "bloklar": self.bloklar(gun),
            "basari": self.basari_cumlesi(gun, gunler, seri),
            "gelecek_hafta": {"hafta_baslangic": hafta.isoformat(), "oneri_dk": oneri, "ortalama_etkin_dk": ort,
                              "onayli_dk": self.onayli_hedef(hafta)},
        }
