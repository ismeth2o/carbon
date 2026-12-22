"""Koç kapisi ve kosesinin kullaniciya gorunen metinleri ve kisaltma yardimcisi (ui/koc_kapisi'ndan ayrildi)."""


KOC_KIMLIK = "koc"
KOC_SAYFA_ADI = "Koç"

ONERI_NOTU = "Öneri yöneticiye iletildi, onayın olmadan uygulanmaz."
ONERI_NOTR_NOTU = "Koç bir öneri yaptı; onayın olmadan uygulanmaz."      # kaydedildigi dogrulanamazsa
GONDERILEMEDI_METNI = "Soru gönderilemedi; ayrıntı için Koç sayfasına bak."
KAPALI_METNI = "Koç kapalı. İzinlerini onaylayınca açılır; onayın olmadan hiçbir şey çalışmaz."
IZIN_BEKLIYOR_METNI = "Koç açık ama izinleri henüz onaylanmadı."
ONAY_YOK_METNI = "Onay verilmedi; Koç kapalı kaldı. İstediğin zaman yeniden deneyebilirsin."
YENIDEN_AC_METNI = "Koç etkinleştirildi. Uygulamayı yeniden açınca çalışmaya başlar."
BULUNAMADI_METNI = "Koç eklentisi bulunamadı ya da bilgileri okunamadı."
CLAUDE_YOK_METNI = ("Claude Code bu bilgisayarda bulunamadı. Claude Code'u kurup bir kez `claude` yazarak giriş yap "
                    "ya da Ayarlar > Koç bölümünden claude.exe yolunu göster.")
MESGUL_METNI = "Koç şu an başka bir soruyu yanıtlıyor; biraz sonra tekrar dene."
DUSUNUYOR_METNI = "Koç düşünüyor…"
BALON_IPUCU = "Koç ile konuş"
BALON_ACIK_IPUCU = "Koç panelini kapat (Esc)"
YENI_YANIT_METNI = "Yeni yanıt var"
BILDIRIM_TURLERI = ("koc", "oneri")       # hata/bilgi icin bildirim noktasi yanmaz
KISA_SINIR = 300                          # panel ~340 px: birkac satir; tam metin Koç sayfasinda


def kisa_metin(metin, sinir=KISA_SINIR):
    """Tek satira indirger ve sinirda keser (kutu icin)."""
    t = " ".join(str(metin or "").split())
    return t if len(t) <= sinir else t[:sinir - 1].rstrip() + "…"
