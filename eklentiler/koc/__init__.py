"""Koc: Claude Code (claude -p) tabanli, sinirli (salt okunur) calisma kocu + Beyin veri koprusu + oneri kutusu.

- Sayfa: kenar cubugunda "Koç" (sohbet) + mod secici (Dusuk / Yuksek). Claude cagrisi claude_istemci.py
  (Read/Grep/Glob, kapsamli okuma; yazma/komut araci YOK). Dusuk (Sonnet): yalniz mesajdaki linklerin alan adlari
  (WebFetch) + YouTube altyazisi (uygulama ceker). Yuksek (Opus): WebSearch + WebFetch + Chrome; Chrome adimlari kapidan
  (X2 denetci + kullanici karti) gecer; site kararlari ayar `site_izinleri` + Beyin site-izinleri.md (kullanici karari
  2026-12-02).
- Beyin koprusu: gunluk ozet Markdown'i yalniz <Beyin>/notes/ders-takip/ altina (beyin_koprusu.py). Dahili nota yalniz
  sayilar ve hazir secenek etiketleri girer; serbest metin yalniz `kisisel_notlar` izni + ayariyla _kisisel.md'ye.
- Oneri kutusu: koc/oneriler/gelen/*.json (uygulama kodu yazar) + `koc_onerisi` olayi.
Veri yalniz cekirdegin DurumAPI metotlarindan gelir (ham servis/db yok); ayarlar `baglam.ayarlar` ad alaninda
(eklenti.koc.*). Varsayilan KAPALI; zorunlu izinler Ayarlar > Eklentiler'den onaylanir, kisisel notlar ve Beyin'e yazma
isteğe bagli izinlerdir (tek tek onaylanir).
"""
EKLENTI = {
    "ad": "Koç",
    "surum": "0.3",
    "aciklama": "Çalışma verine bakarak kısa, destekleyici öneriler veren asistan (Claude Code ile). Düşük modda "
                "yalnızca senin yapıştırdığın linkleri ve YouTube altyazılarını okur; Yüksek modda internette arama "
                "yapar ve Chrome'u kullanır (yeni siteler ve yazma adımları denetlenir, gerekirse sana sorulur; "
                "ayrı, hesapsız bir Chrome profili önerilir). İstersen bir not klasörünü (Beyin) okuyup günlük özetini oraya "
                "yazabilir; böyle bir klasör gerekmez. "
                "geliştirme fikirlerini yöneticiye iletir. İstersen Ayarlar'dan başka bir yapay zekâ modeline de "
                "bağlanabilirsin (OpenAI uyumlu API, Anthropic API ya da bilgisayarındaki Ollama; yalnız sohbet).",
    # Beyin (not klasörü) isteğe bağlıdır: çoğu kullanıcıda yoktur; izin verilmezse Koç onsuz çalışır.
    "izinler": ["ag_erisimi"],
    "istege_bagli_izinler": ["beyin_okuma", "kisisel_notlar", "beyin_yazma"],
}


def _site_listesi(izinler):
    """Ayarlar > Koç: 'bir daha sorma' denen siteler (gor + sil)."""
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.addWidget(QLabel("Yüksek mod: bir daha sorulmayan siteler"))
    liste = QListWidget()
    liste.setObjectName("kocSiteIzinleri")
    liste.setMaximumHeight(120)
    durum = QLabel("")
    durum.setWordWrap(True)

    def yenile():
        liste.clear()
        liste.addItems(izinler.izinli_siteler())

    def sil():
        it = liste.currentItem()
        if it is None:
            return
        izinler.sil(it.text())
        yenile()
        s = izinler.son_beyin_sonucu or {}
        durum.setText(f"{it.text()} listeden çıkarıldı." + (f" {s['mesaj']}" if s.get("durum") == "hata" else ""))

    dugme = QPushButton("Seçili siteyi listeden çıkar")
    dugme.clicked.connect(sil)
    satir = QHBoxLayout()
    satir.addWidget(dugme)
    satir.addStretch(1)
    v.addWidget(liste)
    v.addLayout(satir)
    v.addWidget(durum)
    yenile()
    w.liste, w.sil_dugmesi, w.yenile, w.durum = liste, dugme, yenile, durum
    return w


