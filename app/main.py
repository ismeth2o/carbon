import logging
import sys
import os
from pathlib import Path

# Proje kokunu sys.path'e ekle (app/main.py'den 2 seviye yukari)
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox
from core import otomatik_baslatma
from core.otomatik_baslatma import ARKA_PLAN_ARGUMANI
from ui.tepsi import Tepsi
from database.repositories import Database
from services.container import ServiceContainer
from ui.main_window import MainWindow

KILIT_BAYAT_MS = 30000       # cokmus surecten kalan kilit dosyasi bu sureden sonra bayat sayilir (Qt PID'i de denetler)
ZATEN_ACIK_METNI = "Uygulama zaten açık. Açık olan pencereden devam edebilirsin."
# Tek ornek soketi yalniz calisma aninda vardir (kalici degil): ad degisikligi icin gecis gerekmez. Eski surumle
# yeni surum ayni anda acilmaya calisirsa veritabani kilidi (QLockFile) yine ikinci ornegi durdurur.
SOKET_ONEKI = "Carbon-"
GOSTER_ISTEGI = b"goster"


def tek_ornek_kilidi(db_path):
    """Ayni veritabani icin TEK uygulama ornegi: <db>.lock (QLockFile). Alinirsa kilit nesnesi (uygulama boyunca
    tutulmali), baska bir ornek aciksa None. Iki pencere ayni asimi iki kez cezalandirmasin, aktif_durum karismasin."""
    kilit = QLockFile(str(db_path) + ".lock")
    kilit.setStaleLockTime(KILIT_BAYAT_MS)
    if kilit.tryLock(100):
        return kilit
    if kilit.error() == QLockFile.LockFailedError and kilit.removeStaleLockFile() and kilit.tryLock(100):
        return kilit
    return None


def sunucu_adi(db_path):
    """Ayni veritabani icin sabit yerel soket adi (tek ornek haberlesmesi)."""
    import hashlib
    return SOKET_ONEKI + hashlib.sha1(os.path.normcase(str(db_path)).encode("utf-8")).hexdigest()[:12]


def mevcut_ornege_goster_de(ad, bekleme_ms=500):
    """Calisan ornege "goster" mesaji yollar. True: mesaj iletildi (mevcut pencere one gelecek)."""
    sock = QLocalSocket()
    sock.connectToServer(ad)
    if not sock.waitForConnected(bekleme_ms):
        return False
    sock.write(GOSTER_ISTEGI)
    sock.flush()
    sock.waitForBytesWritten(bekleme_ms)
    sock.waitForReadyRead(bekleme_ms)           # sunucu okuyunca "tamam" yollar; cikmadan once veri kaybolmasin
    sock.disconnectFromServer()
    return True


def goster_sunucusu(ad, pencere):
    """Ikinci ornekten gelen "goster" mesajinda pencereyi one getirir. Sunucu nesnesi tutulmali."""
    QLocalServer.removeServer(ad)               # cokmus surecten kalan soket
    sunucu = QLocalServer(pencere)

    def baglandi():
        while sunucu.hasPendingConnections():
            s = sunucu.nextPendingConnection()
            def oku(s=s, tampon=bytearray()):
                tampon += bytes(s.readAll().data())
                gelen = bytes(tampon).strip()
                if gelen != GOSTER_ISTEGI:      # yalniz bilinen istek pencereyi one getirir
                    if not GOSTER_ISTEGI.startswith(gelen) or len(tampon) > 64:
                        s.disconnectFromServer()
                    return
                tampon.clear()
                pencere.pencereyi_goster()
                s.write(b"tamam")
                s.flush()
            s.readyRead.connect(oku)
            s.disconnected.connect(s.deleteLater)
            if s.bytesAvailable():              # veri baglanti kabul edilmeden once gelmis olabilir
                oku()

    sunucu.newConnection.connect(baglandi)
    sunucu.listen(ad)
    return sunucu


def baslangic_goster(pencere, tepsi, arka_plan):
    """Acilis gorunumu: --arka-plan ise tepside (tepsi yoksa simge durumunda), degilse normal pencere."""
    if tepsi is not None:
        tepsi.goster()
    if not arka_plan:
        pencere.show()
    elif tepsi is not None and tepsi.kullanilabilir:
        pass                                    # yalniz tepsi simgesi
    else:
        pencere.showMinimized()


def _kamera_olaylarini_duzelt(db):
    """Eski kamera surumunun camera_events'e yanlis yazdigi satirlar (mesaj course_id'de, zaman UTC) bir kez
    duzeltilir; tekrar calismasi zararsizdir. Hata acilisi durdurmaz."""
    try:
        from takipkamera.olay_kaydi import eski_satirlari_duzelt
        sayi = eski_satirlari_duzelt(db.conn)
        if sayi:
            logging.getLogger("derstakip.acilis").info("kamera olaylari duzeltildi: %d satir", sayi)
    except Exception:                               # noqa: BLE001
        logging.getLogger("derstakip.acilis").exception("kamera olaylari duzeltilemedi")


