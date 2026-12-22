"""Saldiri benzetimi ortami: PC esitleme sunucusu (GERCEK ag.EsitlemeSunucusu + kimlik.Dogrulayici + denetleyici
eslestirme akisi + EsitlemeServisi + ProgramServisi) YALNIZ 127.0.0.1'de, gecici veritabaniyla kurulur. Gercek
derslik.db'ye, ayarlara, telefona ya da baska bir makineye dokunulmaz.

Qt'siz calisir: PySide6 yoksa denetleyici.py yalniz ice aktarma icin gecici bir sahte QtCore ile yuklenir (AnaKopru
kullanilmaz; is parcacigi koprusu yerine tek kilitli SeriKopru). CNG yoksa Ortam kurulurken yerel_kripto saf Python
karsiligi kurulur (kapat() ile geri alinir).

Saldirgan "baska IP": Linux'ta 127.0.0.0/8'in her adresi yereldir; istemci soketi 127.0.0.X'e baglanarak farkli
kaynak IP'ler taklit edilir (Windows'ta 127.0.0.1 disi baglama da calisir).
"""
import http.client
import ipaddress
import json
import os
import secrets
import shutil
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import types
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(KOK))

from araclar.saldiri import yerel_kripto                     # noqa: E402

from eklentiler.telefon_esitleme import ag                    # noqa: E402
from eklentiler.telefon_esitleme import kimlik as km          # noqa: E402
from eklentiler.telefon_esitleme import kripto as kr          # noqa: E402

TZ = timezone(timedelta(hours=3))
LOOP = ipaddress.ip_network("127.0.0.0/8")


def _denetleyici_modulu():
    """eklentiler.telefon_esitleme.denetleyici; PySide6 yoksa sahte QtCore ile (sonra sys.modules'tan geri alinir)."""
    try:
        import PySide6.QtCore  # noqa: F401
        from eklentiler.telefon_esitleme import denetleyici
        return denetleyici
    except ImportError:
        pass
    ps, qc = types.ModuleType("PySide6"), types.ModuleType("PySide6.QtCore")

    class QObject:
        def __init__(self, *a, **k):
            pass

    class _Sinyal:
        def connect(self, *a, **k):
            pass

        def emit(self, *a):
            raise RuntimeError("sahte Qt: AnaKopru kullanilmaz")

    qc.QObject, qc.Signal, qc.Qt = QObject, (lambda *a, **k: _Sinyal()), types.SimpleNamespace(QueuedConnection=2)
    ps.QtCore = qc
    eski = {k: sys.modules.get(k) for k in ("PySide6", "PySide6.QtCore")}
    sys.modules["PySide6"], sys.modules["PySide6.QtCore"] = ps, qc
    try:
        from eklentiler.telefon_esitleme import denetleyici
        return denetleyici
    finally:
        for k, v in eski.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


dn = _denetleyici_modulu()


class SeriKopru:
    """AnaKopru yerine: isleri tek kilit altinda (ana is parcacigi gibi sirayla) calistirir."""

    def __init__(self):
        self._k = threading.Lock()

    def cagir(self, fn, iptal=None):
        with self._k:
            return fn()


class Saat:
    """PC saati: gercek zaman + kaydirma (yeniden oynatma penceresi denemeleri icin)."""

    def __init__(self):
        self.kayma = 0.0

    def __call__(self):
        return time.time() + self.kayma


class Ayar(dict):
    def get(self, k, v=None):
        return super().get(k, v)

    def set(self, k, v):
        self[k] = json.loads(json.dumps(v))


class _AnaSahte:
    def hedef_yenile(self):
        pass


