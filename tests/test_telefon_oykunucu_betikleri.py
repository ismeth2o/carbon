"""Öykünücü deneme betiklerinin ekran okuması (telefon/oykunucu_ortak.sh), sahte bir `adb` ile gerçekten çalıştırılarak.
22 Aralık'ta bulunan kusur: başarısız dökümde önceki ekran okunuyor, düğme bulunamayınca denetim sessizce atlanıyordu."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
ORTAK = KOK / "telefon" / "oykunucu_ortak.sh"
BETIKLER = ("zorla.sh", "surec_olumu.sh", "erisim_deneme.sh")
pytestmark = pytest.mark.skipif(not ORTAK.exists(), reason="kurulu kopyada telefon klasörü yok")


def _bash():
    if os.name != "nt":
        return shutil.which("bash")
    yol = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "bin" / "bash.exe"
    return str(yol) if yol.exists() else None      # PATH'teki bash WSL olabilir


SAHTE_ADB = r'''
P=com.carbon.sayac
sleep() { :; }
timeout() { shift; "$@"; }
adb() {
  case "$*" in
    *"input tap"*) echo "DOKUNDU $4 $5" ;;
    *uiautomator*) echo x >> sayac; [ "$(wc -l < sayac)" -gt "${BOS:-0}" ] && printf '%s' "$EKRAN" ;;
  esac
  return 0
}
'''
DUGUM = '<node text="{}" package="{}" bounds="[{},100][{},200]" />'


def _kos(tmp_path, komut, ekran="", bos=0):
    if not _bash():
        pytest.skip("bash yok")
    (tmp_path / "ortak.sh").write_bytes(ORTAK.read_bytes().replace(b"\r\n", b"\n"))
    (tmp_path / "dene.sh").write_bytes((SAHTE_ADB + ". ./ortak.sh\n" + komut + "\n").encode("utf-8"))
    r = subprocess.run([_bash(), "dene.sh"], cwd=tmp_path, capture_output=True, timeout=60,
                       env={**os.environ, "EKRAN": ekran, "BOS": str(bos), "LC_ALL": "C.UTF-8"})
    return r.returncode, r.stdout.decode("utf-8", "replace")


def test_bos_dokumde_yeniden_dener_ve_dugmenin_ortasina_dokunur(tmp_path):
    kod, cikti = _kos(tmp_path, "ui_dok 'text=\"Ekle\"'", DUGUM.format("Ekle", "com.carbon.sayac", 100, 300), bos=3)
    assert kod == 0 and "DOKUNDU 200 150" in cikti


def test_ekran_hic_okunamazsa_ve_dugme_yoksa_basarisiz_doner(tmp_path):
    kod, cikti = _kos(tmp_path, "ui_dok 'text=\"Ekle\"'")
    assert kod == 1 and "ekranda yok" in cikti and "DOKUNDU" not in cikti


def test_baska_uygulamanin_dugumu_karismaz_tire_ile_her_paket_aranir(tmp_path):
    ekran = DUGUM.format("11:44", "com.android.systemui", 0, 20) + DUGUM.format("00:34", "com.carbon.sayac", 40, 60)
    _, cikti = _kos(tmp_path, "ekran_bul 'text=\"[0-9:]+\"'; echo ---; ekran_bul 'text=\"[0-9:]+\"' -", ekran)
    yalniz, hepsi = cikti.split("---")
    assert "00:34" in yalniz and "11:44" not in yalniz and "11:44" in hepsi


@pytest.mark.parametrize("ad", BETIKLER)
def test_betikler_ortak_okumayi_kullanir_ve_denetimi_sessizce_atlamaz(ad):
    metin = (KOK / "telefon" / ad).read_text(encoding="utf-8")
    assert "/oykunucu_ortak.sh" in metin and "uiautomator dump /" not in metin and "ui_dok()" not in metin
    assert "denetim atlandı" not in metin and "denetimleri atlandı" not in metin


def test_is_akisi_ortak_dosyayi_da_ceker():
    metin = (KOK / ".github" / "workflows" / "telefon.yml").read_text(encoding="utf-8")
    assert metin.count("telefon/oykunucu_ortak.sh") == 2       # zorla + erisim
