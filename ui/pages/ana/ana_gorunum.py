"""Ana Menu gorunumu: baslik + gunluk hedef seridi ve oturum sutunu (ders secimi, halka sayac, dugmeler).

Yalniz gorunum kurar; is mantigi core/oturum_makinesi.py + services/mola_asim_servisi.py'dedir.
Kurulan pencere ogeleri sayfaya eski adlariyla baglanir (lbl_date, t_val, t_hint, progress, course_combo,
circular_timer, lbl_time, lbl_course, b_start, b_pause, b_resume, b_reset) - testler ve eski kod bu adlari kullanir.
"""
import logging
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout,
                               QWidget)
from PySide6.QtCore import Qt, QDate

from ui.tokens import COLORS as C, FONTS as F, SPACING as S, SIZES as Z
from ui.components import TextButton, SayacDugmesi, RingTimer
from ui.pages.ana import yuvalar
from core.gun import servis_bugunu

_log = logging.getLogger("derstakip.ui.pages.ana.ana_gorunum")

GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
         "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


# Sinav kisaltmalari buyuk harf kalir ("TYT Matematik" -> "Tyt Matematik" olmasin).
_KISALTMALAR = {"TYT", "AYT", "YKS", "YDT", "LGS", "KPSS", "ALES", "DGS", "YDS", "MSÜ"}


def tr_title(s: str) -> str:
    """Yalnizca GOSTERIM icin: GEOMETRİ -> Geometri (Türkçe i/ı kurallı); TYT/AYT gibi kisaltmalar korunur."""
    out = []
    for ham in (s or "").split():
        if ham.upper() in _KISALTMALAR:
            out.append(ham.upper())
            continue
        w = ham.replace("I", "ı").replace("İ", "i").lower()
        first = w[:1].replace("i", "İ").replace("ı", "I").upper()
        out.append(first + w[1:])
    return " ".join(out)


class Gosterge:
    """Eski kodun lbl_time / lbl_course.setText(...) cagrilari halkaya yonlenir."""
    def __init__(self, fn):
        self._fn = fn
        self._son = ""

    def setText(self, text):
        self._son = text
        self._fn(text)

    def text(self):
        return self._son


def sayfa_kur(sayfa, yan_sutun_kur):
    """Tum sayfa iskeleti: kaydirma alani > baslik + hedef seridi > (ust yuva) > oturum sutunu | yan sutun."""
    outer = QVBoxLayout(sayfa)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    content = QWidget()
    content.setMinimumHeight(660)
    root = QVBoxLayout(content)
    root.setContentsMargins(S["xl"], S["lg"], S["xl"], S["lg"])
    root.setSpacing(0)
    scroll.setWidget(content)
    outer.addWidget(scroll)

    baslik_kur(sayfa, root)
    sayfa._ust_ogeler = []
    # Cekirdek ust ogeler (MainWindow verir: hedef seridi sira=10, oneri karti sira=20) + eklenti kayitlari (UST_YUVA)
    tum = list(getattr(sayfa, "_cekirdek_ust_yuvalar", ()) or ()) + list(yuvalar.UST_YUVA)
    ust_kayitlar = [k for k in tum if getattr(k, "yer", "ust") != "ders_alti"]
    sayfa._ders_alti_kayitlari = [k for k in tum if getattr(k, "yer", "ust") == "ders_alti"]
    if ust_kayitlar:                           # kayit yoksa duzen aynen kalir
        root.addSpacing(S["sm"])
        sayfa._ust_ogeler = yuvalar.yuva_kur(root, ust_kayitlar, sayfa)
        if getattr(sayfa, "hedef_seridi", None) is not None:
            eski_hedef_gizle(sayfa)
    root.addSpacing(S["lg"])

    body = QHBoxLayout()
    body.setSpacing(0)
    body.addLayout(oturum_sutunu_kur(sayfa), 1)
    sep = QFrame()
    sep.setFixedWidth(1)
    sep.setStyleSheet(f"background: {C['iz']};")   # masa zemininde secilen cizgi
    body.addWidget(sep)
    yan = yan_sutun_kur(sayfa)
    body.addWidget(yan)
    root.addLayout(body, 1)
    sayfa.lbl_odak_ipucu = QLabel("Odaktan çıkmak için Esc")
    sayfa.lbl_odak_ipucu.setObjectName("odakIpucu")
    sayfa.lbl_odak_ipucu.setAlignment(Qt.AlignCenter)
    sayfa.lbl_odak_ipucu.setVisible(False)
    root.addWidget(sayfa.lbl_odak_ipucu)
    sayfa._odak_ogeleri = [sep, yan] + list(sayfa._ust_ogeler) + list(sayfa._baslik_ogeleri)   # odak modunda solar
    sayfa.odak_aktif = False
    return root


