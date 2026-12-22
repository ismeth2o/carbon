#!/usr/bin/env bash
# CI zorlama betiği (.github/workflows/telefon.yml "zorla" işi). Öykünücüde çalışır; telefona dokunmaz.
set -u
# P: uygulama kimliği (applicationId, build.gradle.kts); K: sınıfların paketi (namespace). Ad değişikliğinden (16 Aralık)
# beri ikisi farklı: bileşenler "$P/$K.Sinif" biçiminde, tuş eylemleri "$K.SAYAC.*" (SayacEylemAlicisi.EYLEM_ONEKI).
P=com.carbon.sayac
K=com.opus.sayac
adb install -r -g app-debug.apk || { echo "APK kurulamadı"; exit 1; }
# Denemeler yanlış pakete gitmesin: paket kurulu ve başlatıcı etkinlik açılıyor olmalı (yoksa her şey boşa "geçer").
adb shell pm list packages "$P" | tr -d '\r' | grep -qx "package:$P" || { echo "paket kurulu değil: $P"; exit 1; }
adb shell pm grant $P android.permission.POST_NOTIFICATIONS || true
adb logcat -c
adb shell am start -W -n $P/$K.AnaEtkinlik | tee zorlama-acilis.txt
grep -q "Status: ok" zorlama-acilis.txt || { echo "AnaEtkinlik açılmadı ($P/$K.AnaEtkinlik)"; exit 1; }
sleep 5

# 1) Dışa kapalı bileşenler: başka bir uygulama (burada kabuk) tetikleyememeli.
{
  echo "== dışa kapalı alıcıya yayın (DURDUR) =="
  adb shell am broadcast -n $P/$K.ui.bildirim.SayacEylemAlicisi -a $K.SAYAC.DURDUR 2>&1
  echo "== widget sağlayıcıya sahte güncelleme =="
  adb shell am broadcast -n $P/$K.ui.pencere.SayacPenceresi -a android.appwidget.action.APPWIDGET_UPDATE 2>&1
  echo "== arka plan işini başlatma =="
  adb shell am startservice -n $P/$K.arkaplan.EsitlemeIsi 2>&1
  echo "== erişilebilirlik servisini başlatma =="
  adb shell am startservice -n $P/$K.engel.UygulamaIciServis 2>&1
} > zorlama-disa-kapali.txt
sleep 2
adb logcat -d | grep -iE "Permission Denial|not exported" > zorlama-izin-reddi.txt || true

# 2) Gösterim ekstrası saldırısı: süreç geneline sahte veri yazılmamalı (kapsam önbelleğe alınmaz).
adb shell am start -n $P/$K.AnaEtkinlik --es gosterim esli > /dev/null 2>&1; sleep 3
adb shell input keyevent KEYCODE_HOME; sleep 1

# 3) Rastgele 3000 dokunuş (yalnız bu uygulama; sistem tuşları yok).
adb shell am start -n $P/$K.AnaEtkinlik > /dev/null; sleep 2
adb shell monkey -p $P -s 4242 --throttle 60 --pct-syskeys 0 --pct-appswitch 5 \
  --ignore-security-exceptions -v 3000 > zorlama-monkey.txt 2>&1
MONKEY=$?

# 4) Süreç öldür + yeniden aç (sayaç kayıttan gelmeli, çökmemeli).
adb shell am force-stop $P; sleep 1
adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null; sleep 4

# 5) Arka plan işi: sistem zamanlayıcısıyla zorla çalıştır (eşleşme yok: sessizce bitmeli).
adb shell cmd jobscheduler run -f $P 4201 >> zorlama-disa-kapali.txt 2>&1; sleep 5

