"""Saldiri benzetimi (2026-12-11, araclar/saldiri/): ayni Wi-Fi'deki saldirgan ve esli telefondan hile denemeleri
GERCEK esitleme sunucusuna (127.0.0.1, gecici veritabani) karsi calistirilir; engellenmesi gerekenler engelli kalsin.
Windows CNG yoksa (Linux) kripto saf Python karsiligiyla (araclar/saldiri/yerel_kripto.py) calisir; o karsilik
burada resmi vektorlerle denetlenir. Gercek derslik.db'ye, ayarlara ya da agdaki baska bir cihaza dokunulmaz."""
import ipaddress
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pytest

from araclar.saldiri import saldirilar as sd
from araclar.saldiri import yerel_kripto as yk
from araclar.saldiri.ortam import Ortam, servis_kur
from eklentiler.telefon_esitleme import ag

V = json.loads((Path(__file__).parent / "vektorler" / "kripto_v2.json").read_text(encoding="utf-8"))
h = bytes.fromhex
PZT, BUGUN = date(2026, 12, 7), date(2026, 12, 9)        # benzetimde bugun Carsamba


@pytest.fixture
def o():
    with Ortam() as ortam:
        ortam.eslestir()
        yield ortam


def _hepsi_engellendi(sonuclar):
    kotu = [(x.ad, x.sonuc, x.ayrinti) for x in sonuclar if x.sonuc != sd.ENGELLENDI]
    assert not kotu, kotu


# ---------------------------------------------------------------- benzetim kriptosunun kendisi
@pytest.mark.parametrize("v", V["aes256_gcm"], ids=lambda v: v["kaynak"][-25:])
def test_saf_python_gcm_nist(v):
    k, n, aad = h(v["anahtar"]), h(v["nonce"]), h(v["aad"])
    if v["beklenen"] == "gecerli":
        assert yk.gcm_sifrele(k, n, h(v["duz"]), aad) == h(v["sifreli"]) + h(v["etiket"])
        assert yk.gcm_coz(k, n, h(v["sifreli"]) + h(v["etiket"]), aad) == h(v["duz"])
    else:
        assert yk.gcm_coz(k, n, h(v["sifreli"]) + h(v["etiket"]), aad) is None


@pytest.mark.parametrize("v", V["ecdh_p384_cavp"], ids=lambda v: v["kaynak"][-25:])
def test_saf_python_p384_nist(v):
    assert yk.EcAnahtar.ozelden(h(v["ozel"]), h(v["kendi_acik"])).ortak(h(v["karsi_acik"])) == h(v["ortak"])


# ---------------------------------------------------------------- ayni ag saldirgani
def test_alt_ag_disindan_baglanti_islenmez():
    _hepsi_engellendi(sd.alt_ag_filtresi())


def test_eslesmesiz_yuzey_taramasi_bilgi_vermez(o):
    r = sd.yuzey_tarama(o)
    _hepsi_engellendi(r)
    assert set(r[0].veri["kodlar"]) <= {401, 429, 501}


def test_kod_kaba_kuvvet_kilitlenir_ve_matematik_olarak_imkansiz(o):
    r = sd.kaba_kuvvet_kod(o, deneme=25, ip_sayisi=2)[0]
    assert r.sonuc == sd.ENGELLENDI
    assert r.veri["ilk_kilit"] == 22                      # 20'den fazla hata -> 21. hata kilitler, 22. istek 429
    assert r.veri["yil"] > 1e12


def test_kodu_goren_ikinci_cihaz_her_seyi_iptal_ettirir(o):
    r, dikkatsiz = sd.ikinci_cihaz_kodla(o)
    assert r.veri["iptal"] and r.veri["telefon"] == 409 and r.veri["uyari"] and not o.d.aday_bekliyor()
    # Kullanici telefondaki kodu yazmadan / tahminle onaylayamaz; yanlis kod tek denemede iptal eder.
    assert dikkatsiz.sonuc == sd.ENGELLENDI, dikkatsiz.ayrinti
    assert dikkatsiz.veri["bos"] is False and dikkatsiz.veri["yanlis"] is False and dikkatsiz.veri["sonra"] is False
    assert dikkatsiz.veri["durum"] == 401 and dikkatsiz.veri["uyari"]


