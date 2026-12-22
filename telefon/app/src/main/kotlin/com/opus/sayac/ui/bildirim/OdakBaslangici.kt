package com.opus.sayac.ui.bildirim

import com.opus.sayac.ui.kapsamHataIsleyici
import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.SystemClock
import com.opus.sayac.AnaEtkinlik
import com.opus.sayac.OpusUygulama
import com.opus.sayac.R
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.veri.AktifPencere
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.GunBlogu
import com.opus.sayac.veri.OdakKurali
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.gunBloklari
import com.opus.sayac.veri.yakinHaftalar
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.time.Instant
import java.time.ZoneId

/*
 * Aşama 3, fikir 3: saatli engel penceresi = ders başlangıcı. Pencere başlamadan ~10 dk önce:
 * "17:00'de odak saati başlıyor. Kimya ile 5 dk?" [Başla] [17:15'te sor]. Kurallar saf: veri/OdakKurali.kt.
 *
 * PlanliHatirlatma desenini izler: YENİ İZİN YOK, tam zamanlı alarm yok (`setWindow` 10 dk + Doze yedeği
 * `setAndAllowWhileIdle`, aynı alıcı); alıcı dışa kapalı; PendingIntent'ler açık ve değişmez; dokununca açılış planlı
 * hatırlatmanın jetonuyla (AnaEtkinlik yalnız jetonla gelen dersi seçer). Alarm açılıştan geçen süreyle
 * (ELAPSED_REALTIME) ve takvimin güvenli saatiyle kurulur: telefon saatini değiştirmek soruyu kaydırmaz.
 * Gösterilen pencerenin başı `opus_odak` tercihinde saklanır (aynı pencere iki kez sorulmaz); ders sürüyorsa ya da
 * pencere başladıysa sorulmaz. Ayarlar › Planlı saatler anahtarı (hatirlatmaAcik) kapalıysa sorulmaz.
 * Planlı ders hatırlatmasıyla çakışma: başlangıçları 15 dk içindeyse yalnız bu soru gelir (PlanliHatirlatma
 * [planliyiKapsar]'a bakar; soru o bloğun dersini sorar).
 * Yeniden kurulma: eşitleme, takvim değişimi, tercih, uygulama açılışı (UiKapsami → [OdakHatirlatici]), cihaz
 * açılışı / paket güncellemesi ([OdakBaslangiciAlicisi]) ve her alarm.
 */

/** UiKapsami'dan: takvim / eşitleme / tercih değişince soruyu yeniden kurar; ders başlayınca açık soruyu kaldırır. */
class OdakHatirlatici(
    baglam: Context,
    private val depo: YerelDepo,
    private val engel: EngelDenetleyici,
    private val acik: StateFlow<Boolean>,
    private val dersSuruyor: Flow<Boolean>,
    private val kapsam: CoroutineScope,
) {
    private val uyg = baglam.applicationContext

    fun baslat() {
        kapsam.launch {
            combine(depo.sonEsitleme, engel.takvim, engel.yerelTakvim, acik) { _, _, _, _ -> Unit }.collectLatest {
                withContext(Dispatchers.Default) { runCatching { OdakBaslangici.kur(uyg, depo, engel) } }
            }
        }
        kapsam.launch {
            dersSuruyor.distinctUntilChanged().collectLatest { if (it) runCatching { OdakBaslangici.basladi(uyg) } }
        }
    }
}

internal object OdakBaslangici {
    const val KANAL = "odak_baslangici"
    /** OrtakBildirim (1), PlanliHatirlatma (2) ve diğer bildirimlerle çakışmaz. */
    const val KIMLIK = 7201
    const val EYLEM_ALARM = "com.opus.sayac.ODAK.ALARM"
    const val EYLEM_BASLA = "com.opus.sayac.ODAK.BASLA"
    const val EYLEM_ERTELE = "com.opus.sayac.ODAK.ERTELE"
    const val EK_DERS = "odak_ders"

    private const val TERCIH = "opus_odak"
    private const val SON = "son_sorulan"
    private const val ERTELENEN = "ertelenen"
    private const val GOSTERILEN = "gosterilen"
    private const val ISTEK_PENCERE = 7211
    private const val ISTEK_YEDEK = 7212
    private const val ISTEK_AC = 7213
    private const val ISTEK_BASLA = 7214
    private const val ISTEK_ERTELE = 7215
    private const val DK_MS = 60_000L

    private val kilit = Mutex()

