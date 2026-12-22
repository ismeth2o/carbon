"""Bagimsiz inceleme Y4: calisirken hata kaydi. kur() print, logging, yakalanmamis istisna (ana ve diger is
parcaciklari) ciktilarini kayitlar/carbon.log'a yazmali. Her test ayri bir alt surecte calisir (kancalar kuresel)."""
import pytest
import os
import subprocess
import sys
import textwrap

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _calistir(tmp_path, govde, stdout_none=False):
    betik = textwrap.dedent(f"""
        import sys, threading, logging
        sys.path.insert(0, {KOK!r})
        {"sys.stdout = None; sys.stderr = None" if stdout_none else ""}
        from core import gunluk_kaydi
        yol = gunluk_kaydi.kur({str(tmp_path)!r})
        assert yol is not None
    """) + textwrap.dedent(govde)
    p = subprocess.run([sys.executable, "-c", betik], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    with open(os.path.join(str(tmp_path), "kayitlar", "carbon.log"), encoding="utf-8") as f:
        return p, f.read()


def test_print_ve_logging_kayda_yazilir_pythonw_gibi_konsolsuz(tmp_path):
    p, kayit = _calistir(tmp_path, """
        print("[Borc] devir hesaplanamadi: deneme-1")
        logging.getLogger("x").warning("deneme-2")
    """, stdout_none=True)
    assert p.returncode == 0, p.stderr
    assert "deneme-1" in kayit and "deneme-2" in kayit


def test_yakalanmamis_istisna_ana_ve_yan_is_parcacigi(tmp_path):
    p, kayit = _calistir(tmp_path, """
        t = threading.Thread(target=lambda: 1 / 0, name="yan-is")
        t.start(); t.join()
        raise RuntimeError("ana-hata-3")
    """)
    assert p.returncode != 0
    assert "ZeroDivisionError" in kayit and "yan-is" in kayit
    assert "RuntimeError: ana-hata-3" in kayit


def test_qt_yuvasindaki_istisna_kayda_yazilir(tmp_path):
    pytest.importorskip("PySide6")                     # alt surec Qt ister
    p, kayit = _calistir(tmp_path, """
        from PySide6.QtCore import QTimer, QCoreApplication
        app = QCoreApplication([])
        def yuva():
            raise ValueError("yuva-hatasi-4")
        QTimer.singleShot(0, yuva)
        QTimer.singleShot(50, app.quit)
        app.exec()
    """)
    assert "ValueError: yuva-hatasi-4" in kayit


def test_ikinci_kur_cagrisi_ayni_yolu_doner(tmp_path):
    p, kayit = _calistir(tmp_path, """
        assert gunluk_kaydi.kur("/baska/yer") == yol
        logging.getLogger("x").info("tek-kayit-5")
    """)
    assert p.returncode == 0, p.stderr
    assert kayit.count("tek-kayit-5") == 1