def test_yeniden_oynatma_ve_yansitma_engelli(o):
    _hepsi_engellendi(sd.yeniden_oynatma(o))


def test_kurcalanmis_istekler_reddedilir(o):
    _hepsi_engellendi(sd.kurcalama(o))


def test_buyuk_ve_bozuk_http_sunucuyu_dusurmez(o):
    _hepsi_engellendi(sd.buyuk_ve_bozuk_http(o))


def test_tek_ip_yarim_baglantilari_telefonu_engellemez(o):
    soketler = []
    for _ in range(30):
        try:
            k = o.baglan("127.0.0.90")
            k.sendall(b"GET /v2/durum HTTP/1.1\r\n")
            soketler.append(k)
        except OSError:
            break
    try:
        assert o.muhurlu("GET", "/v2/durum")[0] == 200
    finally:
        for k in soketler:
            k.close()


def test_udp_kesif_saldirilari(o):
    _hepsi_engellendi(sd.udp_kesif(o))


def test_udp_kesif_tablosu_dolunca_en_eski_atilir():
    """Saldiri: 64 sahte kaynak IP ile tablo doldurulunca yeni gelen telefon cevapsiz kaliyordu (duzeltildi)."""
    s = ag.EsitlemeSunucusu("127.0.0.1", None, None, [ipaddress.ip_network("127.0.0.0/8")])
    for i in range(ag.EN_FAZLA_KESIF_IP * 3):
        assert s._hiz_uygun(f"10.0.{i // 250}.{i % 250}")
    assert len(s._kovalar) == ag.EN_FAZLA_KESIF_IP
    assert s._hiz_uygun("192.168.1.42")                    # telefon
    assert sum(s._hiz_uygun("192.168.1.42") for _ in range(20)) <= ag.KESIF_KOVA   # kova yine sinirli


# ---------------------------------------------------------------- eski / bekleyen / eslesmesiz cihaz, program
def test_eski_bekleyen_eslesmesiz_cihaz_program_degistiremez(o):
    _hepsi_engellendi(sd.eski_cihaz_ve_aday(o))


def test_esli_telefon_program_kurallarini_asamaz(o):
    _hepsi_engellendi(sd.program_kurallari(o))


def test_esli_telefon_sahte_oturum_kurallarini_asamaz(o):
    _hepsi_engellendi(sd.oturum_hileleri(o))


@pytest.fixture
def prg():
    s = servis_kur(tempfile.mkdtemp(prefix="opus-saldiri-"), {"yerel_ag_sunucusu", "oturum_yazma", "program_yazma"})
    yield s
    s.baglam.geri_al()
    s.db_.close()


@pytest.mark.parametrize("yeni_dk", [0, 15, 180])
def test_bu_haftadan_itibaren_gecmis_gunleri_geriye_donuk_degistirmez(prg, yeni_dk):
    """Saldiri: 'bu haftadan itibaren' sablonu Pazartesi'ye hizalandigi icin Pzt/Sal (gecmis) hedefleri geriye donuk
    dusuyor (ya da artiyordu). Artik gecmis gunler eski planla sabitlenir; yarindan itibaren yeni plan."""
    p = prg.prg
    gecmis = [PZT, PZT + timedelta(days=1)]
    once = {g: p.etkin_plan(g) for g in gecmis}
    yeni = {(g, prg.mat): yeni_dk for g in range(7)} if yeni_dk else {}
    p.bu_haftadan_itibaren_guvenli_kaydet(yeni, bugun=BUGUN, zaman="Z")
    assert {g: p.etkin_plan(g) for g in gecmis} == once
    yarin = p.etkin_plan(BUGUN + timedelta(days=1))
    assert yarin == ({prg.mat: yeni_dk} if yeni_dk else {})
    assert p.etkin_plan(PZT - timedelta(days=7)) == once[PZT]          # onceki hafta zaten degismez


