package com.opus.sayac.ui.ana

import com.opus.sayac.veri.EngelDurumu

/*
 * Ana sayfanın küçük uyarı kartları için saf kararlar ve metinler (Android'e bağımlı değil; birim testli).
 */

/**
 * "Shorts engeli kapalı" kartı: ders sürerken (duraklatılmış / molada da) ya da engel açıkken, uygulama içi engel
 * (Erişilebilirlik servisi) kapalıysa görünür. Ders ve engel yokken hiç görünmez (dırdır yok). Servis durumu
 * uygulama arka plandayken değişebildiği için ekran her öne gelince yeniden okunur (AnaSayfa).
 */
fun shortsUyarisiGorunur(dersSuruyor: Boolean, engel: EngelDurumu, icEngelAcik: Boolean): Boolean =
    !icEngelAcik && (dersSuruyor || (engel as? EngelDurumu.Hazir)?.acik == true)

const val SHORTS_UYARI_BASLIGI = "Shorts engeli kapalı"

fun shortsUyarisiMetni(dersSuruyor: Boolean): String =
    if (dersSuruyor) "Ders sürerken Shorts ve Reels'i kapatabilmem için Erişilebilirlik'te Carbon'u aç."
    else "Engel açıkken Shorts ve Reels'i kapatabilmem için Erişilebilirlik'te Carbon'u aç."

/** Servis ayarda açık ama çalışmıyor ("hatalı çalışıyor"): ders ya da engel varken ayrı metinle uyarılır. */
fun shortsUyarisiBasligi(calismiyor: Boolean): String = if (calismiyor) "Shorts engeli çalışmıyor" else SHORTS_UYARI_BASLIGI

fun shortsUyarisiMetni(dersSuruyor: Boolean, calismiyor: Boolean): String =
    if (calismiyor) "Telefon engel hizmetini durdurmuş. Erişilebilirlik'te Carbon'u kapatıp yeniden açman yeterli."
    else shortsUyarisiMetni(dersSuruyor)