def odak_modu_uygula(sayfa, aktif, animasyon=True):
    """Odak: yan panel + ayirac + ust yuva solar ve gizlenir; halka tam genislikte ortalanir. Mantik degismez."""
    from PySide6.QtCore import QPropertyAnimation
    from PySide6.QtWidgets import QGraphicsOpacityEffect
    sayfa.odak_aktif = bool(aktif)
    sayfa.lbl_odak_ipucu.setVisible(bool(aktif))
    anims = []
    for w in sayfa._odak_ogeleri:
        w.odakta = bool(aktif)                   # kendini gosteren ogeler (hedef seridi) buna bakar
        eski = getattr(w, "_odak_anim", None)
        if eski is not None:
            eski.stop()
        if not animasyon:
            w.setGraphicsEffect(None)
            w.setVisible(not aktif)
            continue
        fx = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(fx)
        w.setVisible(True)
        a = QPropertyAnimation(fx, b"opacity", w)
        a.setDuration(180)
        a.setStartValue(1.0 if aktif else 0.0)
        a.setEndValue(0.0 if aktif else 1.0)

        def bitti(w=w, aktif=aktif):
            w.setVisible(not aktif)
            w.setGraphicsEffect(None)
        a.finished.connect(bitti)
        w._odak_anim = a
        a.start()
        anims.append(a)
    return anims


def baslik_kur(sayfa, root):
    """Baslik satiri + gunluk hedef seridi + ilerleme cubugu."""
    # Minimal: kenar cubugu zaten "Ana Menü" diyor; baslik yerine yalniz tarih (kucuk, ikincil)
    head = QHBoxLayout()
    sayfa.lbl_date = QLabel()
    sayfa.lbl_date.setObjectName("pageDate")
    head.addWidget(sayfa.lbl_date)
    head.addStretch()
    root.addLayout(head)
    sayfa.baslik_satiri = head                 # eklenti noktasi: baslik_ogesi_ekle (tarih satirinin sag ucu)
    sayfa._baslik_ogeleri = []
    root.addSpacing(S["sm"])

    goal = QHBoxLayout()
    gl = QLabel("Günlük hedef")
    gl.setObjectName("timerSubtitle")
    sayfa.t_val = QLabel("0 dk")
    sayfa.t_val.setStyleSheet(
        f"font-size: {F['size_body']}px; font-weight: {F['weight_semibold']}; "
        f"color: {C['text_primary']}; background: transparent;")
    sayfa.t_hint = QLabel(" / 0 dk · %0")
    sayfa.t_hint.setObjectName("timerSubtitle")
    goal.addWidget(gl)
    goal.addStretch()
    goal.addWidget(sayfa.t_val)
    goal.addWidget(sayfa.t_hint)
    root.addLayout(goal)
    root.addSpacing(6)

    sayfa.progress = QProgressBar()
    sayfa.progress.setRange(0, 100)
    sayfa.progress.setValue(0)
    sayfa.progress.setTextVisible(False)
    sayfa.progress.setFixedHeight(Z["progress_bar"])
    root.addWidget(sayfa.progress)
    sayfa.lbl_hedef_baslik = gl