def test_itibaren_gecmis_gunun_kendi_istisnasina_dokunmaz(prg):
    p = prg.prg
    p.gun_istisnasi_kaydet(PZT, {prg.fiz: 10}, zaman="ONCE")
    p.bu_haftadan_itibaren_guvenli_kaydet({(1, prg.mat): 5}, bugun=BUGUN)
    assert p.etkin_plan(PZT) == {prg.fiz: 10}
    assert p.etkin_plan(PZT + timedelta(days=1)) == {prg.mat: 60, prg.fiz: 30}
    assert prg.db_.conn.execute("SELECT zaman FROM program_istisna WHERE tarih = ?",
                                (PZT.isoformat(),)).fetchone()[0] == "ONCE"


# ---------------------------------------------------------------- planli saatler (islem=saat, saatler/yapilan, birlestirme)
def test_yetkisiz_ve_izinsiz_saat_yazilamaz(o):
    _hepsi_engellendi(sd.saat_yetkisiz(o))


def test_saat_yazimi_tekrar_ve_yarista_bir_kez_gecer(o):
    _hepsi_engellendi(sd.saat_yeniden_oynatma(o))


def test_saat_kurallari_asilamaz_tablo_degismez(o):
    r = sd.saat_kurallari(o)
    _hepsi_engellendi(r)
    assert r[0].veri["kabul"] == []


def test_yapilan_ve_plan_sisirilemez(o):
    r = sd.yapilan_sisirme(o)
    _hepsi_engellendi(r)
    assert r[0].veri["artis"] == 75                       # 08:00-09:15 birlesimi; 5 oturumun toplami 285 dk


def test_zehirli_birlestirme_telefona_kural_disi_blok_gondermez(o):
    r = sd.saat_zehirli_birlestirme(o)
    _hepsi_engellendi(r)
    g = r[0].veri["gosterilen"]
    assert len(g["2026-12-11"]) == 12                      # 48 satirlik surumden en cok 12
    assert g["2026-12-10"] == [(o.s.mat, "15:00", "16:00")]   # KOPYA'nin surumu ANA ile karismadi


def test_saat_yuzeyi_diger(o):
    r = sd.saat_yuzeyi_diger(o)
    _hepsi_engellendi([x for x in r if x.sonuc != sd.BILGI])


# ---------------------------------------------------------------- gunluk eklemeler guvenlik turu (S-1 .. S-10)
def test_gunluk_durum_ekleri_gerileme_basarisizliktir(o):
    """S-1: sabit mola bitisi gibi duzeltilmis bir hata geri gelirse KISMEN degil BASARILI (calistir cikis 1)."""
    r = sd.gunluk_durum_ekleri(o)
    _hepsi_engellendi([x for x in r if x.sonuc != sd.BILGI])


@pytest.mark.parametrize("ad", ["gunluk_durum_anahtarlari", "gunluk_durum_salt_okunur", "gunluk_durum_sozlesme",
                                "gunluk_yerel_kararlar"])
def test_gunluk_guvenlik_turu_vakalari(o, ad):
    f = getattr(sd, ad)
    assert f in sd.HEPSI
    _hepsi_engellendi(f(o))


def test_calistir_basarili_ve_hata_cikis_1(monkeypatch):
    from araclar.saldiri import calistir as cl
    for sonuc, beklenen in ((sd.BASARILI, 1), (sd.KISMEN, 0), ("HATA", 1), (sd.ENGELLENDI, 0)):
        monkeypatch.setattr(cl, "calistir", lambda adlar=None, s=sonuc: [sd.Sonuc("x", "y", s)])
        assert cl.main(["y"]) == beklenen