def servis_kur(klasor, izinler, bugun=datetime(2026, 12, 9, 10, 0, tzinfo=TZ)):
    """Gecici veritabani + gercek servisler + EsitlemeServisi. Program: her gun Matematik 60 + Fizik 30
    (4 hafta once baslayan sablon)."""
    from core import eklenti_yukleyici as ey
    from core import olay_yolu as oy
    from core.clock import Clock
    from core.durum_api import DurumAPI
    from database.db import Database
    from database.migrations import migrate
    from eklentiler.telefon_esitleme.engel_olaylari import SEMA as ENGEL_OLAY_SEMA
    from eklentiler.telefon_esitleme.servis import SEMA, EsitlemeServisi
    from services.container import ServiceContainer
    from services.program_servisi import pazartesi_bul

    db = Database(str(Path(klasor) / "saldiri.db"))
    migrate(db)
    clock = Clock()
    clock.set_fake(bugun)
    s = ServiceContainer(db, clock)
    s.clock = clock
    s.mat = s.courses.create("Matematik", "#38bdf8")["id"]
    s.fiz = s.courses.create("Fizik", "#f97316")["id"]
    api = DurumAPI(s, ana_sayfa=lambda: _AnaSahte()).izinli(set(izinler))
    bilgi = ey.EklentiBilgisi(kimlik="telefon_esitleme", yol=KOK / "eklentiler" / "telefon_esitleme")
    baglam = ey.EklentiBaglami(bilgi, oy.OlayYolu(), api, ey.ServisKaydi(), Ayar(), db=db,
                               verilen_izinler=set(izinler))
    baglam.ek_sema_kaydet(SEMA)
    baglam.ek_sema_kaydet(ENGEL_OLAY_SEMA)                 # eklenti.kur ile ayni
    s.api, s.baglam, s.db_ = api, baglam, db
    s.servis = EsitlemeServisi(api, lambda: None, baglam.ek_satir_ekle, baglam.ek_satirlar, pc_adi="EV-PC",
                               saat=lambda: clock.now().timestamp(), ek_sil=baglam.ek_satir_sil)
    s.prg = api._prg()
    pzt = pazartesi_bul(bugun.date())
    s.prg.sablon_kaydet({**{(g, s.mat): 60 for g in range(7)}, **{(g, s.fiz): 30 for g in range(7)}},
                        pzt - timedelta(weeks=4))
    return s