def kisisel_dis_acik_mi(baglam):
    """Serbest kisisel metinler harici saglayiciya gidebilir mi: hem `kisisel_notlar` izni hem kullanicinin kutusu.
    Izin Eklentiler'den geri alinirsa kutu isaretli kalsa da kapali sayilir (eski turlar da yeniden gonderilmez)."""
    return bool(baglam.izin_var("kisisel_notlar") and baglam.ayarlar.get("saglayici_kisisel", False))


def _saglayici_bolumu(baglam, kasa):
    """Ayarlar > Koç: yapay zekâ sağlayıcısı (varsayılan Claude Code), adres, model, anahtar, gönderilecek veri."""
    import threading
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                                   QPushButton, QVBoxLayout, QWidget)
    from . import baglam as bag, saglayici as sg
    st = baglam.ayarlar
    w = QWidget()
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.addWidget(QLabel("Yapay zekâ modeli"))
    hazir = QComboBox()
    hazir.setObjectName("kocHazirAyar")
    hazir.addItem("Hızlı kurulum: bir hazır ayar seç…", None)
    for i, (ad, _t, _a) in enumerate(sg.HAZIR_AYARLAR):
        hazir.addItem(ad, i)
    secim = QComboBox()
    secim.setObjectName("kocSaglayici")
    for t in sg.SAGLAYICILAR:
        secim.addItem(sg.ADLAR[t], t)
    adres, model, anahtar = QLineEdit(), QLineEdit(), QLineEdit()
    adres.setObjectName("kocSaglayiciAdres")
    model.setObjectName("kocSaglayiciModel")
    anahtar.setObjectName("kocSaglayiciAnahtar")
    anahtar.setEchoMode(QLineEdit.EchoMode.Password)
    model.setPlaceholderText("Model adı (sağlayıcının belgesindeki ad)")
    kisisel = QCheckBox("Kişisel notlarım da bu sağlayıcıya gitsin (oturum konusu ve planı, kapanış ve günlük "
                        "notları, seri, video ve deneme adları)")
    kisisel.setObjectName("kocSaglayiciKisisel")
    kisisel.setChecked(bool(st.get("saglayici_kisisel", False)))
    kisisel.setEnabled(baglam.izin_var("kisisel_notlar"))
    kisisel.toggled.connect(lambda b: st.set("saglayici_kisisel", bool(b)))
    bilgi, durum = QLabel(""), QLabel("")
    for x in (bilgi, durum):
        x.setWordWrap(True)
    kaydet, sil, goster = QPushButton("Anahtarı kaydet"), QPushButton("Anahtarı sil"), QPushButton(
        "Gönderilecek veriyi göster")
    getir, test = QPushButton("Modelleri getir"), QPushButton("Bağlantıyı test et")
    getir.setObjectName("kocModelleriGetir")
    test.setObjectName("kocBaglantiTesti")
    liste = QComboBox()
    liste.setObjectName("kocModelListesi")
    liste.setVisible(False)

    class _Haber(QObject):                        # arka plandaki ag isinin sonucu arayuz is parcacigina
        bitti = Signal(str, object)
    haber = _Haber(w)
    istek = {"no": 0}                             # yalniz son istegin sonucu gecerli (ayar degisince eskisi atilir)

    def _arka_planda(ad, is_):
        istek["no"] += 1
        no = istek["no"]
        getir.setEnabled(False)
        test.setEnabled(False)
        durum.setText("Sağlayıcıya bağlanılıyor…")
        a = sg.ayar_oku(st.get)
        anahtar_ = kasa.oku(sg.anahtar_bagi(a))   # anahtar yalniz bu is parcacigina, hicbir yere yazilmaz

        def calis():
            try:
                sonuc = is_(a, anahtar_)
            except Exception as e:                 # noqa: BLE001 - ayrinti (anahtar) yazilmaz
                sonuc = e
            haber.bitti.emit(ad, (no, sonuc))
        threading.Thread(target=calis, daemon=True, name="koc-saglayici-ayar").start()

    def _istegi_eskit():
        """Saglayici ya da adres degisti: suren istegin sonucu ve eski yerin model listesi artik gecersiz."""
        istek["no"] += 1
        getir.setEnabled(True)
        test.setEnabled(True)
        liste.clear()
        liste.setVisible(False)

    def _sonuc(ad, gelen):
        no, sonuc = gelen
        if no != istek["no"]:
            return
        getir.setEnabled(True)
        test.setEnabled(True)
        if ad == "liste":
            if isinstance(sonuc, sg.SaglayiciHatasi):
                durum.setText(sg.HATA_METINLERI.get(sonuc.kod, sg.HATA_METINLERI[sg.BOZUK]))
                return
            if isinstance(sonuc, Exception):
                durum.setText(sg.HATA_METINLERI[sg.BOZUK])
                return
            liste.blockSignals(True)
            liste.clear()
            liste.addItem("Listeden bir model seç…" if sonuc else "Kurulu model bulunamadı", "")
            for m in sonuc:
                liste.addItem(m, m)
            mevcut = model.text().strip()
            if mevcut and liste.findData(mevcut) >= 0:
                liste.setCurrentIndex(liste.findData(mevcut))
            liste.blockSignals(False)
            liste.setVisible(True)
            durum.setText(f"{len(sonuc)} model bulundu." if sonuc else (
                "Ollama açık ama hiç model kurulu değil. Terminalde 'ollama pull <model adı>' ile indirebilirsin."
                if sg.ayar_oku(st.get).tur == sg.OLLAMA else "Sağlayıcı model listesi vermedi; model adını yazabilirsin."))
        else:
            ok, metin = sonuc if isinstance(sonuc, tuple) else (False, sg.HATA_METINLERI[sg.BOZUK])
            durum.setText(("✓ " if ok else "") + metin)
    haber.bitti.connect(_sonuc)

    def modelleri_getir():
        _arka_planda("liste", sg.modelleri_listele)

    def baglanti_test():
        _arka_planda("test", sg.baglanti_testi)

    def listeden_sec(_i=None):
        m = liste.currentData()
        if m:
            model.setText(m)
            model_kaydet()

    def hazir_sec(_i=None):
        i = hazir.currentData()
        if i is None:
            return
        _ad, tur, adr = sg.HAZIR_AYARLAR[i]
        secim.blockSignals(True)
        secim.setCurrentIndex(max(0, secim.findData(tur)))
        secim.blockSignals(False)
        st.set("saglayici", tur)
        st.set("saglayici_adres", adr)
        st.set("saglayici_model", "")
        _istegi_eskit()
        hazir.blockSignals(True)
        hazir.setCurrentIndex(0)
        hazir.blockSignals(False)
        tazele()
        if tur == sg.OLLAMA or not sg.anahtar_gerekir(sg.ayar_oku(st.get)):
            modelleri_getir()                     # bu bilgisayardaki sunucu: kurulu modeller kendiliginden listelenir
        else:
            durum.setText("Şimdi API anahtarını kaydet, sonra 'Modelleri getir'e bas.")

    def tazele():
        a = sg.ayar_oku(st.get)
        secim.blockSignals(True)
        secim.setCurrentIndex(max(0, secim.findData(a.tur)))
        secim.blockSignals(False)
        harici = a.harici_mi
        adres.setText(a.adres)
        adres.setPlaceholderText(sg.VARSAYILAN_ADRES.get(a.tur, ""))
        model.setText(a.model)
        gerek = harici and sg.ANAHTAR_GEREKIR.get(a.tur, False)
        for x in (adres, model, goster, kisisel, getir, test):
            x.setVisible(harici)
        if not harici:
            liste.setVisible(False)
        for x in (anahtar, kaydet, sil):
            x.setVisible(gerek)
        bag_ = sg.anahtar_bagi(a)
        anahtar.setPlaceholderText("Kayıtlı anahtar var (değiştirmek için yenisini yaz)" if kasa.var_mi(bag_) else
                                   "Adres ya da sağlayıcı değişti: anahtarı bu adres için yeniden gir"
                                   if kasa.baska_yere_ait_mi(bag_) else "API anahtarı")
        bilgi.setText("" if not harici else
                      "Koç bu modelle yalnız sohbet eder: dosya okuyamaz, internete çıkamaz, öneri dosyası yazamaz. "
                      "Her mesajla çalışma verin (hedef, seri, bugünün oturumları, ruh hali ve kötü gün işaretleri) ve "
                      "mesajın bu sağlayıcıya gider; ne gittiğini aşağıdan görebilirsin. "
                      "Kendi hesabını ve anahtarını kullanırsın; ücretlendirme sağlayıcının kurallarına bağlıdır.")

    def tur_degisti(_i=None):
        st.set("saglayici", secim.currentData() or sg.VARSAYILAN)
        st.set("saglayici_adres", "")              # eski adres (ve ona bagli anahtar) yeni saglayiciya tasinmasin
        st.set("saglayici_model", "")
        _istegi_eskit()
        durum.setText("")
        tazele()
        if secim.currentData() == sg.OLLAMA:
            modelleri_getir()                     # yalniz bu bilgisayardaki Ollama'ya sorulur

    def adres_kaydet():
        a = sg.ayar_oku(st.get)
        metin = adres.text().strip()
        try:
            if metin:
                sg.adres_dogrula(a.tur, metin)
            if metin != a.adres:
                _istegi_eskit()
            st.set("saglayici_adres", metin)
            durum.setText("")
        except sg.SaglayiciHatasi:
            durum.setText(sg.HATA_METINLERI[sg.ADRES_HATASI] + " Kaydedilmedi.")
            adres.setText(a.adres)

    def model_kaydet():
        metin = model.text().strip()
        try:
            st.set("saglayici_model", sg.model_dogrula(metin) if metin else "")
            durum.setText("")
        except sg.SaglayiciHatasi:
            durum.setText("Model adı geçerli görünmüyor (harf, rakam ve . _ : / - kullanılabilir). Kaydedilmedi.")

    def anahtar_kaydet():
        try:
            k = sg.anahtar_dogrula(anahtar.text())
        except sg.SaglayiciHatasi:
            durum.setText("Anahtar geçerli görünmüyor (boşluksuz, en az 8 karakter).")
            return
        try:
            kalici = kasa.kaydet(k, sg.anahtar_bagi(sg.ayar_oku(st.get)))
        except Exception:                          # noqa: BLE001 - ayrinti (anahtar) yazilmaz
            durum.setText("Anahtar güvenli kasaya kaydedilemedi.")
            return
        finally:
            anahtar.clear()
        durum.setText("Anahtar Windows'un güvenli kasasıyla şifrelenip kaydedildi." if kalici else
                      "Bu bilgisayarda güvenli kasa yok; anahtar yalnız uygulama açık kaldıkça hatırlanır.")
        tazele()

    def anahtar_sil():
        kasa.sil()
        durum.setText("Anahtar silindi.")
        tazele()

    def onizle():
        a = sg.ayar_oku(st.get)
        api = sg.dis_veri_api(baglam.durum_api, kisisel_dis_acik_mi(baglam))
        metin = sg.gonderim_onizlemesi(a, sg.sistem_istemi(), bag.istem_olustur("(yazacağın mesaj)", api, None))
        d = QDialog(w)
        d.setWindowTitle("Koç'a gönderilecek veri")
        d.resize(720, 560)
        dv = QVBoxLayout(d)
        t = QPlainTextEdit(metin)
        t.setReadOnly(True)
        dv.addWidget(t)
        k = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=d)
        k.rejected.connect(d.reject)
        dv.addWidget(k)
        d.exec()

    secim.currentIndexChanged.connect(tur_degisti)
    adres.editingFinished.connect(adres_kaydet)
    model.editingFinished.connect(model_kaydet)
    kaydet.clicked.connect(anahtar_kaydet)
    sil.clicked.connect(anahtar_sil)
    goster.clicked.connect(onizle)
    hazir.currentIndexChanged.connect(hazir_sec)
    getir.clicked.connect(modelleri_getir)
    test.clicked.connect(baglanti_test)
    liste.currentIndexChanged.connect(listeden_sec)
    satir = QHBoxLayout()
    for x in (kaydet, sil):
        satir.addWidget(x)
    satir.addStretch(1)
    msatir = QHBoxLayout()
    msatir.addWidget(model, 1)
    msatir.addWidget(getir)
    for x in (hazir, secim, bilgi, adres):
        v.addWidget(x)
    v.addLayout(msatir)
    v.addWidget(liste)
    for x in (anahtar, kisisel):
        v.addWidget(x)
    v.addLayout(satir)
    v.addWidget(test)
    v.addWidget(goster)
    v.addWidget(durum)
    tazele()
    w.secim, w.adres, w.model, w.anahtar, w.kaydet, w.sil, w.goster, w.durum, w.tazele = (
        secim, adres, model, anahtar, kaydet, sil, goster, durum, tazele)
    w.hazir, w.getir, w.test, w.liste, w.haber = hazir, getir, test, liste, haber
    return w