def baslik_ogesi_ekle(sayfa, oge):
    """Tarih satirinin sag ucuna kucuk bir oge ekler (or. site engeli rozeti). Odak modunda ust ogelerle gizlenir;
    gizliyken yeri korunur (satir yuksekligi degismez). Yalniz yerlesim; mantik yok."""
    sp = oge.sizePolicy()
    sp.setRetainSizeWhenHidden(True)
    oge.setSizePolicy(sp)
    sayfa.baslik_satiri.addWidget(oge)
    sayfa._baslik_ogeleri.append(oge)
    odak = getattr(sayfa, "_odak_ogeleri", None)
    if odak is not None and oge not in odak:   # sayfa kurulduktan sonra eklendiyse
        odak.append(oge)
    if getattr(sayfa, "odak_aktif", False):    # odak surerken eklendiyse odaktan cikana dek gizli
        oge.odakta = True
        oge.setVisible(False)
    return oge


def eski_hedef_gizle(sayfa):
    """Hedef seridi (P3) varken eski 'Gunluk hedef' satiri + ilerleme cubugu gizlenir (tek hedef gosterimi).
    Ogeler silinmez: eski kod/testler t_val, t_hint, progress'e yazmaya devam edebilir."""
    for w in (sayfa.lbl_hedef_baslik, sayfa.t_val, sayfa.t_hint, sayfa.progress):
        w.setVisible(False)


def oturum_sutunu_kur(sayfa):
    """Sol sutun: ders secimi (+ gunu sifirla), halka sayac, oturum dugmeleri. Odak sayacta; baslik yok."""
    col = QVBoxLayout()
    col.setContentsMargins(0, 0, S["xl"], 0)
    col.setSpacing(S["sm"])

    top = QHBoxLayout()
    top.setSpacing(S["xs"])
    sayfa.course_combo = QComboBox()
    sayfa.course_combo.setFixedHeight(Z["combo_height"])
    sayfa.course_combo.setMinimumWidth(200)
    sayfa.course_combo.setCursor(Qt.PointingHandCursor)
    sayfa.course_combo.setToolTip("Çalışılacak ders")
    sayfa.course_combo.currentIndexChanged.connect(sayfa._on_course_changed)
    sayfa.course_combo.currentIndexChanged.connect(
        lambda _i: sayfa.circular_timer.set_ders_rengi(_ders_rengi(sayfa)))
    btn_reset_day = TextButton("Sıfırla")
    btn_reset_day.setToolTip("Günü sıfırla: bugünkü oturumlar silinir (önce sorar)")
    btn_reset_day.clicked.connect(sayfa._reset_today)
    top.addStretch()
    top.addWidget(sayfa.course_combo)
    top.addWidget(btn_reset_day)
    top.addStretch()
    secici = QVBoxLayout()                     # ders secici + altindaki ikincil satir: siki aralik
    secici.setSpacing(S["xxs"])
    secici.addLayout(top)
    col.addLayout(secici)
    sayfa.btn_gunu_sifirla = btn_reset_day
    # Ders secicinin hemen altinda tek satir ikincil oge (oneri: "Öneri: Kimya · 20 dk  Başka"); yoksa yer kaplamaz
    sayfa._ders_alti_ogeler = []
    if getattr(sayfa, "_ders_alti_kayitlari", None):
        alt = QHBoxLayout()
        alt.setContentsMargins(0, 0, 0, 0)
        alt.addStretch()
        sayfa._ders_alti_ogeler = yuvalar.yuva_kur(alt, sayfa._ders_alti_kayitlari, sayfa)
        alt.addStretch()
        secici.addLayout(alt)

    col.addStretch(1)
    sayfa.circular_timer = RingTimer()
    sayfa.lbl_time = Gosterge(sayfa.circular_timer.set_time)
    sayfa.lbl_course = Gosterge(sayfa.circular_timer.set_subtitle)
    col.addWidget(sayfa.circular_timer, 0, Qt.AlignHCenter)
    col.addStretch(1)

    btns = QHBoxLayout()
    btns.setSpacing(S["xs"])
    # Ilk projedeki sayac dugmeleri (SayacDugmesi: 40 px hap, dolgusuz ikincil). Tek birincil (mavi) dugme:
    # hangisi oldugu oturum_dugmelerini_uygula'da modla belirlenir. Durdur kirmizi metin (yikici eylem).
    sayfa.b_start = SayacDugmesi("Başlat", "primary")
    sayfa.b_start.clicked.connect(sayfa._start_session)
    sayfa.b_pause = SayacDugmesi("Duraklat", "ghost")
    sayfa.b_pause.clicked.connect(sayfa._pause_session)
    sayfa.b_resume = SayacDugmesi("Devam", "ghost")
    sayfa.b_resume.clicked.connect(sayfa._resume_session)
    sayfa.b_reset = SayacDugmesi("Durdur", "danger")
    sayfa.b_reset.clicked.connect(sayfa._stop_session)
    btns.addStretch()
    for b in (sayfa.b_start, sayfa.b_pause, sayfa.b_resume, sayfa.b_reset):
        btns.addWidget(b)
    btns.addStretch()
    col.addLayout(btns)
    col.addSpacing(S["md"])
    return col


