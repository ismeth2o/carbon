"""
Kamera olaylarini derslik.db'ye yazar (asil yazma: olay_kaydi.py; OpenCV istemez, ayri sinanir).
denetci.py'den cagrilir, services/kamera_koprusu.py tarafindan okunur.
"""
import olay_kaydi


# --no-olay ile kapatilir (ornegin gercek derslik.db'ye dokunmamasi gereken testler icin).
OLAY_YAZ = True


def write_camera_event(event_type, message=None, *, course_id=None, db_path=None):
    """Kamera olayini DB'ye yaz. Ikinci konumsal arguman MESAJDIR (eskiden course_id idi ve mesaj o sutuna
    yaziliyordu); zaman +03 ISO (olay_kaydi.olay_zamani)."""
    if not OLAY_YAZ:
        return False
    return olay_kaydi.write_camera_event(event_type, message, course_id=course_id, db_path=db_path)

"""Aşama 5: Vücut + el + telefon birlikte (tek kamera, tek pencere).

Bu dosya yalnızca ALGILAMA ve DURUM gösterir. Sesli uyarı/kayıt henüz yok.
Gereken dosyalar (aynı klasörde): kamera_testi.py, el_testi.py, pose_testi.py,
yolo_telefon_testi.py, pose_landmarker_heavy.task, hand_landmarker.task
Gereken paketler: opencv-python, mediapipe, ultralytics (GPU'lu PyTorch önerilir)

Kullanım:
    python denetci.py
    python denetci.py --no-telefon              # sadece vücut + el
    python denetci.py --vucut-motor mediapipe   # vücut için MediaPipe (varsayılan: yolo)
    python denetci.py --yolo-model yolo11m.pt --boyut 640   # daha hızlı telefon algılama
    python denetci.py --index 1 --backend msmf

Çıkmak için 'q' veya ESC. Görüntü kaydedilmez, hiçbir yere gönderilmez.

Kurallar:
- Çizimler yalnızca o karedeki gerçek algılamalardan gelir; eski koordinat çizilmez.
- "Algılanmadı" hiçbir zaman "yok" kanıtı sayılmaz.
- Telefon-el ilişkisi yalnızca bir İPUCUDUR (kesin kanıt değil).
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
    """MediaPipe Windows'ta Turkce karakterli yolu acamiyor; modeli bayt olarak verir. Bilinen modelin SHA-256 ozeti
    uymazsa (model_karmalari.json) dosya verilmez: ValueError."""
    import model_yukleme
    gecerli, mesaj = model_yukleme.karma_dogrula(yol)
    if not gecerli:
        raise ValueError(mesaj)
    with open(yol, "rb") as f:
        return f.read()

from kamera_testi import BACKENDS, kamera_ac
from el_testi import ElDurumu, el_ciz
from pose_testi import iskelet_ciz, MODEL_ADRESI
from yolo_telefon_testi import yolo_yukle, kutu_ciz, TELEFON_SINIF_ADI

# Model dosyalari bu dosyanin klasorunde aranir (calisma dizininden bagimsiz).
MODELLER_DIZINI = os.path.dirname(os.path.abspath(__file__))


def _model_yolu(ad):
    return ad if os.path.isabs(ad) else os.path.join(MODELLER_DIZINI, ad)


EL_MODELI = _model_yolu("hand_landmarker.task")
EL_MODEL_ADRESI = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
                   "hand_landmarker/float16/1/hand_landmarker.task")   # sabit surum (model_karmalari.json)

# YOLO pose (COCO) 17 nokta: 0 burun, 1-2 göz, 3-4 kulak, 5-6 omuz, 7-8 dirsek,
# 9-10 bilek, 11-12 kalça, 13-14 diz, 15-16 ayak bileği
YOLO_UST_BAGLANTILAR = [(0, 1), (0, 2), (1, 3), (2, 4), (5, 6), (5, 7), (7, 9),
                        (6, 8), (8, 10), (5, 11), (6, 12), (11, 12)]
YOLO_ALT_BAGLANTILAR = [(11, 13), (13, 15), (12, 14), (14, 16)]

GORUNTU_YOK_KODU = 4    # kamera acildi ama kare vermiyor (ui/pages/camera_page.py bu kodu tanir)

BEYAZ = (255, 255, 255)
YESIL = (0, 255, 0)
TURUNCU = (0, 165, 255)


def model_kontrol(args):
    """Açık olan özellikler için gereken model dosyaları var mı? Yoksa indirme komutunu yazar."""
    eksik = []
    if args.vucut and args.vucut_motor == "mediapipe" and not os.path.isfile(_model_yolu(args.pose_model)):
        boyut = next((b for b in ("lite", "full", "heavy") if f"_{b}." in args.pose_model), "heavy")
        eksik.append((args.pose_model, MODEL_ADRESI.format(boyut=boyut)))
    if args.el and not os.path.isfile(EL_MODELI):
        eksik.append((EL_MODELI, EL_MODEL_ADRESI))
    # YOLO modelleri de once denetlenir: eksikse ultralytics'e hic verilmez (kendiliginden indirmesin, tur 8)
    if args.telefon and not os.path.isfile(_model_yolu(args.yolo_model)):
        eksik.append((args.yolo_model, None))
    if args.vucut and args.vucut_motor == "yolo" and not os.path.isfile(_model_yolu(args.yolo_pose_model)):
        eksik.append((args.yolo_pose_model, None))
    for dosya, adres in eksik:
        print(f"HATA: '{dosya}' bulunamadı (aranan klasör: {MODELLER_DIZINI}). Model internetten indirilmez.")
        if adres:
            print(f"  Elle indirmek istersen:  curl.exe -L -o {dosya} {adres}")
    # Var olan bilinen modeller acilmadan once SHA-256 ile denetlenir (model_karmalari.json); uymayan dosya acilmaz.
    import model_yukleme
    gerekli = []
    if args.vucut and args.vucut_motor == "mediapipe":
        gerekli.append(_model_yolu(args.pose_model))
    if args.el:
        gerekli.append(EL_MODELI)
    if args.telefon:
        gerekli.append(_model_yolu(args.yolo_model))
    if args.vucut and args.vucut_motor == "yolo":
        gerekli.append(_model_yolu(args.yolo_pose_model))
    bozuk = False
    for yol in gerekli:
        if os.path.isfile(yol):
            gecerli, mesaj = model_yukleme.karma_dogrula(yol)
            if not gecerli:
                print(mesaj)
                bozuk = True
    return not eksik and not bozuk


def goruntu_kalitesi(kare, karanlik_esigi, bulanik_esigi):
    """Basit sezgisel kontrol: parlaklık ve netlik. Eşikler ortama göre ayarlanmalıdır."""
    h, w = kare.shape[:2]
    kucuk = cv2.resize(kare, (320, max(int(320 * h / w), 1)))
    gri = cv2.cvtColor(kucuk, cv2.COLOR_BGR2GRAY)
    parlaklik = float(gri.mean())
    netlik = float(cv2.Laplacian(gri, cv2.CV_64F).var())
    sorunlar = []
    if parlaklik < karanlik_esigi:
        sorunlar.append("karanlik")
    if netlik < bulanik_esigi:
        sorunlar.append("bulanik")
    return sorunlar, parlaklik, netlik


def elde_ipucu(el_pikseller, kutu, en_az_nokta=3, pay=0.1):
    """El noktalarından en az `en_az_nokta` tanesi telefon kutusunun içindeyse True.
    Bu yalnızca bir İPUCUDUR; telefonun gerçekten tutulduğunu kanıtlamaz."""
    x1, y1, x2, y2 = kutu
    gx, gy = (x2 - x1) * pay, (y2 - y1) * pay
    icinde = sum(1 for (x, y) in el_pikseller
                 if x1 - gx <= x <= x2 + gx and y1 - gy <= y <= y2 + gy)
    return icinde >= en_az_nokta


def yolo_iskelet_ciz(kare, xy, guven, esik, tam_vucut):
    """YOLO pose'un 17 noktasını çizer. Güveni `esik` altındaki noktalar çizilmez."""
    gorunur = [g >= esik for g in guven]
    if not tam_vucut:
        for i in range(13, 17):  # diz ve ayak bileği noktalarını gizle
            gorunur[i] = False
    baglantilar = YOLO_UST_BAGLANTILAR + (YOLO_ALT_BAGLANTILAR if tam_vucut else [])
    for a, b in baglantilar:
        if gorunur[a] and gorunur[b]:
            cv2.line(kare, (int(xy[a][0]), int(xy[a][1])), (int(xy[b][0]), int(xy[b][1])),
                     YESIL, 2, cv2.LINE_AA)
    for (x, y), g in zip(xy, gorunur):
        if g:
            cv2.circle(kare, (int(x), int(y)), 4, (0, 0, 255), -1, cv2.LINE_AA)


