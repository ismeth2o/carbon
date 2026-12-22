package com.opus.sayac.veri

import java.util.Locale

/*
 * Bir süreç kapanışının "kullanıcı durdurdu" sayılıp sayılmadığı (saf Kotlin, birim testli). Bu kararı iki yer kullanır
 * ve ikisi de buradaki TEK kuralı çağırır ([kapanislariSinifla]): ders sayacı (süren ders o anda duraklar) ve engel
 * kırılma defteri (engel etkinken "zorla durdurma" olarak PC'ye ve koça bildirilir).
 *
 * Android'in REASON_USER_REQUESTED bildirimi Android 14'ten önce paket GÜNCELLEMESİNİ de kapsar (AOSP 12/13 güncellemede
 * uygulamayı forceStopPackage yolundan öldürür; API 34 bunun için ayrı REASON_PACKAGE_UPDATED ekledi) ve üretici
 * temizleyicileri (MIUI güvenlik merkezi / pil yöneticisi) de çoğu zaman aynı yolu kullanır. Bunlar kullanıcı
 * durdurması sayılsaydı `installYayin` ile güncellemede ya da MIUI'nin arka plan temizliğinde ders duraklar ve PC'ye
 * haksız bir zorla durdurma giderdi.
 *
 * Kural: yalnız kullanıcı isteğiyle bildirilen ve güncelleme / üretici izine uymayan kapanış "kullanıcı durdurdu"
 * sayılır; belirsiz durumda (güncelleme anına yakın, açıklamada güncelleme ya da üretici temizleyici izi) kullanıcı
 * durdurması SAYILMAZ (sayaç sürer, deftere yazılmaz). Bilinen sınır: Ayarlar'daki "Zorla durdur" ile açıklamasız bir
 * üretici temizleyicisi Android 13'ün açık API'sinde ayırt edilemez (ikisi de "from pid N"). Cihazda doğrulamak için:
 * `adb shell dumpsys activity exit-info com.carbon.sayac` (uygulama günlüğe değişken içerik yazmaz).
 */

/** Güncellemeden şu kadar önce/sonra olan "kullanıcı" kapanışı güncellemenin kendisi sayılır (kurulum birkaç sn sürer). */
const val GUNCELLEME_ONCE_PAYI_MS = 120_000L
const val GUNCELLEME_SONRA_PAYI_MS = 30_000L

private val GUNCELLEME_IZLERI = listOf("replace", "install", "update", "upgrade", "pkg", "package", "dexopt", "split")
/** "kill background": `killBackgroundProcesses` (bellek temizleyici uygulamalar). Android bunu da REASON_USER_REQUESTED
 * diye bildirir; Ayarlar'daki "Zorla durdur"un açıklaması farklıdır ("stop com... due to from pid N"). */
private val TEMIZLEYICI_IZLERI = listOf("kill background")
private val URETICI_IZLERI = listOf(
    "miui", "xiaomi", "securitycenter", "powerkeeper", "greenguard", "clean", "battery", "memory", "lowmem", "boost",
    "oneclick", "smartpower", "hans", "freeze",
)

/**
 * [kullaniciIstedi]: Android REASON_USER_REQUESTED bildirdi; [paketGuncellendi]: REASON_PACKAGE_UPDATED (API 34+);
 * [aciklama]: ApplicationExitInfo.getDescription(); [zamanMs]: kapanış anı; [sonGuncellemeMs]: paketin son kurulum /
 * güncelleme anı (PackageInfo.lastUpdateTime; okunamadıysa null). İkisi de duvar saati.
 */
fun kullaniciKapanisiMi(
    kullaniciIstedi: Boolean, paketGuncellendi: Boolean, aciklama: String?, zamanMs: Long, sonGuncellemeMs: Long?,
): Boolean {
    if (!kullaniciIstedi || paketGuncellendi) return false
    val a = aciklama?.lowercase(Locale.ROOT).orEmpty()
    if ((GUNCELLEME_IZLERI + TEMIZLEYICI_IZLERI + URETICI_IZLERI).any { it in a }) return false
    if (sonGuncellemeMs != null && zamanMs >= sonGuncellemeMs - GUNCELLEME_ONCE_PAYI_MS &&
        zamanMs <= sonGuncellemeMs + GUNCELLEME_SONRA_PAYI_MS) return false
    return true
}

/** Android'in ApplicationExitInfo kaydının sınıflandırmaya giren alanları (Android'den bağımsız; testte elle kurulur). */
data class HamKapanis(
    val zamanMs: Long,
    val kullaniciIstedi: Boolean,
    val paketGuncellendi: Boolean,
    val aciklama: String?,
)

/**
 * Ham kapanışları [kullaniciKapanisiMi] ile sınıflandırır. Sayaç ([KapanisGecmisi]) ve engel kırılma defteri aynı
 * girdiden aynı sonucu bu işlevle alır. [sonGuncellemeMs]: paketin son kurulum / güncelleme anı (bilinmiyorsa null).
 */
fun kapanislariSinifla(ham: List<HamKapanis>, sonGuncellemeMs: Long?): List<SurecKapanisi> = ham.map {
    SurecKapanisi(it.zamanMs, kullaniciKapanisiMi(it.kullaniciIstedi, it.paketGuncellendi, it.aciklama, it.zamanMs, sonGuncellemeMs))
}