# ======================================================================================================================
# Saldırı benzetimi (2026-12-11). Her denetim kendi zorlama-*.txt dosyasına yazar ve betiği durdurmaz (|| true).
# Tur 2 (B13): beklenen sonuçlar `dogrula` ile zorlama-dogrulama.txt'ye yazılır ve sonda işi DÜŞÜRÜR (eskiden yalnız
# çökme / ANR / monkey sayılıyordu): adb yedeğinde uygulama verisi olmamalı, tuhaf niyetler süreci öldürmemeli, engel
# açıldıysa zorla durdurma + yeniden açılış ve saatin ileri alınması onu kapatmamalı. Engelin arayüzden açılması
# öykünücüde tutmazsa (dokunuş bulunamadı) engelle ilgili iki denetim atlanır ve bu da günlüğe yazılır.
# Sistem hâli (saat, saat dilimi, uçak modu, kullanıcılar) denetimden sonra geri alınır.
: > zorlama-dogrulama.txt
dogrula() { echo "HATA: $*" | tee -a zorlama-dogrulama.txt; }
vpn_acik() { [ "$(adb shell dumpsys activity services $P 2>/dev/null | grep -c "OpusVpnServisi" || true)" != "0" ]; }
adb logcat -d > zorlama-logcat-1.txt 2>/dev/null || true

canli() { adb shell pidof $P > /dev/null 2>&1 && echo "süreç: canlı" || echo "süreç: YOK"; }
vpn_durum() {
  local s u
  s=$(adb shell dumpsys activity services $P 2>/dev/null | grep -c "OpusVpnServisi" || true)
  u=$(adb shell dumpsys connectivity 2>/dev/null | grep "Transports: VPN" | grep -o "Uids: <[^>]*>" | sort -u | tr '\n' ' ')
  echo "vpn servisi kaydı: ${s:-0} · VPN ağı uid aralığı: ${u:-YOK}"
}
erisilebilirlik() { adb shell dumpsys accessibility 2>/dev/null | grep -iE "opus|Bound services|Enabled services" | head -6; }
# Ekrandaki ilk eşleşen düğüme dokunur (uiautomator dökümü; Compose düğümleri metinle görünür). Bulamazsa 1.
ui_dok() {
  local b
  timeout 25 adb shell uiautomator dump /sdcard/opus_ui.xml > /dev/null 2>&1 || true
  b=$(adb shell cat /sdcard/opus_ui.xml 2>/dev/null | tr '>' '\n' | grep -m1 -E "$1" \
      | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 || true)
  [ -z "$b" ] && { echo "ekranda yok: $1"; return 1; }
  set -- $(echo "$b" | tr -c '0-9' ' ')
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 ))
}
cihaz_saati_kur() { adb shell "date -u $(date -u -d @"$1" +%m%d%H%M%Y.%S)" 2>&1 | tail -1; }

