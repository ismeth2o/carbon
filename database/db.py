from contextlib import contextmanager
from pathlib import Path
import logging
import os
import sqlite3
import threading
import traceback

_log = logging.getLogger("derstakip.db")
# Tek baglanti arayuz (ana) is parcacigina aittir. check_same_thread=False yalniz kapanista / testlerde baglantinin
# baska is parcacigindan KAPATILABILMESI icindir; arka plan is parcaciklari veriye kuyruklu Qt sinyaliyle ana is
# parcacigi uzerinden erisir (telefon esitleme, Koc kapisi). Baska is parcacigindan kullanim kilitsiz eszamanli erisim
# demektir: her is parcacigi icin bir kez yigin izleriyle carbon.log'a yazilir; CARBON_DB_SIKI=1 iken hata firlatir
# (testlerde ve gelistirmede yanlis kullanimi yakalamak icin).
SIKI_ORTAM = "CARBON_DB_SIKI"


class BaskaIsParcacigiHatasi(RuntimeError):
    """Veritabani baglantisi sahibi olmayan bir is parcacigindan kullanildi (CARBON_DB_SIKI=1)."""

DEFAULT = Path(__file__).resolve().parent.parent / "data" / "app.db"

class _IslemBaglantisi:
    """Database.islem() icindeyken `conn` yerine verilen vekil: commit() ertelenir (islemin sonunda TEK commit),
    rollback() gercekten geri alir ve islemi 'bozuk' isaretler (dis islem commit etmez, hata firlatir). Diger her sey
    gercek sqlite3.Connection'a gider. Repo metotlarindaki ic commit()'ler boylece cok adimli bir yazmayi bolmez."""
    __slots__ = ("_c", "_db")

    def __init__(self, c, db):
        object.__setattr__(self, "_c", c)
        object.__setattr__(self, "_db", db)

    def commit(self):
        pass

    def rollback(self):
        self._db._islem_bozuk = True
        self._c.rollback()

    def executescript(self, betik):
        """sqlite3'un executescript'i once bekleyen islemi COMMIT eder: islem() atomikligi sessizce bozulurdu.
        Islem icinde reddedilir; tablo kurulumu migrate()/EK_SEMALAR'da ya da database.sema_kur.sema_uygula ile
        (tek tek execute, islemi bolmez) yapilir."""
        _islem_icinde_betik()

    def cursor(self, *a, **k):
        return _IslemImleci(self._c.cursor(*a, **k))

    def __getattr__(self, ad):
        return getattr(self._c, ad)

    def __setattr__(self, ad, deger):
        setattr(self._c, ad, deger)


class IslemBozuldu(RuntimeError):
    """Islem icinde bir bilesen kendi hatasini yakalayip rollback() cagirdi: yarim yazma kalici olmasin diye dis islem
    commit edilmez."""


class IslemIcindeBetik(IslemBozuldu):
    """Database.islem() icinde executescript cagrildi (bekleyen islemi commit ederdi). Islem geri alinir."""


def _islem_icinde_betik():
    raise IslemIcindeBetik("islem() icinde executescript kullanilamaz (bekleyen yazmayi commit eder); "
                           "database.sema_kur.sema_uygula kullanin")


class _IslemImleci:
    """Islem icindeki imlec vekili: executescript reddedilir, geri kalan her sey gercek imlece gider."""
    __slots__ = ("_i",)

    def __init__(self, imlec):
        object.__setattr__(self, "_i", imlec)

    def executescript(self, betik):
        _islem_icinde_betik()

    def __iter__(self):
        return iter(self._i)

    def __getattr__(self, ad):
        return getattr(self._i, ad)

    def __setattr__(self, ad, deger):
        setattr(self._i, ad, deger)


class Database:
    def __init__(self, p=None):
        self.db_path = Path(p) if p else DEFAULT
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._c = None
        self._islem_derinligi = 0              # islem() ic ice sayaci
        self._islem_bozuk = False
        self._sahip = None                     # baglantiyi acan is parcacigi
        self._uyarilan = set()                 # baska is parcacigi uyarisi yazilmis is parcaciklari
    def _is_parcacigi_denetle(self):
        simdiki = threading.get_ident()
        if self._sahip is None or simdiki == self._sahip:
            return
        if os.environ.get(SIKI_ORTAM) == "1":
            raise BaskaIsParcacigiHatasi(f"veritabanı bağlantısı başka iş parçacığından kullanıldı "
                                         f"({threading.current_thread().name})")
        if simdiki not in self._uyarilan:
            self._uyarilan.add(simdiki)
            _log.warning("veritabanı bağlantısı başka iş parçacığından kullanıldı (%s); veriye ana iş parçacığı "
                         "üzerinden erişilmeli:\n%s", threading.current_thread().name,
                         "".join(traceback.format_stack(limit=8)))
    @property
    def conn(self):
        if self._c is None:
            self._c = sqlite3.connect(str(self.db_path), check_same_thread=False)
            self._c.row_factory = sqlite3.Row
            self._c.execute("PRAGMA foreign_keys = ON")
            self._c.execute("PRAGMA journal_mode = WAL")
            self._sahip = threading.get_ident()
        else:
            self._is_parcacigi_denetle()
        if self._islem_derinligi:
            return _IslemBaglantisi(self._c, self)
        return self._c

    @contextmanager
    def islem(self):
        """Cok adimli yazmayi TEK islemde yapar: icerideki repo/servis commit()'leri ertelenir; blok hatasiz biterse bir
        kez commit, hata olursa hepsi geri alinir (cokmede yarim durum kalmaz). Ic ice kullanilabilir (en distaki
        commit eder). Icerideki bir bilesen kendi hatasini yutup rollback() cagirirsa dis islem IslemBozuldu firlatir."""
        c = self.conn
        if self._islem_derinligi:
            self._islem_derinligi += 1
            try:
                yield c
            finally:
                self._islem_derinligi -= 1
            return
        if c.in_transaction:                   # onceki (commit edilmemis) yazma bu isleme karismasin
            c.commit()
        self._islem_derinligi = 1
        self._islem_bozuk = False
        try:
            yield self.conn
        except BaseException:
            self._islem_derinligi = 0
            self._islem_bozuk = False
            c.rollback()
            raise
        self._islem_derinligi = 0
        if self._islem_bozuk:
            self._islem_bozuk = False
            c.rollback()
            raise IslemBozuldu("islem icinde geri alma yapildi; degisiklikler yazilmadi")
        try:
            c.commit()
        except BaseException:                  # disk dolu / kilitli: yarim islem sonraki islemle birlikte yazilmasin
            c.rollback()
            raise
    @contextmanager
    def cursor(self):
        cur = self.conn.cursor()
        try: yield cur; self.conn.commit()
        except Exception: self.conn.rollback(); raise
        finally: cur.close()
    def fetch_one(self, sql, p=()):
        cur = self.conn.execute(sql, p); r = cur.fetchone(); cur.close()
        return dict(r) if r else None
    def fetch_all(self, sql, p=()):
        cur = self.conn.execute(sql, p); rows = cur.fetchall(); cur.close()
        return [dict(r) for r in rows]
    def close(self):
        if self._c: self._c.close(); self._c = None; self._sahip = None