def yaz(kare, metin, satir, renk=BEYAZ):
    cv2.putText(kare, metin, (10, 25 + 22 * satir), cv2.FONT_HERSHEY_SIMPLEX,
                0.55, renk, 2, cv2.LINE_AA)


def _stdin_kapaninca(olay):
    """Uygulama stdin borusunu kapatinca (Durdur ya da uygulama kapandi/coktu) olay kurulur.
    Boylece ana surec ne sekilde biterse bitsin bu surec kamerayi birakip cikar."""
    import threading

    # os.read: BufferedReader kilidini tutmaz. sys.stdin.buffer.read kullanilirsa surec kendiliginden biterken
    # daemon is parcacigi kilidi tutar ve kapanista "_enter_buffered_busy" ile coker (0xC0000005).
    try:
        fd = sys.stdin.fileno() if sys.stdin is not None else None
    except (OSError, ValueError, AttributeError):
        fd = None
    if fd is None:
        return

    def bekle():
        try:
            while os.read(fd, 1024):
                pass
        except Exception:
            pass
        olay.set()

    threading.Thread(target=bekle, name="stdin-bekci", daemon=True).start()


def calistir(args):
    global OLAY_YAZ
    OLAY_YAZ = getattr(args, "olay", True)
    paylasim_adi = getattr(args, "paylasim", None)
    if not (args.vucut or args.el or args.telefon):
        print("HATA: En az bir özellik açık olmalı (--vucut, --el, --telefon).")
        return 1
    if not model_kontrol(args):
        return 1

    yolo = None
    telefon_id = None
    if args.telefon:
        yolo = yolo_yukle(_model_yolu(args.yolo_model))
        if yolo is None:
            return 1
        telefon_id = next((i for i, ad in yolo.names.items() if ad == TELEFON_SINIF_ADI), None)
        if telefon_id is None:
            print(f"HATA: Bu modelde '{TELEFON_SINIF_ADI}' sınıfı yok. COCO ile eğitilmiş model kullan.")
            return 1

    pose_yolo = None
    if args.vucut and args.vucut_motor == "yolo":
        pose_yolo = yolo_yukle(_model_yolu(args.yolo_pose_model))
        if pose_yolo is None:
            return 1

    cap = kamera_ac(args.index, args.backend)
    if cap is None:
        print(f"HATA: Kamera açılamadı (index={args.index}, backend={args.backend}).")
        return 1

    yazici = None
    stdin_bitti = None
    if paylasim_adi:
        # Uygulama icine gomulu mod: pencere acilmaz, kareler paylasilan bellege yazilir.
        import threading
        from kare_paylasim import KareYazici, EN_FAZLA_G, EN_FAZLA_Y, CALISIYOR, BITTI
        try:
            yazici = KareYazici(paylasim_adi)
        except Exception as e:
            print(f"HATA: paylasilan bellege baglanilamadi: {e}")
            cap.release()
            return 1
        stdin_bitti = threading.Event()
        _stdin_kapaninca(stdin_bitti)

    pose_lm = hand_lm = None
    vucut_karar = ElDurumu(args.vucut_onay, args.vucut_kayip)
    # Zaman tabanli tolerans (5 sn)
    import time as _time
    _vucut_son_goruldu = _time.monotonic()
    _vucut_durum = "VAR"  # VAR / YOK
    _vucut_yok_baslangic = None
    _vucut_geri_baslangic = None
    el_kararlar = {"Left": ElDurumu(args.el_onay, args.el_kayip),
                   "Right": ElDurumu(args.el_onay, args.el_kayip)}
    telefon_karar = ElDurumu(args.telefon_onay, args.telefon_kayip)
    
    # Vucut zaman tabanli takip
    import time as _time_body
    _body_state = False
    _last_body_time = _time_body.time()
    BODY_GONE_SECONDS = 7.0
    BODY_RETURN_SECONDS = 1.5
    
    # Telefon zaman tabanli takip
    import time as _time_phone
    _phone_state = False
    _last_phone_time = 0.0
    PHONE_GONE_SECONDS = 3.0

    pencere = "Calisma Denetcisi"
    baslangic = time.time()
    son_zd = -1
    kare_no = 0
    hatali_kare = 0
    onceki = time.time()
    fps = 0.0
    kalite = ([], 0.0, 0.0)
    cikis_kodu = 0

    try:
        if args.vucut and args.vucut_motor == "mediapipe":
            pose_lm = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=_oku(_model_yolu(args.pose_model))),
                running_mode=vision.RunningMode.VIDEO, num_poses=1,
                min_pose_detection_confidence=0.6, min_pose_presence_confidence=0.6,
                min_tracking_confidence=0.6))
        if args.el:
            hand_lm = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_buffer=_oku(EL_MODELI)),
                running_mode=vision.RunningMode.VIDEO, num_hands=2,
                min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.6,
                min_tracking_confidence=0.5))

        if yazici:
            yazici.durum_yaz(CALISIYOR)
            print("Basladi (gomulu mod: kareler uygulamaya aktariliyor).")
        else:
            print("Başladı. Çıkmak için 'q' veya ESC.")

        while True:
            if yazici and (yazici.durdur_istendi() or stdin_bitti.is_set()):
                break
            ok, kare = cap.read()
            if not ok or kare is None:
                hatali_kare += 1
                if hatali_kare >= 30:
                    print("HATA: Kameradan görüntü alınamıyor.")
                    cikis_kodu = GORUNTU_YOK_KODU      # uygulama bunu kullaniciya gosterir (kod 0 sessiz kalirdi)
                    break
                continue
            hatali_kare = 0
            kare_no += 1

            if args.ayna:
                kare = cv2.flip(kare, 1)
            h, w = kare.shape[:2]
            temiz = kare.copy()  # YOLO'ya iskelet/el çizimi OLMAYAN kare verilir

            if kare_no % 10 == 1:  # kalite kontrolü her karede gerekmez
                kalite = goruntu_kalitesi(kare, args.karanlik_esigi, args.bulanik_esigi)

            rgb = cv2.cvtColor(kare, cv2.COLOR_BGR2RGB)
            mp_goruntu = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            zd = max(int((time.time() - baslangic) * 1000), son_zd + 1)
            son_zd = zd

            satir_metinleri = []  # (metin, renk)

            # ---- VÜCUT ----
            if pose_lm:
                s = pose_lm.detect_for_video(mp_goruntu, zd)
                goruldu = bool(s.pose_landmarks)
                old_aktif = vucut_karar.aktif
                vucut_karar.guncelle(goruldu)
                if goruldu:
                    iskelet_ciz(kare, s.pose_landmarks[0], args.gorunurluk_esigi, not args.tam_vucut)
                # Event yaz: durum degistiyse
                if not old_aktif and vucut_karar.aktif:
                    write_camera_event("person_seen", "Vucut algilandi (mediapipe)")
                elif old_aktif and not vucut_karar.aktif:
                    write_camera_event("person_lost", "Vucut kayboldu (mediapipe)")
                satir_metinleri.append((f"Vucut: {vucut_karar.durum_metni(goruldu)}",
                                        YESIL if vucut_karar.aktif else BEYAZ))
            elif pose_yolo:
                s = pose_yolo.predict(temiz, conf=args.vucut_esik, imgsz=args.vucut_boyut,
                                      verbose=False)[0]
                goruldu = False
                if s.keypoints is not None and len(s.boxes) > 0:
                    kutu_guvenleri = [float(c) for c in s.boxes.conf]
                    en = kutu_guvenleri.index(max(kutu_guvenleri))  # en güvenilir kişi
                    xy = s.keypoints.xy[en].tolist()
                    kp_conf = s.keypoints.conf
                    guven = kp_conf[en].tolist() if kp_conf is not None else [1.0] * len(xy)
                    goruldu = True
                    yolo_iskelet_ciz(kare, xy, guven, args.gorunurluk_esigi, args.tam_vucut)
                if goruldu:
                    _vucut_son_goruldu = _time.monotonic()
                    _vucut_yok_baslangic = None
                    if _vucut_durum == "YOK":
                        if _vucut_geri_baslangic is None:
                            _vucut_geri_baslangic = _time.monotonic()
                        elif _time.monotonic() - _vucut_geri_baslangic >= 1.5:
                            _vucut_durum = "VAR"
                            _vucut_geri_baslangic = None
                            write_camera_event("person_seen", "Vucut geri dondu")
                else:
                    _vucut_geri_baslangic = None
                    if _vucut_durum == "VAR":
                        if _vucut_yok_baslangic is None:
                            _vucut_yok_baslangic = _time.monotonic()
                        elif _time.monotonic() - _vucut_yok_baslangic >= 7.0:
                            _vucut_durum = "YOK"
                            write_camera_event("person_lost", "Vucut 7 sn gorulmedi")
                satir_metinleri.append((f"Vucut: {vucut_karar.durum_metni(goruldu)}",
                                        YESIL if vucut_karar.aktif else BEYAZ))

            # ---- EL ----
            el_pikseller = []  # kararlı ve bu karede görülen ellerin nokta pikselleri
            if hand_lm:
                s = hand_lm.detect_for_video(mp_goruntu, zd)
                bu_karede = {}
                for noktalar, bilgi in zip(s.hand_landmarks, s.handedness):
                    etiket, skor = bilgi[0].category_name, bilgi[0].score
                    if skor < args.el_guven:
                        continue
                    if etiket not in bu_karede or skor > bu_karede[etiket][1]:
                        bu_karede[etiket] = (noktalar, skor)
                for etiket, karar in el_kararlar.items():
                    goruldu = etiket in bu_karede
                    karar.guncelle(goruldu)
                    if goruldu:
                        noktalar, skor = bu_karede[etiket]
                        renk = YESIL if karar.aktif else TURUNCU
                        bilek = el_ciz(kare, noktalar, renk)
                        cv2.putText(kare, f"{etiket} {skor:.2f}", (bilek[0] - 20, bilek[1] + 25),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, renk, 2, cv2.LINE_AA)
                        if karar.aktif:
                            el_pikseller.append([(int(n.x * w), int(n.y * h)) for n in noktalar])
                    satir_metinleri.append((f"El {etiket}: {karar.durum_metni(goruldu)}",
                                            YESIL if karar.aktif else BEYAZ))

            # ---- TELEFON ----
            en_iyi_kutu = None
            if yolo:
                if kare_no % args.yolo_aralik == 0:
                    sonuc = yolo.predict(temiz, conf=args.esik, imgsz=args.boyut,
                                         classes=[telefon_id], verbose=False)[0]
                    tespitler = []
                    for k in sonuc.boxes:
                        xy = k.xyxy[0].tolist()
                        bw = abs(xy[2] - xy[0])
                        bh = abs(xy[3] - xy[1])
                        area = bw * bh
                        cy = (xy[1] + xy[3]) / 2
                        # Kulaklik filtresi: cok kucuk veya cok yukarida ise atla
                        if area < 8000:
                            continue  # cok kucuk (kulaklik gibi)
                        if cy < h * 0.15:
                            continue  # kameranin cok ustunde (kulakta)
                        # En-boy orani: telefon genelde 1:1.5 - 1:2
                        ratio = max(bw, bh) / max(min(bw, bh), 1)
                        if ratio < 1.3 or ratio > 3.0:
                            continue  # sekil telefon degil
                        tespitler.append((xy, float(k.conf[0])))
                    en_iyi = max(tespitler, key=lambda t: t[1]) if tespitler else None
                    goruldu = en_iyi is not None
                    
                    # Zaman tabanli telefon takibi
                    _now = _time_phone.time()
                    if goruldu:
                        _last_phone_time = _now
                        if not _phone_state:
                            _phone_state = True
                            write_camera_event("phone_seen", "Telefon algilandi")
                            print("[denetci] EVENT: phone_seen")
                    else:
                        if _phone_state and (_now - _last_phone_time) >= PHONE_GONE_SECONDS:
                            _phone_state = False
                            write_camera_event("phone_gone", "Telefon birakildi")
                            print("[denetci] EVENT: phone_gone")
                    if goruldu:
                        en_iyi_kutu = en_iyi[0]
                        kutu_ciz(kare, en_iyi[0], "telefon", en_iyi[1],
                                 YESIL if telefon_karar.aktif else TURUNCU, 3)
                    metin = telefon_karar.durum_metni(goruldu)
                else:
                    metin = "(bu karede atlandi)"
                satir_metinleri.append((f"Telefon: {metin}", YESIL if telefon_karar.aktif else BEYAZ))

            # ---- İLİŞKİ İPUCU (kesin değil) ----
            if en_iyi_kutu and telefon_karar.aktif and any(
                    elde_ipucu(p, en_iyi_kutu) for p in el_pikseller):
                satir_metinleri.append(("Telefon + el ayni bolgede (IPUCU, kesin degil)", TURUNCU))

            # ---- GÖRÜNTÜ KALİTESİ ----
            sorunlar, parlaklik, netlik = kalite
            if sorunlar:
                satir_metinleri.append((f"UYARI: goruntu {'/'.join(sorunlar)} -> algilama guvenilmez", TURUNCU))

            simdi = time.time()
            anlik = 1.0 / max(simdi - onceki, 1e-6)
            fps = anlik if fps == 0 else 0.9 * fps + 0.1 * anlik
            onceki = simdi
            cikis_ipucu = "" if yazici else "  (q: cikis)"
            yaz(kare, f"{fps:.0f} FPS  parlaklik={parlaklik:.0f} netlik={netlik:.0f}{cikis_ipucu}", 0)
            for i, (metin, renk) in enumerate(satir_metinleri):
                yaz(kare, metin, i + 1, renk)

            if yazici:
                if w > EN_FAZLA_G or h > EN_FAZLA_Y:
                    oran = min(EN_FAZLA_G / w, EN_FAZLA_Y / h)
                    kare = cv2.resize(kare, (int(w * oran), int(h * oran)), interpolation=cv2.INTER_AREA)
                yazici.yaz(kare)
                continue
            cv2.imshow(pencere, kare)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
            if cv2.getWindowProperty(pencere, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        # MediaPipe modellerini guvenli kapat (executor kapanmis olabilir)
        for lm in (pose_lm, hand_lm):
            if lm:
                try:
                    lm.close()
                except Exception as e:
                    print(f"[denetci] model kapatma hatasi: {e}")
        try:
            cap.release()
        except Exception:
            pass
        if yazici:
            yazici.durum_yaz(BITTI)
            yazici.kapat()
        else:
            cv2.destroyAllWindows()
    return cikis_kodu


def main():
    ap = argparse.ArgumentParser(description="Vücut + el + telefon birleşik denetçi")
    ap.add_argument("--index", type=int, default=0, help="kamera indeksi")
    ap.add_argument("--backend", choices=BACKENDS.keys(), default="dshow")
    ap.add_argument("--ayna", action=argparse.BooleanOptionalAction, default=True,
                    help="görüntüyü ayna gibi çevir (kapatmak için --no-ayna)")
    for ad in ("vucut", "el", "telefon"):
        ap.add_argument(f"--{ad}", action=argparse.BooleanOptionalAction, default=True,
                        help=f"{ad} algılamayı aç/kapat (kapatmak için --no-{ad})")
    # vücut
    ap.add_argument("--vucut-motor", choices=["yolo", "mediapipe"], default="yolo",
                    help="vücut takibi için model ailesi (yolo: GPU, bol kıyafette genelde daha iyi)")
    ap.add_argument("--yolo-pose-model", default="yolo11x-pose.pt",
                    help="YOLO pose modeli (yolo11n-pose / s / m / l / x)")
    ap.add_argument("--vucut-esik", type=float, default=0.5, help="YOLO pose kişi güven eşiği")
    ap.add_argument("--vucut-boyut", type=int, default=640, help="YOLO pose giriş boyutu")
    ap.add_argument("--pose-model", default="pose_landmarker_heavy.task",
                    help="(yalnızca --vucut-motor mediapipe)")
    ap.add_argument("--gorunurluk-esigi", type=float, default=0.5, help="nokta güven eşiği (bunun altı çizilmez)")
    ap.add_argument("--tam-vucut", action="store_true", help="bacak noktalarını da çiz")
    ap.add_argument("--vucut-onay", type=int, default=3)
    ap.add_argument("--vucut-kayip", type=int, default=10)
    # el
    ap.add_argument("--el-guven", type=float, default=0.7)
    ap.add_argument("--el-onay", type=int, default=3)
    ap.add_argument("--el-kayip", type=int, default=5)
    # telefon
    ap.add_argument("--yolo-model", default="yolo11x.pt")
    ap.add_argument("--esik", type=float, default=0.5, help="telefon güven eşiği")
    ap.add_argument("--boyut", type=int, default=960, help="YOLO giriş boyutu")
    ap.add_argument("--yolo-aralik", type=int, default=1,
                    help="YOLO kaç karede bir çalışsın (1 = her kare; yavaşsa 2-3 yap)")
    ap.add_argument("--telefon-onay", type=int, default=30)
    ap.add_argument("--telefon-kayip", type=int, default=2)
    # görüntü kalitesi
    ap.add_argument("--karanlik-esigi", type=float, default=50.0)
    ap.add_argument("--bulanik-esigi", type=float, default=15.0)
    # uygulama icine gomulu calisma (ui/pages/camera_page.py)
    ap.add_argument("--paylasim", default=None,
                    help="pencere acma; kareleri bu adli paylasilan bellege yaz (kare_paylasim.py)")
    ap.add_argument("--olay", action=argparse.BooleanOptionalAction, default=True,
                    help="kamera olaylarini derslik.db'ye yaz (kapatmak icin --no-olay)")
    return calistir(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
