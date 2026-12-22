"""Kamera modelleri: sabit surumlu adres + SHA-256 (takipkamera/model_karmalari.json). Ozeti uymayan bilinen model
acilmaz; model calisma klasorunde aranmaz (oraya birakilan .pt pickle acilirken kod calistirabilir)."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

KAMERA = Path(__file__).resolve().parents[1] / "takipkamera"


@pytest.fixture
def my(monkeypatch):
    monkeypatch.syspath_prepend(str(KAMERA))
    sys.modules.pop("model_yukleme", None)
    import model_yukleme
    model_yukleme._karma_onbellegi.clear()
    yield model_yukleme
    sys.modules.pop("model_yukleme", None)


def test_karma_dosyasi_gecerli_ve_adresler_sabit_surumlu(my):
    veri = json.loads((KAMERA / "model_karmalari.json").read_text(encoding="utf-8"))["modeller"]
    assert set(veri) == {"yolo11x.pt", "yolo11x-pose.pt", "hand_landmarker.task"}
    for ad, b in veri.items():
        assert len(b["sha256"]) == 64 and int(b["sha256"], 16) >= 0, ad
        assert b["adres"].startswith("https://") and "latest" not in b["adres"], ad    # surum sabit
        assert b["adres"].endswith("/" + ad) and b["boyut"] > 1_000_000
    assert my.bilinen_karmalar()["yolo11x.pt"] == veri["yolo11x.pt"]["sha256"]


def test_ozeti_uymayan_bilinen_model_acilmaz(my, tmp_path, capsys):
    (tmp_path / "yolo11x.pt").write_bytes(b"degistirilmis model (pickle ile kod)")
    cagrilar = []
    assert my.yolo_yukle("yolo11x.pt", yukleyici=cagrilar.append, klasorler=[str(tmp_path)]) is None
    assert cagrilar == []
    assert "SHA-256 uymuyor" in capsys.readouterr().out


def test_ozeti_uyan_model_yuklenir(my, tmp_path, monkeypatch):
    icerik = b"gercek model yerine gecen bayt"
    (tmp_path / "yolo11x.pt").write_bytes(icerik)
    monkeypatch.setattr(my, "bilinen_karmalar", lambda dosya=None: {"yolo11x.pt": hashlib.sha256(icerik).hexdigest()})
    cagrilar = []
    assert my.yolo_yukle("yolo11x.pt", yukleyici=lambda y: cagrilar.append(y) or "model",
                         klasorler=[str(tmp_path)]) == "model"
    assert cagrilar == [str(tmp_path / "yolo11x.pt")]


def test_calisma_klasorundeki_model_aranmaz(my, tmp_path, monkeypatch):
    (tmp_path / "sahte_model.pt").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    assert my.model_yolu_bul("sahte_model.pt") is None                 # yalniz takipkamera klasoru


def test_karma_bozuk_ya_da_okunamazsa(my, tmp_path):
    assert my.bilinen_karmalar(str(tmp_path / "yok.json")) == {}
    gecerli, mesaj = my.karma_dogrula(str(tmp_path / "hand_landmarker.task"))   # bilinen ad, dosya yok
    assert not gecerli and "okunamadi" in mesaj
