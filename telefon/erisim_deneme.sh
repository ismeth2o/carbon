#!/usr/bin/env bash
# Erişilebilirlik servisi (UygulamaIciServis) + YouTube Shorts denemesi (.github/workflows/telefon.yml "erisim" işi).
# Öykünücüde çalışır: APK kurulur, servis açılır, elle engel açılır, YouTube'da Shorts açılır; servis bağlı mı,
# çöktü mü, ANR var mı, hepsi iş günlüğüne yazılır. Not: `uiautomator dump` UiAutomation bağlar ve bağlıyken öteki
# erişilebilirlik servislerini askıya alır; bu yüzden Shorts açıkken dökümden ÖNCE servis durumu okunur.
set -u
# P: uygulama kimliği (applicationId); K: sınıfların paketi (namespace). Ad değişikliğinden (16 Aralık) beri farklı.
P=com.carbon.sayac
K=com.opus.sayac
S=$P/$K.engel.UygulamaIciServis
YT=com.google.android.youtube

bolum() { echo; echo "==================== $* ===================="; }
canli() { adb shell pidof $P > /dev/null 2>&1 && echo "süreç: canlı (pid $(adb shell pidof $P | tr -d '\r'))" || echo "süreç: YOK"; }
erisim() {
  adb shell dumpsys accessibility 2>/dev/null \
    | grep -iE "Bound services|Enabled services|Binding services|Crashed services|opus|isAccessibilityEnabled" | head -12
}
odak() {
  adb shell dumpsys activity activities 2>/dev/null | grep -m1 -E "topResumedActivity|mResumedActivity" | tr -s ' '
  adb shell dumpsys window 2>/dev/null | grep -m1 "mCurrentFocus" | tr -s ' '
}
# Ekranı kapatan sistem iletişim kutuları: "... isn't responding" (Bekle), bildirim izni (İzin verme),
# Chrome karşılama ekranı (koşul kabulü YOK: geri tuşu).
engelleri_gec() {
  local i x
  for i in 1 2 3; do
    timeout 25 adb shell uiautomator dump /sdcard/opus_ui.xml > /dev/null 2>&1 || return 0
    x=$(adb shell cat /sdcard/opus_ui.xml 2>/dev/null)
    if echo "$x" | grep -q 'aerr_wait'; then
      echo "(ANR kutusu: $(echo "$x" | grep -o 'text="[^"]*responding"' | head -1) -> Bekle)"
      ui_dok 'resource-id="android:id/aerr_wait"' > /dev/null; sleep 3
    elif echo "$x" | grep -q 'permission_deny_button'; then
      echo "(izin kutusu -> İzin verme)"; ui_dok 'resource-id="com.android.permissioncontroller:id/permission_deny_button"' > /dev/null; sleep 2
    elif echo "$x" | grep -q 'com.android.chrome:id/fre_'; then
      echo "(Chrome karşılama ekranı -> geri)"; adb shell input keyevent KEYCODE_BACK; sleep 2
    else
      return 0
    fi
  done
}
ui_dok() {
  local b
  timeout 25 adb shell uiautomator dump /sdcard/opus_ui.xml > /dev/null 2>&1 || true
  b=$(adb shell cat /sdcard/opus_ui.xml 2>/dev/null | tr '>' '\n' | grep -m1 -E "$1" \
      | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 || true)
  [ -z "$b" ] && { echo "ekranda yok: $1"; return 1; }
  set -- $(echo "$b" | tr -c '0-9' ' ')
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 ))
}
# Ekrandaki metinler / kimlikler (son ui_dok ya da yeni döküm).
ui_metin() {
  timeout 25 adb shell uiautomator dump /sdcard/opus_ui.xml > /dev/null 2>&1 || { echo "(ui dökümü alınamadı)"; return; }
  adb shell cat /sdcard/opus_ui.xml 2>/dev/null | tr '>' '\n' \
    | grep -oE '(text|content-desc|resource-id)="[^"]+"|checked="true"' | grep -v '=""' | head -70 | tr '\n' ' '
  echo
}
engel_hali() {
  echo "-- opus_engel tercihleri (run-as) --"
  adb shell run-as $P cat shared_prefs/opus_engel.xml 2>&1 | head -20
}

adb logcat -G 16M > /dev/null 2>&1 || true
# Açılış yatışsın (ilk denemede Pixel Launcher ANR kutusu ekranı kapattı).
timeout 120 adb shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 2; done'
sleep 30
engelleri_gec
adb logcat -c

