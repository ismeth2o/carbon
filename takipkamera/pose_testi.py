"""Aşama 2: Kamera görüntüsü üzerinde MediaPipe ile iskelet (duruş) noktalarını çizme.

Gereken: kamera_testi.py (aynı klasörde) ve pose_landmarker_lite.task model dosyası.

Kullanım:
    python pose_testi.py
    python pose_testi.py --index 1 --backend msmf

Çıkmak için 'q' veya ESC. Görüntü kaydedilmez, hiçbir yere gönderilmez.
Her şey bilgisayarında yerel çalışır.
"""

import argparse
import os
import sys
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

def _oku(yol):
    """MediaPipe Windows'ta Turkce karakterli yolu acamiyor; modeli bayt olarak verir."""
    with open(yol, "rb") as f:
        return f.read()

from kamera_testi import BACKENDS, kamera_ac

# Model boyutları: lite (hızlı, az doğru) < full < heavy (yavaş, en doğru)
VARSAYILAN_MODEL = "pose_landmarker_full.task"
MODEL_ADRESI = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
                "pose_landmarker_{boyut}/float16/latest/pose_landmarker_{boyut}.task")

ALT_VUCUT_BASLANGIC = 25  # 25 ve üzeri indeksler: diz, ayak bileği, ayak (bacaklar)

# 33 noktalı MediaPipe iskeletinde hangi noktaların çizgiyle bağlanacağı.
BAGLANTILAR = [
    # yüz
    (0, 1), (1, 2), (2, 3), (3, 7), (0, 4), (4, 5), (5, 6), (6, 8), (9, 10),
    # omuzlar ve kollar
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
    # eller
    (15, 17), (15, 19), (15, 21), (17, 19), (16, 18), (16, 20), (16, 22), (18, 20),
    # gövde
    (11, 23), (12, 24), (23, 24),
    # bacaklar ve ayaklar
    (23, 25), (25, 27), (24, 26), (26, 28),
    (27, 29), (27, 31), (29, 31), (28, 30), (28, 32), (30, 32),
]

def iskelet_ciz(kare, noktalar, gorunurluk_esigi, sadece_ust):
    """Normalize (0-1) koordinatları piksele çevirip çizgi ve nokta çizer.

    gorunurluk_esigi: bunun altındaki noktalar çizilmez (model 'görünmüyor' diyor demektir).
    sadece_ust: True ise bacak noktaları hiç çizilmez (masada otururken uydurma bacakları gizler).
    """
    h, w = kare.shape[:2]
    piksel = [(int(n.x * w), int(n.y * h)) for n in noktalar]
    gorunur = [n.visibility >= gorunurluk_esigi for n in noktalar]
    if sadece_ust:
        for i in range(ALT_VUCUT_BASLANGIC, len(gorunur)):
            gorunur[i] = False

    for a, b in BAGLANTILAR:
        if gorunur[a] and gorunur[b]:
            cv2.line(kare, piksel[a], piksel[b], (0, 255, 0), 2, cv2.LINE_AA)
    for p, g in zip(piksel, gorunur):
        if g:
            cv2.circle(kare, p, 4, (0, 0, 255), -1, cv2.LINE_AA)


def calistir(args):
    if not os.path.isfile(args.model):
        print(f"HATA: '{args.model}' bulunamadı (şu klasörde aranıyor: {os.getcwd()}).")
        for boyut in ("lite", "full", "heavy"):
            if f"_{boyut}." in args.model:
                print("Şu komutla indirebilirsin (adres çalışmazsa MediaPipe Pose Landmarker "
                      "sayfasındaki 'Models' bölümünü kullan):")
                print(f"  curl.exe -L -o {args.model} {MODEL_ADRESI.format(boyut=boyut)}")
        return 1

    cap = kamera_ac(args.index, args.backend)
    if cap is None:
        print(f"HATA: Kamera açılamadı (index={args.index}, backend={args.backend}).")
        return 1

    secenekler = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=_oku(args.model)),
        running_mode=vision.RunningMode.VIDEO,  # video akışı: kareler arası takip yapar
        num_poses=1,                            # tek kişi
        min_pose_detection_confidence=args.tespit_esigi,
        min_pose_presence_confidence=args.varlik_esigi,
        min_tracking_confidence=args.takip_esigi,
    )

    print("Başladı. Çıkmak için 'q' veya ESC.")
    pencere = "Pose Testi"
    baslangic = time.time()
    son_zaman_damgasi = -1
    hatali_kare = 0
    onceki_zaman = time.time()
    fps = 0.0

    with vision.PoseLandmarker.create_from_options(secenekler) as landmarker:
        while True:
            ok, kare = cap.read()
            if not ok or kare is None:
                hatali_kare += 1
                if hatali_kare >= 30:
                    print("HATA: Kameradan görüntü alınamıyor.")
                    break
                continue
            hatali_kare = 0

            # OpenCV BGR verir, MediaPipe RGB bekler.
            rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
            mp_goruntu = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            # Zaman damgası (ms) her karede kesinlikle artmalı.
            zd = int((time.time() - baslangic) * 1000)
            zd = max(zd, son_zaman_damgasi + 1)
            son_zaman_damgasi = zd

            sonuc = landmarker.detect_for_video(mp_goruntu, zd)

            if sonuc.pose_landmarks:
                iskelet_ciz(kare, sonuc.pose_landmarks[0],
                            args.gorunurluk_esigi, args.sadece_ust)
                durum = "Kisi bulundu"
            else:
                durum = "Kisi yok"

            # Basit FPS (yumuşatılmış): ağır model yavaşsa burada görürsün.
            simdi = time.time()
            anlik = 1.0 / max(simdi - onceki_zaman, 1e-6)
            fps = anlik if fps == 0 else 0.9 * fps + 0.1 * anlik
            onceki_zaman = simdi

            cv2.putText(kare, f"{durum}  {fps:.0f} FPS  (q: cikis)", (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
            cv2.imshow(pencere, kare)

            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
            if cv2.getWindowProperty(pencere, cv2.WND_PROP_VISIBLE) < 1:
                break

    cap.release()
    cv2.destroyAllWindows()
    return 0


def main():
    ap = argparse.ArgumentParser(description="MediaPipe pose testi")
    ap.add_argument("--index", type=int, default=0, help="kamera indeksi")
    ap.add_argument("--backend", choices=BACKENDS.keys(), default="dshow")
    ap.add_argument("--model", default=VARSAYILAN_MODEL,
                    help="model dosyası: pose_landmarker_lite.task / _full.task / _heavy.task")
    ap.add_argument("--tespit-esigi", type=float, default=0.6, help="kişi tespit güveni (0-1)")
    ap.add_argument("--varlik-esigi", type=float, default=0.6, help="kişi varlık güveni (0-1)")
    ap.add_argument("--takip-esigi", type=float, default=0.6, help="takip güveni (0-1)")
    ap.add_argument("--gorunurluk-esigi", type=float, default=0.6,
                    help="bir nokta bu değerin altında görünürlükteyse çizilmez (0-1)")
    ap.add_argument("--sadece-ust", action="store_true",
                    help="bacak noktalarını hiç çizme (masada otururken önerilir)")
    return calistir(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
