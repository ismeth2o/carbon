"""Durum API: telefondan gelen kayitlarin ICE AKTARILMASI (tek yazma yolu; core/durum_api.DurumAPI'ye karistirilir).

dis_oturum_ekle / dis_mola_dus / dis_ders_ekle / dis_ders_hedefi / borc_yeniden_hesapla / ekrani_tazele. Hepsi
`oturum_yazma` izniyle; dogrulama, cakisan surenin bir kez sayilmasi (bosluklara_yerlestir), mola odulu ve gecmis gun
borc devri PC'deki kurallarla. Okuma tarafi (ozet, gecmis, program) core/durum_api.py'de kalir. Adlar geriye uyum icin
core.durum_api uzerinden de erisilir.
"""
import logging
import re
from datetime import date, datetime, timedelta, timezone

from core.metin_anahtari import ad_anahtari

_log = logging.getLogger("derstakip.durum_api")

OTURUM_YAZMA = "oturum_yazma"
MOLA_UST_SN = 6 * 3600              # /v2/durum mola.sure_sn ust siniri
# dis_oturum_ekle sinirlari (telefon esitleme)
DIS_EN_UZUN_SN = 48 * 3600          # tek oturumun basi ile sonu arasi en fazla 48 saat (20 Aralik: 12 sa idi)
DIS_EN_UZUN_NET_SN = 16 * 3600      # tek oturumda net calisma en fazla 16 saat
DIS_EN_ESKI_GUN = 30                # 30 gunden eski oturum kabul edilmez
DIS_GELECEK_TOLERANS_SN = 120       # saat farki payi
DIS_EN_FAZLA_ARALIK = 500           # tek oturumda calisma araligi
DIS_TEKRAR_PAYI_SN = 3              # ayni ders + bu kadar yakin bas/son = ayni oturumun tekrari (saat farki duzeltmesi
                                    # istek basina +-1 sn oynayabilir; telefon esitleme B3)
# dis_ders_ekle sinirlari (telefonda eklenen ders)
DIS_DERS_AD_EN_UZUN = 40            # telefon "Yeni ders" alaniyla ayni
DIS_DERS_EN_FAZLA = 200             # etkin ders sayisi bu kadarsa telefondan yeni ders olusturulmaz
_RENK_RE = re.compile(r"#[0-9a-fA-F]{6}")
_YEREL_TZ = timezone(timedelta(hours=3))      # core.gun.YEREL_OFFSET ile ayni


def _zaman_coz(metin):
    """ISO-8601 metni (saat dilimi ZORUNLU) -> +03:00'e cevrilmis, saniyeye yuvarlanmis datetime. Gecersizse None."""
    if not isinstance(metin, str) or not 10 <= len(metin) <= 40:
        return None
    try:
        dt = datetime.fromisoformat(metin)
        if dt.tzinfo is None or dt.utcoffset() is None:
            return None
        dt = dt.astimezone(_YEREL_TZ).replace(microsecond=0)
    except (ValueError, OverflowError):      # uc tarih (0001-01-01T00:30+14:00) tum partiyi dusurmesin
        return None
    if not 2000 <= dt.year <= 2100:
        return None
    return dt


def dis_ders_adi_temizle(ad):
    """Telefondan gelen ders adi: denetim karakterleri (yon degistiren gorunmez isaretler dahil) ve < > atilir (ad
    arayuzde zengin metin sanilmasin), bosluklar teke iner, bas/son bosluk kirpilir. Bos ya da DIS_DERS_AD_EN_UZUN
    karakterden uzunsa None. Saf fonksiyon."""
    if not isinstance(ad, str) or len(ad) > 4 * DIS_DERS_AD_EN_UZUN:
        return None
    t = "".join(" " if ch.isspace() else ch for ch in ad if ch.isspace() or (ch.isprintable() and ch not in "<>"))
    t = " ".join(t.split())
    return t if 0 < len(t) <= DIS_DERS_AD_EN_UZUN else None


def _kilit(ana):
    from ui.pages.program_mola_kilidi import mola_dugmesini_guncelle
    mola_dugmesini_guncelle(ana)