def main():
    from core import gunluk_kaydi
    gunluk_kaydi.kur(ROOT)                      # pythonw: print/logging/yakalanmamis hatalar kayitlar/carbon.log'a
    from core import uygulama_simgesi
    uygulama_simgesi.kimlik_ver()
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(uygulama_simgesi.SIMGE_YOLU)))     # pencere, gorev cubugu ve tepsi
    arka_plan = ARKA_PLAN_ARGUMANI in sys.argv[1:]

    # Proje dizininde kesin olarak derslik.db olusturulmasini sagliyoruz
    db_path = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "derslik.db"))
    kilit = tek_ornek_kilidi(db_path)
    if kilit is None:
        if not mevcut_ornege_goster_de(sunucu_adi(db_path)) and not arka_plan:
            QMessageBox.information(None, "Carbon", ZATEN_ACIK_METNI)
        sys.exit(0)
    db = Database(db_path)
    from database.migrations import migrate  # yalniz CREATE IF NOT EXISTS: derslik.db yoksa sema kurulur
    migrate(db)
    _kamera_olaylarini_duzelt(db)

    services = ServiceContainer(db)
    # Windows acilisinda baslatma ayari (varsayilan acik) ile registry Run degerini esitle; hata uygulamayi durdurmaz
    from ui.baslangic_ayarlari import acik_mi
    otomatik_baslatma.senkronla(acik_mi(services.settings, "general.otomatik_baslat", True))
    # Baslat menusunde "Carbon" kisayolu yoksa eklenir (yalniz Windows, asil klasor); acilisi bekletmemek icin arka planda
    import threading
    from core import baslat_kisayolu
    threading.Thread(target=baslat_kisayolu.senkronla, name="baslat-kisayolu", daemon=True).start()
    window = MainWindow(services)
    window.tepsi = Tepsi(window)
    app.setQuitOnLastWindowClosed(False)        # X tepsiye kucultebilir; gercek cikis cikis_yap / closeEvent'tedir
    sunucu = goster_sunucusu(sunucu_adi(db_path), window)   # noqa: F841 (uygulama boyunca tutulur)
    # Kapanista son canli an aktif_durum'a yazilir (P1); tepside gizliyken Windows kapanisinda da temizlik calisir
    from ui.main_window import kapanis_baglantilarini_kur
    kapanis_baglantilarini_kur(app, window)
    baslangic_goster(window, window.tepsi, arka_plan)
    kod = app.exec()
    kilit.unlock()
    cikis_yap(kod)


def cikis_yap(kod):
    """Sureci bitirir. Kapanista iptal edilip beklenen bir Koç isi hala calisiyorsa yorumlayici temizligi atlanir
    (os._exit): yorumlayici kapanirken calisan bir QThread nesnesinin yok edilmesi sureci cokertir. Kayitlar ve
    veritabani kapanis temizliginde yazilmistir; kayit akislari burada bosaltilir."""
    modul = sys.modules.get("eklentiler.koc.is_parcacigi")
    if modul is not None and modul.calisan_sahipsiz_var():
        logging.getLogger("derstakip.acilis").warning("çıkışta Koç işi bitmedi; süreç doğrudan kapatılıyor")
        for akis in [*logging.getLogger().handlers, sys.stdout, sys.stderr]:
            try:
                akis.flush()
            except Exception:                       # noqa: BLE001
                pass
        os._exit(kod)
        return
    sys.exit(kod)


HATA_KAYDI = "carbon_hata.log"


def acilis_hatasi_metni(hata, kayit_yolu=None):
    """Acilis hatasinda kullaniciya gosterilecek metin: eksik/bozuk paket ya da dosya icin kurulumu yenilemek,
    digerleri icin yeniden baslatmak onerilir."""
    if isinstance(hata, (ImportError, SyntaxError)):
        oneri = ("Bir program parçası eksik ya da bozuk görünüyor. Kurulum satırını yeniden çalıştırmak "
                 "(README'deki tek satır) bunu düzeltir; verilerin korunur.")
    elif isinstance(hata, PermissionError):
        oneri = ("Carbon klasörüne yazılamadı. Başka bir Carbon penceresi ya da güvenlik programı dosyayı tutuyor "
                 "olabilir; biraz bekleyip yeniden açmayı deneyebilirsin.")
    else:
        oneri = "Bilgisayarı yeniden başlatıp tekrar dener misin?"
    ek = f"\n\nAyrıntılar şu dosyada: {kayit_yolu}" if kayit_yolu else ""
    return "Carbon açılırken bir sorun çıktı, bu yüzden kapanıyor. " + oneri + ek


def _acilis_hatasini_yaz(hata):
    """Acilista beklenmeyen hata: pythonw ile (otomatik baslatma) konsol yok, uygulama iz birakmadan kapanmasin.
    Ayrintili kayit proje klasorundeki carbon_hata.log'a eklenir; kullaniciya kisa bir pencere gosterilir."""
    import traceback
    from datetime import datetime
    yol = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", HATA_KAYDI))
    try:
        with open(yol, "a", encoding="utf-8") as f:
            f.write(f"\n--- {datetime.now().isoformat(timespec='seconds')} ---\n")
            f.write("".join(traceback.format_exception(type(hata), hata, hata.__traceback__)))
    except OSError:
        yol = None
    try:
        if QApplication.instance() is None:
            QApplication(sys.argv)
        QMessageBox.warning(None, "Carbon", acilis_hatasi_metni(hata, yol))
    except Exception:                               # noqa: BLE001  (pencere de acilamazsa kayit yeter)
        pass


def calistir():
    """Baslaticilarin girisi: main(); acilista beklenmeyen hata olursa kayda yazip kisa bir pencere gosterir."""
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:                          # noqa: BLE001
        _acilis_hatasini_yaz(e)
        sys.exit(1)


if __name__ == "__main__":
    calistir()