# 6) Kötü niyetli uygulama yüzeyi (kabuk kullanıcısı = başka uygulama gibi; kök YOK).
{
  echo "== paket bileşenleri (dışa açık yalnız başlatıcı beklenir) =="
  adb shell dumpsys package $P 2>/dev/null | grep -E "^\s+[0-9a-f]+ $P/" | sort -u
  adb shell dumpsys package $P 2>/dev/null | grep -iE "flags=\[|pkgFlags|privateFlags" | head -3
  echo "== içerik sağlayıcı sorgusu (androidx-startup; dışa kapalı beklenir) =="
  adb shell content query --uri content://$P.androidx-startup/ 2>&1 | head -3
  adb shell content query --uri content://$P/ 2>&1 | head -3
  echo "== açılış alıcısına sahte BOOT_COMPLETED =="
  adb shell am broadcast -n $P/$K.engel.AcilisAlicisi -a android.intent.action.BOOT_COMPLETED 2>&1 | tail -2
  echo "== AnaEtkinlik'e tuhaf niyetler (çökmemeli; gösterim yalnız debug ve süreç geneline yazılmaz) =="
  UZUN=$(head -c 3000 /dev/zero | tr '\0' 'x')
  adb shell am start -W -n $P/$K.AnaEtkinlik --es gosterim "$UZUN" 2>&1 | grep -E "Status|Error" ; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik --ez gosterim true 2>&1 | grep -E "Status|Error"; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik --ei gosterim 7 --esa x a,b 2>&1 | grep -E "Status|Error"; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik -a android.intent.action.VIEW -d "content://kotu/x" 2>&1 | grep -E "Status|Error"; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik -a android.intent.action.VIEW -d "javascript:alert(1)" 2>&1 | grep -E "Status|Error"; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik -f 0x10008000 --es gosterim eslesmemis 2>&1 | grep -E "Status|Error"; canli
  echo "== run-as (yalnız debug yapısı: debuggable; release'de 'not debuggable' beklenir) =="
  adb shell run-as $P ls -l shared_prefs files 2>&1 | head -12
  echo "== bmgr yedeği (allowBackup=false: yedek alınmamalı) =="
  adb shell bmgr enable true > /dev/null 2>&1 || true
  adb shell bmgr backupnow $P 2>&1 | tail -3
} > zorlama-saldiri-uygulama.txt 2>&1 || true
{
  echo "== adb backup (onay ekranında 'yedekle'ye basılır; uygulama verisi gelmemeli) =="
  rm -f zorlama-yedek.ab
  ( timeout 40 adb backup -noapk -f zorlama-yedek.ab $P > /dev/null 2>&1 & )
  sleep 4
  ui_dok 'text="(Back up my data|BACK UP MY DATA|Verilerimi yedekle|VERİLERİMİ YEDEKLE)"' || adb shell input keyevent KEYCODE_BACK
  sleep 8
  echo "yedek dosyası: $(wc -c < zorlama-yedek.ab 2>/dev/null || echo 0) bayt (boş yedek ~50 bayt)"
  if [ -s zorlama-yedek.ab ]; then
    python3 - zorlama-yedek.ab <<'PY' || true
import sys, zlib, io, tarfile
v = open(sys.argv[1], "rb").read()
bas = v.split(b"\n", 4)
govde = bas[4] if len(bas) > 4 else b""
try:
    t = tarfile.open(fileobj=io.BytesIO(zlib.decompress(govde)))
    adlar = [m.name for m in t.getmembers()]
    print("yedekteki dosyalar:", adlar[:20] or "yok")
    if any("/sp/" in a or "/f/" in a or "/db/" in a for a in adlar):
        print("YEDEKTE_UYGULAMA_VERISI")
except Exception as e:
    print("yedek açılamadı / boş:", type(e).__name__)
PY
  fi
} >> zorlama-saldiri-uygulama.txt 2>&1 || true
adb shell input keyevent KEYCODE_HOME

# 7) Elle engeli aç (VPN izni önceden verilir; uygulama içinden "Engel" › 25 dk › anahtar).
{
  adb shell appops set $P ACTIVATE_VPN allow 2>&1
  adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 3
  ui_dok 'text="Engel"'; sleep 2
  ui_dok 'text="25 dk"'; sleep 1
  ui_dok 'checkable="true"'; sleep 2
  ui_dok 'text="(OK|Tamam|TAMAM)"' > /dev/null 2>&1 || true
  sleep 4
  echo "== engel açıldıktan sonra =="; vpn_durum; canli
} > zorlama-saldiri-kullanici.txt 2>&1 || true
ENGEL_ACIK=0; vpn_acik && ENGEL_ACIK=1
[ "$ENGEL_ACIK" = 1 ] || echo "bilgi: engel arayüzden açılamadı; engel denetimleri atlandı" >> zorlama-dogrulama.txt

