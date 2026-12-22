"""5. guvenlik turu (2026-12-11): onceki turlarin bakmadigi yerler.

- Eslestirme onayi: PC 6 haneli kodu GOSTERMEZ; kullanici telefonundakini yazar. Kodsuz / bicimsiz onay hicbir sey
  yapmaz, yanlis kod TEK denemede her seyi iptal eder (kodu PC ekraninda goren yabanci, kullanici dikkatsizce
  "Onayla"ya bassa da eslesemez).
- Telefon DNS sunucusu (site_engeli/dns_sunucu.py): hiz tablosu sahte kaynak IP'leriyle doldurulunca gercek telefon
  reddedilmez (en eski kayit atilir).

Qt'siz calisir (araclar/saldiri/ortam: gercek sunucu 127.0.0.1'de, gecici veritabani). Gercek derslik.db'ye,
ayarlara, telefona dokunulmaz.
"""
import pytest

from araclar.saldiri.ortam import Ortam, dn
from eklentiler.site_engeli import dns_sunucu as dns


@pytest.fixture
def o():
    with Ortam() as ortam:
        yield ortam


def _aday(o, ad="Redmi Note 12 Pro", kaynak="127.0.0.1"):
    durum, kok, sas = o.eslestir(o.kod_al(), cihaz_adi=ad, onayla=False, kaynak=kaynak)
    assert durum == 200 and o.d.aday_bekliyor()
    return kok, sas


# ---------------------------------------------------------------- eslestirme onayi
@pytest.mark.parametrize("girilen", [None, "", "12345", "1234567", "abcdef", "12 34 5", 123456,
                                     "١٢٣٤٥٦",     # Arapca-Hint rakamlari
                                     "１２３４５６"])    # tam genislik rakamlar
def test_kodsuz_ya_da_bicimsiz_onay_hicbir_sey_yapmaz(o, girilen):
    kok, sas = _aday(o)
    assert o.d.onayla(girilen) is False
    assert o.d.aday_bekliyor() and not o.d.esli_mi() and o.d.uyari is None   # aday durur: telefon kodu yazilabilir
    assert o.d.onayla(sas) is True and o.d.dogrulayici.anahtar() == kok


@pytest.mark.parametrize("bicim", ["{}", "{} {}", "{}-{}", " {} {} "])
def test_dogru_kod_bosluk_ve_tireyle_kabul(o, bicim):
    kok, sas = _aday(o)
    metin = bicim.format(sas[:3], sas[3:]) if bicim.count("{}") == 2 else bicim.format(sas)
    assert o.d.onayla(metin) is True
    assert o.d.esli_mi() and o.d.cihaz_adi() == "Redmi Note 12 Pro" and o.muhurlu("GET", "/v2/durum", kok=kok)[0] == 200


def test_yanlis_kod_tek_denemede_her_seyi_iptal_eder(o):
    kok, sas = _aday(o, kaynak="127.0.0.66")
    yanlis = f"{(int(sas) + 1) % 1000000:06d}"
    assert o.d.onayla(yanlis) is False
    assert o.d.aday is None and not o.d.aday_bekliyor() and not o.d.esli_mi()
    assert o.d.uyari == dn.UYARI_KOD_TUTMADI
    assert not o.d.dogrulayici.bekleyen_var() and o.d.kod is None             # kod da gecersiz: yeni kod gerekir
    assert o.d.onayla(sas) is False                                          # sonradan dogru kod ise yaramaz
    assert o.d.sunucu is None                                                # eslesme yok: sunucu kapanir


def test_yanlis_kod_onceki_eslesmeyi_bozmaz(o):
    o.eslestir(cihaz_adi="Telefonum")                                        # gercek telefon esli
    eski = o.kok
    kok, sas = _aday(o, ad="Telefonum", kaynak="127.0.0.66")                 # saldirgan ayni adla
    assert o.d.onayla("000000" if sas != "000000" else "999999") is False
    assert o.d.esli_mi() and o.d.dogrulayici.anahtar() == eski
    assert o.muhurlu("GET", "/v2/durum", kok=eski)[0] == 200
    assert o.muhurlu("GET", "/v2/durum", kok=kok)[0] == 401


def test_aday_bilgisi_kodu_kart_metnine_tasimaz():
    """Kart metni (gorunum.aday_metni) PySide6 ister; burada ayni kurali denetleyici tarafinda tutariz: onay icin
    kodun kendisi gerekir, aday sozlugundeki ad/IP yeterli degildir."""
    assert dn.Denetleyici.dogrulama_normalle("012 345") == "012345"
    assert dn.Denetleyici.dogrulama_normalle("012345 ") == "012345"
    assert dn.Denetleyici.dogrulama_normalle("0123456") is None
    assert dn.Denetleyici.dogrulama_normalle(b"012345") is None


# ---------------------------------------------------------------- telefon DNS sunucusu hiz tablosu
def test_dns_hiz_tablosu_sahte_kaynaklarla_doldurulamaz():
    t = [100.0]
    sv = dns.DnsSunucusu([], saat=lambda: t[0])
    for i in range(dns.EN_FAZLA_KAYNAK):                                      # ayni Wi-Fi'de taklit edilen kaynaklar
        t[0] += 0.001
        assert sv._hiz_uygun(f"192.168.{1 + i // 250}.{i % 250 + 1}")
        sv._toplam.jeton = dns.TOPLAM_HIZ                                     # toplam siniri bu denemede olcu degil
    assert len(sv._kovalar) == dns.EN_FAZLA_KAYNAK
    assert sv._hiz_uygun("192.168.9.42")                                     # gercek telefon yine cevap alir
    assert len(sv._kovalar) == dns.EN_FAZLA_KAYNAK                           # tablo buyumez (en eski atildi)
    assert "192.168.1.1" not in sv._kovalar
    sonuc = [sv._hiz_uygun("192.168.9.42") for _ in range(int(dns.KAYNAK_KOVA) + 10)]
    assert sonuc.count(True) <= int(dns.KAYNAK_KOVA)                         # kova siniri yine gecerli


def test_dns_toplam_hiz_siniri_hala_gecerli():
    t = [100.0]
    sv = dns.DnsSunucusu([], saat=lambda: t[0])
    kabul = sum(sv._hiz_uygun(f"10.0.{i // 250}.{i % 250}") for i in range(2000))
    assert kabul <= dns.TOPLAM_HIZ
