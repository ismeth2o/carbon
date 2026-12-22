"""Aşama 4b: Ultralytics YOLO ile telefon algılama.

Gereken: kamera_testi.py ve el_testi.py (aynı klasörde), `pip install ultralytics`.
Python 3.12 önerilir (PyTorch uyumu için).

Kullanım:
    python yolo_telefon_testi.py
    python yolo_telefon_testi.py --boyut 960          # uzaktaki telefon için (daha yavaş)
    python yolo_telefon_testi.py --model yolo11n.pt   # daha hızlı, daha az doğru
    python yolo_telefon_testi.py --hepsi              # tüm nesneleri göster (hata ayıklama)
    python yolo_telefon_testi.py --index 1 --backend msmf

Çıkmak için 'q' veya ESC.

Gizlilik: Kamera görüntüsü kaydedilmez ve hiçbir yere gönderilmez. Model dosyası (.pt) internetten
İNDİRİLMEZ: bu klasörde (ya da çalışma klasöründe) yoksa açık bir hata yazılır (model_yukleme.py).
Ultralytics'in isteğe bağlı kullanım istatistiği (sync) kapatılır.

Lisans: Ultralytics AGPL-3.0'dır. Kişisel/öğrenme amaçlı kullanımda sorun yoktur.
Ürün olarak dağıtırsan kaynak kodunu açman veya ticari lisans alman gerekir.

"Algılanmadı" demek "telefon yok" demek DEĞİLDİR.
"""

import argparse
import sys

import cv2

from kamera_testi import BACKENDS, kamera_ac
from el_testi import ElDurumu  # aynı "ardışık kare" mantığı; birleştirirken ortak dosyaya taşınacak

TELEFON_SINIF_ADI = "cell phone"  # COCO sınıf adı (YOLO modelleri COCO ile eğitilmiştir)


def yolo_yukle(model_adi):
    """Yerel model dosyasindan YOLO | None. Dosya yoksa indirilmez (model_yukleme.yolo_yukle)."""
    import model_yukleme
    if model_yukleme.model_yolu_bul(model_adi) is None:
        print(model_yukleme.eksik_model_metni(model_adi))
        return None
    model_yukleme.cevrimdisi_ortam_kur()
    try:
        import torch
        if torch.cuda.is_available():
            print(f"Cihaz: GPU ({torch.cuda.get_device_name(0)})")
        else:
            print("Cihaz: CPU (GPU görünmüyor, yavaş çalışır; GPU'lu PyTorch kurulumuna bak)")
    except ImportError:
        pass
    return model_yukleme.yolo_yukle(model_adi)


def kutu_ciz(kare, kutu, etiket, skor, renk, kalin=2):
    x1, y1, x2, y2 = (int(v) for v in kutu)
    cv2.rectangle(kare, (x1, y1), (x2, y2), renk, kalin)
    cv2.putText(kare, f"{etiket} {skor:.2f}", (x1, max(y1 - 6, 15)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, renk, 2, cv2.LINE_AA)


def calistir(args):
    model = yolo_yukle(args.model)
    if model is None:
        return 1

    cap = kamera_ac(args.index, args.backend)
    if cap is None:
        print(f"HATA: Kamera açılamadı (index={args.index}, backend={args.backend}).")
        return 1

    # Telefon sınıfının numarasını modelden öğren (COCO'da 67).
    telefon_id = next((i for i, ad in model.names.items() if ad == TELEFON_SINIF_ADI), None)
    if telefon_id is None and not args.hepsi:
        print(f"HATA: Bu modelde '{TELEFON_SINIF_ADI}' sınıfı yok. COCO ile eğitilmiş bir model kullan.")
        cap.release()
        return 1

    karar = ElDurumu(args.onay_kare, args.kayip_kare)

    print("Başladı (ilk kare yavaş olabilir). Çıkmak için 'q' veya ESC.")
    pencere = "YOLO Telefon Testi"
    hatali_kare = 0

    while True:
        ok, kare = cap.read()
        if not ok or kare is None:
            hatali_kare += 1
            if hatali_kare >= 30:
                print("HATA: Kameradan görüntü alınamıyor.")
                break
            continue
        hatali_kare = 0

        sonuc = model.predict(
            kare,
            conf=args.esik,
            imgsz=args.boyut,
            classes=None if args.hepsi else [telefon_id],
            verbose=False,
        )[0]

        # Bu karedeki tespitler: (kutu, sınıf adı, skor)
        tespitler = []
        for kutu in sonuc.boxes:
            tespitler.append((kutu.xyxy[0].tolist(), model.names[int(kutu.cls[0])], float(kutu.conf[0])))

        telefonlar = [t for t in tespitler if t[1] == TELEFON_SINIF_ADI]
        en_iyi = max(telefonlar, key=lambda t: t[2]) if telefonlar else None

        goruldu = en_iyi is not None
        karar.guncelle(goruldu)

        # Çizim: yalnızca bu karedeki gerçek tespitler.
        for t in tespitler:
            if t is en_iyi:
                kutu_ciz(kare, t[0], t[1], t[2], (0, 255, 0) if karar.aktif else (0, 165, 255), 3)
            else:
                kutu_ciz(kare, t[0], t[1], t[2], (160, 160, 160), 1)

        if karar.aktif:
            durum, renk = "TELEFON ALGILANDI (kararli)", (0, 255, 0)
        elif goruldu:
            durum, renk = "telefon olabilir (dogrulaniyor)", (0, 165, 255)
        else:
            durum, renk = "telefon algilanmadi (yok demek degil)", (255, 255, 255)

        # Modelin işlem süresi (ms) -> FPS tahmini
        ms = sum(sonuc.speed.values())
        fps = 1000.0 / ms if ms > 0 else 0.0
        cv2.putText(kare, durum, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, renk, 2, cv2.LINE_AA)
        cv2.putText(kare, f"{args.model} esik={args.esik} boyut={args.boyut}  ~{fps:.0f} FPS  (q: cikis)",
                    (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

        cv2.imshow(pencere, kare)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break
        if cv2.getWindowProperty(pencere, cv2.WND_PROP_VISIBLE) < 1:
            break

    cap.release()
    cv2.destroyAllWindows()
    return 0


def main():
    ap = argparse.ArgumentParser(description="YOLO telefon algılama testi")
    ap.add_argument("--index", type=int, default=0, help="kamera indeksi")
    ap.add_argument("--backend", choices=BACKENDS.keys(), default="dshow")
    ap.add_argument("--model", default="yolo11s.pt",
                    help="model: yolo11n.pt (hızlı) / yolo11s.pt (dengeli) / yolo11m.pt (doğru, yavaş)")
    ap.add_argument("--esik", type=float, default=0.4, help="güven eşiği (0-1)")
    ap.add_argument("--boyut", type=int, default=640,
                    help="model giriş boyutu; büyütmek (960) uzaktaki küçük nesneleri iyileştirir")
    ap.add_argument("--onay-kare", type=int, default=4, help="'algılandı' için gereken ardışık kare")
    ap.add_argument("--kayip-kare", type=int, default=8, help="'algılanmadı' için gereken ardışık kayıp kare")
    ap.add_argument("--hepsi", action="store_true", help="tüm sınıfları göster (hata ayıklama)")
    return calistir(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