def _ayar_bolumu(baglam, kopru, izinler=None, kasa=None):
    def fabrika(services):
        import os
        from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
        from ui.tokens import COLORS, SPACING, TYPO
        from . import beyin_koprusu as bk
        st = baglam.ayarlar
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(SPACING["xs"])
        ipucu = f"color: {COLORS['text_secondary']}; font-size: {TYPO['size_label']}px; background: transparent;"

        akt = QCheckBox("Günlük özeti Beyin'e aktar")
        akt.setChecked(bool(st.get("beyin_aktarim", True)))
        akt.toggled.connect(lambda b: st.set("beyin_aktarim", bool(b)))
        akt.setEnabled(baglam.izin_var("beyin_yazma"))
        yol = QLineEdit(str(st.get("beyin_yol", bk.VARSAYILAN_YOL)))
        yol.setPlaceholderText("Beyin klasörü")
        uyari = QLabel("")
        uyari.setWordWrap(True)

        def yol_kaydet():
            m = yol.text().strip() or bk.VARSAYILAN_YOL
            if bk.kasa_mi(m) or not os.path.exists(m):
                st.set("beyin_yol", m)
                uyari.setText("" if bk.kasa_mi(m) else "Klasör henüz yok; Beyin kasası olunca kullanılır.")
            else:                                  # var olan ama kasa olmayan klasor: kaydedilmez
                uyari.setText("Bu klasör bir Beyin kasası gibi görünmüyor (içinde AGENTS.md ya da .obsidian yok); "
                              "kaydedilmedi.")
                yol.setText(str(st.get("beyin_yol", bk.VARSAYILAN_YOL)))
        yol.editingFinished.connect(yol_kaydet)
        from . import claude_istemci as ci
        ek = QLineEdit(str(st.get("beyin_ek_klasor", ci.COMPANION_KLASORU) or ""))
        ek.setPlaceholderText("Core.md ve Kurallar.md'nin olduğu klasörün adı")
        ek_uyari = QLabel("")
        ek_uyari.setWordWrap(True)

        def ek_kaydet():
            m = ci.ek_klasor_gecerli(ek.text())
            if m is None:
                ek_uyari.setText("Yalnız Beyin klasörünün içindeki bir klasörün adını yaz (yol değil); kaydedilmedi.")
                ek.setText(str(st.get("beyin_ek_klasor", ci.COMPANION_KLASORU) or ""))
            else:
                st.set("beyin_ek_klasor", m)
                ek_uyari.setText("")
        ek.editingFinished.connect(ek_kaydet)
        kis = QCheckBox("Kişisel notlarımı da (ayrı, özel bir dosyaya) aktar")
        kis.setChecked(bool(st.get("beyin_kisisel_notlar", False)))
        kis.toggled.connect(lambda b: st.set("beyin_kisisel_notlar", bool(b)))
        kis.setEnabled(baglam.izin_var("kisisel_notlar"))
        cy = QLineEdit(str(st.get("claude_yolu", "") or ""))
        cy.setPlaceholderText("claude.exe yolu (boşsa otomatik bulunur; dosya adı claude.exe olmalı)")
        cy.editingFinished.connect(lambda: st.set("claude_yolu", cy.text().strip()))
        sonuc = QLabel("")
        sonuc.setWordWrap(True)
        dugme = QPushButton("Şimdi Beyin'e aktar")
        dugme.setEnabled(baglam.izin_var("beyin_yazma"))

        def aktar():
            sonuc.setText(kopru.aktar(neden="elle")["mesaj"])
        dugme.clicked.connect(aktar)
        for x in (akt, QLabel("Beyin klasörü:"), yol, uyari, QLabel("Beyin'deki ek klasör (Core.md, Kurallar.md):"), ek,
                  ek_uyari, kis, QLabel("Claude yolu (isteğe bağlı):"), cy, dugme,
                  sonuc):
            v.addWidget(x)
        w.saglayici = _saglayici_bolumu(baglam, kasa) if kasa is not None else None
        if w.saglayici is not None:
            v.addWidget(w.saglayici)
        w.site_listesi = _site_listesi(izinler) if izinler is not None else None
        if w.site_listesi is not None:
            v.addWidget(w.site_listesi)
        for x in w.findChildren(QLabel):
            x.setStyleSheet(ipucu)
        w.aktar_dugmesi, w.sonuc_etiketi, w.yol_alani, w.yol_uyarisi = dugme, sonuc, yol, uyari
        w.yol_kaydet = yol_kaydet
        w.ek_alani, w.ek_uyarisi, w.ek_kaydet = ek, ek_uyari, ek_kaydet
        return w
    return fabrika


