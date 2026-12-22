"""Program sayfasinin cizimleri (program_page'den ayrildi): haftalik tablo (gun durumlari, satirlar, toplamlar) ve
bugunun programi + mola kilidi karti. ProgramPage bu sinifi karisim (mixin) olarak alir; durum ProgramPage'dedir."""
import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.pages.program_gorsel import UYARI, Cubuk, YiginCubuk, ikon_pixmap
from ui.tokens import COLORS as C, RADIUS
from core.gun import ilerleme_yuzdesi
from services.program_servisi import GUN_ADLARI, YUKSEK_EK_ORAN
from ui.pages.program_yardimci import (
    GUN_KISA, AY_UZUN, SATIR_H, dk_yaz, kalan_yaz, hafta_etiketi, _alfa, _etiket, _seffaf, _temizle, _nokta,
)


class ProgramCizimleri:
    """ProgramPage karisimi: yalniz cizim; alanlar (tablo_izgara, lbl_*, kilit_karti ...) ProgramPage._build_ui'da kurulur."""

    # ---- tablo
    def _gun_durumlari(self, gunler, iptaller, planlar, bugun):
        """Gecmis gunler icin (durum, yapilan_dk): durum 'tamam' | '%N' | 'iptal' | ''. Salt okuma (program.ilerleme)."""
        durum, yapilan = [""] * 7, [0] * 7
        for i, g in enumerate(gunler):
            if iptaller[i]:
                durum[i] = "iptal"
                continue
            if g > bugun or not planlar[i]:
                continue
            try:
                ilr = self.program.ilerleme(g)
            except Exception:
                continue
            yapilan[i] = int(ilr.get("sayilan_sn", 0) or 0) // 60
            if g < bugun:
                durum[i] = "tamam" if ilr.get("tamam") else f"%{ilr.get('yuzde', 0)}"
            elif ilr.get("tamam"):
                durum[i] = "tamam"
        return durum, yapilan

    def _tabloyu_ciz(self, dersler, hafta, bugun, ilk=False):
        g = self.tablo_izgara
        _temizle(g)
        for c in range(0, 10):
            g.setColumnMinimumWidth(c, 0)
            g.setColumnStretch(c, 0)
        for r in range(0, g.rowCount() + 1):
            g.setRowMinimumHeight(r, 0)
            g.setRowStretch(r, 0)
        gunler, planlar, iptaller = hafta["gunler"], hafta["planlar"], hafta["iptal"]
        self._hayalet.setEnabled(ilk and bool(dersler))
        self.tablo_kaydirma.setVisible(bool(dersler))
        self.bos_kap.setVisible(ilk or not dersler)
        if not dersler:
            self.lbl_bos_baslik.setText("Önce ders ekle")
            self.lbl_bos_metin.setText("Dersler sayfasından ekleyebilirsin.")
            self.bos_ikon.setVisible(True)
            self.btn_olustur.setVisible(False)
        elif ilk:
            self.lbl_bos_baslik.setText("Haftalık programını kur")
            self.lbl_bos_metin.setText("Her ders için günlük dakikayı yaz; program her hafta tekrarlanır.")
            self.bos_ikon.setVisible(False)
            self.btn_olustur.setVisible(True)
            self.btn_olustur.setEnabled(self.btn_duzenle.isEnabled())
        g.setColumnMinimumWidth(0, 132)
        g.setColumnMinimumWidth(8, 76)
        for c in range(1, 8):
            g.setColumnStretch(c, 1)
            g.setColumnMinimumWidth(c, 64)
        gosterilen = dersler[:3] if ilk else dersler
        n = len(gosterilen)
        son_satir = 2 + 2 * n + 1                                              # alt toplam satiri
        bugun_sutun = gunler.index(bugun) + 1 if bugun in gunler else None
        if bugun_sutun:                                                        # bugun sutunu: ilk eklenir -> en altta
            tint = QFrame()
            tint.setObjectName("pBugunTint")
            g.addWidget(tint, 0, bugun_sutun, (son_satir + 1) if not ilk else (son_satir - 1), 1)
        gelecek_hafta = gunler[0] > bugun
        durum, yapilan = ([""] * 7, [0] * 7) if (ilk or gelecek_hafta) else self._gun_durumlari(gunler, iptaller, planlar, bugun)
        for i in range(7):
            if iptaller[i]:
                durum[i] = "iptal"

        # baslik satiri
        g.setRowMinimumHeight(0, 60)
        l = _etiket("Ders", "pGunKisa")
        g.addWidget(l, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        for i, d in enumerate(gunler):
            h = _seffaf(QWidget())
            v = QVBoxLayout(h)
            v.setContentsMargins(0, 4, 0, 4)
            v.setSpacing(0)
            bugun_mu = (i + 1 == bugun_sutun)
            l1 = _etiket("Bugün" if bugun_mu else GUN_KISA[i], "pGunBugun" if bugun_mu else "pGunKisa")
            l1.setAlignment(Qt.AlignCenter)
            l2 = _etiket(str(d.day), "pGunTarih")
            l2.setAlignment(Qt.AlignCenter)
            v.addWidget(l1)
            v.addWidget(l2)
            l3 = QLabel()
            l3.setObjectName("pGunDurum")
            l3.setFixedHeight(14)
            l3.setAlignment(Qt.AlignCenter)
            if durum[i] == "tamam":
                l3.setPixmap(ikon_pixmap("tick", "", 12))
                l3.setToolTip("Tamamlandı")
            elif durum[i]:
                l3.setText(durum[i])                                          # "%70" / "iptal"
            v.addWidget(l3)
            ek = {"tamam": " (tamamlandı)", "iptal": " (iptal edildi)"}.get(durum[i], f" ({durum[i]})" if durum[i] else "")
            h.setAccessibleName(f"{GUN_ADLARI[i]} {d.day} {AY_UZUN[d.month - 1]}{ek}")
            g.addWidget(h, 0, i + 1)
        l = _etiket("Hafta", "pGunKisa")
        l.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        g.addWidget(l, 0, 8, Qt.AlignRight | Qt.AlignVCenter)

        gun_toplam, haftalik_toplam = [0] * 7, 0
        gun_dilim = [[] for _ in range(7)]
        ozet = []
        en_uzun = 0
        for k, d in enumerate(gosterilen):
            r = 2 + 2 * k
            g.addWidget(self._ayirici(), r - 1, 0, 1, 9)
            g.setRowMinimumHeight(r, SATIR_H)
            renk = self._renk(d)
            ad = _seffaf(QWidget())
            ah = QHBoxLayout(ad)
            ah.setContentsMargins(0, 0, 0, 0)
            ah.setSpacing(8)
            ah.addWidget(_nokta(renk))
            ad_lbl = _etiket(d["name"], "pGovdeKalin")
            ah.addWidget(ad_lbl)
            ah.addStretch()
            g.addWidget(ad, r, 0)
            ad_lbl.ensurePolished()                                            # QSS yazi tipi uygulansin
            ad_lbl.setMinimumWidth(ad_lbl.sizeHint().width())                   # ders adi ASLA kesilmez
            en_uzun = max(en_uzun, ad_lbl.sizeHint().width())
            ders_toplam = 0
            for i in range(7):
                dk = planlar[i].get(d["id"], 0)
                if dk > 0:
                    soluk = iptaller[i]
                    hap = QLabel(f"{dk} dk")
                    hap.setAlignment(Qt.AlignCenter)
                    hap.setFixedHeight(26)
                    hap.setMinimumWidth(52)
                    hap.setStyleSheet(
                        f"background: {_alfa(renk, 0.07 if soluk else 0.16)}; "
                        f"color: {C['text_muted'] if soluk else C['text_primary']}; border-radius: {RADIUS['btn_sm']}px; "
                        f"padding: 0 8px; font-size: 12px; font-weight: 600;")
                    g.addWidget(hap, r, i + 1, Qt.AlignCenter)
                    gun_dilim[i].append((renk, dk))
                else:
                    g.addWidget(_etiket("·", "pSoluk"), r, i + 1, Qt.AlignCenter)
                ders_toplam += dk
                gun_toplam[i] += dk
            haftalik_toplam += ders_toplam
            t = _etiket(dk_yaz(ders_toplam), "pYardimci")
            t.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(t, r, 8, Qt.AlignRight | Qt.AlignVCenter)
            if ders_toplam:
                ozet.append(f"{d['name']}: {dk_yaz(ders_toplam)}")
        g.setColumnMinimumWidth(0, max(132, en_uzun + 8 + 8 + 16))               # nokta + bosluk + kenar payi
        if not ilk:                                                            # alt toplam satiri
            g.addWidget(self._ayirici(), son_satir - 1, 0, 1, 9)
            g.setRowMinimumHeight(son_satir, 54)
            g.addWidget(_etiket("Günlük toplam", "pYardimci"), son_satir, 0, Qt.AlignLeft | Qt.AlignVCenter)
            for i in range(7):
                hucre = _seffaf(QWidget())
                hv = QVBoxLayout(hucre)
                hv.setContentsMargins(0, 0, 0, 0)
                hv.setSpacing(5)
                hv.addWidget(YiginCubuk(56, 6, gun_dilim[i]), 0, Qt.AlignHCenter)
                x = _etiket(dk_yaz(gun_toplam[i]), "pToplam" if gun_toplam[i] else "pToplamSoluk")
                x.setAlignment(Qt.AlignCenter)
                hv.addWidget(x, 0, Qt.AlignHCenter)
                g.addWidget(hucre, son_satir, i + 1, Qt.AlignCenter)
            x = _etiket(dk_yaz(haftalik_toplam), "pToplam")
            x.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            g.addWidget(x, son_satir, 8, Qt.AlignRight | Qt.AlignVCenter)
            g.setRowStretch(son_satir + 1, 1)

        # haftalik ozet: yapilan / plan + yesil cubuk + yuzde (gelecek haftada yalniz toplam)
        yap = sum(yapilan[i] for i in range(7) if not iptaller[i])
        if haftalik_toplam <= 0:
            self.lbl_haftalik_toplam.setText("Toplam —")
        elif gelecek_hafta:
            self.lbl_haftalik_toplam.setText(f"Toplam {dk_yaz(haftalik_toplam)}")
        else:
            self.lbl_haftalik_toplam.setText(f"{dk_yaz(yap) if yap else '0 dk'} / {dk_yaz(haftalik_toplam)}")
        oran = ilerleme_yuzdesi(yap, haftalik_toplam)
        cubuk_var = haftalik_toplam > 0 and not gelecek_hafta
        self.ozet_cubuk.yuzde_ayarla(oran)
        self.ozet_cubuk.setVisible(cubuk_var)
        self.lbl_haftalik_yuzde.setText(f"%{oran}")
        self.lbl_haftalik_yuzde.setVisible(cubuk_var)
        self.ozet_kap.setVisible(not ilk)
        self.tablo_kaydirma.setAccessibleDescription(
            f"{hafta_etiketi(self._hafta)} haftası. Haftalık toplam {dk_yaz(haftalik_toplam)}. " + "; ".join(ozet) + ".")
        self._haftalik_toplam_dk = haftalik_toplam
        self._gun_durumu = durum
        self._tablo_yuksekligi()

    # ---- bugunun programi + mola kilidi
    def _ders_satiri(self, d, x, uyar):
        satir = _seffaf(QWidget())
        satir.setFixedHeight(26)
        h = QHBoxLayout(satir)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        renk = self._renk(d)
        h.addWidget(_nokta(renk))
        ad = _etiket(d["name"], "pGovde")
        h.addWidget(ad)
        ad.ensurePolished()
        ad.setMinimumWidth(max(82, ad.sizeHint().width()))
        cubuk = Cubuk(6, min(100, x["yapilan_sn"] / max(1, x.get("hedef_sn", x["hedef_dk"] * 60)) * 100), renk)
        h.addWidget(cubuk, 1)
        yap = int(x["yapilan_sn"] // 60)
        borc_dk = int(math.ceil(x.get("borc_sn", 0) / 60))
        sayi = _etiket(f"{yap} / {x['hedef_dk'] + borc_dk} dk" if borc_dk else f"{yap} / {x['hedef_dk']} dk", "pYardimci")
        if uyar and x.get("plan_dk", x["hedef_dk"]) != x["hedef_dk"]:
            sayi.setText(sayi.text() + f" · plan {x['plan_dk']}")       # etkin hedef + plan birlikte
        sayi.setMinimumWidth(70)
        sayi.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        h.addWidget(sayi)
        return satir

    def _bugunu_ciz(self, dersler, bugun):
        ilr = self.program.ilerleme(bugun)
        kilit = self.program.kilit_ozeti(bugun, self.zorlama_seviyesi())
        self.lbl_bugun_tarih.setText(f"{bugun.day} {AY_UZUN[bugun.month - 1]}, {GUN_ADLARI[bugun.weekday()]}")
        _temizle(self.bugun_satirlar)
        adlar = {d["id"]: d for d in dersler}
        plan_var = ilr["plan_var"]
        uyar = ilr.get("mod") == "uyarlanir"
        if uyar and plan_var and not ilr["iptal"]:
            self.lbl_hedef_plan.setText(f"Bugünkü hedef {ilr.get('etkin_dk', 0)} dk · plan {ilr.get('plan_dk', 0)} dk")
            self.lbl_hedef_plan.setToolTip("Bugünkü hedef son iki haftandaki gerçek çalışmana göre ayarlanır; "
                                           "plan, ulaşmak istediğin ideal süredir.")
        else:
            self.lbl_hedef_plan.setText("")
        self.lbl_hedef_plan.setVisible(bool(self.lbl_hedef_plan.text()))
        if self.zorlama_seviyesi() == "siki":      # Yuksek: ekran kilit karti ile ayni olcuyu (hedef + ek oran) kullanir
            tamam, kalan_sn = not kilit["kilitli"], kilit["kalan_sn"]
        else:
            tamam, kalan_sn = ilr["tamam"], ilr["kalan_sn"]
        if plan_var and ilr["iptal"]:
            self.lbl_kalan_buyuk.setText("İptal")
            self.lbl_kalan_alt.setText("bugün için")
        elif plan_var:
            self.lbl_kalan_buyuk.setText(kalan_yaz(kalan_sn) if not tamam else "Tamam")
            self.lbl_kalan_alt.setText(f"kaldı · %{ilr['yuzde']}" if not tamam else f"%{ilr['yuzde']}")
        else:
            self.lbl_kalan_buyuk.setText("—")
            self.lbl_kalan_alt.setText("plan yok")
        borc_sn = ilr["borc_sn"] if plan_var else ilr.get("genel_borc_sn", 0)
        if borc_sn > 0 and not ilr["iptal"]:
            ek = " Bugünün hedefine eklendi." if plan_var else ""
            self.lbl_borc.setText(f"Dünden borç: {dk_yaz(int(math.ceil(borc_sn / 60)))}.{ek}")
        else:
            self.lbl_borc.setText("")
        self.lbl_borc.setVisible(bool(self.lbl_borc.text()))
        self.halka.yuzde_ayarla(ilr["yuzde"], dolu=plan_var and not ilr["iptal"])
        for x in ilr["dersler"]:
            d = adlar.get(x["ders_id"], {"name": f"Ders {x['ders_id']}", "id": x["ders_id"]})
            self.bugun_satirlar.addWidget(self._ders_satiri(d, x, uyar))
        alt = False
        if ilr["iptal"]:
            kayit = self.program.iptal_kaydi(bugun)
            self.lbl_bugun_bos.setText(f"Bugün iptal edildi. Sebep: {kayit['sebep']}.")
        elif not plan_var:
            self.lbl_bugun_bos.setText("Bugün için plan yok.")
            alt = bool(getattr(self, "_ilk", False))
        elif tamam:
            self.lbl_bugun_bos.setText("Bugünkü hedef tamamlandı. Mola açık." if uyar
                                       else "Program tamamlandı. Mola açık.")
        else:
            self.lbl_bugun_bos.setText("")
        self.lbl_bugun_bos.setObjectName("pGovdeKalin" if not plan_var else "pYardimci")
        self.lbl_bugun_bos.style().unpolish(self.lbl_bugun_bos)
        self.lbl_bugun_bos.style().polish(self.lbl_bugun_bos)
        self.lbl_bugun_bos.setVisible(bool(self.lbl_bugun_bos.text()))
        self.lbl_bugun_bos_alt.setVisible(alt)
        self.btn_bugunu_duzenle.setEnabled(True)
        self.btn_bugunu_duzenle.setVisible(bool(dersler))
        self.btn_iptal.setEnabled(plan_var and not ilr["iptal"])

        kilitli = kilit["kilitli"]
        self.ikon_kilit.setPixmap(ikon_pixmap("lock" if kilitli else "unlock", C["text_primary"], 18))
        uyari = bool(kilit.get("uyari"))
        hedef_satiri = (f" Bugünkü hedef {kilit.get('etkin_dk', 0)} dk · plan {kilit.get('plan_dk', 0)} dk."
                        if uyar else "")
        if uyari:                                   # Dusuk: kilit yok ama program bitmedi
            self.lbl_kilit_baslik.setText("Mola serbest · hedef bitmedi" if uyar else "Mola serbest · program bitmedi")
            self.lbl_kilit_metin.setText(f"Kalan {kalan_yaz(kilit['kalan_sn'])}. Düşük seviyede mola kilitlenmez; "
                                         "kullanırsan yalnızca uyarı gösterilir." + hedef_satiri)
        elif kilitli and uyar:                      # sebep: Orta toplam bazli, Yuksek ders bazli (servisten)
            self.lbl_kilit_baslik.setText("Mola kilitli")
            self.lbl_kilit_metin.setText(f"{kilit['sebep']} Kalan {kalan_yaz(kilit['kalan_sn'])}." + hedef_satiri)
        elif kilitli:
            self.lbl_kilit_baslik.setText("Mola kilitli")
            if self.zorlama_seviyesi() == "siki":
                self.lbl_kilit_metin.setText(f"Hedefler %{int(YUKSEK_EK_ORAN * 100)} ek hedefle bitince açılır. "
                                             f"Kalan {kalan_yaz(kilit['kalan_sn'])}.")
            else:
                self.lbl_kilit_metin.setText(f"Program bitince açılır. Kalan {kalan_yaz(kilit['kalan_sn'])}.")
        else:
            self.lbl_kilit_baslik.setText("Mola açık")
            self.lbl_kilit_metin.setText(kilit["sebep"] or "Bugün için plan yok.")
        # uyari tonu: amber (mavi yalniz birincil dugmede)
        self.lbl_kilit_baslik.setStyleSheet(f"color: {UYARI};" if uyari else "")
        self.kilit_karti.setAccessibleName("Mola kilidi: " + ("kilitli" if kilitli else ("serbest, program bitmedi" if uyari else "açık")))
        self.durum = {"kilitli": kilitli, "ilerleme": ilr, "kilit": kilit}