def _birlesim(araliklar):
    """[(bas, bit)] -> sirali, birlesik, cakismayan araliklar."""
    sonuc = []
    for b, e in sorted(a for a in araliklar if a[1] > a[0]):
        if sonuc and b <= sonuc[-1][1]:
            sonuc[-1] = (sonuc[-1][0], max(sonuc[-1][1], e))
        else:
            sonuc.append((b, e))
    return sonuc


def bosluklara_yerlestir(bas, bit, dolu, sure_sn):
    """[bas, bit] icinde `dolu` araliklarin DISINDA kalan bosluklara bastan baslayarak toplam sure_sn saniye yerlestirir.
    Donus: (cakisan_sn, [(b, e)] yerlestirilen parcalar). Yerlestirilen = min(sure_sn, bos sure). Saf fonksiyon."""
    kirpik = _birlesim([(max(bas, b), min(bit, e)) for b, e in dolu])
    cakisan = int(sum((e - b).total_seconds() for b, e in kirpik))
    bosluklar, imlec = [], bas
    for b, e in kirpik:
        if b > imlec:
            bosluklar.append((imlec, b))
        imlec = max(imlec, e)
    if imlec < bit:
        bosluklar.append((imlec, bit))
    parcalar, kalan = [], max(0, int(sure_sn))
    for b, e in bosluklar:
        if kalan <= 0:
            break
        uz = int((e - b).total_seconds())
        al = min(uz, kalan)
        if al > 0:
            parcalar.append((b, b + timedelta(seconds=al)))
            kalan -= al
    return cakisan, parcalar


