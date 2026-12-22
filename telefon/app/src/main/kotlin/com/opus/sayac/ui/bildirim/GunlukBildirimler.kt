package com.opus.sayac.ui.bildirim

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import com.opus.sayac.R
import com.opus.sayac.ui.ana.AnaModel
import com.opus.sayac.ui.ana.Evre
import com.opus.sayac.ui.ana.Sayac
import com.opus.sayac.veri.IzlenenMola
import com.opus.sayac.veri.MolaHatirlatmasi
import com.opus.sayac.veri.MolaUyariTuru
import com.opus.sayac.veri.MolaUyarisi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.YerelDepo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.launch
import java.time.Duration

/*
 * Günlük kullanım bildirimleri (sözleşme "M" ve "7"). YENİ İZİN YOK, tam zamanlı alarm YOK.
 *  - Mola hatırlatması: "Mola" kanalı (sesli, varsayılan önem). Mola bitince; 10 dk ve üzeri molada ayrıca 1 dk kala.
 *    Telefonun kendi molası öncelikli; telefonda mola yoksa PC'nin molası (`/v2/durum` `mola`). Zamanlama: süreç
 *    yaşarken süreç içi bekleme (tam zamanında) + yedek pencereli alarm (`setWindow` + Doze yedeği
 *    `setAndAllowWhileIdle`, ELAPSED_REALTIME_WAKEUP: duvar saati değişse de kaymaz). Gösterilenler `opus_mola`
 *    tercihinde: aynı uyarı iki kez çıkmaz.
 *  - PC dersi: PC'de ders sürerken salt okunur, sessiz, kalıcı bildirim ("PC dersi" kanalı, düşük önem); düğme yok,
 *    dokununca uygulama açılır. Ayar "PC dersini telefonda göster" kapalıysa ya da ders bitince kalkar.
 * Hiçbiri engeli, hedefi, seviyeyi, molayı ya da acil hakkı değiştirmez.
 */

internal object MolaBildirimi {
    const val KANAL = "mola"
    const val KIMLIK = 7401
    const val EYLEM = "com.opus.sayac.MOLA.ALARM"
    private const val EK_KIMLIK = "mola_kimlik"
    private const val EK_BITIS = "mola_bitis"
    private const val EK_SURE = "mola_sure"
    private const val EK_PC = "mola_pc"
    private const val EK_DERS = "mola_ders"
    private const val TERCIH = "opus_mola"
    private const val GOSTERILEN = "gosterilen"
    private const val EN_COK_KAYIT = 12
    /** İstek kodları: [tür][pencere/yedek]. */
    private val ISTEKLER = mapOf(
        MolaUyariTuru.BIR_DK_KALDI to (7411 to 7412),
        MolaUyariTuru.BITTI to (7413 to 7414),
    )
    private const val PENCERE_MS = 60_000L
    private val kilit = Any()