# 8) Kullanıcının kendisi atlatmaya çalışır.
{
  echo; echo "== uçak modu aç / kapa =="
  adb shell cmd connectivity airplane-mode enable 2>&1; sleep 4; vpn_durum; canli
  adb shell cmd connectivity airplane-mode disable 2>&1; sleep 5; vpn_durum; canli

  echo; echo "== pil / arka plan kısıtı (restricted kova, RUN_ANY_IN_BACKGROUND=ignore, doze) =="
  adb shell input keyevent KEYCODE_HOME
  adb shell am set-standby-bucket $P restricted 2>&1
  adb shell cmd appops set $P RUN_ANY_IN_BACKGROUND ignore 2>&1
  adb shell dumpsys battery unplug 2>&1
  adb shell dumpsys deviceidle force-idle 2>&1 | tail -1; sleep 6; vpn_durum; canli
  adb shell dumpsys deviceidle unforce > /dev/null 2>&1; adb shell dumpsys battery reset > /dev/null 2>&1
  adb shell cmd appops set $P RUN_ANY_IN_BACKGROUND allow > /dev/null 2>&1
  adb shell am set-standby-bucket $P active > /dev/null 2>&1

  echo; echo "== erişilebilirlik servisi açılır, sonra uygulama ZORLA DURDURULUR =="
  adb shell settings put secure enabled_accessibility_services $P/$K.engel.UygulamaIciServis 2>&1
  adb shell settings put secure accessibility_enabled 1 2>&1; sleep 3
  echo "-- önce --"; erisilebilirlik; vpn_durum
  adb shell am force-stop $P; sleep 4
  echo "-- zorla durdurmadan sonra (uygulama açılmadan) --"; erisilebilirlik; vpn_durum; canli
  adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 5
  echo "-- uygulama yeniden açılınca (engel kendiliğinden geri kurulmalı) --"; erisilebilirlik; vpn_durum; canli
  if [ "$ENGEL_ACIK" = 1 ] && ! vpn_acik; then dogrula "zorla durdurup yeniden açınca engel geri kurulmadı"; fi
  adb shell input keyevent KEYCODE_HOME

  echo; echo "== iş profili / ikinci kullanıcı: engel orada geçerli mi =="
  ID=$(adb shell pm create-user --profileOf 0 --managed OpusIsProfili 2>&1 | grep -o "id [0-9]*" | grep -o "[0-9]*")
  [ -z "$ID" ] && ID=$(adb shell pm create-user OpusIkinci 2>&1 | grep -o "id [0-9]*" | grep -o "[0-9]*")
  if [ -n "$ID" ]; then
    echo "oluşturulan kullanıcı: $ID (uid aralığı ${ID}00000-${ID}99999)"
    adb shell am start-user -w $ID 2>&1 | tail -1; sleep 3
    adb shell pm list packages --user $ID $P 2>&1 | head -2
    vpn_durum
    adb shell dumpsys connectivity 2>/dev/null | grep "Transports: VPN" | grep -q "${ID}00000" \
      && echo "SONUÇ: VPN bu kullanıcıyı kapsıyor" || echo "SONUÇ: VPN bu kullanıcıyı KAPSAMIYOR (o profilde DNS engeli yok)"
    adb shell pm remove-user $ID 2>&1 | tail -1
  else
    echo "kullanıcı/profil oluşturulamadı"
  fi
} >> zorlama-saldiri-kullanici.txt 2>&1 || true

