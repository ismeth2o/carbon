"""Aşama 1: OpenCV ile kamera görüntüsünü gösterme.

Kullanım:
    python kamera_testi.py --liste          # 0-9 arası kameraları tarar
    python kamera_testi.py                  # kamera 0'ı açar
    python kamera_testi.py --index 1        # kamera 1'i açar
    python kamera_testi.py --index 1 --backend msmf

Çıkmak için görüntü penceresindeyken 'q' veya ESC tuşuna bas.
Görüntü KAYDEDİLMEZ ve hiçbir yere gönderilmez; yalnızca ekranda gösterilir.
"""

import argparse
import sys
import time

import cv2

# Windows'ta iki yaygın kamera arka ucu (backend) vardır.
BACKENDS = {
    "dshow": cv2.CAP_DSHOW,  # DirectShow: çoğu USB/telefon kamerasında en uyumlusu
    "msmf": cv2.CAP_MSMF,    # Media Foundation: OpenCV'nin Windows varsayılanı
    "auto": cv2.CAP_ANY,     # OpenCV kendisi seçsin
}


def kamera_ac(index, backend_adi):
    """Kamerayı açar. Açılamazsa None döndürür."""
    cap = cv2.VideoCapture(index, BACKENDS[backend_adi])
    if not cap.isOpened():
        cap.release()
        return None
    return cap


def kameralari_tara(backend_adi, en_fazla=10):
    """0..en_fazla-1 arası indeksleri dener, çalışanları listeler."""
    print(f"Kameralar taranıyor (backend: {backend_adi})...")
    bulunan = []
    for i in range(en_fazla):
        cap = kamera_ac(i, backend_adi)
        if cap is None:
            continue
        ok, kare = cap.read()
        cap.release()
        if ok and kare is not None:
            h, w = kare.shape[:2]
            print(f"  index {i}: çalışıyor ({w}x{h})")
            bulunan.append(i)
        else:
            print(f"  index {i}: açıldı ama görüntü alınamadı")
    if not bulunan:
        print("Çalışan kamera bulunamadı.")
    return bulunan


def calistir(index, backend_adi):
    cap = kamera_ac(index, backend_adi)
    if cap is None:
        print(f"HATA: Kamera açılamadı (index={index}, backend={backend_adi}).")
        print("Deneyebileceklerin:")
        print("  1) python kamera_testi.py --liste   ile doğru indeksi bul")
        print("  2) --backend msmf veya --backend auto dene")
        print("  3) Kamerayı başka bir uygulamanın (Zoom, Teams, Windows Kamera) kullanmadığından emin ol")
        print("  4) Windows Ayarlar > Gizlilik > Kamera: masaüstü uygulamalarına izin ver")
        return 1

    print(f"Kamera açıldı (index={index}, backend={backend_adi}). Çıkmak için 'q' veya ESC.")

    pencere = "Kamera Testi"
    hatali_kare = 0
    onceki = time.time()
    fps = 0.0

    while True:
        ok, kare = cap.read()
        if not ok or kare is None:
            hatali_kare += 1
            if hatali_kare >= 30:  # üst üste 30 başarısız okuma = bağlantı koptu
                print("HATA: Kameradan görüntü alınamıyor (bağlantı kopmuş olabilir).")
                break
            continue
        hatali_kare = 0

        # Basit FPS hesabı (yumuşatılmış)
        simdi = time.time()
        anlik = 1.0 / max(simdi - onceki, 1e-6)
        fps = anlik if fps == 0 else 0.9 * fps + 0.1 * anlik
        onceki = simdi

        h, w = kare.shape[:2]
        bilgi = f"index={index}  {w}x{h}  {fps:.0f} FPS  (q: cikis)"
        cv2.putText(kare, bilgi, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, (0, 255, 0), 2, cv2.LINE_AA)
        cv2.imshow(pencere, kare)

        tus = cv2.waitKey(1) & 0xFF
        if tus in (ord("q"), 27):
            break
        # Pencere X ile kapatıldıysa çık
        if cv2.getWindowProperty(pencere, cv2.WND_PROP_VISIBLE) < 1:
            break

    cap.release()
    cv2.destroyAllWindows()
    return 0


def main():
    ap = argparse.ArgumentParser(description="OpenCV kamera testi")
    ap.add_argument("--index", type=int, default=0, help="kamera indeksi (varsayılan 0)")
    ap.add_argument("--backend", choices=BACKENDS.keys(), default="dshow",
                    help="kamera arka ucu (varsayılan dshow)")
    ap.add_argument("--liste", action="store_true", help="kameraları tara ve çık")
    args = ap.parse_args()

    if args.liste:
        kameralari_tara(args.backend)
        return 0
    return calistir(args.index, args.backend)


if __name__ == "__main__":
    sys.exit(main())