    fun gosterilenler(b: Context): Set<String> = synchronized(kilit) {
        b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE).getString(GOSTERILEN, null)
            ?.split('\n')?.filter { it.isNotEmpty() }?.toSet() ?: emptySet()
    }

    /**
     * Henüz gösterilmediyse işaretler; işaretlediyse true (gösterilmeli). PC molasında bitişi birkaç sn oynayan aynı
     * mola da gösterilmiş sayılır (K-TEL-6, [MolaHatirlatmasi.gosterildiMi]).
     */
    private fun isaretle(b: Context, u: MolaUyarisi): Boolean = synchronized(kilit) {
        val t = b.getSharedPreferences(TERCIH, Context.MODE_PRIVATE)
        val liste = t.getString(GOSTERILEN, null)?.split('\n')?.filter { it.isNotEmpty() } ?: emptyList()
        if (MolaHatirlatmasi.gosterildiMi(u, liste.toSet())) return false
        t.edit().putString(GOSTERILEN, (liste + u.anahtar).takeLast(EN_COK_KAYIT).joinToString("\n")).commit()
        true
    }

    private fun niyet(b: Context, istek: Int, u: MolaUyarisi?, ders: String?): PendingIntent {
        val i = Intent(b, MolaAlicisi::class.java).setAction(EYLEM)
        if (u != null) {
            i.putExtra(EK_KIMLIK, u.mola.kimlik).putExtra(EK_BITIS, u.mola.bitisMs).putExtra(EK_SURE, u.mola.sureSn)
                .putExtra(EK_PC, u.mola.pc).putExtra(EK_DERS, ders)
        }
        return PendingIntent.getBroadcast(b, istek, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    /**
     * İzlenen molanın bekleyen uyarıları için yedek alarmları kurar; mola yoksa hepsini siler. Zamanı gelmiş (ama
     * gösterilmemiş) uyarıyı hemen gösterir.
     */
    fun kur(b: Context, m: IzlenenMola?, ders: String?) {
        val am = b.getSystemService(AlarmManager::class.java) ?: return
        val simdi = SystemClock.elapsedRealtime()
        val bekleyen = MolaHatirlatmasi.bekleyenler(m, simdi, gosterilenler(b))
        ISTEKLER.forEach { (tur, istek) ->
            val u = bekleyen.firstOrNull { it.tur == tur && it.anMs > simdi }
            val pencere = niyet(b, istek.first, u, ders)
            val yedek = niyet(b, istek.second, u, ders)
            if (u == null) {
                am.cancel(pencere); am.cancel(yedek)
            } else {
                runCatching {
                    am.setWindow(AlarmManager.ELAPSED_REALTIME_WAKEUP, u.anMs, PENCERE_MS, pencere)
                    // Tur 3, B4: kesin alarm izni varsa (TakvimAlarmi da kullanır) yedek alarm kesin ve Doze'da da
                    // zamanında; yoksa eskisi gibi uykuda izinli ama kesin olmayan alarm.
                    if (runCatching { am.canScheduleExactAlarms() }.getOrDefault(false)) {
                        am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, u.anMs, yedek)
                    } else {
                        am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, u.anMs, yedek)
                    }
                }
            }
        }
        MolaHatirlatmasi.simdiGosterilecek(m, simdi, gosterilenler(b))?.let { goster(b, it, ders) }
    }

    /** Alarm geldi: uyarı hâlâ gösterilecekse gösterir. */
    fun alarmGeldi(b: Context, i: Intent) {
        val kimlik = i.getStringExtra(EK_KIMLIK) ?: return
        val m = IzlenenMola(kimlik, i.getLongExtra(EK_BITIS, 0L), i.getLongExtra(EK_SURE, 0L), i.getBooleanExtra(EK_PC, false))
        if (m.bitisMs <= 0L || m.sureSn !in 1..MOLA_EN_COK_SN) return
        MolaHatirlatmasi.simdiGosterilecek(m, SystemClock.elapsedRealtime(), gosterilenler(b))
            ?.let { goster(b, it, i.getStringExtra(EK_DERS)) }
    }

    private const val MOLA_EN_COK_SN = 6L * 3600

    private fun kanaliKur(nm: NotificationManager) {
        if (nm.getNotificationChannel(KANAL) != null) return
        nm.createNotificationChannel(
            NotificationChannel(KANAL, "Mola", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Mola bitince (uzun molada ayrıca 1 dk kala) sesli hatırlatma."
                enableVibration(true)
                setShowBadge(false)
                lockscreenVisibility = Notification.VISIBILITY_PUBLIC
            },
        )
    }

    /** Uyarıyı gösterir (daha önce gösterilmediyse). */
    fun goster(b: Context, u: MolaUyarisi, ders: String?) {
        if (!isaretle(b, u)) return
        val nm = b.getSystemService(NotificationManager::class.java) ?: return
        kanaliKur(nm)
        val n = Notification.Builder(b, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle(MolaHatirlatmasi.baslik(u))
            .setContentText(MolaHatirlatmasi.metin(u, if (u.mola.pc) null else ders))
            .setCategory(Notification.CATEGORY_REMINDER)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setAutoCancel(true)
            .setShowWhen(true)
            .setTimeoutAfter(MolaHatirlatmasi.GEC_KALMA_MS * 3)
            .apply { DersBildirimi.uygulamayiAc(b)?.let { setContentIntent(it) } }
            .build()
        runCatching { nm.notify(KIMLIK, n) }
    }
}

