package com.opus.sayac.ui

/*
 * Tur 2, B9: reddedilmiş bildirim izni ve Android 14+'da varsayılan kapalı kesin alarm izni için yol. Uygulamanın kendi
 * ekranına yeni bir şey eklenmez; gerektiğinde sistemin kendi izin penceresi ya da izin sayfası açılır, en çok haftada
 * bir (kullanıcı bilerek reddettiyse sürekli rahatsız edilmez). Saf karar: birim testli; uygulayan AnaEtkinlik.
 */

enum class IzinAdimi(
    /** Soruluş anının saklandığı anahtar: iki bildirim adımı AYNI anahtarı paylaşır (pencerede reddeden kullanıcıya hemen
     *  ardından ayar sayfası açılmasın). */
    val anahtar: String,
) {
    /** Sistem izin penceresi (POST_NOTIFICATIONS). */
    BILDIRIM_ISTE("bildirim"),
    /** İzin kalıcı reddedilmiş ya da uygulama bildirimleri kapalı: uygulamanın bildirim ayarları sayfası. */
    BILDIRIM_AYARI("bildirim"),
    /** Android 14+: "Alarmlar ve hatırlatıcılar" izni (saatli engel penceresi zamanında açılsın). */
    KESIN_ALARM_AYARI("kesin_alarm"),
}

/** Aynı adımın yeniden sorulmasından önce en az bu kadar geçer. */
const val IZIN_SORU_ARASI_MS = 7L * 24 * 3600 * 1000

/**
 * Öne gelişte yapılacak izin adımı ya da null. [bildirimAcik]: izin var VE uygulama bildirimleri açık.
 * [sorulabilir]: sistem pencereyi yeniden gösterebilir (shouldShowRequestPermissionRationale). [sonSoru]: anahtarın
 * ([IzinAdimi.anahtar]) en son sorulduğu an (epoch ms) | null: hiç sorulmadı (ilk açılış: izin penceresi hemen).
 * Saatli engel yoksa kesin alarm sorulmaz (izin yalnız onun için gerekir).
 */
fun izinAdimi(
    bildirimAcik: Boolean, bildirimIzniVar: Boolean, sorulabilir: Boolean,
    sdk: Int, kesinAlarmVar: Boolean, saatliEngelVar: Boolean,
    sonSoru: (String) -> Long?, simdiMs: Long,
): IzinAdimi? {
    fun vakti(a: IzinAdimi) = sonSoru(a.anahtar)?.let { s -> simdiMs - s !in 0 until IZIN_SORU_ARASI_MS } ?: true
    if (!bildirimAcik) {
        val hicSorulmadi = sonSoru(IzinAdimi.BILDIRIM_ISTE.anahtar) == null
        val a = if (!bildirimIzniVar && (sorulabilir || hicSorulmadi)) IzinAdimi.BILDIRIM_ISTE else IzinAdimi.BILDIRIM_AYARI
        if (vakti(a)) return a
    }
    if (sdk >= 34 && !kesinAlarmVar && saatliEngelVar && vakti(IzinAdimi.KESIN_ALARM_AYARI)) return IzinAdimi.KESIN_ALARM_AYARI
    return null
}
