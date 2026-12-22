"""Uctan uca: gercek Python PC sunucusu <-> gercek Kotlin telefon istemcisi (WifiEsitleme, gercek soket ve UDP kesif).

Surucu araclar/esitleme_kotlin_uctan_uca.py: Kotlin derleyicisi (Gradle'in gomulu kotlin-compiler-embeddable'i ya da
OPUS_KOTLIN_LIB) ve telefonun kabul ettigi ozel bir yerel IPv4 (yoksa Linux'ta root ile gecici 10.77.0.1) gerekir;
bulunmazsa test ATLANIR (Kotlin araclari olmayan Windows CI gibi). Derleme ~15-40 sn surer.
"""
import pytest

from araclar import esitleme_kotlin_uctan_uca as e2e


def test_python_pc_ile_kotlin_istemci_uctan_uca():
    try:
        tamam, cikti = e2e.kos(yaz=lambda *_: None)
    except e2e.Atlandi as e:
        pytest.skip(f"uçtan uca deneme bu makinede yapılamıyor: {e}")
    assert tamam, cikti
    assert "E2E sonuç: GEÇTİ" in cikti