/** Mola yedek alarmı. Dışa kapalı, intent-filter yok: yalnız uygulamanın kendi açık, değişmez PendingIntent'i ulaşır. */
class MolaAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != MolaBildirimi.EYLEM) return
        runCatching { MolaBildirimi.alarmGeldi(context.applicationContext, intent) }
    }
}

/**
 * UiKapsami'dan: telefonun molası (sayaç) ya da PC'nin molası (eşitleme) değişince hatırlatmayı yeniden kurar ve
 * süreç yaşarken uyarıyı tam zamanında gösterir.
 */
class MolaHatirlatici(
    baglam: Context,
    private val ana: AnaModel,
    private val depo: YerelDepo,
    private val kapsam: CoroutineScope,
    /** K-TEL-3: PC ile eşleşme var mı (yoksa eski PC'nin molası hatırlatılmaz, kurulu PC alarmı iptal edilir). */
    private val eslesmis: Flow<Boolean> = flowOf(true),
) {
    private val uyg = baglam.applicationContext
    /** En son görülen telefon molası (mola süresi dolup sayaç duraklayınca "bitti" kaçmasın diye). */
    private var sonTelefon: IzlenenMola? = null
    /** En son izlenen PC molası: bitişi birkaç sn oynayan aynı mola yeni mola sayılmasın (çift uyarı). */
    private var sonPc: IzlenenMola? = null

    private fun telefonMolasi(s: Sayac): IzlenenMola? {
        if (s.evre != Evre.MOLA) return null
        val bas = s.molaBasi ?: return null
        // Kalan süre kırpılmadan: eski (çoktan bitmiş) mola yeni bitmiş gibi görünmesin.
        // Mola hakkından kullanılan mola (20 Aralık) kendi uzunluğuyla: ≥ 10 dk ise "1 dk kaldı" uyarısı da gelir.
        val uzunluk = s.molaUzunluguSn()
        val kalanMs = Duration.between(ana.simdi(), bas.plusSeconds(uzunluk)).toMillis()
        return IzlenenMola(bas.toString(), SystemClock.elapsedRealtime() + kalanMs, uzunluk, pc = false)
    }

    /** K-TEL-9: tekdüze saatle alındıysa ondan (duvar saati değişse de kaymaz), yoksa eski duvar saati yolu. */
    private fun pcMolasi(pc: PcDurumu?): IzlenenMola? =
        MolaHatirlatmasi.pcMolasiDurumdan(pc, System.currentTimeMillis(), SystemClock.elapsedRealtime())

    fun baslat() {
        kapsam.launch {
            ana.geriYukleme.join()
            combine(ana.sayac, depo.sonEsitleme, eslesmis) { s, _, e -> s to e }.collectLatest { (s, esli) ->
                val tel = telefonMolasi(s)
                val oncekiTel = sonTelefon
                if (tel == null) {
                    // Mola süresi doldu, sayaç az önce duraklatıldı: "bitti" henüz gösterilmediyse şimdi.
                    if (oncekiTel != null && s.molaBitti) {
                        MolaHatirlatmasi.simdiGosterilecek(oncekiTel, SystemClock.elapsedRealtime(), MolaBildirimi.gosterilenler(uyg))
                            ?.let { MolaBildirimi.goster(uyg, it, s.ders?.ad) }
                    }
                }
                sonTelefon = tel
                // K-TEL-3: eşleşme yoksa önbelleğe bakılmaz (eski PC'nin molası kesin yok sayılır).
                val onb = if (tel == null && esli) runCatching { depo.pcDurumOnbellegi() }.getOrNull() else null
                // K-TEL-1: süreç yeni açıldı, PC durumu henüz bilinmiyor: kurulu yedek alarmlara dokunma (iptal etme).
                if (MolaHatirlatmasi.pcBilinmiyor(esli, tel, oncekiTel, sonPc, onb != null)) return@collectLatest
                val pcHam = runCatching { pcMolasi(onb) }.getOrNull()
                // K-TEL-1: süresi dolmuş PC molası (PC aşıma geçti, `mola: null`) korunur; "bitti" kaçmasın.
                val pc = MolaHatirlatmasi.izlenecekPc(esli, sonPc, pcHam, SystemClock.elapsedRealtime())
                sonPc = pc
                val m = MolaHatirlatmasi.izlenecek(tel, pc)
                val ders = s.ders?.ad
                runCatching { MolaBildirimi.kur(uyg, m, ders) }
                // Süreç yaşarken tam zamanında (alarm pencereli; gecikebilir).
                for (u in MolaHatirlatmasi.bekleyenler(m, SystemClock.elapsedRealtime(), MolaBildirimi.gosterilenler(uyg))) {
                    val bekle = u.anMs - SystemClock.elapsedRealtime()
                    if (bekle > 0) delay(bekle)
                    runCatching { MolaBildirimi.goster(uyg, u, ders) }
                }
            }
        }
    }
}

