"""ORNEK ISKELET - islevsiz. Kenar cubuguna "Asistan" sayfasi ekler ve durum_api'den asistana verilecek baglam metnini
uretir. HICBIR API CAGRISI YOKTUR: ag erisimi, API anahtari, dis paket yok. Gercek asistan icin API anahtari ve paket
gerekir -> kullanici onayi + guvenlik incelemesi sart.
"""
EKLENTI = {
    "ad": "Örnek asistan",
    "surum": "0.1",
    "aciklama": "İskelet: kenar çubuğuna Asistan sayfası ekler ve durum özetinden bağlam metni üretir. "
                "Hiçbir yere bağlanmaz.",
    "izinler": ["ag_erisimi"],
}


def baglam_metni(ozet):
    """durum_api.ozet() sozlugunden kisa, insan okunur baglam (ileride asistana gidecek metin). Kisisel not icermez
    (notlar yalniz kisisel_notlar izniyle gelir; bu ornek o izni istemez)."""
    satirlar = []
    h = ozet.get("hedef") or {}
    if h:
        satirlar.append(f"Bugünkü hedef {h.get('hedef_dk', 0)} dk, yapılan {h.get('yapilan_dk', 0)} dk.")
    s = ozet.get("seri") or {}
    if s:
        satirlar.append(f"Seri {s.get('gun', 0)} gün.")
    d = ozet.get("aktif_ders")
    if d:
        satirlar.append(f"Şu an {d.get('ad')} çalışılıyor.")
    k = ozet.get("kilit") or {}
    if k.get("kilitli"):
        satirlar.append(f"Mola kilitli: {k.get('sebep', '')}")
    denge = ozet.get("ders_dengesi") or []
    if denge:
        satirlar.append(f"En geride kalan ders: {denge[0].get('ad')} (%{denge[0].get('yuzde')}).")
    return "\n".join(satirlar)


def _sayfa(baglam):
    def fabrika(services, pencere):
        from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(24, 24, 24, 24)
        baslik = QLabel("Asistan")
        baslik.setObjectName("pageTitle")
        aciklama = QLabel("Bu bir örnek eklentidir; asıl asistan Koç'tur. Bu sayfa yalnızca eklenti yazarken örnek olsun diye durur: asistana bağlı değil, aşağıda ona verilecek bağlamı gösterir.")
        aciklama.setWordWrap(True)
        metin = QLabel()
        metin.setWordWrap(True)
        metin.setObjectName("asistanBaglam")
        yenile = QPushButton("Bağlamı yenile")

        def guncelle():
            metin.setText(baglam_metni(baglam.durum_api.ozet()) if baglam.durum_api is not None else "")
        yenile.clicked.connect(guncelle)
        for x in (baslik, aciklama, metin, yenile):
            v.addWidget(x)
        v.addStretch(1)
        w.baglam_etiketi = metin
        guncelle()
        return w
    return fabrika


def kur(baglam):
    baglam.kenar_sayfasi_kaydet("Asistan", _sayfa(baglam), sira=500)
