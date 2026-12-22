"""P5: gunluk kapanis servisi + mikro oturum birlestirme (bloklar).

- gunun_konulari(gun): o mantiksal gunun oturum konulari/sonuclari (kapanis kartinin hazir secenekleri)
- kapanis_kaydet(...): daily_notes'un learned/incomplete/difficulties/tomorrow_plan alanlarina yazar (general_note'a
  ve mevcut metne dokunmaz, yalniz yeni satirlari ekler); ruh hali + kotu gun isareti gun_ozeti'ne gider
- kapanis_yapildi_mi(gun), hatirlatma_zamani_mi(simdi)
- bloklar(gun): yoksay=1 oturumlar ve arasi <= 2 dk ayni ders oturumlari birlestirilerek blok sayilir
  (istatistik sayfalari bunu sonradan kullanir; burada yalniz yardimci).
"""
from datetime import datetime, timedelta

from core.gun import TR, gun_baslangic_saati, mantiksal_bugun, mantiksal_gun_araligi, tr_simdi, tr_simdi_metin
from database.daily_log_repo import DailyLogRepo
from database.ekler.gun_ozeti import SEMA as _GUN_OZETI_SEMA
from database.ekler.oturum_meta import SEMA as _OTURUM_META_SEMA
from services.hedef_servisi import VARSAYILAN_CEKIRDEK_DK

KAPANIS_SAAT_VARSAYILAN = "23:30"
CEKIRDEK_DK = VARSAYILAN_CEKIRDEK_DK   # kotu gunun ertesi icin onerilen kucuk hedef: cekirdek hedef (hedef.cekirdek_dk) varsayilani
BLOK_ARA_SN = 120                # ayni ders oturumlari arasi bu kadar sn veya daha azsa tek blok
DUSUK_RUH_HALI = 2               # ruh hali <= bu deger: kotu gun

RUH_HALLERI = {1: "Çok zor", 2: "Zor", 3: "Fena değil", 4: "İyi", 5: "Çok iyi"}

DESTEK_SABLONU = ("Zor bir gündü, bugün oturup başlaman bile önemliydi. "
                  "Yarın {dk} dakikalık küçük bir hedefle başlayalım mı?")
DESTEK_MESAJI = DESTEK_SABLONU.format(dk=CEKIRDEK_DK)       # varsayilan cekirdek hedefle


def destek_mesaji(ruh_hali, cekirdek_dk=CEKIRDEK_DK):
    """Ruh hali dusukse kisa, suclamayan destek mesaji (yarinki kucuk hedef = cekirdek hedef); degilse None."""
    try:
        r = int(ruh_hali)
    except (TypeError, ValueError):
        return None
    return DESTEK_SABLONU.format(dk=int(cekirdek_dk)) if 1 <= r <= DUSUK_RUH_HALI else None


def _dt(ts):
    """ISO metin -> saat dilimsiz datetime (veritabani +03:00 sabit yazar); gecersizse None."""
    try:
        return datetime.fromisoformat(str(ts)).replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def _satirlar(liste):
    return [str(s).strip() for s in (liste or []) if str(s).strip()]


def _birlestir(mevcut, yeni):
    """Mevcut metni AYNEN korur (bos satirlar/paragraf araliklari dahil); yeni ogelerden olmayanlari sona ekler."""
    mevcut = mevcut or ""
    var = {s.strip().casefold() for s in mevcut.split("\n") if s.strip()}
    eklenecek = []
    for y in yeni:
        if y.casefold() not in var:
            eklenecek.append(y)
            var.add(y.casefold())
    if not eklenecek:
        return mevcut
    ayrac = "" if (not mevcut.strip() or mevcut.endswith("\n")) else "\n"
    return (mevcut if mevcut.strip() else "") + ayrac + "\n".join(eklenecek)