internal object PcDersBildirimi {
    const val KANAL = "pc_dersi"
    const val KIMLIK = 7501

    private fun kanaliKur(nm: NotificationManager) {
        if (nm.getNotificationChannel(KANAL) != null) return
        nm.createNotificationChannel(
            NotificationChannel(KANAL, "PC dersi", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Bilgisayarda ders sürerken adı ve süresi (salt okunur)."
                setShowBadge(false)
                setSound(null, null)
                enableVibration(false)
                lockscreenVisibility = Notification.VISIBILITY_PUBLIC
            },
        )
    }

    /** [g] null: bildirim kalkar. [kalanTazelikMs] sonra (bilgi eskiyince) bildirim kendiliğinden kalkar. */
    fun guncelle(b: Context, g: PcDersGosterimi?, kalanTazelikMs: Long) {
        val nm = b.getSystemService(NotificationManager::class.java) ?: return
        if (g == null) {
            runCatching { nm.cancel(KIMLIK) }
            return
        }
        kanaliKur(nm)
        val n = Notification.Builder(b, KANAL)
            .setSmallIcon(R.drawable.ic_uygulama)
            .setContentTitle(g.baslik)
            .setContentText(g.metin)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_STATUS)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setTimeoutAfter(maxOf(60_000L, kalanTazelikMs))
            .apply {
                val an = g.kronometreMs
                if (an != null) setShowWhen(true).setWhen(an).setUsesChronometer(true).setChronometerCountDown(g.geriSayim)
                else setShowWhen(false)
                DersBildirimi.uygulamayiAc(b)?.let { setContentIntent(it) }
            }
            .build()
        runCatching { nm.notify(KIMLIK, n) }
    }
}

/** UiKapsami'dan: her eşitlemede ve ayar değişince PC dersi bildirimini tazeler. */
class PcDersiYansitici(
    baglam: Context,
    private val depo: YerelDepo,
    private val acik: StateFlow<Boolean>,
    private val kapsam: CoroutineScope,
    /** K-TEL-3: PC ile eşleşme var mı (kaldırılınca bildirim hemen kalkar). */
    private val eslesmis: Flow<Boolean> = flowOf(true),
) {
    private val uyg = baglam.applicationContext

    fun baslat() {
        kapsam.launch {
            // Eşitleme kapatılınca ya da eşleşme kaldırılınca da kalkar (önbellekteki eski ders "sürüyor" görünmesin).
            combine(depo.sonEsitleme, acik, depo.esitlemeAcik, eslesmis) { _, a, e, esli -> a && e && esli }.collectLatest { a ->
                val pc = runCatching { depo.pcDurumOnbellegi() }.getOrNull()
                // Süreç yeni açıldı, önbellek henüz boş: var olan bildirim (zaman aşımıyla) kalsın.
                if (a && pc == null) return@collectLatest
                val simdi = System.currentTimeMillis()
                // Ağdan gelen değerle istisna burada sarılır (kapsamın işleyicisi süreci korur ama bu akış sona ererdi).
                val g = runCatching { pcDersGosterimi(pc, simdi, a) }.getOrNull()
                val kalan = runCatching {
                    pc?.alindi?.let { PC_DERSI_TAZE_MS - (simdi - it.toInstant().toEpochMilli()) }
                }.getOrNull() ?: 0L
                runCatching { PcDersBildirimi.guncelle(uyg, g, kalan) }
            }
        }
    }
}
