package com.opus.sayac.ui.pencere

import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.os.SystemClock
import android.view.View
import android.widget.RemoteViews
import com.opus.sayac.OpusUygulama
import com.opus.sayac.R
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.bildirim.DersBildirimi
import com.opus.sayac.ui.bildirim.DersGosterimi
import com.opus.sayac.ui.bildirim.kisaAd
import kotlinx.coroutines.launch

/**
 * Ana ekran widget'ı: ders adı, akan süre (sistem kronometresi), durum satırı ve en çok üç tuş. Tuşlar bildirimle
 * aynı alıcıya gider. Ekler (PencereEki): günlük hedef çubuğu, seri, ders yokken tek satır koç cümlesi. Sistem
 * güncelleme isteyince (açılış, yeni widget) uygulama kapsamı kurulur ve yeniden çizilir.
 */
class SayacPenceresi : AppWidgetProvider() {
    override fun onUpdate(context: Context, yonetici: AppWidgetManager, kimlikler: IntArray) {
        val app = context.applicationContext as? OpusUygulama ?: return
        val k = UiKapsami.gercek(app)
        val bekle = goAsync()
        k.kapsam.launch {
            try {
                k.ana.geriYukleme.join()
                k.yansitici?.yenidenCiz()
            } finally {
                bekle.finish()
            }
        }
    }
}

object PencereCizici {
    private val TUS_KIMLIKLERI = intArrayOf(R.id.pencere_tus1, R.id.pencere_tus2, R.id.pencere_tus3)

    fun ciz(baglam: Context, g: DersGosterimi?, ek: PencereEki? = null) {
        val yonetici = AppWidgetManager.getInstance(baglam) ?: return
        val kimlikler = yonetici.getAppWidgetIds(ComponentName(baglam, SayacPenceresi::class.java))
        if (kimlikler.isEmpty()) return
        val rv = RemoteViews(baglam.packageName, R.layout.pencere_sayac)
        DersBildirimi.uygulamayiAc(baglam)?.let { rv.setOnClickPendingIntent(R.id.pencere_kok, it) }

        ekleriCiz(rv, ek, g?.evre)
        if (g == null) {
            rv.setTextViewText(R.id.pencere_baslik, "Carbon")
            rv.setTextViewText(R.id.pencere_metin, "Açmak için dokun")
            rv.setViewVisibility(R.id.pencere_sure, View.GONE)
            TUS_KIMLIKLERI.forEach { rv.setViewVisibility(it, View.GONE) }
        } else {
            rv.setTextViewText(R.id.pencere_baslik, g.baslik)
            rv.setTextViewText(R.id.pencere_metin, g.metin)
            // Ders yokken koç satırı görünüyorsa 00:00 yerine o yer alır (yükseklik aynı kalsın).
            val kocVar = g.evre == Evre.DURUYOR && ek?.kocSatiri != null
            rv.setViewVisibility(R.id.pencere_sure, if (kocVar) View.GONE else View.VISIBLE)
            val simdi = SystemClock.elapsedRealtime()
            val taban = if (g.geriSayim) simdi + g.sureSn * 1000 else simdi - g.sureSn * 1000
            rv.setChronometerCountDown(R.id.pencere_sure, g.geriSayim)
            // Donukken (duraklatıldı / duruyor) kronometre çalışmaz ama doğru süreyi gösterir.
            rv.setChronometer(R.id.pencere_sure, taban, null, g.isliyor)
            TUS_KIMLIKLERI.forEachIndexed { i, id ->
                val t = g.tuslar.getOrNull(i)
                if (t == null) {
                    rv.setViewVisibility(id, View.GONE)
                } else {
                    rv.setViewVisibility(id, View.VISIBLE)
                    rv.setTextViewText(id, t.kisaAd())
                    rv.setOnClickPendingIntent(id, DersBildirimi.tusNiyeti(baglam, t))
                }
            }
        }
        yonetici.updateAppWidget(kimlikler, rv)
    }

    /** Sözleşme "3": hedef çubuğu, seri ve koç satırı (yalnız metin; düğme yok). */
    private fun ekleriCiz(rv: RemoteViews, ek: PencereEki?, evre: Evre?) {
        val seri = ek?.seriMetni
        rv.setViewVisibility(R.id.pencere_seri, if (seri != null) View.VISIBLE else View.GONE)
        rv.setTextViewText(R.id.pencere_seri, seri ?: "")
        val yuzde = ek?.hedefYuzde
        rv.setViewVisibility(R.id.pencere_hedef, if (yuzde != null) View.VISIBLE else View.GONE)
        rv.setProgressBar(R.id.pencere_hedef_cubuk, 100, yuzde ?: 0, false)
        rv.setTextViewText(R.id.pencere_hedef_metin, ek?.hedefMetni ?: "")
        val koc = ek?.kocSatiri?.takeIf { evre == Evre.DURUYOR }
        rv.setViewVisibility(R.id.pencere_koc, if (koc != null) View.VISIBLE else View.GONE)
        rv.setTextViewText(R.id.pencere_koc, koc ?: "")
    }
}
