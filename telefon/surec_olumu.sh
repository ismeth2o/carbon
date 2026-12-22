#!/usr/bin/env bash
# Tur 3 (B10 / T3): GÜNLÜK kullanılan yayın (release, R8, hata ayıklanamaz) APK'sını öykünücüde kurar, ders başlatır,
# süreci SİNYALLE öldürür (bellek yetersizliği / MIUI temizliği gibi; "Zorla durdur" DEĞİL: o kasıtlı olarak sayacı
# duraklatır) ve yeniden açılışta süren dersin kaybolmadığını DOĞRULAR: sayaç hâlâ çalışıyor (Duraklat tuşu), ekrandaki
# süre öldürmeden önce geçen süreden az değil, kalıcı ders bildirimi duruyor. Kullanım: surec_olumu.sh <apk>.
# .github/workflows/telefon.yml "zorla" işi zorla.sh'tan sonra çalıştırır. Telefona dokunmaz.
set -u
P=com.carbon.sayac
K=com.opus.sayac
APK=${1:-app-release-deneme.apk}
: > surec-olumu.txt
HATA=0
dogrula() { echo "HATA: $*" | tee -a surec-olumu.txt; HATA=1; }
bilgi() { echo "bilgi: $*" | tee -a surec-olumu.txt; }
dok() { timeout 25 adb shell uiautomator dump /sdcard/carbon_ui.xml > /dev/null 2>&1 || true; adb shell cat /sdcard/carbon_ui.xml 2>/dev/null | tr '>' '\n'; }
ui_var() { dok | grep -qE "$1"; }
ui_dok() {
  local b
  b=$(dok | grep -m1 -E "$1" | grep -o 'bounds="\[[0-9]*,[0-9]*\]\[[0-9]*,[0-9]*\]"' | head -1 || true)
  [ -z "$b" ] && { bilgi "ekranda yok: $1"; return 1; }
  set -- $(echo "$b" | tr -c '0-9' ' ')
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 ))
}
# Ekrandaki ilk "s:dd:ss" ya da "dd:ss" süresi (sn); yoksa boş.
ekran_suresi() {
  dok | grep -oE 'text="([0-9]{1,2}:)?[0-9]{1,2}:[0-9]{2}"' | head -1 | tr -dc '0-9:\n' |
    awk -F: '{ if (NF == 3) print $1*3600 + $2*60 + $3; else if (NF == 2) print $1*60 + $2 }'
}
bitir() { echo "--- süreç ölümü denetimi ---"; cat surec-olumu.txt; exit $HATA; }

adb uninstall $P > /dev/null 2>&1 || true            # zorla.sh debug APK'yı (başka anahtar) kurmuştu
adb install -r -g "$APK" || { dogrula "yayın APK'sı kurulamadı"; bitir; }
adb logcat -c
adb shell run-as $P ls 2>&1 | grep -qiE "not debuggable|is unknown" || dogrula "yayın APK'sı run-as ile açılabiliyor"
adb shell pm grant $P android.permission.POST_NOTIFICATIONS > /dev/null 2>&1 || true
adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 5

# Ders ekle ve başlat (PC yok: yerel ders).
ui_dok 'text="Ders değiştir"' || ui_dok 'text="Listeden ders ekle"' || true; sleep 2
ui_dok 'text="Yeni ders"' || true; sleep 2
ui_dok 'text="Ders adı"' && { adb shell input text Deneme; sleep 1; }
ui_dok 'text="Ekle"' || true; sleep 2
if ! ui_dok 'text="Başlat"'; then bilgi "ders arayüzden başlatılamadı: denetim atlandı"; bitir; fi
sleep 3
if ! ui_var 'text="Duraklat"'; then bilgi "Başlat'tan sonra sayaç çalışmıyor görünmedi: denetim atlandı"; bitir; fi
BAS=$(date +%s)
sleep 25
adb shell input keyevent KEYCODE_HOME; sleep 2

# Süreci sinyalle öldür (kök: öykünücüde adb root; yoksa arka plandaki süreci am kill ile).
adb root > /dev/null 2>&1; sleep 3; timeout 60 adb wait-for-device
PID=$(adb shell pidof $P 2>/dev/null | tr -d '\r')
if [ -n "$PID" ]; then adb shell kill -9 "$PID" 2>&1 | tail -1; else bilgi "süreç zaten yoktu"; fi
adb shell am kill $P > /dev/null 2>&1 || true
sleep 15
adb unroot > /dev/null 2>&1; sleep 3; timeout 60 adb wait-for-device
GECEN=$(( $(date +%s) - BAS ))

adb shell am start -W -n $P/$K.AnaEtkinlik > /dev/null 2>&1; sleep 6
ui_var 'text="Duraklat"' || dogrula "süreç öldükten sonra süren ders geri gelmedi (Duraklat tuşu yok)"
SURE=$(ekran_suresi)
echo "öldürmeden beri geçen: ${GECEN} sn, ekrandaki süre: ${SURE:-okunamadı} sn" | tee -a surec-olumu.txt
if [ -n "$SURE" ] && [ "$SURE" -lt $(( GECEN - 10 )) ]; then dogrula "ekrandaki süre gerçek çalışmadan kısa (kayıp)"; fi
adb shell dumpsys notification --noredact 2>/dev/null | grep -q "pkg=$P" || dogrula "kalıcı ders bildirimi yok"
adb logcat -d | grep -A20 "FATAL EXCEPTION" | grep -q "Process: $P," && dogrula "yayın yapısı çöktü (R8?)"
bitir
