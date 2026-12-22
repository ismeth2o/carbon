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
import com.opus.sayac.AnaEtkinlik
import com.opus.sayac.OpusUygulama
import com.opus.sayac.R
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.veri.GunBlogu
import com.opus.sayac.veri.PlanliHatirlatmaKurali
import com.opus.sayac.veri.PlanliNiyetKurali
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.planliDersAdi
import com.opus.sayac.veri.yakinHaftalar
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.time.LocalDateTime
import java.time.ZoneId

/*
 * Planlı saat hatırlatması (SOZLESME-KOD "Planlı saatler"). Yeni izin YOK: tam zamanlı alarm (SCHEDULE_EXACT_ALARM)
 * kullanılmaz; bloğun başlangıcından ~15 dk önce pencereli alarm (`setWindow`, 10 dk pencere: bildirim 15–5 dk önce
 * gelir) ve Doze'da da çalışan yedeği (`setAndAllowWhileIdle`, kesin değil) kurulur. Hangisi önce gelirse gösterir;
 * gösterilen bloğun başlangıcı saklanır, ikinci alarm bir şey göstermez. Tek bekleyen hatırlatma vardır: her alarmda,
 * eşitlemeden / program yazımından sonra, uygulama açılışında ve cihaz açılışında bir sonraki yeniden kurulur.
 * Ders zaten sürüyorsa gösterilmez. Veriler yalnız önbellekten okunur (ağ yok).
 */

/** UiKapsami'dan: önbellek / tercih değişince hatırlatmayı yeniden kurar. */
class PlanliHatirlatici(
    baglam: Context,
    private val depo: YerelDepo,
    private val acik: StateFlow<Boolean>,
    private val surum: StateFlow<Int>,
    private val kapsam: CoroutineScope,
) {
    private val uyg = baglam.applicationContext

    fun baslat() {
        kapsam.launch {
            combine(depo.sonEsitleme, surum, acik) { _, _, _ -> Unit }.collectLatest {
                withContext(Dispatchers.Default) { runCatching { PlanliHatirlatma.kur(uyg, depo) } }
            }
        }
    }
}

internal object PlanliHatirlatma {
    const val KANAL = "planli"
    /** OrtakBildirim.KIMLIK (1) ile çakışmaz. */
    const val KIMLIK = 2
    const val EYLEM_ALARM = "com.opus.sayac.PLANLI.ALARM"
    const val EYLEM_BASLA = "com.opus.sayac.PLANLI.BASLA"
    const val EK_DERS = "planli_ders"
    const val EK_JETON = "planli_jeton"

    private const val TERCIH = "opus_hatirlatma"
    private const val SON = "son_bildirilen"
    private const val JETON = "niyet_jetonu"
    private const val ISTEK_PENCERE = 300
    private const val ISTEK_YEDEK = 301
    private const val ISTEK_AC = 302
    private const val ISTEK_BASLA = 303
    private const val DK_MS = 60_000L

    private fun ms(an: LocalDateTime): Long = an.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()