class KapanisServisi:
    def __init__(self, db, settings=None, clock=None, courses=None):
        self.db = db
        self.settings = settings
        self.clock = clock
        self.courses = courses
        self._hatirlatilan = None
        from database.sema_kur import sema_uygula
        sema_uygula(self.db.conn, _OTURUM_META_SEMA, _GUN_OZETI_SEMA)
        self.db.conn.commit()
        self.repo = DailyLogRepo(db)

    @classmethod
    def servislerden(cls, services):
        return cls(services.db, getattr(services, "settings", None), getattr(services, "clock", None),
                   getattr(services, "courses", None))

    # ---------------------------------------------------------------- zaman
    def bugun(self):
        return mantiksal_bugun(self.clock, self.settings)

    def _gun(self, gun):
        if gun is None:
            gun = self.bugun()          # mantiksal_bugun date doner (eskiden [:10] date'te hata veriyordu)
        return (gun if isinstance(gun, str) else gun.isoformat())[:10]

    def _simdi_iso(self):
        if self.clock is not None:
            return self.clock.now_iso()
        return tr_simdi_metin()

    # ---------------------------------------------------------------- gunun oturumlari
    def _oturumlar(self, gun):
        bas, bit = mantiksal_gun_araligi(self._gun(gun), self.settings)
        return self.db.fetch_all(
            "SELECT w.id AS session_id, w.course_id AS ders_id, c.name AS ders_adi, w.started_at, w.ended_at, "
            "COALESCE(w.net_seconds,0) AS net_sn, m.konu AS konu, m.sonuc AS sonuc, COALESCE(m.yoksay,0) AS yoksay "
            "FROM work_sessions w LEFT JOIN courses c ON c.id=w.course_id "
            "LEFT JOIN oturum_meta m ON m.session_id=w.id "
            "WHERE w.started_at >= ? AND w.started_at < ? ORDER BY w.started_at, w.id", (bas, bit))

    @staticmethod
    def _etiket(o):
        konu = (o.get("konu") or "").strip()
        ders = (o.get("ders_adi") or "").strip()
        return f"{ders} · {konu}" if konu and ders else (konu or ders)

    def gunun_konulari(self, gun=None):
        """Yoksayilmayan oturumlar: [{session_id, ders_id, ders_adi, konu, sonuc, etiket, net_sn}]."""
        cikti = []
        for o in self._oturumlar(gun):
            if o["yoksay"]:
                continue
            o["etiket"] = self._etiket(o)
            if o["etiket"]:
                cikti.append(o)
        return cikti

    @staticmethod
    def _tekil(etiketler):
        goruldu, sonuc = set(), []
        for e in etiketler:
            if e.casefold() not in goruldu:
                goruldu.add(e.casefold())
                sonuc.append(e)
        return sonuc

    def secenekler(self, gun=None):
        """Kapanis karti icin hazir secenekler: {'bitti': [...], 'yarim': [...], 'zor': [...]}.
        Sonuc isaretlenmemis gunlerde 'bitti' ve 'zor' listesi gunun tum konularina duser."""
        k = self.gunun_konulari(gun)
        bitti = self._tekil(o["etiket"] for o in k if o["sonuc"] == "bitti")
        yarim = self._tekil(o["etiket"] for o in k if o["sonuc"] in ("yarim", "yarım"))
        zor = self._tekil(o["etiket"] for o in k if o["sonuc"] in ("takildim", "takıldım"))
        tum = self._tekil(o["etiket"] for o in k)
        return {"bitti": bitti or tum, "yarim": yarim, "zor": zor or tum}

    def yarin_secenekleri(self, gun=None):
        """'Yarin ilk is' icin ders/konu onerileri: yarim ve takilan konular, sonra ders adlari."""
        s = self.secenekler(gun)
        k = self.gunun_konulari(gun)
        yarim = self._tekil(o["etiket"] for o in k if o["sonuc"] in ("yarim", "yarım", "takildim", "takıldım"))
        dersler = []
        if self.courses is not None:
            try:
                dersler = [c["name"] for c in self.courses.list_active()][:4]
            except Exception:
                dersler = []
        return self._tekil(list(yarim) + dersler)[:6]

    # ---------------------------------------------------------------- kapanis
    def gun_ozeti(self, gun=None):
        return self.db.fetch_one("SELECT * FROM gun_ozeti WHERE tarih=?", (self._gun(gun),))

    def kapanis_yapildi_mi(self, gun=None):
        r = self.gun_ozeti(gun)
        return bool(r and r.get("kapanis_ts"))

    def kapanis_kaydet(self, gun=None, bitti=(), yarim=(), zor=(), zor_metin="", yarin="", ruh_hali=None):
        """Kapanis kartini yazar. daily_notes: learned<-bitti, incomplete<-yarim, difficulties<-zor+zor_metin,
        tomorrow_plan<-yarin; mevcut satirlar ve general_note korunur. Donus: {kotu_gun, destek_mesaji, cekirdek_teklifi}."""
        g = self._gun(gun)
        n = self.repo.get_notes(g)
        veri = {k: n.get(k, "") for k in ("learned", "incomplete", "difficulties", "tomorrow_plan", "general_note")}
        veri["learned"] = _birlestir(veri["learned"], _satirlar(bitti))
        veri["incomplete"] = _birlestir(veri["incomplete"], _satirlar(yarim))
        veri["difficulties"] = _birlestir(veri["difficulties"], _satirlar(zor) + _satirlar([zor_metin]))
        veri["tomorrow_plan"] = _birlestir(veri["tomorrow_plan"], _satirlar([yarin]))
        if any(_satirlar(x) for x in (bitti, yarim, zor, [zor_metin], [yarin])):
            self.repo.upsert_notes(g, veri)

        r = None
        if ruh_hali is not None:
            r = min(5, max(1, int(ruh_hali)))
        kotu = 1 if (r is not None and r <= DUSUK_RUH_HALI) else 0
        simdi = self._simdi_iso()
        with self.db.cursor() as cur:
            cur.execute(
                "INSERT INTO gun_ozeti(tarih, ruh_hali, kotu_gun, kapanis_ts, olusturma_ts) VALUES(?,?,?,?,?) "
                "ON CONFLICT(tarih) DO UPDATE SET ruh_hali=COALESCE(excluded.ruh_hali, gun_ozeti.ruh_hali), "
                "kotu_gun=CASE WHEN excluded.ruh_hali IS NULL THEN gun_ozeti.kotu_gun ELSE excluded.kotu_gun END, "
                "kapanis_ts=excluded.kapanis_ts", (g, r, kotu, simdi, simdi))
        cek = self.cekirdek_dk()
        return {"kotu_gun": bool(kotu), "destek_mesaji": destek_mesaji(r, cek), "cekirdek_teklifi": bool(kotu),
                "cekirdek_dk": cek}

    def cekirdek_dk(self):
        """Cekirdek hedef (hedef.cekirdek_dk; HedefServisi ile ayni ayar/varsayilan): "yarin N dk" teklifi bundan uretilir."""
        try:
            return max(1, int((self.settings.get("hedef.cekirdek_dk", VARSAYILAN_CEKIRDEK_DK)
                               if self.settings is not None else VARSAYILAN_CEKIRDEK_DK) or VARSAYILAN_CEKIRDEK_DK))
        except (TypeError, ValueError):
            return VARSAYILAN_CEKIRDEK_DK

    def yarin_cekirdek_kabul(self, gun=None, dk=None):
        """Kabul edilen 'yarin cekirdek N dk' onerisini gun_ozeti.yarin_hedef_dk'ye yazar (hedef servisini cagirmaz;
        yarinin hedefini kucultmek icin hedef tarafi bu degeri okur). Donus: yazilan dk."""
        g = self._gun(gun)
        dk = max(5, int(self.cekirdek_dk() if dk is None else dk))
        simdi = self._simdi_iso()
        with self.db.cursor() as cur:
            cur.execute("INSERT INTO gun_ozeti(tarih, yarin_hedef_dk, olusturma_ts) VALUES(?,?,?) "
                        "ON CONFLICT(tarih) DO UPDATE SET yarin_hedef_dk=excluded.yarin_hedef_dk", (g, dk, simdi))
        return dk

    def yarin_hedef_onerisi(self, gun=None):
        """gun kapanisinda kabul edilen, ertesi gun icin kucultulmus hedef (dk) ya da None."""
        r = self.gun_ozeti(gun)
        return r["yarin_hedef_dk"] if r else None

    # ---------------------------------------------------------------- hatirlatma
    def kapanis_saati(self):
        try:
            v = self.settings.get("kapanis.saat", KAPANIS_SAAT_VARSAYILAN) if self.settings is not None \
                else KAPANIS_SAAT_VARSAYILAN
            h, m = str(v or KAPANIS_SAAT_VARSAYILAN).split(":")[:2]
            return min(23, max(0, int(h))), min(59, max(0, int(m)))
        except Exception:
            return 23, 30

    def _dakika(self, h, m):
        """Mantiksal gun icindeki dakika: gun baslangicindan once olan saatler gunun sonuna (24 saat sonrasi) sayilir."""
        dk = h * 60 + m
        return dk + 1440 if h < gun_baslangic_saati(self.settings) else dk

    def hatirlatildi_isaretle(self, gun=None):
        """Bugunku hatirlatma gosterildi: ayni gun tekrar tetiklenmez."""
        g = self._gun(gun)
        self._hatirlatilan = g
        try:
            if self.settings is not None:
                self.settings.set("kapanis.son_hatirlatma", g)
        except Exception:
            pass

    def hatirlatma_zamani_mi(self, simdi=None):
        """Kapanis saati gectiyse, gun kapanmadiysa, o gun calisma varsa ve bugun hatirlatilmadiysa True."""
        try:
            if self.settings is not None and self.settings.get("kapanis.hatirlat", True) in (False, 0, "false", "0"):
                return False
        except Exception:
            pass
        if simdi is None:
            simdi = self.clock.now() if self.clock is not None else tr_simdi()
        if simdi.tzinfo is not None:
            simdi = simdi.astimezone(TR)                 # duvar saati +03 (OS saat dilimi degisse de)
        simdi = simdi.replace(tzinfo=None)
        gun = (simdi - timedelta(hours=gun_baslangic_saati(self.settings))).date().isoformat()
        kh, km = self.kapanis_saati()
        if self._dakika(simdi.hour, simdi.minute) < self._dakika(kh, km):
            return False
        if self.kapanis_yapildi_mi(gun):
            return False
        son = self._hatirlatilan
        try:
            if son is None and self.settings is not None:
                son = self.settings.get("kapanis.son_hatirlatma", None)
        except Exception:
            pass
        if son == gun:
            return False
        return any(not o["yoksay"] for o in self._oturumlar(gun))

    # ---------------------------------------------------------------- bloklar (mikro oturum birlestirme)
    def bloklar(self, gun=None, ara_sn=BLOK_ARA_SN):
        """Gunun oturumlari -> bloklar. Ayni dersin art arda oturumlari arasi <= ara_sn ise birlesir; yoksay=1 oturumlar
        komsu bloga katilabilir ama yalniz yoksay oturumlardan olusan blok sayilmaz.
        Donus: [{ders_id, ders_adi, baslangic, bitis, net_sn, oturum_idleri, oturum_sayisi}] (zamana gore)."""
        bloklar = []
        for o in self._oturumlar(gun):
            bas = _dt(o["started_at"])
            if bas is None:
                continue
            bit = _dt(o["ended_at"]) or bas + timedelta(seconds=o["net_sn"])
            son = bloklar[-1] if bloklar else None
            if son and son["ders_id"] == o["ders_id"] and 0 <= (bas - son["_bit"]).total_seconds() <= ara_sn:
                son["_bit"] = max(son["_bit"], bit)
                son["net_sn"] += o["net_sn"]
                son["oturum_idleri"].append(o["session_id"])
                son["_hepsi_yoksay"] = son["_hepsi_yoksay"] and bool(o["yoksay"])
            else:
                bloklar.append({"ders_id": o["ders_id"], "ders_adi": o["ders_adi"], "_bas": bas, "_bit": bit,
                                "net_sn": o["net_sn"], "oturum_idleri": [o["session_id"]],
                                "_hepsi_yoksay": bool(o["yoksay"])})
        cikti = []
        for b in bloklar:
            if b["_hepsi_yoksay"]:
                continue
            cikti.append({"ders_id": b["ders_id"], "ders_adi": b["ders_adi"],
                          "baslangic": b["_bas"].isoformat(timespec="seconds"),
                          "bitis": b["_bit"].isoformat(timespec="seconds"), "net_sn": b["net_sn"],
                          "oturum_idleri": b["oturum_idleri"], "oturum_sayisi": len(b["oturum_idleri"])})
        return cikti
