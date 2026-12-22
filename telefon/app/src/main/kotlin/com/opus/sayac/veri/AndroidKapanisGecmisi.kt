package com.opus.sayac.veri

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.content.pm.PackageManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * [KapanisGecmisi]'nin gerçeği: `ActivityManager.getHistoricalProcessExitReasons` (API 30+, kendi paketi için izin
 * gerekmez) ve işlenen kapanışlar için küçük bir SharedPreferences dosyası (`opus_kapanis`). "Kullanıcı durdurdu"
 * kararı [kullaniciKapanisiMi]'nda (REASON_USER_REQUESTED, güncelleme ve üretici temizleyici izleri ayıklanarak);
 * bellek yetersizliği, çökme, pil yöneticisi kullanıcıyı cezalandırmaz.
 */
class AndroidKapanisGecmisi(baglam: Context) : KapanisGecmisi {
    private val uyg = baglam.applicationContext
    private val tercih = uyg.getSharedPreferences(DOSYA, Context.MODE_PRIVATE)

    override suspend fun sonKapanislar(): List<SurecKapanisi> = withContext(Dispatchers.IO) {
        try {
            androidKapanislari(uyg, EN_COK)
        } catch (e: Exception) {
            HataGunlugu.yaz("kapanis.gecmis", e)
            emptyList()
        }
    }

    override suspend fun islenenler(): Set<Long>? = withContext(Dispatchers.IO) {
        try {
            tercih.getString(K_ISLENEN, null)?.split(',')?.mapNotNull { it.trim().toLongOrNull() }?.toSet()
        } catch (e: Exception) {
            HataGunlugu.yaz("kapanis.islenen_okuma", e)
            emptySet()                                  // okunamadı: kapanış yine bir kez işlenir (yalnız ders sürerken)
        }
    }

    override suspend fun islenenleriYaz(zamanlar: Set<Long>) {
        withContext(Dispatchers.IO) {
            try {
                tercih.edit().putString(K_ISLENEN, zamanlar.joinToString(",")).commit()
            } catch (e: Exception) {
                HataGunlugu.yaz("kapanis.islenen_yazim", e)
                // yazılamadı: sonraki açılışta yeniden değerlendirilir
            }
        }
    }

    private companion object {
        const val DOSYA = "opus_kapanis"
        const val K_ISLENEN = "islenen_kapanislar"
        /** Okunan en çok kapanış (sistem paket başına zaten sınırlı tutar). */
        const val EN_COK = 16
    }
}

/**
 * Android'in bu paket için tuttuğu son [enCok] süreç kapanışı, [kapanislariSinifla] ile sınıflandırılmış (en yeniden).
 * Ders sayacı ([AndroidKapanisGecmisi]) ve engel kırılma defteri (engel/EngelMerkezi) bunu kullanır: aynı kapanış iki
 * yerde farklı yorumlanmaz. ActivityManager okunamazsa istisna atar (çağıran günlüğe yazar). IO iş parçacığında çağrılır.
 */
fun androidKapanislari(baglam: Context, enCok: Int = 16): List<SurecKapanisi> {
    val uyg = baglam.applicationContext
    val am = uyg.getSystemService(ActivityManager::class.java) ?: return emptyList()
    // Güncellemenin "kullanıcı durdurdu" diye bildirilen öldürmesi paketin son kurulum anıyla ayrılır.
    val guncelleme = runCatching {
        uyg.packageManager.getPackageInfo(uyg.packageName, PackageManager.PackageInfoFlags.of(0)).lastUpdateTime
    }.gunlukle("kapanis.paket_bilgisi").getOrNull()
    val ham = am.getHistoricalProcessExitReasons(uyg.packageName, 0, enCok).map {
        HamKapanis(
            zamanMs = it.timestamp,
            kullaniciIstedi = it.reason == ApplicationExitInfo.REASON_USER_REQUESTED,
            paketGuncellendi = it.reason == ApplicationExitInfo.REASON_PACKAGE_UPDATED,
            aciklama = it.description,
        )
    }
    return kapanislariSinifla(ham, guncelleme)
}
