"""Koç klasörü korumalı alan düzeltmeleri (kullanıcı onayıyla, 12 Aralık):
KR2 kapı sunucusunda port paylaşımı kapalı, KR3 sistem araçları tam yolla çağrılır."""
import socket

import pytest

from core.sistem_araci import sistem_araci
from eklentiler.oyun_engelleyici import surecler


def test_kr3_windows_tam_yol():
    assert sistem_araci("taskkill", "nt", {"SystemRoot": r"C:\Windows"}) == r"C:\Windows\System32\taskkill.exe"
    assert sistem_araci("tasklist", "nt", {"SystemRoot": r"D:\WIN"}) == r"D:\WIN\System32\tasklist.exe"


@pytest.mark.parametrize("kok", ["", "goreli", r"\\sunucu\paylasim", "   "])
def test_kr3_bozuk_systemroot_varsayilana_doner(kok):
    assert sistem_araci("taskkill", "nt", {"SystemRoot": kok}) == r"C:\Windows\System32\taskkill.exe"
    assert sistem_araci("taskkill", "nt", {}) == r"C:\Windows\System32\taskkill.exe"


def test_kr3_windows_disinda_yalin_ad():
    assert sistem_araci("tasklist", "posix") == "tasklist"


def test_kr3_bilinmeyen_arac_reddedilir():
    with pytest.raises(ValueError):
        sistem_araci("cmd", "nt", {"SystemRoot": r"C:\Windows"})


def test_kr3_oyun_engelleyici_yardimci_araci_kullanir(monkeypatch):
    monkeypatch.setattr(surecler, "sistem_araci", lambda ad: "/tam/yol/" + ad)
    cagrilar = []

    class R:
        returncode = 0
        stdout = ""

    def calistir(arg, **k):
        cagrilar.append(arg)
        return R()

    surecler.taskkill_kapat(1234, "steam.exe", calistir=calistir)
    monkeypatch.setenv("USERNAME", "deneme")
    surecler.tasklist_listele(None, calistir=calistir)
    assert cagrilar[0][0] == "/tam/yol/taskkill" and cagrilar[1][0] == "/tam/yol/tasklist"


def test_kr2_kapi_sunucusu_port_paylasmaz():
    from eklentiler.koc.kapi import _OzelSunucu
    from http.server import BaseHTTPRequestHandler

    s = _OzelSunucu(("127.0.0.1", 0), BaseHTTPRequestHandler)
    try:
        assert _OzelSunucu.allow_reuse_address is False
        assert s.socket.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR) == 0
    finally:
        s.server_close()
