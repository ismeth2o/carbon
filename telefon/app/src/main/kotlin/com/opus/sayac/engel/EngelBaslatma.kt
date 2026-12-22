package com.opus.sayac.engel

/*
 * Bulgu 4 (20 Aralık; saf Kotlin, birim testli): saatli engel ve VPN, Android 12+'nın arka plandan ön plan servisi
 * başlatma kısıtına takılınca SESSİZCE açılmıyordu (hata yalnız log'a gidiyordu). Üç önlem:
 * 1) Kısıttan kaçınmak: kullanıcı kesin alarm izni verdiyse (SCHEDULE_EXACT_ALARM; Android 13'te kurulumda verilidir)
 *    sınır alarmı kesin ve uykuda da çalışan alarmdır (setExactAndAllowWhileIdle): sistem alarm anında uygulamaya
 *    kısa süreli ön plan servisi başlatma izni verir. İzin yoksa eski pencereli alarm. Yedek alarm her durumda kalır.
 * 2) Göstermek: başlatma reddedilince ve engel hâlâ etkinken "Engel başlatılamadı" bildirimi (mevcut "Ders" kanalı);
 *    dokununca uygulama açılır, açılış VPN'i yeniden dener.
 * 3) Yeniden denemek: uygulama öne gelince (AnaEtkinlik.onResume -> durumuYenile -> servisiEsitle) zaten denenir;
 *    servis başlayınca uyarı kalkar.
 */

internal enum class AlarmTuru {
    /** setExactAndAllowWhileIdle: kesin, Doze'da da; ön plan servisi başlatma muafiyeti verir. */
    KESIN,
    /** setWindow (1 dk pencere): kesin alarm izni yoksa. */
    PENCERELI,
    /** setAndAllowWhileIdle (kesin değil): ilk alarm kaçarsa / Doze'da gecikirse. */
    YEDEK,
}

internal data class AlarmPlani(val tur: AlarmTuru, val tetikMs: Long, val istek: Int)

internal object AlarmKurali {
    const val ISTEK_ANA = 7301
    const val ISTEK_YEDEK = 7302
    /** Pencereli alarmın genişliği ve yedeğin gecikmesi. */
    const val PENCERE_MS = 60_000L

    /** [tetikMs]: açılıştan geçen süre (ELAPSED_REALTIME) cinsinden sınır anı. [kesinIzin]: canScheduleExactAlarms. */
    fun plan(tetikMs: Long, kesinIzin: Boolean): List<AlarmPlani> = listOf(
        AlarmPlani(if (kesinIzin) AlarmTuru.KESIN else AlarmTuru.PENCERELI, tetikMs, ISTEK_ANA),
        AlarmPlani(AlarmTuru.YEDEK, tetikMs + PENCERE_MS, ISTEK_YEDEK),
    )
}

/**
 * VPN servisinin arka plandan başlatılıp başlatılamadığını izler (süreç içi). [basarisiz]: startForegroundService ya da
 * servisteki startForeground reddedildi. [basladi]: servis çalışıyor. [uyari]: kullanıcıya "Engel başlatılamadı"
 * gösterilmeli mi (başlatma reddedildi, engel hâlâ etkin, servis çalışmıyor).
 */
internal class BaslatmaIzleyici {
    @Volatile var basarisizAnMs: Long? = null
        private set
    @Volatile var basarisizSayisi: Int = 0
        private set

    fun basarisiz(anMs: Long) {
        if (basarisizAnMs == null) basarisizAnMs = anMs
        basarisizSayisi++
    }

    fun basladi() {
        basarisizAnMs = null
        basarisizSayisi = 0
    }

    fun uyari(etkin: Boolean, calisiyor: Boolean): Boolean = basarisizAnMs != null && etkin && !calisiyor
}
