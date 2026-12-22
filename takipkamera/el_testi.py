"""Aşama 3: MediaPipe Hand Landmarker ile iki el / 21 nokta takibi.

Gereken: kamera_testi.py (aynı klasörde) ve hand_landmarker.task model dosyası.

Kullanım:
    python el_testi.py
    python el_testi.py --index 1 --backend msmf
    python el_testi.py --guven-esigi 0.8 --onay-kare 4 --kayip-kare 8

Çıkmak için 'q' veya ESC. Görüntü kaydedilmez, hiçbir yere gönderilmez.

Önemli kural: Çizilen noktalar HER ZAMAN o karedeki gerçek algılamadan gelir.
El bu karede bulunamadıysa eski koordinatlar çizilmez.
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

MODEL_DOSYASI = "hand_landmarker.task"

# 21 el noktası: 0 bilek, 1-4 başparmak, 5-8 işaret, 9-12 orta, 13-16 yüzük, 17-20 serçe
EL_BAGLANTILARI = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


class ElDurumu:
    """Tek bir elin (Left/Right) var/yok kararını kare sayarak kararlı hâle getirir.

    - onay_kare kadar ARDIŞIK karede görülürse el 'var' sayılır.
    - Görülmediğinde hemen 'yok' denmez; kayip_kare kadar ardışık kayıptan sonra 'yok' olur.
    Bu sınıf yalnızca KARARI tutar. Koordinat tutmaz; bu yüzden eski koordinatla
    el çizmek mümkün değildir.
    """

    def __init__(self, onay_kare, kayip_kare):
        self.onay_kare = onay_kare
        self.kayip_kare = kayip_kare
        self.gorulen = 0       # ardışık görülen kare sayısı
        self.kayip = 0         # ardışık görülmeyen kare sayısı
        self.aktif = False     # kararlı karar: el var mı?

    def guncelle(self, goruldu):
        if goruldu:
            self.gorulen += 1
            self.kayip = 0
            if self.gorulen >= self.onay_kare:
                self.aktif = True
        else:
            self.kayip += 1
            if self.kayip >= self.kayip_kare:
                self.aktif = False
                self.gorulen = 0
            elif not self.aktif:
                self.gorulen = 0  # henüz onaylanmamışken kayıp: sayaç sıfırlanır
        return self.aktif

    def durum_metni(self, goruldu):
        if goruldu and self.aktif:
            return "var"
        if goruldu:
            return "bekliyor"
        if self.aktif:
            return "kisa kayip"
        return "yok"


def el_ciz(kare, noktalar, renk):
    h, w = kare.shape[:2]
    piksel = [(int(n.x * w), int(n.y * h)) for n in noktalar]
    for a, b in EL_BAGLANTILARI:
        cv2.line(kare, piksel[a], piksel[b], renk, 2, cv2.LINE_AA)
    for p in piksel:
        cv2.circle(kare, p, 3, (0, 0, 255), -1, cv2.LINE_AA)
    return piksel[0]  # bilek konumu (yazı için)


def calistir(args):
    if not os.path.isfile(MODEL_DOSYASI):
        print(f"HATA: '{MODEL_DOSYASI}' bulunamadı (aranan klasör: {os.getcwd()}).")
        print("Model dosyasını indirip bu klasöre koy (talimat için sohbetteki adımlara bak).")
        return 1

    cap = kamera_ac(args.index, args.backend)
    if cap is None:
        print(f"HATA: Kamera açılamadı (index={args.index}, backend={args.backend}).")
        return 1

    secenekler = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=_oku(MODEL_DOSYASI)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=args.tespit_esigi,
        min_hand_presence_confidence=args.varlik_esigi,
        min_tracking_confidence=args.takip_esigi,
    )

    durumlar = {
        "Left": ElDurumu(args.onay_kare, args.kayip_kare),
        "Right": ElDurumu(args.onay_kare, args.kayip_kare),
    }

    print("Başladı. Çıkmak için 'q' veya ESC.")
    pencere = "El Testi"
    baslangic = time.time()
    son_zd = -1
    hatali_kare = 0

    with vision.HandLandmarker.create_from_options(secenekler) as landmarker:
        while True:
            ok, kare = cap.read()
            if not ok or kare is None:
                hatali_kare += 1
                if hatali_kare >= 30:
                    print("HATA: Kameradan görüntü alınamıyor.")
                    break
                continue
            hatali_kare = 0

            if args.ayna:
                # Ayna görüntüsü: MediaPipe'ın Sol/Sağ etiketi ayna görüntüde doğru çalışır.
                kare = cv2.flip(kare, 1)

            rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
            mp_goruntu = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            zd = max(int((time.time() - baslangic) * 1000), son_zd + 1)
            son_zd = zd
            sonuc = landmarker.detect_for_video(mp_goruntu, zd)

            # Bu karede güveni yeterli olan elleri topla (etiket -> (noktalar, skor)).
            bu_karede = {}
            for noktalar, el_bilgisi in zip(sonuc.hand_landmarks, sonuc.handedness):
                etiket = el_bilgisi[0].category_name   # "Left" / "Right"
                skor = el_bilgisi[0].score
                if skor < args.guven_esigi:
                    continue  # düşük güvenli algılamayı yok say
                if etiket not in bu_karede or skor > bu_karede[etiket][1]:
                    bu_karede[etiket] = (noktalar, skor)

            # Durumları güncelle ve YALNIZCA bu karedeki noktaları çiz.
            satirlar = []
            for etiket, durum in durumlar.items():
                goruldu = etiket in bu_karede
                durum.guncelle(goruldu)
                metin = durum.durum_metni(goruldu)
                if goruldu:
                    noktalar, skor = bu_karede[etiket]
                    renk = (0, 255, 0) if durum.aktif else (0, 165, 255)
                    bilek = el_ciz(kare, noktalar, renk)
                    cv2.putText(kare, f"{etiket} {skor:.2f}", (bilek[0] - 20, bilek[1] + 25),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, renk, 2, cv2.LINE_AA)
                satirlar.append(f"{etiket}: {metin}")

            ham_sayi = len(sonuc.hand_landmarks)
            kararli = sum(d.aktif for d in durumlar.values())
            ust = f"Ham: {ham_sayi}  Kararli el: {kararli}  (q: cikis)"
            cv2.putText(kare, ust, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 255, 0), 2, cv2.LINE_AA)
            for i, s in enumerate(satirlar):
                cv2.putText(kare, s, (10, 50 + 22 * i), cv2.FONT_HERSHEY_SIMPLEX,
                            0.55, (255, 255, 255), 2, cv2.LINE_AA)

            cv2.imshow(pencere, kare)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
            if cv2.getWindowProperty(pencere, cv2.WND_PROP_VISIBLE) < 1:
                break

    cap.release()
    cv2.destroyAllWindows()
    return 0


def main():
    ap = argparse.ArgumentParser(description="MediaPipe el takibi testi")
    ap.add_argument("--index", type=int, default=0, help="kamera indeksi")
    ap.add_argument("--backend", choices=BACKENDS.keys(), default="dshow")
    ap.add_argument("--tespit-esigi", type=float, default=0.6, help="el tespit güveni (0-1)")
    ap.add_argument("--varlik-esigi", type=float, default=0.6, help="el varlık güveni (0-1)")
    ap.add_argument("--takip-esigi", type=float, default=0.5, help="takip güveni (0-1)")
    ap.add_argument("--guven-esigi", type=float, default=0.7,
                    help="sol/sağ sınıflandırma skoru bunun altındaysa el yok sayılır")
    ap.add_argument("--onay-kare", type=int, default=3, help="el 'var' için gereken ardışık kare")
    ap.add_argument("--kayip-kare", type=int, default=5, help="el 'yok' için gereken ardışık kayıp kare")
    ap.add_argument("--ayna", action=argparse.BooleanOptionalAction, default=True,
                    help="görüntüyü ayna gibi çevir (kapatmak için --no-ayna)")
    return calistir(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