class TelefonIceAktarma:
    """DurumAPI karisimi: telefon kayitlarini PC veritabanina yazan metotlar. self._services, self._ana, izin_var,
    _bugun, _prg, _simdi, _sorgu DurumAPI'den gelir."""

    def _calisma_araliklari(self, bas, bit, simdi):
        """[bas, bit] ile kesisebilecek kayitli calisma araliklari [(b, e)] (yoksay=1 oturumlar haric): timeline 'work'
        olaylari; olayi olmayan oturumlarda oturumun kendisi. Acik olay/oturum simdiye kadar sayilir."""
        from services.hedef_servisi import yoksay_kosulu
        conn = self._services.db.conn
        katil, kosul = yoksay_kosulu(conn)
        alt, ust = (bas - timedelta(days=1)).isoformat(), (bit + timedelta(days=1)).isoformat()   # genis on suzme
        satirlar = conn.execute(
            f"SELECT t.start_ts, t.end_ts FROM timeline_events t JOIN work_sessions w ON w.id = t.session_id{katil} "
            f"WHERE t.event_type = 'work' AND t.start_ts < ? AND (t.end_ts IS NULL OR t.end_ts > ?){kosul}",
            (ust, alt)).fetchall()
        satirlar += conn.execute(
            f"SELECT w.started_at, w.ended_at FROM work_sessions w{katil} WHERE w.started_at < ? "
            f"AND (w.ended_at IS NULL OR w.ended_at > ?) "
            f"AND NOT EXISTS (SELECT 1 FROM timeline_events t WHERE t.session_id = w.id){kosul}", (ust, alt)).fetchall()
        sonuc = []
        for b, e in satirlar:
            try:
                bd = datetime.fromisoformat(str(b))
                ed = datetime.fromisoformat(str(e)) if e else simdi
            except ValueError:
                continue
            bd = (bd if bd.tzinfo else bd.replace(tzinfo=_YEREL_TZ)).astimezone(_YEREL_TZ)
            ed = (ed if ed.tzinfo else ed.replace(tzinfo=_YEREL_TZ)).astimezone(_YEREL_TZ)
            if bd < bit and ed > bas:
                sonuc.append((bd, ed))
        return sonuc

    def _araliklari_coz(self, araliklar, bas, bit, net_sn):
        """[[b, e], ...] -> sirali, cakismayan [(b, e)] (her biri [bas, bit] icinde); toplam net_sn ile tutarli
        (yuvarlama payi: aralik basina 1 sn). Gecersizse ValueError("zaman"/"sure")."""
        if not isinstance(araliklar, list) or not 1 <= len(araliklar) <= DIS_EN_FAZLA_ARALIK:
            raise ValueError("zaman")
        sonuc = []
        for a in araliklar:
            if not isinstance(a, (list, tuple)) or len(a) != 2:
                raise ValueError("zaman")
            b, e = _zaman_coz(a[0]), _zaman_coz(a[1])
            if b is None or e is None:
                raise ValueError("zaman")
            if not bas <= b < e <= bit or (sonuc and b < sonuc[-1][1]):
                raise ValueError("sure")
            sonuc.append((b, e))
        toplam = sum((e - b).total_seconds() for b, e in sonuc)
        if abs(toplam - net_sn) > len(sonuc):
            raise ValueError("sure")
        return sonuc

    def dis_oturum_ekle(self, ders_id, basladi, bitti, net_sn, araliklar=None, borc_ertele=False):
        """Baska cihazda (telefon) biten oturumu kaydeder. YALNIZ `oturum_yazma` izniyle (yoksa PermissionError).

        Dogrulama (hata: ValueError, mesaj = kisa kod): ders_id pozitif tamsayi ve ders var ("ders"/"ders_yok");
        zamanlar saat dilimli ISO-8601 ("zaman"); bitti > basladi, sure <= 48 sa, 0 <= net_sn <= min(sure, 16 sa) ("sure"; 20 Aralik: bas-son
        arasi 12 saati asan uzun telefon dersi (sabah baslayip molalarla aksama dek suren) reddediliyor ve telefonda
        "gonderildi" sayilip bugunku toplamdan dusuyordu);
        bitti gelecekte degil ("gelecek", 2 dk pay); basladi 30 gunden eski degil ("eski"); ayni ders+basladi+bitti
        (+-DIS_TEKRAR_PAYI_SN) kaydi yoksa ("tekrar"). araliklar (telefonun calisma araliklari, [[b, e], ...]): sirali, cakismayan, oturumun
        icinde, toplami net_sn ("sure"/"zaman").
        Cakisma bir kez sayilir: araliklar verildiyse her calisma araligindan kayitli calisma araliklariyla (PC oturumlari,
        onceden alinan dis oturumlar) cakisan kisim dusulur, kalan parcalar GERCEK saatleriyle yazilir. Verilmediyse
        (eski bicim) muhafazakar kural: yazilan = max(0, net_sn - cakisan), bosluklara bastan yerlestirilir.
        Yazilan > 0 ise work_sessions + timeline 'work' olaylari tek islemde yazilir; sonra PC'deki gibi mola odulu
        (her parca icin WorkService kurali; eksi bakiyeyi once kapatir) ve gecmis gunse borc devri yeniden hesaplanir.
        borc_ertele=True: borc devri burada hesaplanmaz; cagiran toplu istegin sonunda en eski gun icin bir kez
        borc_yeniden_hesapla() cagirir.
        Donus: {"session_id": int|None, "yazilan_sn": int, "cakisan_sn": int, "gecmis_gun": "YYYY-MM-DD"|None}."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        if isinstance(ders_id, bool) or not isinstance(ders_id, int) or not 0 < ders_id < 2 ** 31:
            raise ValueError("ders")
        if isinstance(net_sn, bool) or not isinstance(net_sn, int) or net_sn < 0:
            raise ValueError("sure")
        bas, bit = _zaman_coz(basladi), _zaman_coz(bitti)
        if bas is None or bit is None:
            raise ValueError("zaman")
        sure = (bit - bas).total_seconds()
        if sure <= 0 or sure > DIS_EN_UZUN_SN or net_sn > sure or net_sn > DIS_EN_UZUN_NET_SN:
            raise ValueError("sure")
        calisma = None if araliklar is None else self._araliklari_coz(araliklar, bas, bit, net_sn)
        simdi = self._simdi()
        if bit > simdi + timedelta(seconds=DIS_GELECEK_TOLERANS_SN):
            raise ValueError("gelecek")
        if bas < simdi - timedelta(days=DIS_EN_ESKI_GUN):
            raise ValueError("eski")
        conn = self._services.db.conn
        if conn.execute("SELECT 1 FROM courses WHERE id = ?", (ders_id,)).fetchone() is None:
            raise ValueError("ders_yok")
        b_iso, e_iso = bas.isoformat(), bit.isoformat()
        pay = timedelta(seconds=DIS_TEKRAR_PAYI_SN)
        if conn.execute("SELECT 1 FROM work_sessions WHERE course_id = ? AND started_at BETWEEN ? AND ? "
                        "AND ended_at BETWEEN ? AND ?",
                        (ders_id, (bas - pay).isoformat(), (bas + pay).isoformat(), (bit - pay).isoformat(),
                         (bit + pay).isoformat())).fetchone() is not None:
            raise ValueError("tekrar")
        dolu = self._calisma_araliklari(bas, bit, simdi)
        if calisma is not None:
            parcalar, cakisan = [], 0
            for b, e in calisma:
                c, p = bosluklara_yerlestir(b, e, dolu, int((e - b).total_seconds()))
                cakisan += c
                parcalar += p
            yazilan = int(sum((e - b).total_seconds() for b, e in parcalar))
        else:
            cakisan, _ = bosluklara_yerlestir(bas, bit, dolu, 0)
            yazilan = max(0, net_sn - cakisan)
            parcalar = bosluklara_yerlestir(bas, bit, dolu, yazilan)[1] if yazilan > 0 else []
        if yazilan <= 0:
            return {"session_id": None, "yazilan_sn": 0, "cakisan_sn": cakisan, "gecmis_gun": None}
        db = self._services.db
        islem = getattr(db, "islem", None)
        # TEK islem: oturum + olaylar + mola odulu. Hata olursa hicbiri yazilmaz; telefon yeniden
        # gonderdiginde "tekrar" reddi yuzunden odul kalici kaybolmaz.
        with (islem() if callable(islem) else conn):
            c = db.conn
            sid = c.execute("INSERT INTO work_sessions (course_id, started_at, ended_at, net_seconds) "
                            "VALUES (?, ?, ?, ?)", (ders_id, b_iso, e_iso, yazilan)).lastrowid
            c.executemany("INSERT INTO timeline_events (session_id, start_ts, end_ts, event_type, course_id) "
                          "VALUES (?, ?, ?, 'work', ?)",
                          [(sid, pb.isoformat(), pe.isoformat(), ders_id) for pb, pe in parcalar])
            self._dis_oturum_odulu(ders_id, sid, parcalar)
        gun = self._dis_oturum_yan_etkileri(ders_id, bas, parcalar, borc=not borc_ertele)
        return {"session_id": sid, "yazilan_sn": yazilan, "cakisan_sn": cakisan, "gecmis_gun": gun}

    def dis_mola_dus(self, oturum_uuid, mola_sn, basladi, bitti, net_sn):
        """Telefonda mola hakkindan ("Mola kullan") kullanilan sure genel mola bakiyesinden BIR KEZ duser (20 Aralik).
        YALNIZ `oturum_yazma` izniyle (yoksa PermissionError). Telefon yalniz DUSURUR: mola_sn pozitif tamsayi, en cok
        MOLA_UST_SN ve oturumun calisma disindaki suresi (bitti - basladi - net_sn, 60 sn pay); degilse ValueError("mola")
        ve hicbir sey yazilmaz. Ayni oturum (uuid) icin ikinci kez dusulmez (ref_id "telefon:<uuid>"). Hareket nedeni
        PC'deki gibi "planned_break" (mola istatistikleri ayni sayar). Donus: dusulen sn (zaten dusulduyse 0)."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        if not isinstance(oturum_uuid, str) or not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", oturum_uuid):
            raise ValueError("mola")
        if isinstance(mola_sn, bool) or not isinstance(mola_sn, int) or not 0 < mola_sn <= MOLA_UST_SN:
            raise ValueError("mola")
        if isinstance(net_sn, bool) or not isinstance(net_sn, int) or net_sn < 0:
            raise ValueError("mola")
        bas, bit = _zaman_coz(basladi), _zaman_coz(bitti)
        if bas is None or bit is None or mola_sn > (bit - bas).total_seconds() - net_sn + 60:
            raise ValueError("mola")
        ref = f"telefon:{oturum_uuid}"
        conn = self._services.db.conn
        if conn.execute("SELECT 1 FROM break_movements WHERE ref_id = ? LIMIT 1", (ref,)).fetchone() is not None:
            return 0
        # Mola telefondaki oturumun gunune sayilir (esitleme ertesi gun gelse de)
        self._services.breaks.use(0, mola_sn, reason="planned_break", ref_id=ref, kaynak_ts=bas.isoformat())
        return mola_sn

    def _dis_oturum_odulu(self, ders_id, sid, parcalar):
        """PC'de calisilmis gibi mola odulu (WorkService ile ayni kural, parca basina; eksi bakiyeyi once kapatir).
        Odul oturuma baglanir (ref_id 'oturum:<sid>'): oturum silinir / yoksayilirsa geri alinir. Cagiranin isleminde
        calisir; hata yukari cikar (oturum da yazilmaz)."""
        work = getattr(self._services, "work", None)
        if work is None:
            return
        try:
            for pb, pe in parcalar:
                work.odul_ver(ders_id, (pe - pb).total_seconds(), pe.isoformat(), sid)
        finally:
            work.odul_tasimasini_bitir(sid)

    def _dis_oturum_yan_etkileri(self, ders_id, bas, parcalar, borc=True):
        """Gecmis gunun borc devri (borc=False ise yalniz gun doner). Hata kaydi bozmaz (oturum yazildi).
        Donus: gecmis gun ISO | None."""
        try:
            from core.gun import ts_mantiksal_gun
            gun = ts_mantiksal_gun(bas, getattr(self._services, "settings", None))
            if not gun or gun >= self._bugun().isoformat():
                return None
            if borc:
                self._borc_hesapla(gun)
            return gun
        except Exception as e:                       # noqa: BLE001
            _log.warning(f"borc devri guncellenemedi: {e}")
            return None

    def _borc_hesapla(self, gun):
        borclar = getattr(self._services, "debts", None)
        if hasattr(borclar, "gun_yeniden_hesapla"):
            return borclar.gun_yeniden_hesapla(date.fromisoformat(str(gun)[:10]))
        return 0

    def borc_yeniden_hesapla(self, gun):
        """Gecmis gune dis oturum yazildiktan sonra o gunden itibaren borc devri (tek islem). YALNIZ `oturum_yazma`."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        if not isinstance(gun, str) or len(gun) != 10 or date.fromisoformat(gun) >= self._bugun():
            raise ValueError("zaman")
        return self._borc_hesapla(gun)

    def dis_ders_ekle(self, ad, renk=None):
        """Telefonda eklenen dersi PC'de bulur ya da olusturur. YALNIZ `oturum_yazma` izniyle (yoksa PermissionError).

        ad dis_ders_adi_temizle ile temizlenir; gecersizse ValueError("ad"). Ayni adli ETKIN ders varsa (bosluk ve
        buyuk/kucuk harf farki gozetilmez) o kullanilir, rengine dokunulmaz. Arsivde ayni adli ders varsa yeniden
        etkinlesir (rengi korunur). Yoksa yeni ders: renk "#RRGGBB" ise o, degilse Dersler sayfasindaki gibi yedek
        paletten sirayla. Etkin ders sayisi DIS_DERS_EN_FAZLA ise ValueError("cok").
        Donus: {"id": int, "ad": str, "renk": str|None, "yeni": bool}."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        temiz = dis_ders_adi_temizle(ad)
        if temiz is None:
            raise ValueError("ad")
        dersler = self._services.courses
        anahtar = ad_anahtari(temiz)
        etkin = [dict(c) for c in dersler.list_active()]
        uyan = [c for c in etkin if ad_anahtari(c.get("name")) == anahtar]
        if uyan:                                         # birebir ayni adli ders varsa o (eskiden kalma ikizler olabilir)
            c = next((c for c in uyan if c["name"] == temiz), uyan[0])
            return {"id": int(c["id"]), "ad": c["name"], "renk": c.get("color"), "yeni": False}
        if len(etkin) >= DIS_DERS_EN_FAZLA:
            raise ValueError("cok")
        arsiv = next((dict(c) for c in dersler.list_all() if c.get("is_archived")
                      and ad_anahtari(c.get("name")) == anahtar), None)
        if arsiv is not None:
            dersler.courses.update(int(arsiv["id"]), is_archived=0)
            return {"id": int(arsiv["id"]), "ad": arsiv["name"], "renk": arsiv.get("color"), "yeni": False}
        if not (isinstance(renk, str) and _RENK_RE.fullmatch(renk)):
            try:
                from ui.pages.stats_tokenlar import YEDEK_DERS_RENKLERI
                renk = YEDEK_DERS_RENKLERI[len(etkin) % len(YEDEK_DERS_RENKLERI)]
            except Exception:                        # noqa: BLE001
                renk = None
        c = dersler.create(temiz, renk)
        c = dict(c) if c is not None else {}
        return {"id": int(c["id"]), "ad": c.get("name", temiz), "renk": c.get("color"), "yeni": True}

    def _takvim_gunu(self):
        """Uygulama saatine (services.clock) gore +03 TAKVIM gunu (mantiksal gun degil); saat yoksa sistem saati."""
        from core.gun import TR, tr_simdi
        try:
            an = self._services.clock.now()
            return (an.astimezone(TR) if an.tzinfo is not None else an).date()
        except Exception:                            # noqa: BLE001
            return tr_simdi().date()

    def dis_ders_hedefi(self, ders_id, hedef_dk, tarih):
        """Telefonda eklenen dersin "Hedef (dk)"si: tarih PC'nin mantiksal bugunuyse ve gun iptal edilmemisse dersin
        bugunku hedefi en az hedef_dk olur (yalniz ARTIRIR; bugunun diger dersleri aynen kalir, "Bugunu duzenle" gibi
        gun plani). Baska gunun hedefi (cevrimdisi eklenip sonra eslenen ders) yazilmaz. YALNIZ `oturum_yazma` izniyle
        (sikilastirma: telefonun ekleyebildigi ders kadar). Donus: True (yazildi) / False."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        prg = self._prg()
        bugun = prg.bugun()
        # Gece (gun baslangic saatinden once) telefon takvim gununu yazar: PC'nin mantiksal bugunu bir gun geride.
        from core.gun import TR, tr_simdi
        gece = tarih == (bugun + timedelta(days=1)).isoformat() == self._takvim_gunu().isoformat()
        if (tarih != bugun.isoformat() and not gece) or prg.iptal_mi(bugun):
            return False
        plan = dict(prg.etkin_plan(bugun))
        if plan.get(int(ders_id), 0) >= int(hedef_dk):
            return False
        plan[int(ders_id)] = int(hedef_dk)
        # Hedef yukseltme birlestirmedir, telefonun "en yeni kazanir" sirasiyla yarismaz: kayit zamani haftanin onceki
        # son degisikligi olur. Yoksa bu yazma, telefonda sirada bekleyen (bu dersten once yapilmis) program
        # degisikliklerini "bilgisayardaki daha yeni" diye dusururdu (services/program_uzak.py _sira).
        from services.program_uzak import son_degisiklik
        onceki = son_degisiklik(prg, bugun)
        if onceki == 0:                     # haftada hic kayit yok (varsayilan plan): yarismayan en eski an
            onceki = 86400.0
        zaman = datetime.fromtimestamp(onceki, TR).isoformat(timespec="seconds") \
            if onceki < tr_simdi().timestamp() else None
        prg.gun_istisnasi_kaydet(bugun, plan, zaman)
        self._program_tazele()
        return True

    def ekrani_tazele(self, ders_id=None):
        """Dis oturum yazildiktan sonra ana sayfa: hedef seridi (+ hedef olaylari: gun_tamamlandi vb.), ders listesi,
        mola/borc gostergesi, mola kilidi. Oturum sonu sorulari ACILMAZ. YALNIZ `oturum_yazma` izniyle."""
        if not self.izin_var(OTURUM_YAZMA):
            raise PermissionError("oturum_yazma izni yok")
        ana = self._ana()
        if ana is None:
            return False
        for ad, fn in (("hedef", lambda: ana.hedef_yenile()), ("ders listesi", lambda: ana.ders_listesi_yenile()),
                       ("bakiye", lambda: ana._update_break_display(ders_id or 1)), ("kilit", lambda: _kilit(ana))):
            try:
                fn()
            except Exception as e:                   # noqa: BLE001
                _log.warning(f"{ad} tazelenemedi: {e}")
        return True