class Ortam:
    """Calisan PC esitleme sunucusu (127.0.0.1, isletim sisteminin verdigi bos kapi) + saldirgan yardimcilari."""

    def __init__(self, izinler=("yerel_ag_sunucusu", "oturum_yazma", "program_yazma"), klasor=None, adres="127.0.0.1",
                 portlar=(0,)):
        """adres: sunucunun baglanacagi yerel IPv4 (varsayilan 127.0.0.1; uctan uca Kotlin denemesi ozel bir adres
        verir). portlar: denenecek kapilar (0: isletim sistemi secer)."""
        self.adres, self._portlar = adres, tuple(portlar)
        self._yama = yerel_kripto.kur()
        self._gecici = klasor is None
        self.klasor = Path(klasor or tempfile.mkdtemp(prefix="opus-saldiri-"))
        self.s = None
        try:
            self._kur(izinler)
        except BaseException:                                    # yarim kurulum: baglanti/yama/klasor birakilmaz
            if self.s is not None:
                try:
                    self.s.db_.close()
                except Exception:                                # noqa: BLE001
                    pass
            if self._gecici:
                shutil.rmtree(self.klasor, ignore_errors=True)
            if self._yama:
                yerel_kripto.geri_al()
            raise

    def _kur(self, izinler):
        self.s = servis_kur(self.klasor, izinler)
        self.saat = Saat()
        self.ayar = Ayar({"acik": True})
        self.d = dn.Denetleyici(self.ayar, self.s.servis, saat=self.saat, ip_f=lambda: self.adres,
                                ag_f=lambda _ip: ipaddress.ip_network(f"{self.adres}/32"),
                                profil_f=lambda _ip: dn.dns.PROFIL_OZEL, adres=self.adres, portlar=self._portlar,
                                kesif_portu=0, kopru=SeriKopru(), pc_adi="EV-PC",
                                koru_f=lambda b: b.hex() if b else None,
                                coz_f=lambda v: bytes.fromhex(v) if isinstance(v, str) else None)
        self.kok = None

    # ---- yasam dongusu
    def kapat(self):
        """Sunucu durur, eklenti baglami geri alinir, veritabani KAPANIR, sonra gecici klasor silinir. Her adim
        oncekinin hatasindan bagimsiz: eskiden durdur()/geri_al() hata verirse baglanti acik kaliyor, Windows'ta
        saldiri.db kilitli kaldigi icin klasor de silinemiyordu."""
        adimlar = (self.d.durdur, self.s.baglam.geri_al, self.s.db_.close)
        hata = None
        for adim in adimlar:
            try:
                adim()
            except Exception as e:                               # noqa: BLE001
                hata = hata or e
        if self._gecici:
            shutil.rmtree(self.klasor, ignore_errors=True)
        if self._yama:
            yerel_kripto.geri_al()
            self._yama = False
        if hata is not None:
            raise hata

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.kapat()

    @property
    def port(self):
        return self.d.port()

    @property
    def kesif_port(self):
        return self.d.sunucu.kesif_port if self.d.sunucu is not None else None

    # ---- esleme
    def kod_al(self):
        """PC'de 'Eslestir': yeni kod (bicimli) - sunucu acilir."""
        return self.d.eslestirme_baslat()

    def eslestir(self, kod=None, cihaz_adi="Redmi Note 12 Pro", onayla=True, kaynak="127.0.0.1"):
        """Telefon tarafinin tam eslestirmesi (iki adim: taahhut, acma), sonra PC'de telefondaki kodu yazip 'Onayla',
        gercek telefon gibi onay yoklamasi (kesinlesme) ve yoklama disi ilk istek (teyit). Donus: (durum, K_kok | None,
        sas); durum son adimin HTTP durumu."""
        kod = kod or self.kod_al()
        ist = km.IstemciEslestirmesi(km.kod_anahtari(kod), cihaz_adi, saat=self.saat)
        gonder = lambda b, g: self.gonder("POST", "/v2/eslestir", b, g, kaynak=kaynak)   # noqa: E731
        try:
            durum, c = ist.taahhut_gonder(gonder)
            if durum != 200 or c is None:
                return durum, None, None
            durum, c = ist.ac_gonder(gonder)
            if durum != 200 or c is None:
                return durum, None, None
            kok, sas = ist.turet()
        finally:
            ist.kapat()
        if onayla:
            assert self.d.aday["dogrulama"] == sas
            assert self.d.onayla(sas)                  # kullanici telefondaki kodu PC'ye yazar
            # Onay yoklamasi (yeni anahtar): PC ilk 2xx'ten once kesinlestirir; telefon anahtari yazinca yoklama disi
            # ilk istek teyittir (onceki eslesme o anda biter; bkz. denetleyici "Kesinlesme").
            assert self.muhurlu("GET", dn.ESLESME_YOKLAMA_YOLU, kok=kok, kaynak=kaynak)[0] == 200
            assert not self.d.kesinlesme_bekliyor()
            assert self.muhurlu("GET", "/v2/durum", kok=kok, kaynak=kaynak)[0] == 200
            assert not self.d.teyit_bekliyor()
            self.kok = kok
        return durum, kok, sas

    # ---- ham ag
    def baglan(self, kaynak="127.0.0.1", zaman_asimi=10.0):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(zaman_asimi)
        if kaynak:
            s.bind((kaynak, 0))
        s.connect((self.adres, self.port))
        return s

    def ham(self, veri, kaynak="127.0.0.1", zaman_asimi=10.0, yarim_kapat=True):
        """Ham baytlari gonderir, cevabin tamamini okur. Donus: (durum | None, ham cevap baytlari)."""
        s = self.baglan(kaynak, zaman_asimi)
        try:
            s.sendall(veri)
            if yarim_kapat:
                try:
                    s.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            parca = []
            while True:
                try:
                    p = s.recv(65536)
                except (ConnectionError, socket.timeout, OSError):
                    break
                if not p:
                    break
                parca.append(p)
        finally:
            s.close()
        cevap = b"".join(parca)
        try:
            durum = int(cevap.split(b" ", 2)[1]) if cevap.startswith(b"HTTP/") else None
        except (IndexError, ValueError):
            durum = None
        return durum, cevap

    def gonder(self, metot, yol, basliklar, govde=b"", kaynak="127.0.0.1", zaman_asimi=30.0):
        """http.client ile istek (kaynak IP secilebilir). Donus: (durum, basliklar, govde);
        baglanti koparsa (None, {}, b'')."""
        c = http.client.HTTPConnection(self.adres, self.port, timeout=zaman_asimi,
                                       source_address=(kaynak, 0) if kaynak else None)
        try:
            c.request(metot, yol, body=govde or None, headers=basliklar)
            r = c.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        except (ConnectionError, socket.timeout, http.client.HTTPException, OSError):
            return None, {}, b""
        finally:
            c.close()

    def muhurlu(self, metot, yol, nesne=None, kok=None, kaynak="127.0.0.1", zaman=None, nonce=None, adres=None):
        """Eslesmis telefon gibi muhurlu istek. adres ("ip:port"): verilirse istek adres baglamasi ister ve cevap yalniz
        bu adrese bagliysa acilir. Donus: (durum, cevap nesnesi | None, (basliklar, govde))."""
        kok = kok or self.kok
        b, g = km.istek_hazirla(kok, metot, yol, nesne, zaman=self.saat() if zaman is None else zaman, nonce=nonce)
        if adres is not None:
            b[km.BASLIK_ADRES] = "1"
        durum, cb, veri = self.gonder(metot, yol, b, g, kaynak=kaynak)
        duz = km.cevap_ac(kok, metot, yol, durum, b[km.BASLIK_NONCE], cb, veri, simdi=self.saat(), adres=adres) \
            if durum and veri else None
        nesne_c = None
        if duz:
            try:
                nesne_c = json.loads(duz)
            except ValueError:
                nesne_c = {"_ham": len(duz)}
        return durum, nesne_c, (b, g)

    def udp(self, veri, kaynak="127.0.0.1", bekle=0.3, adet=1):
        """Kesif kapisina UDP. Donus: alinan cevaplar listesi."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((kaynak, 0))
        s.settimeout(bekle)
        alinan = []
        try:
            for _ in range(adet):
                s.sendto(veri, (self.adres, self.kesif_port))
            son = time.monotonic() + bekle
            while time.monotonic() < son:
                try:
                    alinan.append(s.recvfrom(256)[0])
                except socket.timeout:
                    break
        finally:
            s.close()
        return alinan


class GeciciDB:
    """Servislerin bekledigi `.conn` (sqlite3) - kaydedildigi gecici_klasor kapanirken kapatilir."""

    def __init__(self, yol, kayit):
        self.conn = sqlite3.connect(str(yol))
        kayit.append(self.conn)


@contextmanager
def gecici_klasor(onek="opus-saldiri-"):
    """(klasor, ac) verir; ac(yol) -> GeciciDB. Cikista (hata olsa da) ONCE tum baglantilar kapanir, SONRA klasor
    silinir. Eskiden senaryolardaki baglantilar acik kaliyordu: Windows'ta acik SQLite dosyasi kilitli oldugu icin
    TemporaryDirectory temizligi PermissionError verip senaryoyu HATA'ya dusuruyordu (yedek/birlestirme dahil)."""
    baglantilar = []
    kok = Path(tempfile.mkdtemp(prefix=onek))
    try:
        yield kok, (lambda yol: GeciciDB(yol, baglantilar))
    finally:
        for c in baglantilar:
            try:
                c.close()
            except Exception:                                    # noqa: BLE001
                pass
        shutil.rmtree(kok, ignore_errors=True)


def rastgele_nonce():
    return secrets.token_hex(16)


def bekle_kapandi(ortam, sure=2.0):
    son = time.monotonic() + sure
    while time.monotonic() < son and ortam.d.sunucu is not None and ortam.d.sunucu.aktif_baglanti():
        time.sleep(0.02)


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
