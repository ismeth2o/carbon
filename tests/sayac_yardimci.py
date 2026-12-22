"""Testler icin sanal sayac adimi: "1 sn gecti" (core.oturum_makinesi.tik) + ana sayfanin yenileme yan etkileri.
Uygulamada zamanlayici yalniz saate dayali _yenile'yi kullanir; bu sanal adim yalniz testlerde vardir."""


def tik(sayfa):
    sayfa._uygula(sayfa._makine.tik())
    sayfa._kamera_olaylari()
    sayfa._bes_dk_kontrol()