def kur(baglam):
    from core import olay_yolu as oy
    from . import ana_is, anahtar_kasasi, beyin_koprusu, claude_istemci as ci, kapi, oneri_kutusu, saglayici, sayfa

    api = baglam.durum_api
    ayar = baglam.ayarlar

    kopru = beyin_koprusu.BeyinKoprusu(api, ayar.get)
    baglam.servis_kaydet("koc.beyin_koprusu", kopru)
    # Site kararlari: uygulama ayari + (beyin_yazma izniyle) <Beyin>/notes/ders-takip/site-izinleri.md
    izinler = kapi.SiteIzinleri(lambda: ayar.get("site_izinleri", []), lambda v: ayar.set("site_izinleri", v),
                                kopru.site_izinlerini_yaz, ana_is=ana_is.AnaIs())
    baglam.servis_kaydet("koc.site_izinleri", izinler)
    istemci = ci.ClaudeIstemci(
        claude_yolu_ayari=lambda: ayar.get("claude_yolu", None),
        beyin_yolu=(lambda: ayar.get("beyin_yol", beyin_koprusu.VARSAYILAN_YOL)) if baglam.izin_var("beyin_okuma")
        else None,
        ek_klasor=lambda: ayar.get("beyin_ek_klasor", ci.COMPANION_KLASORU),
        # eski `model` ayari (sonnet/opus) geriye uyumlu okunur: sonnet -> dusuk, opus -> yuksek
        mod_ayari=lambda: ayar.get("mod", None) or ayar.get("model", ci.VARSAYILAN_MOD),
        mod_kaydet=lambda m: ayar.set("mod", m),
        site_izinleri=izinler,
        # *_kisisel.md yalniz kisisel_notlar izni VE beyin_kisisel_notlar ayari acikken okunabilir (yoksa deny surer)
        kisisel_okuma=lambda: baglam.izin_var("kisisel_notlar") and bool(ayar.get("beyin_kisisel_notlar", False)))
    baglam.servis_kaydet("koc.istemci", istemci)
    # Istenen yapay zeka modeli (varsayilan Claude Code; harici saglayici yalniz kullanici secerse, yalniz sohbet)
    kasa = anahtar_kasasi.AnahtarKasasi(ayar.get, ayar.set)
    try:                                           # eski bicimde kayitli anahtar (tur|host) yeniden sorulmasin
        _a = saglayici.ayar_oku(ayar.get)
        kasa.bag_yukselt(saglayici.eski_anahtar_bagi(_a), saglayici.anahtar_bagi(_a))
    except Exception:                              # noqa: BLE001
        pass
    saglayici_ayari = lambda: saglayici.ayar_oku(ayar.get)          # noqa: E731
    sohbet_istemcisi = saglayici.SaglayiciIstemcisi(
        istemci, saglayici.ApiIstemci(saglayici_ayari, lambda a: kasa.oku(saglayici.anahtar_bagi(a))),
        saglayici_ayari)                         # ortak servislere kaydedilmez (anahtar baska eklentiye acilmasin)
    def oneri_fn(oneri, mesaj):
        # web acik bir sohbetten (ya da bilinmiyorsa) gelen oneri guvenilmez klasore yazilir (dolayli istem enjeksiyonu)
        web = bool(getattr(istemci, "oturumda_web", True))
        yol = oneri_kutusu.oneri_yaz(oneri, sayfa.sohbet_ozeti(mesaj), web=web)
        t = oneri_kutusu.oneri_temizle(oneri)
        baglam.olay_yolu.yayinla(oy.KOC_ONERISI, {"dosya": yol.name, "baslik": t["baslik"], "oncelik": t["oncelik"]})
        return yol.name

    if oneri_kutusu.gelistirici_kanali_acik_mi(ayar.get):
        oneri_kutusu.klasorleri_hazirla()
    else:
        oneri_fn = None                          # son kullanici kurulumu: gelistirme onerisi kanali yok

    gecmis_kaydi = None
    try:                                        # sohbet gecmisi: yalniz uygulamanin kendi DB'si (ek_koc_* tablolari)
        from .gecmis import SohbetGecmisi
        gecmis_kaydi = SohbetGecmisi(baglam)
    except Exception as e:                      # noqa: BLE001 - gecmis olmadan da Koc calisir
        baglam.log.warning("sohbet geçmişi kurulamadı: %s", e)
    baglam.kenar_sayfasi_kaydet("Koç", sayfa.sayfa_fabrikasi(
        sohbet_istemcisi, api, oneri_fn, gecmis_kaydi,
        hakkinda_ayari=lambda: bool(ayar.get("hakkinda_acik", False)),
        hakkinda_kaydet=lambda v: ayar.set("hakkinda_acik", bool(v)),
        kisisel_dis_fn=lambda: kisisel_dis_acik_mi(baglam)), sira=500)
    baglam.ayar_bolumu_kaydet("koc", "Koç", _ayar_bolumu(baglam, kopru, izinler, kasa), sira=500)

    # Beyin koprusu tetikleri: gun kapanisi (yoklama), gun degisimi, uygulama kapanisi
    if baglam.izin_var("beyin_yazma"):
        kopru.kapanis_izini_hatirla()
        baglam.olay_yolu.abone_ol(oy.UYGULAMA_KAPANIYOR, lambda y: kopru.aktar(neden="uygulama_kapandi"))
        baglam.olay_yolu.abone_ol(oy.GUN_DEGISTI, lambda y: kopru.aktar(gun=y.get("onceki"), neden="gun_degisti"))
        try:
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QApplication
            if QApplication.instance() is not None:
                zamanlayici = QTimer(QApplication.instance())
                zamanlayici.setInterval(60_000)
                zamanlayici.timeout.connect(lambda: kopru.kapanis_denetle())
                zamanlayici.start()
                kopru.zamanlayici = zamanlayici
                baglam.temizlik_kaydet(zamanlayici.stop)            # eklenti kapatilinca durur (yeniden baslatma gerekmez)
        except Exception as e:                  # noqa: BLE001 - yoklama olmasa da diger tetikler calisir
            baglam.log.warning("kapanış yoklaması başlatılamadı: %s", e)
