package com.opus.sayac.ui.tema

import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge

/** Ayarlar > Tema seçimi. Varsayılan aydınlık (Kâğıt). */
enum class TemaSecimi(val ad: String) { ACIK("Aydınlık"), KOYU("Karanlık"), SISTEM("Sistem") }

/**
 * Tema tercihi: yalnız bu cihazda (SharedPreferences), eşitlenmez. Görünümden başka hiçbir şeye etkisi yoktur.
 * "Sistem" seçiliyken telefonun karanlık modu değişince etkinlik yeniden kurulur ve [uygula] yeni paleti seçer.
 */
object TemaTercihi {
    private const val DOSYA = "opus_tema"
    private const val ANAHTAR = "tema"

    fun oku(b: Context): TemaSecimi = runCatching {
        TemaSecimi.valueOf(b.applicationContext.getSharedPreferences(DOSYA, Context.MODE_PRIVATE).getString(ANAHTAR, null) ?: "ACIK")
    }.getOrDefault(TemaSecimi.ACIK)

    fun palet(b: Context, s: TemaSecimi = oku(b)): Palet = when (s) {
        TemaSecimi.ACIK -> Palet.KAGIT
        TemaSecimi.KOYU -> Palet.GECE
        TemaSecimi.SISTEM -> if ((b.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) ==
            Configuration.UI_MODE_NIGHT_YES) Palet.GECE else Palet.KAGIT
    }

    /** Etkin paleti ve durum / gezinme çubuğu simge rengini tercihe göre ayarlar. */
    fun uygula(e: ComponentActivity) {
        val p = palet(e)
        OpusRenk.aktif = p
        val stil = if (p.koyu) SystemBarStyle.dark(Color.TRANSPARENT) else SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
        e.enableEdgeToEdge(stil, stil)
    }

    fun degistir(e: ComponentActivity, s: TemaSecimi) {
        if (oku(e) == s) return
        e.applicationContext.getSharedPreferences(DOSYA, Context.MODE_PRIVATE).edit().putString(ANAHTAR, s.name).commit()
        // Etkinlik baştan kurulur: hatırlanmış (remember) renkler de yeni paletle çizilsin. Sayaç/engel servisleri etkilenmez.
        e.recreate()
    }
}