def tarih_guncelle(sayfa):
    """Mantiksal gun (04:00'te baslar; gece 01:00'de hala dunun tarihi gorunur - hedef/ozet ile ayni gun)."""
    d = servis_bugunu(getattr(sayfa, "services", None))
    sayfa.lbl_date.setText(f"{d.day} {AYLAR[d.month - 1]} {d.year}, {GUNLER[d.weekday()]}")


def hedef_goster(sayfa, calisma_metni, hedef_metni, yuzde):
    sayfa.progress.setValue(yuzde)
    sayfa.t_val.setText(calisma_metni)
    sayfa.t_hint.setText(f" / {hedef_metni} · %{yuzde}")


def oturum_dugmelerini_uygula(sayfa, dd):
    """dd: OturumDurumu.dugmeler() sozlugu."""
    sayfa.b_start.setEnabled(dd["baslat"])
    sayfa.b_pause.setEnabled(dd["duraklat"])
    sayfa.b_resume.setEnabled(dd["devam"])
    sayfa.b_reset.setEnabled(dd["durdur"])
    gunu_sifirla = getattr(sayfa, "btn_gunu_sifirla", None)
    if gunu_sifirla is not None:
        # Gunu sifirla yalniz bostayken: oturum/mola/asim surerken silmek makineyi tutarsiz birakir (mola sayarken
        # halka "Başlamaya hazır · 00:00" der). Baslat'in etkinligi bostaki durumla aynidir.
        bos = getattr(getattr(sayfa, "_makine", None), "durum", None)
        gunu_sifirla.setEnabled(getattr(bos, "mod", "BOS") == "BOS")
    try:
        durum = sayfa._makine.durum
        mod = durum.mod
        # Birincil eylem: Devam (mola/duraklama/asim) > Duraklat (calisirken) > Baslat (bosta)
        if dd["devam"]:
            birincil = sayfa.b_resume
        elif dd["duraklat"]:
            birincil = sayfa.b_pause
        else:
            birincil = sayfa.b_start
        for b in (sayfa.b_start, sayfa.b_pause, sayfa.b_resume, sayfa.b_reset):
            ikincil = "danger" if b is sayfa.b_reset else "ghost"
            b.set_variant("primary" if b is birincil else ikincil)
        sayfa.circular_timer.set_durum(mod)
        sayfa.circular_timer.set_ders_rengi(_ders_rengi(sayfa))
    except Exception as e:                      # gorunum hatasi is mantigini bozmasin
        _log.warning(f"[ana_gorunum] durum gorunumu: {e}")


def _ders_rengi(sayfa):
    cid = getattr(sayfa, "current_course_id", None)
    if not cid or not getattr(sayfa, "services", None):
        return None
    try:
        c = sayfa.services.courses.get(cid)
        return c["color"] if c else None
    except Exception:
        return None