    // ---------------------------------------------------------------- tercih (uygulamaya özel)
    private fun t(b: Context) = b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE)

    private fun oku(b: Context, ad: String): Long? = t(b).let { if (it.contains(ad)) it.getLong(ad, 0L) else null }

    private fun yaz(b: Context, ad: String, deger: Long?) {
        val e = t(b).edit()
        if (deger == null) e.remove(ad) else e.putLong(ad, deger)
        e.apply()
    }

    private fun alarmNiyeti(b: Context, istek: Int): PendingIntent = PendingIntent.getBroadcast(
        b, istek, Intent(b, OdakBaslangiciAlicisi::class.java).setAction(EYLEM_ALARM),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** Engelin uyguladığı takvim: PC'ninki + telefonda eklenip henüz gitmemiş saatler. */
    private fun gecerliTakvim(engel: EngelDenetleyici) =
        com.opus.sayac.veri.YerelTakvimKurali.ekliTakvim(engel.takvim.value, engel.yerelTakvim.value)

    /** Bir sonraki soruyu (ya da bekleyen ertelemeyi) kurar; kapalıysa / yoksa alarmları siler. */
    suspend fun kur(b: Context, depo: YerelDepo, engel: EngelDenetleyici) = kilit.withLock { kurKilitli(b, depo, engel) }

    private fun kurKilitli(b: Context, depo: YerelDepo, engel: EngelDenetleyici) {
        val am = b.getSystemService(AlarmManager::class.java) ?: return
        val pencere = alarmNiyeti(b, ISTEK_PENCERE)
        val yedek = alarmNiyeti(b, ISTEK_YEDEK)
        val an = engel.guvenliSimdi().toEpochSecond()
        val tetik = if (depo.hatirlatmaAcik.value) {
            OdakKurali.sonrakiTetik(gecerliTakvim(engel), an, oku(b, SON), oku(b, ERTELENEN))
        } else null
        if (tetik == null) {
            am.cancel(pencere); am.cancel(yedek)
            return
        }
        val gecen = SystemClock.elapsedRealtime() + (tetik - an) * 1000L
        am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, gecen, OdakKurali.PENCERE_DK * DK_MS, pencere)
        am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, gecen + DK_MS, yedek)
    }

    /** Alarm geldi: zamanı gelen soru / ikinci soru varsa (ders sürmüyorsa) gösterir, sonra bir sonrakini kurar. */
    suspend fun alarmGeldi(b: Context, depo: YerelDepo, engel: EngelDenetleyici) = kilit.withLock {
        if (depo.hatirlatmaAcik.value) {
            val an = engel.guvenliSimdi().toEpochSecond()
            val k = OdakKurali.alarmKarari(gecerliTakvim(engel), an, oku(b, SON), oku(b, ERTELENEN), depo.surenOturum() != null)
            yaz(b, SON, k.son)
            yaz(b, ERTELENEN, k.ertelenen)
            k.ikinci?.let { goster(b, depo, it, an, ikinci = true) }
            k.soru?.let { goster(b, depo, it, an, ikinci = false) }
        }
        kurKilitli(b, depo, engel)
    }

    /** "17:15'te sor": gösterilen pencere başı + 15 dk'da bir kez daha sorulur. */
    suspend fun ertele(b: Context, depo: YerelDepo, engel: EngelDenetleyici) {
        kilit.withLock { oku(b, GOSTERILEN)?.let { yaz(b, ERTELENEN, it) } }
        kaldir(b)
        kur(b, depo, engel)
    }

    /** "Başla" ya da ders başladı: bekleyen erteleme de düşer. */
    suspend fun basladi(b: Context) {
        kilit.withLock { yaz(b, ERTELENEN, null) }
        kaldir(b)
    }

    /**
     * Planlı ders hatırlatması bu blok için susmalı mı (aynı dakikalarda odak sorusu geliyor)? Hatırlatma
     * tercihi kapalıysa iki bildirim de gelmez; bu yalnız tercih açıkken sorulur. Hata: false (planlı gelir).
     */
    fun planliyiKapsar(b: Context, gb: GunBlogu): Boolean = runCatching {
        val app = b.applicationContext as? OpusUygulama ?: return false
        OdakKurali.planliyiKapsar(app.engel.takvim.value, gb.basAn.atZone(ZoneId.systemDefault()).toEpochSecond())
    }.getOrDefault(false)

    private fun kanaliKur(nm: NotificationManager) {
        if (nm.getNotificationChannel(KANAL) != null) return
        nm.createNotificationChannel(
            NotificationChannel(KANAL, "Odak saati başlangıcı", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Saatli engel başlamadan biraz önce kısa bir ders başlangıcı önerisi."
                setShowBadge(false)
            },
        )
    }

    /** Sorudaki ders (planlı blok > son seçilen > yok) ve adı; yalnız önbellek / yerel depo okunur. */
    private suspend fun ders(depo: YerelDepo, p: AktifPencere): Pair<Long, String>? {
        val dersler = depo.dersler.first()
        val zon = ZoneId.systemDefault()
        val tarih = Instant.ofEpochSecond(p.basSn).atZone(zon).toLocalDate()
        val bloklar = runCatching {
            gunBloklari(yakinHaftalar(depo, tarih), tarih).orEmpty().map {
                val gb = GunBlogu(tarih, it)
                OdakKurali.PlanAraligi(it.dersId, gb.basAn.atZone(zon).toEpochSecond(), gb.bitAn.atZone(zon).toEpochSecond())
            }
        }.getOrDefault(emptyList())
        val id = OdakKurali.dersSec(bloklar, p.basSn, depo.sonSecilenDers(), dersler.map { it.id }.toSet()) ?: return null
        val ad = dersler.firstOrNull { it.id == id }?.ad ?: return null
        return id to ad
    }

    private suspend fun goster(b: Context, depo: YerelDepo, p: AktifPencere, an: Long, ikinci: Boolean) {
        val nm = b.getSystemService(NotificationManager::class.java) ?: return
        kanaliKur(nm)
        val d = runCatching { ders(depo, p) }.getOrNull()
        val baslik = if (ikinci) OdakKurali.ikinciBaslik(p) else OdakKurali.baslik(p)
        val soru = OdakKurali.soru(d?.second)
        // İlk soru erteleme anına, ikinci soru pencere sonuna (en çok yarım saat) dek durur.
        val bitis = if (ikinci) minOf(p.bitSn, OdakKurali.ertelemeAni(p.basSn) + 30 * 60) else OdakKurali.ertelemeAni(p.basSn)
        val baslaPi = if (d != null) baslaNiyeti(b, d.first) else acNiyeti(b, null)
        val n = Notification.Builder(b, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle(baslik)
            .setContentText(soru)
            .setStyle(Notification.BigTextStyle().bigText(soru))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setAutoCancel(true)
            .setShowWhen(false)
            .setTimeoutAfter(maxOf(DK_MS, (bitis - an) * 1000L))
            .setContentIntent(acNiyeti(b, d?.first))
            .addAction(Notification.Action.Builder(Icon.createWithResource(b, R.drawable.ic_uygulama), "Başla", baslaPi).build())
        if (!ikinci) {
            n.addAction(
                Notification.Action.Builder(Icon.createWithResource(b, R.drawable.ic_uygulama), OdakKurali.ertelemeTusu(p), erteleNiyeti(b)).build(),
            )
            yaz(b, GOSTERILEN, p.basSn)
        }
        runCatching { nm.notify(KIMLIK, n.build()) }
    }

    fun kaldir(b: Context) {
        runCatching { b.getSystemService(NotificationManager::class.java)?.cancel(KIMLIK) }
    }

    /** Dokununca Opus açılır; ders biliniyorsa planlı hatırlatmanın jetonuyla seçili gelir (başlatılmaz). */
    private fun acNiyeti(b: Context, dersId: Long?): PendingIntent {
        val i = Intent(b, AnaEtkinlik::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (dersId != null) {
            PlanliHatirlatma.jeton(b, olustur = true)?.let {
                i.putExtra(PlanliHatirlatma.EK_DERS, dersId).putExtra(PlanliHatirlatma.EK_JETON, it)
            }
        }
        return PendingIntent.getActivity(b, ISTEK_AC, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    private fun baslaNiyeti(b: Context, dersId: Long): PendingIntent = PendingIntent.getBroadcast(
        b, ISTEK_BASLA,
        Intent(b, OdakBaslangiciAlicisi::class.java).setAction(EYLEM_BASLA).putExtra(EK_DERS, dersId),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun erteleNiyeti(b: Context): PendingIntent = PendingIntent.getBroadcast(
        b, ISTEK_ERTELE, Intent(b, OdakBaslangiciAlicisi::class.java).setAction(EYLEM_ERTELE),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )
}

/**
 * Odak sorusu alarmı, "Başla", "17:15'te sor" ve cihaz açılışı / uygulama güncellemesi. Dışa kapalı (exported=false):
 * yalnız uygulamanın kendi PendingIntent'leri ve sistem yayınları ulaşır.
 */
class OdakBaslangiciAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as? OpusUygulama ?: return
        val eylem = intent.action ?: return
        val bekle = goAsync()
        val k = if (eylem == OdakBaslangici.EYLEM_BASLA) UiKapsami.gercek(app) else null
        val kapsam = k?.kapsam ?: CoroutineScope(Dispatchers.Default + kapsamHataIsleyici {})
        kapsam.launch {
            try {
                withTimeoutOrNull(8_000) { isle(app, k, eylem, intent) }
            } catch (_: Exception) {
            } finally {
                bekle.finish()
            }
        }
    }

    private suspend fun isle(app: OpusUygulama, k: UiKapsami?, eylem: String, intent: Intent) {
        when (eylem) {
            OdakBaslangici.EYLEM_ALARM -> OdakBaslangici.alarmGeldi(app, app.depo, app.engel)
            OdakBaslangici.EYLEM_ERTELE -> OdakBaslangici.ertele(app, app.depo, app.engel)
            OdakBaslangici.EYLEM_BASLA -> {
                val id = intent.getLongExtra(OdakBaslangici.EK_DERS, -1L)
                if (k != null && (PlanliHatirlatma.dersiSec(k, id, basla = true) || k.ana.sayac.value.evre != Evre.DURUYOR)) {
                    OdakBaslangici.basladi(app)
                }
            }
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> OdakBaslangici.kur(app, app.depo, app.engel)
        }
    }
}
