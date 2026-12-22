"""Kalite: kamera goruntusunun uygulamaya gomulmesi (kare_paylasim + camera_page + denetci bayraklari).

Gercek kamera, gercek model ya da gercek derslik.db KULLANILMAZ:
- camera_page testlerinde denetci.py yerine sahte bir alt surec (KareYazici ile kare yazan kucuk betik) calisir.
- denetci.py'nin kendisi yalnizca ayri bir Python surecinde ice aktarilir (mediapipe/cv2 test surecine yuklenmez).
"""
import os
import subprocess
import sys
import textwrap
import time
from multiprocessing import shared_memory
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

from takipkamera import kare_paylasim as kp

KOK = Path(__file__).resolve().parents[1]
KAMERA_DIZINI = KOK / "takipkamera"

import importlib.util  # noqa: E402

YALNIZ_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows'a ozgu (paylasimli bellek omru / tasklist)")
CV2_GEREKLI = pytest.mark.skipif(importlib.util.find_spec("cv2") is None,
                                 reason="takipkamera/denetci.py cv2 (opencv) ister; kamera paketi kurulu degil")


# ============================================================================ yardimcilar

def _paylasim_var_mi(ad):
    try:
        s = shared_memory.SharedMemory(name=ad, create=False)
    except FileNotFoundError:
        return False
    s.close()
    return True


SAHTE_DENETCI = textwrap.dedent(r'''
    import sys, threading, time
    sys.path.insert(0, sys.argv[3])
    import numpy as np
    from kare_paylasim import KareYazici, CALISIYOR, BITTI
    ad, kip = sys.argv[1], sys.argv[2]
    if kip == "cok":
        print("HATA: deneme cokmesi", flush=True)
        sys.exit(3)
    y = KareYazici(ad)
    y.durum_yaz(CALISIYOR)
    bitti = threading.Event()
    def bekle():
        try:
            while sys.stdin.buffer.read(1024):
                pass
        except Exception:
            pass
        bitti.set()
    threading.Thread(target=bekle, daemon=True).start()
    n = 0
    boyutlar = [(480, 640), (720, 1280), (240, 320)]
    while True:
        if kip != "inatci" and (y.durdur_istendi() or bitti.is_set()):
            break
        n += 1
        h, w = boyutlar[(n // 5) % 3] if kip == "boyut" else (480, 640)
        y.yaz(np.full((h, w, 3), n % 251, dtype=np.uint8))
        time.sleep(0.01)
    y.durum_yaz(BITTI)
    y.kapat()
    # stdin bekcisi bu noktada EOF almis olmali (Durdur yolu); ana is parcacigi biter
''')


def _bekle(app, kosul, sure=10.0):
    son = time.monotonic() + sure
    while time.monotonic() < son:
        app.processEvents()
        if kosul():
            return True
        time.sleep(0.01)
    app.processEvents()
    return kosul()