bolum "1) APK kur"
adb install -r -g app-debug.apk || { echo "APK kurulamadı"; exit 1; }
adb shell pm list packages "$P" | tr -d '\r' | grep -qx "package:$P" || { echo "paket kurulu değil: $P"; exit 1; }
adb shell pm grant $P android.permission.POST_NOTIFICATIONS || true
adb shell appops set $P ACTIVATE_VPN allow
adb shell pm grant $YT android.permission.POST_NOTIFICATIONS 2>&1 || true
echo "YouTube: $(adb shell pm list packages $YT | tr -d '\r') · $(adb shell dumpsys package $YT | grep -m1 versionName | tr -d ' \r')"
adb shell wm size
BOY=$(adb shell wm size | grep -o "[0-9]*x[0-9]*" | tail -1); W=${BOY%x*}; H=${BOY#*x}; W=${W:-1080}; H=${H:-1920}
yukari() { adb shell input swipe $((W/2)) $((H*3/4)) $((W/2)) $((H/4)) ${1:-200}; }
asagi() { adb shell input swipe $((W/2)) $((H/4)) $((W/2)) $((H*3/4)) ${1:-200}; }

bolum "2) Elle engeli aç (Engel › 25 dk › anahtar)"
adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 5
engelleri_gec
ui_dok 'text="Engel"'; sleep 3
echo "-- Engel sayfası --"; ui_metin
ui_dok 'text="25 dk"'; sleep 1
ui_dok 'checkable="true"'; sleep 3
echo "-- anahtardan sonra --"; ui_metin
ui_dok 'text="(OK|Tamam|TAMAM)"' && sleep 3
if ! adb shell cat /sdcard/opus_ui.xml 2>/dev/null | grep -q 'checkable="true" checked="true"'; then
  # İlk dokunuş VPN izni isteğine gitmiş olabilir (durum VpnIzniYok idi): bir kez daha.
  adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 2
  ui_dok 'checkable="true" checked="false"'; sleep 3
  ui_dok 'text="(OK|Tamam|TAMAM)"' && sleep 3
fi
echo "-- son hâl --"; ui_metin
engel_hali
adb shell dumpsys activity services $P 2>/dev/null | grep -E "ServiceRecord|OpusVpnServisi" | head -4
canli

bolum "3) Erişilebilirlik servisini aç"
adb shell input keyevent KEYCODE_HOME; sleep 1
adb shell settings put secure enabled_accessibility_services $S
adb shell settings put secure accessibility_enabled 1
sleep 6
erisim; canli
# Tur 2 (B13): servis gerçekten etkin listesinde olmalı (yoksa sonraki adımlar boşa "geçer").
adb shell dumpsys accessibility 2>/dev/null | grep -i "Enabled services" | grep -q "UygulamaIciServis" \
  && SERVIS_ETKIN=1 || SERVIS_ETKIN=0
echo "servis etkin: $SERVIS_ETKIN"

bolum "4) YouTube'u aç (normal)"
adb shell monkey -p $YT -c android.intent.category.LAUNCHER 1 > /dev/null 2>&1
sleep 15
engelleri_gec
odak; erisim; canli
echo "-- YouTube ekranı --"; ui_metin
sleep 4; echo "-- döküm sonrası servis --"; erisim
# Karşılama / giriş istemleri varsa geç.
for t in 'text="(Skip|SKIP|Not now|NOT NOW|No thanks|NO THANKS|Dismiss|Got it|GOT IT|Accept all|ACCEPT ALL|Reject all)"'; do
  ui_dok "$t" && sleep 3
done

bolum "5) Shorts sekmesine dokun"
adb logcat -d > erisim-logcat-oncesi.txt 2>/dev/null || true
if ui_dok '(content-desc|text)="Shorts"'; then
  for i in 1 2 3 4 5 6; do sleep 2; echo "[$((i*2)) sn] $(odak | tr -s ' ' | tr '\n' ' ')"; done
  echo "-- Shorts sonrası servis (dökümsüz) --"; erisim; canli
  yukari; sleep 2
  yukari; sleep 4
  odak; erisim; canli
  echo "-- ekran (Shorts kimlikleri reel_* var mı) --"; ui_metin
  sleep 4; erisim
fi

bolum "6) Shorts bağlantıları (am start VIEW)"
for u in "https://www.youtube.com/shorts/jNQXAC9IVRw" "https://www.youtube.com/shorts/dQw4w9WgXcQ" "https://www.youtube.com/shorts"; do
  echo "--- $u ---"
  adb shell am start -W -a android.intent.action.VIEW -d "$u" $YT 2>&1 | grep -E "Status|Activity|Error"
  sleep 1; adb shell dumpsys window 2>/dev/null | grep -m1 mCurrentFocus | grep -q chrome && engelleri_gec
  for i in 1 2 3 4 5; do sleep 2; echo "[$((i*2)) sn] $(odak | tr -s ' ' | tr '\n' ' ')"; done
  yukari; sleep 3
  echo "-- servis (dökümsüz) --"; erisim; canli
  echo "-- ekran --"; ui_metin
  sleep 4; erisim
done

bolum "6b) Tarayıcıda Shorts (Chrome adres çubuğu; varsa)"
if adb shell pm path com.android.chrome > /dev/null 2>&1; then
  adb shell am start -W -a android.intent.action.VIEW -d "https://www.youtube.com/shorts/jNQXAC9IVRw" com.android.chrome 2>&1 | grep -E "Status|Error"
  sleep 2; engelleri_gec
  for i in 1 2 3 4; do sleep 2; echo "[$((i*2)) sn] $(odak | tr -s ' ' | tr '\n' ' ')"; done
  echo "-- ekrandaki youtube adresleri (Shorts'tan geri çıkıldıysa /shorts görünmemeli) --"
  ui_metin | grep -oE 'text="[^"]*youtube[^"]*"' | head -3 || true
  erisim; canli
else
  echo "Chrome yok: atlandı"
fi

bolum "7) Pencere olayları yağmuru (YouTube içinde dokunuş / kaydırma)"
adb shell am start -W -a android.intent.action.VIEW -d "https://www.youtube.com/shorts/jNQXAC9IVRw" $YT > /dev/null 2>&1; sleep 3
for i in $(seq 1 15); do
  yukari 150; sleep 0.7
  asagi 150; sleep 0.7
done
sleep 5
odak; erisim; canli
adb shell input keyevent KEYCODE_HOME; sleep 2

bolum "8) Sonuç: dumpsys accessibility (tam, servis ile ilgili kısım)"
adb shell dumpsys accessibility 2>/dev/null | head -60
bolum "8b) Uygulama süreç çıkış nedenleri (ApplicationExitInfo)"
adb shell dumpsys activity exit-info $P 2>/dev/null | grep -E "ApplicationExitInfo|reason=|description=|timestamp=|importance=" | head -30
bolum "8c) Servis kaydı"
adb shell dumpsys activity services $P 2>/dev/null | grep -E "ServiceRecord|intent=|app=|crashCount|restartCount|bindings|ConnectionRecord" | head -20

bolum "9) logcat: çökme / ANR / erişilebilirlik"
adb logcat -d > erisim-logcat.txt 2>/dev/null || true
cat erisim-logcat-oncesi.txt erisim-logcat.txt > erisim-logcat-tum.txt
echo "-- FATAL EXCEPTION ($P) --"
grep -A40 "FATAL EXCEPTION" erisim-logcat-tum.txt | grep -B1 -A39 "Process: $P," | awk '!s[$0]++' | head -120 || true
echo "-- ANR --"
grep -A15 "ANR in $P" erisim-logcat-tum.txt | awk '!s[$0]++' | head -40 || true
echo "-- AccessibilityManagerService / servis --"
grep -E "AccessibilityManager|AccessibilityService|A11y|UygulamaIciServis" erisim-logcat-tum.txt | awk '!s[$0]++' | grep -v "^--" | head -80 || true
echo "-- 'crash' / 'died' / 'Process .* has died' (opus) --"
grep -iE "crash|has died|died|Killing" erisim-logcat-tum.txt | grep -iE "opus|sayac|Accessibility" | awk '!s[$0]++' | head -40 || true
echo "-- AndroidRuntime / opus etiketleri (son 60) --"
grep -E "AndroidRuntime|OpusVpn|EngelMerkezi|com\.opus\.sayac|com\.carbon\.sayac" erisim-logcat-tum.txt | awk '!s[$0]++' | tail -60 || true
echo "-- Toast (servis Shorts'u yakaladıysa uyarı gösterir) --"
grep -E "Toast|NotificationService.*toast" erisim-logcat-tum.txt | grep -iE "opus|sayac|10174" | awk '!s[$0]++' | head -20 || true
echo "-- YouTube çökmesi var mı --"
grep -A3 "FATAL EXCEPTION" erisim-logcat-tum.txt | grep -E "Process: $YT" | head -5 || true

# Tur 2 (B13): beklenen sonuçlar doğrulanır; günlük yalnız bilgi değil. Bu uygulamanın çökmesi / ANR'si ya da
# servisin hiç etkinleşmemesi işi düşürür (YouTube'un kendi davranışı öykünücüye göre değiştiği için sınanmaz).
HATA=0
if grep -A2 "FATAL EXCEPTION" erisim-logcat-tum.txt | grep -q "Process: $P,"; then echo "HATA: uygulama çöktü"; HATA=1; fi
if grep -q "ANR in $P" erisim-logcat-tum.txt; then echo "HATA: uygulama yanıt vermedi (ANR)"; HATA=1; fi
if [ "${SERVIS_ETKIN:-0}" != "1" ]; then echo "HATA: erişilebilirlik servisi etkinleşmedi"; HATA=1; fi
exit $HATA