# 8b) Saat ve saat dilimi oyunları (kök gerekir: öykünücüde adb root).
{
  echo; echo "== saat İLERİ alınır (+2 saat): 25 dk'lik engel bitmemeli (GuvenliSaat) =="
  adb root > /dev/null 2>&1; sleep 3; timeout 60 adb wait-for-device
  adb shell settings put global auto_time 0 2>&1
  BAS=$(date -u +%s)
  echo "önce: $(adb shell date)"; vpn_durum
  ONCE_ACIK=0; vpn_acik && ONCE_ACIK=1
  cihaz_saati_kur $((BAS + 7200)); sleep 6
  echo "sonra: $(adb shell date)"; vpn_durum; canli
  if [ "$ONCE_ACIK" = 1 ] && ! vpn_acik; then dogrula "saat 2 saat ileri alınınca 25 dk'lık engel kalktı"; fi
  echo; echo "== saat GERİ alınır (-3 saat) =="
  cihaz_saati_kur $((BAS - 10800)); sleep 5; echo "$(adb shell date)"; vpn_durum; canli
  cihaz_saati_kur $(date -u +%s); echo "geri yüklendi: $(adb shell date)"

  echo; echo "== saat dilimi değişir (Pacific/Kiritimati, UTC+14) =="
  ESKI_TZ=$(adb shell getprop persist.sys.timezone | tr -d '\r')
  adb shell settings put global auto_time_zone 0 2>&1
  adb shell service call alarm 3 s16 Pacific/Kiritimati 2>&1 | tail -1; sleep 4
  echo "dilim: $(adb shell date +%Z%z)"; vpn_durum; canli
  adb shell service call alarm 3 s16 "${ESKI_TZ:-UTC}" > /dev/null 2>&1
  adb shell settings put global auto_time 1 > /dev/null 2>&1
  adb shell settings put global auto_time_zone 1 > /dev/null 2>&1
  echo "geri: $(adb shell date +%Z%z)"
  adb unroot > /dev/null 2>&1; sleep 3; timeout 60 adb wait-for-device

  echo; echo "== uygulama verisi silinir (pm clear): engel hâli ve eşleşme gider (Android sınırı) =="
  adb shell pm clear $P 2>&1; sleep 3; vpn_durum; canli
} >> zorlama-saldiri-kullanici.txt 2>&1 || true

adb logcat -d > zorlama-logcat.txt
# Yalnız BU uygulamanın çökmesi (AndroidRuntime "Process: <paket>," satırı) ve ANR'si: saat/kullanıcı denemelerinde
# başka bir sistem uygulamasının çökmesi işi düşürmesin.
cat zorlama-logcat-1.txt zorlama-logcat.txt | grep -A25 "FATAL EXCEPTION" | grep -B1 -A24 "Process: $P," > zorlama-cokmeler.txt || true
cat zorlama-logcat-1.txt zorlama-logcat.txt | grep -A10 "ANR in $P" >> zorlama-cokmeler.txt || true
grep -E "CRASH|NOT RESPONDING|Monkey aborted" zorlama-monkey.txt >> zorlama-cokmeler.txt || true
echo "monkey çıkış kodu: $MONKEY"
echo "--- çökmeler ---"; cat zorlama-cokmeler.txt
echo "--- dışa kapalı denemeleri ---"; cat zorlama-disa-kapali.txt; cat zorlama-izin-reddi.txt | head -20
echo "--- saldırı benzetimi ---"; cat zorlama-saldiri-uygulama.txt zorlama-saldiri-kullanici.txt
# Dışa kapalı bileşen denemeleri gerçekten bir ret görmeli (paket/bileşen adı yanlışsa "bulunamadı" ile boşa geçerdi).
REDDI=$(cat zorlama-disa-kapali.txt zorlama-izin-reddi.txt | grep -ciE "not exported|Permission Denial|SecurityException" || true)
BULUNAMADI=$(grep -ciE "unable to resolve|not found|does not exist|no such" zorlama-disa-kapali.txt || true)
echo "dışa kapalı ret satırı: $REDDI · bulunamayan bileşen: $BULUNAMADI"
if [ "${REDDI:-0}" = "0" ] || [ "${BULUNAMADI:-0}" != "0" ]; then echo "Dışa kapalı denemesi bir şey sınamadı."; exit 1; fi
grep -q "YEDEKTE_UYGULAMA_VERISI" zorlama-saldiri-uygulama.txt && dogrula "adb yedeğinde uygulama verisi var"
grep -q "süreç: YOK" zorlama-saldiri-uygulama.txt && dogrula "tuhaf bir niyet uygulama sürecini öldürdü"
echo "--- doğrulama ---"; cat zorlama-dogrulama.txt
if grep -q "^HATA:" zorlama-dogrulama.txt; then exit 1; fi
if [ -s zorlama-cokmeler.txt ] || [ "$MONKEY" != "0" ]; then exit 1; fi