    /** Bildirim niyetinin jetonu (uygulamaya özel, rastgele; yoksa [olustur] ise üretilir). */
    @Synchronized
    internal fun jeton(b: Context, olustur: Boolean): String? {
        val t = b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE)
        t.getString(JETON, null)?.takeIf { it.length == PlanliNiyetKurali.JETON_UZUNLUK }?.let { return it }
        if (!olustur) return null
        return PlanliNiyetKurali.yeniJeton().also { t.edit().putString(JETON, it).commit() }
    }

    /**
     * AnaEtkinlik'e gelen niyetteki planlı ders: yalnız bildirimin jetonuyla ve "Son uygulamalar"dan açılış değilse.
     * Ekstralar okunduktan sonra silinir (döndürme / yeniden açılışta tekrar seçilmez). Bozuk ekstra: null.
     */
    fun niyettenDers(b: Context, i: Intent?): Long? = runCatching {
        if (i == null || !i.hasExtra(EK_DERS)) return null
        val id = i.getLongExtra(EK_DERS, -1L)
        val gelen = i.getStringExtra(EK_JETON)
        i.removeExtra(EK_DERS)
        i.removeExtra(EK_JETON)
        PlanliNiyetKurali.ders(id, gelen, jeton(b, olustur = false),
            gecmistenAcildi = i.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0)
    }.getOrNull()

    private fun sonBildirilen(b: Context): LocalDateTime? =
        b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE).getString(SON, null)?.let { runCatching { LocalDateTime.parse(it) }.getOrNull() }

    private fun sonBildirileniYaz(b: Context, an: LocalDateTime) {
        b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE).edit().putString(SON, an.toString()).apply()
    }

    private fun alarmNiyeti(b: Context, istek: Int): PendingIntent = PendingIntent.getBroadcast(
        b, istek, Intent(b, PlanliHatirlatmaAlicisi::class.java).setAction(EYLEM_ALARM),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /** Bir sonraki hatırlatmayı kurar (kapalıysa ya da blok yoksa: yalnız gece yeniden bakar / hepsini siler). */
    suspend fun kur(b: Context, depo: YerelDepo, simdi: LocalDateTime = LocalDateTime.now()) {
        val am = b.getSystemService(AlarmManager::class.java) ?: return
        val pencere = alarmNiyeti(b, ISTEK_PENCERE)
        val yedek = alarmNiyeti(b, ISTEK_YEDEK)
        if (!depo.hatirlatmaAcik.value) {
            am.cancel(pencere); am.cancel(yedek)
            return
        }
        val h = PlanliHatirlatmaKurali.siradaki(yakinHaftalar(depo, simdi.toLocalDate()), simdi, sonBildirilen(b))
        if (h == null) {
            // Yarın için blok önbellekte olmayabilir: gece yarısından sonra bir kez daha bakılır (cihazı uyandırmadan).
            am.cancel(yedek)
            am.setWindow(AlarmManager.RTC, ms(PlanliHatirlatmaKurali.yenidenBak(simdi)), 60 * DK_MS, pencere)
            return
        }
        val tetik = ms(h.tetik)
        am.setWindow(AlarmManager.RTC_WAKEUP, tetik, PlanliHatirlatmaKurali.PENCERE_DK * DK_MS, pencere)
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, tetik + DK_MS, yedek)
    }

    /** Alarm geldi: zamanı gelmiş blok varsa (ders sürmüyorsa) gösterir, sonra bir sonrakini kurar. */
    // Pencere ve yedek alarm art arda gelirse ikisi aynı bloğu "gösterilmedi" okumasın (çift bildirim).
    private val alarmKilidi = Mutex()

    suspend fun alarmGeldi(b: Context, depo: YerelDepo) = alarmKilidi.withLock { alarmGeldiKilitli(b, depo) }

    private suspend fun alarmGeldiKilitli(b: Context, depo: YerelDepo) {
        val simdi = LocalDateTime.now()
        if (depo.hatirlatmaAcik.value) {
            val haftalar = yakinHaftalar(depo, simdi.toLocalDate())
            val gb = PlanliHatirlatmaKurali.simdiGosterilecek(haftalar, simdi, sonBildirilen(b))
            if (gb != null) {
                sonBildirileniYaz(b, gb.basAn)
                // Aşama 3 (A3): aynı dakikalarda saatli engelin odak sorusu geliyorsa yalnız o gösterilir.
                if (depo.surenOturum() == null && !OdakBaslangici.planliyiKapsar(b, gb)) {
                    goster(b, gb, planliDersAdi(haftalar, gb.blok.dersId), simdi)
                }
            }
        }
        kur(b, depo, simdi)
    }

    private fun kanaliKur(nm: NotificationManager) {
        if (nm.getNotificationChannel(KANAL) != null) return
        nm.createNotificationChannel(
            NotificationChannel(KANAL, "Planlı saatler", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Planladığın ders saatinden biraz önce nazik bir hatırlatma."
                setShowBadge(false)
            },
        )
    }

    private fun goster(b: Context, gb: GunBlogu, dersAdi: String?, simdi: LocalDateTime) {
        val nm = b.getSystemService(NotificationManager::class.java) ?: return
        kanaliKur(nm)
        val metin = PlanliHatirlatmaKurali.metin(gb)
        val n = Notification.Builder(b, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle(PlanliHatirlatmaKurali.baslik(dersAdi, gb))
            .setContentText(metin)
            .setStyle(Notification.BigTextStyle().bigText(metin))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setAutoCancel(true)
            .setShowWhen(false)
            // Blok bitince kendiliğinden kalkar.
            .setTimeoutAfter(maxOf(DK_MS, ms(gb.bitAn) - ms(simdi)))
            .setContentIntent(acNiyeti(b, gb.blok.dersId))
            .addAction(
                Notification.Action.Builder(Icon.createWithResource(b, R.drawable.ic_uygulama), "Başla", baslaNiyeti(b, gb.blok.dersId)).build(),
            )
            .build()
        runCatching { nm.notify(KIMLIK, n) }
    }

    fun kaldir(b: Context) {
        runCatching { b.getSystemService(NotificationManager::class.java)?.cancel(KIMLIK) }
    }

    /** Dokununca Opus açılır, ders (varsa ve sayaç duruyorsa) seçili gelir. Açık, değişmez niyet. */
    private fun acNiyeti(b: Context, dersId: Long): PendingIntent = PendingIntent.getActivity(
        b, ISTEK_AC,
        Intent(b, AnaEtkinlik::class.java).putExtra(EK_DERS, dersId).putExtra(EK_JETON, jeton(b, olustur = true))
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun baslaNiyeti(b: Context, dersId: Long): PendingIntent = PendingIntent.getBroadcast(
        b, ISTEK_BASLA,
        Intent(b, PlanliHatirlatmaAlicisi::class.java).setAction(EYLEM_BASLA).putExtra(EK_DERS, dersId),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    /**
     * Bildirimden ya da AnaEtkinlik'ten gelen ders: yalnız sayaç duruyorsa ve ders telefonun listesinde varsa seçilir
     * (AnaEtkinlik'te ayrıca bildirim jetonu aranır: [niyettenDers]). [basla]: seçip başlatır.
     */
    suspend fun dersiSec(k: UiKapsami, dersId: Long, basla: Boolean): Boolean {
        val a = k.ana
        a.geriYukleme.join()
        if (a.sayac.value.evre != Evre.DURUYOR) return false
        val d = k.bag.depo.dersler.first().firstOrNull { it.id == dersId } ?: return false
        a.dersSec(d)
        if (basla) a.basla()
        return true
    }
}

/**
 * Planlı saat alarmı, "Başla" tuşu ve cihaz açılışı / uygulama güncellemesi. Dışa kapalı (exported=false): yalnız
 * uygulamanın kendi PendingIntent'leri ve sistem yayınları ulaşır.
 */
class PlanliHatirlatmaAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val app = context.applicationContext as? OpusUygulama ?: return
        val eylem = intent.action ?: return
        val bekle = goAsync()
        val k = if (eylem == PlanliHatirlatma.EYLEM_BASLA) UiKapsami.gercek(app) else null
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
            PlanliHatirlatma.EYLEM_ALARM -> PlanliHatirlatma.alarmGeldi(app, app.depo)
            PlanliHatirlatma.EYLEM_BASLA -> {
                val id = intent.getLongExtra(PlanliHatirlatma.EK_DERS, -1L)
                if (k != null && PlanliHatirlatma.dersiSec(k, id, basla = true)) PlanliHatirlatma.kaldir(app)
            }
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> PlanliHatirlatma.kur(app, app.depo)
        }
    }
}
