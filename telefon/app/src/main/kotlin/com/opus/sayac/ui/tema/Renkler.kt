package com.opus.sayac.ui.tema

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color

/**
 * Bir renk paleti. İki palet var: [KAGIT] (aydınlık, Opus Sayaç prototipi Aralık 2026) ve [GECE] (aynı dilin koyu
 * karşılığı). Durum renkleri iki biçimde: `durum*` DOLGU içindir (halka, şerit, nokta, çubuk); yazı ve simge için
 * okunur tonları `yazi*`.
 */
class Palet(
    val koyu: Boolean,
    val bgWindow: Color, val bgSidebar: Color, val fill: Color, val bgSelected: Color, val border: Color,
    val textPrimary: Color, val textSecondary: Color, val textMuted: Color,
    val durumCalisma: Color, val durumMola: Color, val durumAsim: Color, val danger: Color, val accentBtn: Color,
    val yaziYesil: Color, val yaziMola: Color, val yaziAmber: Color,
    val golge: Color, val kobaltGolge: Color, val fosfor: Color, val kagitYazi: Color, val halkaIzi: Color,
    val izYesil: Color, val izMola: Color, val izAmber: Color, val okSerit: Color, val griSerit: Color, val veriTel: Color,
    val isiRampasi: List<Color>, val perde: Color,
    /** Parlak durum dolgusunun (yeşil tuş vb.) üstündeki yazı; iki temada da koyu. */
    val dolguYazi: Color = Color(0xFF1D2230),
) {
    companion object {
        val KAGIT = Palet(
            koyu = false,
            bgWindow = Color(0xFFE6E1D6), bgSidebar = Color(0xFFFBF9F4), fill = Color(0xFFECE8DF),
            bgSelected = Color(0xFFE3DFD5), border = Color(0xFFDDDAD2),
            textPrimary = Color(0xFF1D2230), textSecondary = Color(0xFF5A6072), textMuted = Color(0xFF878B97),
            durumCalisma = Color(0xFF35C987), durumMola = Color(0xFF4DC8C0), durumAsim = Color(0xFFF5A623),
            danger = Color(0xFFC8352B), accentBtn = Color(0xFF2B45C9),
            yaziYesil = Color(0xFF16734B), yaziMola = Color(0xFF17807A), yaziAmber = Color(0xFF9A5B00),
            golge = Color(0xFFCFC8B8), kobaltGolge = Color(0xFF1B2C85), fosfor = Color(0xFFF4D27A),
            kagitYazi = Color(0xFFFFFFFF), halkaIzi = Color(0xFFD9D3C6),
            izYesil = Color(0xFFBFEBD5), izMola = Color(0xFFC9EEEA), izAmber = Color(0xFFFBE3B8),
            okSerit = Color(0xFFD4F2E3), griSerit = Color(0xFFECE8DF), veriTel = Color(0xFF8C9CE6),
            isiRampasi = listOf(Color(0xFFF1EFEA), Color(0xFFC9D1F3), Color(0xFF8C9CE6), Color(0xFF5068D6), Color(0xFF2B45C9)),
            perde = Color(0x7314161C),
        )
        val GECE = Palet(
            koyu = true,
            bgWindow = Color(0xFF15171D), bgSidebar = Color(0xFF21242C), fill = Color(0xFF2A2D36),
            bgSelected = Color(0xFF333743), border = Color(0xFF383C48),
            textPrimary = Color(0xFFEFECE4), textSecondary = Color(0xFFA6AAB6), textMuted = Color(0xFF7A7F8C),
            durumCalisma = Color(0xFF35C987), durumMola = Color(0xFF4DC8C0), durumAsim = Color(0xFFF5A623),
            danger = Color(0xFFFF6B5E), accentBtn = Color(0xFF4A63E0),
            yaziYesil = Color(0xFF5FD9A0), yaziMola = Color(0xFF6FD6CF), yaziAmber = Color(0xFFF5B84A),
            golge = Color(0xFF0B0C10), kobaltGolge = Color(0xFF16226A), fosfor = Color(0xFFF4D27A),
            kagitYazi = Color(0xFFFFFFFF), halkaIzi = Color(0xFF353946),
            izYesil = Color(0xFF1F4A37), izMola = Color(0xFF1D4644), izAmber = Color(0xFF4A3B1F),
            okSerit = Color(0xFF1C3B2E), griSerit = Color(0xFF2A2D36), veriTel = Color(0xFF8C9CE6),
            isiRampasi = listOf(Color(0xFF2A2D36), Color(0xFF2F3F7E), Color(0xFF3A52AE), Color(0xFF4562D2), Color(0xFF7C95FF)),
            perde = Color(0x8C000000),
        )
    }
}

/**
 * Renk tokenları. Adlar PC `ui/tokens.py` ile aynı; değerler etkin paletten okunur ([aktif], Compose durumu: tema
 * değişince ekranlar kendiliğinden yeniden çizilir). Uygulamadaki TEK hex kaynağı bu dosyadır.
 */
object OpusRenk {
    var aktif by mutableStateOf(Palet.KAGIT)

    val bgWindow: Color get() = aktif.bgWindow          // masa
    val bgSidebar: Color get() = aktif.bgSidebar        // kâğıt (kart, sekme çubuğu, alt sayfa)
    val fill: Color get() = aktif.fill
    val bgSelected: Color get() = aktif.bgSelected
    val border: Color get() = aktif.border
    val textPrimary: Color get() = aktif.textPrimary    // mürekkep
    val textSecondary: Color get() = aktif.textSecondary
    val textMuted: Color get() = aktif.textMuted
    val durumCalisma: Color get() = aktif.durumCalisma
    val durumMola: Color get() = aktif.durumMola
    val durumAsim: Color get() = aktif.durumAsim
    val danger: Color get() = aktif.danger
    val accentBtn: Color get() = aktif.accentBtn        // kobalt
    val yaziYesil: Color get() = aktif.yaziYesil
    val yaziMola: Color get() = aktif.yaziMola
    val yaziAmber: Color get() = aktif.yaziAmber
    val golge: Color get() = aktif.golge
    val kobaltGolge: Color get() = aktif.kobaltGolge
    val fosfor: Color get() = aktif.fosfor
    val kagitYazi: Color get() = aktif.kagitYazi
    val dolguYazi: Color get() = aktif.dolguYazi
    val halkaIzi: Color get() = aktif.halkaIzi
    val izYesil: Color get() = aktif.izYesil
    val izMola: Color get() = aktif.izMola
    val kenarYesil: Color get() = aktif.textPrimary
    val izAmber: Color get() = aktif.izAmber
    val okSerit: Color get() = aktif.okSerit
    val griSerit: Color get() = aktif.griSerit
    val veriTel: Color get() = aktif.veriTel

    /** Dürtü haritası ısı rampası (tek tonlu kobalt). İndeks = dürtü sayısı (0 boş, 1, 2, 3, 4 ve üstü). */
    val isiRampasi: List<Color> get() = aktif.isiRampasi

    /** Alt sayfa perdesi. */
    val perde: Color get() = aktif.perde

    /** "+ Yeni ders" ile eklenen dersin renk verisi (PC'ye "#RRGGBB" metni gider; PC'de değiştirilebilir). */
    const val YENI_DERS_HEX = "#35C987"
}