@pytest.fixture
def qapp():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def sayfa(qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace
    import ui.pages.camera_page as cp

    betik = tmp_path / "sahte_denetci.py"
    betik.write_text(SAHTE_DENETCI, encoding="utf-8")
    monkeypatch.setattr(cp, "LOG_DOSYASI", str(tmp_path / "denetci_son.log"))   # gercek log'a dokunma
    kip = {"ad": "normal"}

    def sahte_komut(self, paylasim_adi, ek=()):
        return [sys.executable, "-u", str(betik), paylasim_adi, kip["ad"], str(KAMERA_DIZINI)]

    monkeypatch.setattr(cp.CameraPage, "_komut", sahte_komut)
    p = cp.CameraPage(SimpleNamespace())
    p.resize(900, 700)
    p.show()
    p.kip = kip
    yield p
    # test ne olursa olsun arkada surec birakma
    if p._surec is not None and p._surec.poll() is None:
        p._surec.kill()
        p._surec.wait(5)
    p._kaynaklari_birak()


# ============================================================================ kare_paylasim: capraz surec

YAZICI_STRES = textwrap.dedent(r'''
    import sys, time
    sys.path.insert(0, sys.argv[2])
    import numpy as np
    from kare_paylasim import KareYazici
    y = KareYazici(sys.argv[1])
    boyutlar = [(1080, 1920), (720, 1280), (480, 640), (17, 33)]
    son = time.monotonic() + float(sys.argv[3])
    n = 0
    while time.monotonic() < son and not y.durdur_istendi():
        n += 1
        h, w = boyutlar[n % 4]
        y.yaz(np.full((h, w, 3), n % 251, dtype=np.uint8))   # bekleme yok: okuyanla en sert yaris
    y.kapat()
    print(n)
''')


def test_capraz_surec_yarista_yirtik_ya_da_yanlis_boyutlu_kare_yok(tmp_path):
    """Gercek iki surec, beklemesiz yazan + hizli okuyan. Her kare tek renkli olmali ve boyutu
    rengiyle (n) tutarli olmali; aksi yirtik/karisik kare demektir. Boyut her karede degisir."""
    betik = tmp_path / "yazici.py"
    betik.write_text(YAZICI_STRES, encoding="utf-8")
    boyutlar = [(1080, 1920), (720, 1280), (480, 640), (17, 33)]
    ok = kp.KareOkuyucu()
    try:
        p = subprocess.Popen([sys.executable, str(betik), ok.ad, str(KAMERA_DIZINI), "3"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        okunan, hatalar = 0, []
        son = time.monotonic() + 15
        while p.poll() is None and time.monotonic() < son:
            kare = ok.yeni_kare()
            if kare is None:
                continue
            okunan += 1
            seq = ok.son_okunan
            beklenen_boyut = boyutlar[seq % 4]
            if kare.shape[:2] != beklenen_boyut:
                hatalar.append(("boyut", seq, kare.shape))
            if kare.min() != kare.max() or int(kare[0, 0, 0]) != seq % 251:
                hatalar.append(("yirtik", seq, int(kare.min()), int(kare.max())))
        cikti = p.communicate(timeout=15)[0].decode(errors="replace")
        assert p.returncode == 0, cikti
        assert okunan > 20, f"cok az kare okundu: {okunan} (yazilan {cikti.strip()})"
        assert hatalar == [], hatalar[:5]
    finally:
        ok.kapat()


@YALNIZ_WINDOWS
def test_okuyucu_kapaninca_bellek_isletim_sisteminden_silinir():
    ok = kp.KareOkuyucu()
    ad = ok.ad
    y = kp.KareYazici(ad)
    ok.kapat()
    assert _paylasim_var_mi(ad), "yazan hala bagliyken bellek erken yok olmamali"
    y.kapat()
    assert not _paylasim_var_mi(ad)


def test_cozunurluk_degisince_okuyucu_yeni_boyutu_verir():
    ok = kp.KareOkuyucu()
    y = kp.KareYazici(ok.ad)
    try:
        for h, w in [(720, 1280), (480, 640), (1080, 1920), (1, 1)]:
            y.yaz(np.full((h, w, 3), 7, dtype=np.uint8))
            assert ok.yeni_kare().shape == (h, w, 3)
    finally:
        y.kapat()
        ok.kapat()


def test_yazici_yeniden_baglaninca_seq_devam_eder():
    """Ayni bellege ikinci yazan baglanirsa (ornegin yeniden deneme) seq geri sarmaz; okuyan kareyi kacirmaz."""
    ok = kp.KareOkuyucu()
    try:
        y1 = kp.KareYazici(ok.ad)
        y1.yaz(np.zeros((4, 4, 3), np.uint8))
        assert ok.yeni_kare() is not None
        y1.kapat()
        y2 = kp.KareYazici(ok.ad)
        y2.yaz(np.ones((4, 4, 3), np.uint8))
        assert ok.yeni_kare() is not None
        y2.kapat()
    finally:
        ok.kapat()


# ============================================================================ camera_page: komut

def test_komut_kamera_secimi_ve_kutular_alt_surece_iletilir(qapp):
    from types import SimpleNamespace
    from ui.pages.camera_page import CameraPage
    p = CameraPage(SimpleNamespace())
    try:
        k = p._komut("derslik_kamera_x")
        assert k[0] == sys.executable and k[2] == "denetci.py"
        assert k[k.index("--paylasim") + 1] == "derslik_kamera_x"
        assert k[k.index("--index") + 1] == "0"
        assert {"--vucut", "--el", "--telefon"} <= set(k)

        p.cam_combo.setCurrentIndex(3)
        p.chk_hand.setChecked(False)
        p.chk_phone.setChecked(False)
        k = p._komut("ad", ek=("--no-olay",))
        assert k[k.index("--index") + 1] == "3"
        assert "--vucut" in k and "--no-el" in k and "--no-telefon" in k
        assert "--el" not in k and "--telefon" not in k
        assert k[-1] == "--no-olay"
    finally:
        p.close()


def test_hicbir_algilama_secili_degilse_surec_baslamaz(sayfa):
    for chk in (sayfa.chk_body, sayfa.chk_hand, sayfa.chk_phone):
        chk.setChecked(False)
    sayfa._start()
    assert sayfa._surec is None and sayfa._okuyucu is None
    assert "En az bir" in sayfa.status_lbl.text()


# ============================================================================ camera_page: yasam dongusu

def test_baslat_kare_gosterir_cift_baslat_tek_surec_durdur_temizler(sayfa, qapp):
    sayfa._start()
    surec = sayfa._surec
    ad = sayfa._okuyucu.ad
    assert surec is not None and sayfa.btn_stop.isEnabled() and not sayfa.btn_start.isEnabled()

    assert _bekle(qapp, lambda: sayfa.gosterilen_kare > 3), "kare gosterilmedi"
    assert "640x480" in sayfa.status_lbl.text()
    assert not sayfa.preview.pixmap().isNull()

    sayfa._start()                                     # ikinci basis
    sayfa._start(True)                                 # clicked(bool) imzasi
    assert sayfa._surec is surec and sayfa._okuyucu.ad == ad

    t0 = time.monotonic()
    sayfa._stop()
    assert sayfa._durduruluyor
    sayfa._start()                                     # durdurulurken baslat: yok sayilmali
    assert sayfa._surec is surec
    assert _bekle(qapp, lambda: not sayfa._durduruluyor, 10)
    assert time.monotonic() - t0 < 4, "kibar durdurma kill beklemesine dusmemeli"
    assert surec.poll() == 0, f"alt surec temiz cikmadi: {surec.returncode}"
    assert sayfa._surec is None and sayfa._okuyucu is None
    assert not _paylasim_var_mi(ad), "paylasilan bellek temizlenmedi"
    assert sayfa.btn_start.isEnabled() and not sayfa.btn_stop.isEnabled()
    assert sayfa.status_badge.text() == "KAPALI"

    # yeniden baslatilabilir
    sayfa._start()
    assert sayfa._surec is not None and sayfa._surec is not surec
    assert _bekle(qapp, lambda: sayfa._okuyucu is not None and sayfa._okuyucu.son_okunan > 0)


def test_cozunurluk_degisimi_sayfada_gosterilir(sayfa, qapp):
    sayfa.kip["ad"] = "boyut"
    sayfa._start()
    goruldu = set()

    def topla():
        pm = sayfa.preview.pixmap()
        if sayfa._okuyucu is not None and sayfa._okuyucu.son_okunan:
            goruldu.add(sayfa._okuyucu.son_okunan // 5 % 3)
        return len(goruldu) == 3 and not pm.isNull()
    assert _bekle(qapp, topla, 10), goruldu
    # onizleme alani karenin boyutuyla buyumemeli (QSizePolicy.Ignored)
    assert sayfa.preview.width() <= sayfa.width()


def test_durdur_dinlemeyen_surec_olduruluyor(sayfa, qapp, monkeypatch):
    import ui.pages.camera_page as cp
    monkeypatch.setattr(cp, "DURMA_BEKLEME_SN", 0.5)
    sayfa.kip["ad"] = "inatci"
    sayfa._start()
    surec, ad = sayfa._surec, sayfa._okuyucu.ad
    assert _bekle(qapp, lambda: sayfa.gosterilen_kare > 0)
    sayfa._stop()
    assert _bekle(qapp, lambda: not sayfa._durduruluyor, 6)
    assert surec.poll() is not None, "inatci surec arkada kaldi"
    assert not _paylasim_var_mi(ad)


def test_beklenmedik_bitis_durum_satirinda_gosterilir(sayfa, qapp):
    sayfa.kip["ad"] = "cok"
    sayfa._start()
    assert _bekle(qapp, lambda: sayfa._surec is None, 10)
    assert "kod 3" in sayfa.status_lbl.text()
    assert "HATA: deneme cokmesi" in sayfa.status_lbl.text()
    assert sayfa.btn_start.isEnabled() and sayfa._okuyucu is None


def test_sayfa_gizliyken_de_surec_olumu_fark_edilir(sayfa, qapp):
    sayfa.kip["ad"] = "cok"
    sayfa.hide()
    sayfa._start()
    assert _bekle(qapp, lambda: sayfa._surec is None, 10)
    assert "kod 3" in sayfa.status_lbl.text()


@pytest.mark.parametrize("kip", ["normal", "inatci"])
def test_uygulama_kapanirken_arkada_surec_kalmaz(sayfa, qapp, monkeypatch, kip):
    import ui.pages.camera_page as cp
    monkeypatch.setattr(cp, "KAPANIS_BEKLEME_SN", 1.0)
    sayfa.kip["ad"] = kip
    sayfa._start()
    surec, ad = sayfa._surec, sayfa._okuyucu.ad
    assert _bekle(qapp, lambda: sayfa.gosterilen_kare > 0)
    sayfa._uygulama_kapaniyor()
    assert surec.poll() is not None
    if kip == "normal":
        assert surec.returncode == 0
    assert sayfa._surec is None and not _paylasim_var_mi(ad)
    sayfa._uygulama_kapaniyor()                         # ikinci cagri (closeEvent + aboutToQuit) zararsiz


@YALNIZ_WINDOWS
def test_ana_surec_aniden_olunce_alt_surec_kendiliginden_cikar(tmp_path):
    """Uygulama sureci os._exit ile olur: stdin borusu kapanir, sahte denetci cikar."""
    betik = tmp_path / "sahte_denetci.py"
    betik.write_text(SAHTE_DENETCI, encoding="utf-8")
    ana = textwrap.dedent(r'''
        import subprocess, sys, os, time
        sys.path.insert(0, sys.argv[2])
        from kare_paylasim import KareOkuyucu
        ok = KareOkuyucu()
        p = subprocess.Popen([sys.executable, sys.argv[1], ok.ad, "normal", sys.argv[2]], stdin=subprocess.PIPE)
        print(p.pid, flush=True)
        son = time.monotonic() + 10
        while ok.yeni_kare() is None and time.monotonic() < son:
            time.sleep(0.01)
        os._exit(0)
    ''')
    ana_betik = tmp_path / "ana.py"
    ana_betik.write_text(ana, encoding="utf-8")
    c = subprocess.run([sys.executable, str(ana_betik), str(betik), str(KAMERA_DIZINI)],
                       capture_output=True, text=True, timeout=30)
    pid = int(c.stdout.split()[0])
    son = time.monotonic() + 10
    while time.monotonic() < son:
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        if str(pid) not in r.stdout:
            break
        time.sleep(0.2)
    else:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
        pytest.fail("ana surec olunce alt surec 10 sn icinde cikmadi")


# ============================================================================ denetci.py (ayri surecte)

DENETCI_KONTROL = textwrap.dedent(r'''
    import sys, os, sqlite3, json
    sys.path.insert(0, sys.argv[1])
    os.chdir(sys.argv[1])
    import denetci
    sonuc = {}
    db = sys.argv[2]
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE camera_events (id INTEGER PRIMARY KEY, event_type TEXT, course_id, message TEXT, ts TEXT)")
    con.commit(); con.close()
    denetci.OLAY_YAZ = False
    sonuc["kapali_donus"] = denetci.write_camera_event("phone_seen", db_path=db)
    denetci.OLAY_YAZ = True
    sonuc["acik_donus"] = denetci.write_camera_event("phone_seen", message="m", db_path=db)
    sonuc["satirlar"] = [list(r) for r in sqlite3.connect(db).execute("SELECT event_type, message FROM camera_events")]

    yakalanan = {}
    def _yakala(a):
        yakalanan["a"] = a
        return 0
    denetci.calistir = _yakala
    sys.argv = ["denetci.py", "--paylasim", "ad1", "--no-olay", "--index", "2", "--no-el"]
    denetci.main()
    a = yakalanan["a"]
    sonuc["arg"] = [a.paylasim, a.olay, a.index, a.vucut, a.el, a.telefon]
    sys.argv = ["denetci.py"]
    denetci.main()
    a = yakalanan["a"]
    sonuc["arg_vars"] = [a.paylasim, a.olay]

    yol = os.path.join(os.path.dirname(db), "çalışma_ğüşıöç", "m.task")
    os.makedirs(os.path.dirname(yol), exist_ok=True)
    with open(yol, "wb") as f:
        f.write(b"\x00\x01model")
    sonuc["oku"] = denetci._oku(yol) == b"\x00\x01model"
    print("SONUC" + json.dumps(sonuc))
''')


@pytest.mark.yavas
@CV2_GEREKLI
def test_denetci_no_olay_paylasim_bayraklari_ve_oku(tmp_path):
    betik = tmp_path / "kontrol.py"
    betik.write_text(DENETCI_KONTROL, encoding="utf-8")
    db = tmp_path / "test.db"
    c = subprocess.run([sys.executable, str(betik), str(KAMERA_DIZINI), str(db)],
                       capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    satir = next((s for s in c.stdout.splitlines() if s.startswith("SONUC")), None)
    assert satir, c.stdout[-2000:] + c.stderr[-2000:]
    import json
    s = json.loads(satir[5:])
    assert s["kapali_donus"] is False and s["acik_donus"] is True
    assert s["satirlar"] == [["phone_seen", "m"]]                   # --no-olay iken hic satir yazilmadi
    assert s["arg"] == ["ad1", False, 2, True, False, True]
    assert s["arg_vars"] == [None, True]
    assert s["oku"] is True


# ============================================================================ stdin bekcisi

STDIN_BEKCI = textwrap.dedent(r'''
    import sys, threading, time
    sys.path.insert(0, sys.argv[1])
    import denetci
    olay = threading.Event()
    denetci._stdin_kapaninca(olay)
    kip = sys.argv[2]
    if kip == "eof":
        print("SET" if olay.wait(30) else "ZAMAN_ASIMI", flush=True)
    else:
        # "erken": ana is parcacigi stdin borusu hala acikken biter
        # (ornegin kamera 30 kare okunamadi -> break, ya da dongude yakalanmayan hata)
        print("ana is bitti", flush=True)
''')


@pytest.mark.yavas
@CV2_GEREKLI
def test_stdin_bekcisi_boru_kapaninca_olay_kurar(tmp_path):
    betik = tmp_path / "bekci.py"
    betik.write_text(STDIN_BEKCI, encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(betik), str(KAMERA_DIZINI), "eof"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(0.5)
    p.stdin.close()
    out = p.communicate(timeout=120)[0].decode(errors="replace")
    assert "SET" in out, out[-1500:]


@pytest.mark.yavas
@CV2_GEREKLI
def test_stdin_acikken_denetci_kendi_bitince_temiz_cikar(tmp_path):
    """BULGU: stdin bekcisi daemon is parcacigi sys.stdin.buffer.read() icinde kilidi tutarken ana is parcacigi
    biterse (kamera kayboldu / dongude hata), yorumlayici kapanisi 'Fatal Python error: _enter_buffered_busy'
    ile 0xC0000005 olarak coker. Uygulama durum satirinda gercek hata yerine bu satirlari gosterir."""
    betik = tmp_path / "bekci.py"
    betik.write_text(STDIN_BEKCI, encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(betik), str(KAMERA_DIZINI), "erken"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        # communicate() stdin'i kapatir; burada boru acik kalmali (uygulama hala calisiyor)
        out = p.stdout.read().decode(errors="replace")
        p.wait(120)
    finally:
        if p.stdin and not p.stdin.closed:
            p.stdin.close()
    assert p.returncode == 0, f"kod={p.returncode:#x}\n{out[-800:]}"
    assert "Fatal Python error" not in out
