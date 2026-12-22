#!/usr/bin/env bash
# Öykünücü denemelerinin (zorla.sh, surec_olumu.sh, erisim_deneme.sh) ortak ekran okuma / dokunma işlevleri. `. ` ile
# yüklenir; önce P (uygulama kimliği) tanımlı olmalı. Telefona dokunmaz.
# Neden ayrı: eski döküm başarısız olunca önceki ekranın dosyası okunuyor, açık pencerenin (AlertDialog) arkasındaki
# sayfa dökülüyordu; düğme "ekranda yok" sanılıp denetimler sessizce atlanıyordu (22 Aralık).
EKRAN_DOSYASI=/sdcard/carbon_ekran.xml

# Ekranın düğümleri, satır başına bir. Eski dosya önce silinir; boş dökümde yeniden denenir; `--windows` öndeki pencereyi
# de verir (bilmeyen sürümde düz döküm). Okunamazsa 1.
ekran_dok() {
  local i secenek x
  for i in 1 2 3 4; do
    for secenek in "--windows" ""; do
      x=$(timeout 25 adb shell "rm -f $EKRAN_DOSYASI; uiautomator dump $secenek $EKRAN_DOSYASI > /dev/null 2>&1; cat $EKRAN_DOSYASI 2>/dev/null")
      case "$x" in *"<node"*) printf '%s\n' "$x" | tr '>' '\n'; return 0 ;; esac
    done
    sleep 1
  done
  return 1
}
# Desene uyan düğümler. İkinci değer: paket (varsayılan bu uygulama; durum çubuğundaki saat gibi başka pencereler
# karışmasın), "-" her paket (sistem kutuları, YouTube).
ekran_bul() {
  if [ "${2:-$P}" = "-" ]; then ekran_dok | grep -E "$1"; else ekran_dok | grep -F "package=\"${2:-$P}\"" | grep -E "$1"; fi
}
ui_var() { [ -n "$(ekran_bul "$@")" ]; }
# Desene uyan ilk düğüme dokunur; 3 denemede çıkmazsa 1.
ui_dok() {
  local b i
  for i in 1 2 3; do
    b=$(ekran_bul "$@" | head -1 | grep -oE 'bounds="\[[0-9]+,[0-9]+\]\[[0-9]+,[0-9]+\]"')
    [ -n "$b" ] && break
    sleep 1
  done
  [ -z "$b" ] && { echo "ekranda yok: $1"; return 1; }
  set -- $(echo "$b" | tr -c '0-9' ' ')
  adb shell input tap $(( ($1 + $3) / 2 )) $(( ($2 + $4) / 2 ))
}
# Engelin VPN servisi gerçekten çalışıyor mu (servis kaydı; başka satırda geçen ad sayılmaz).
vpn_servisi_acik() { adb shell dumpsys activity services "$P" 2>/dev/null | grep -q "ServiceRecord.*OpusVpnServisi"; }
# Yayın APK'sının adb yedeği: uygulama verisi varsa 0. Geliştirici (debuggable) yapısında Android buna allowBackup=false
# iken de izin verir (Android 12+), bu yüzden yalnız yayın yapısında sınanır.
yedekte_veri_var() {
  local dosya=${1:-zorlama-yedek.ab}
  rm -f "$dosya"
  ( timeout 40 adb backup -noapk -f "$dosya" "$P" > /dev/null 2>&1 & )
  sleep 4
  ui_dok 'text="(Back up my data|BACK UP MY DATA|Verilerimi yedekle|VERİLERİMİ YEDEKLE)"' - || return 2
  sleep 8
  python3 - "$dosya" <<'PY'
import io, sys, tarfile, zlib
v = open(sys.argv[1], "rb").read().split(b"\n", 4)
if len(v) < 5:
    print("yedek dosyası oluşmadı"); sys.exit(2)
adlar = [m.name for m in tarfile.open(fileobj=io.BytesIO(zlib.decompress(v[4]))).getmembers()]
print("yedekteki dosyalar:", adlar[:20] or "yok")
sys.exit(0 if any(p in a for a in adlar for p in ("/sp/", "/f/", "/db/", "/r/")) else 1)
PY
}
