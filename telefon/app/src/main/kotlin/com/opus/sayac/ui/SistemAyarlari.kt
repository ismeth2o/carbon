package com.opus.sayac.ui

import android.content.ActivityNotFoundException
import android.accessibilityservice.AccessibilityServiceInfo
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.os.PowerManager
import android.provider.Settings
import android.view.accessibility.AccessibilityManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.opus.sayac.veri.EngelDenetleyici

/* Android sistem durumları ve ayar ekranları (ui'nin okuyabildiği, izin gerektirmeyen bilgiler). */

/** Özel DNS (Private DNS) etkin ağda açık mı? Engel DNS süzgecini atlatır. */
fun ozelDnsAcik(baglam: Context): Boolean {
    val cm = baglam.getSystemService(ConnectivityManager::class.java) ?: return false
    val ag = cm.activeNetwork ?: return false
    return cm.getLinkProperties(ag)?.isPrivateDnsActive == true
}

/** Pil iyileştirmesinden muaf mı (VPN servisi arka planda kesilmesin)? */
fun pilKisitlamasiz(baglam: Context): Boolean {
    val pm = baglam.getSystemService(PowerManager::class.java) ?: return true
    return pm.isIgnoringBatteryOptimizations(baglam.packageName)
}

/** Sistem ayar ekranını açar; yoksa genel ayarlara düşer. */
fun ayarAc(baglam: Context, eylem: String) {
    val niyet = Intent(eylem).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    try {
        baglam.startActivity(niyet)
    } catch (_: ActivityNotFoundException) {
        baglam.startActivity(Intent(Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}

/** Özel DNS ayarı "Ağ ve internet" altında; doğrudan bir eylem sabiti yok. */
fun ozelDnsAyariniAc(baglam: Context) = ayarAc(baglam, Settings.ACTION_WIRELESS_SETTINGS)

fun vpnAyariniAc(baglam: Context) = ayarAc(baglam, Settings.ACTION_VPN_SETTINGS)

fun erisilebilirlikAyariniAc(baglam: Context) = ayarAc(baglam, Settings.ACTION_ACCESSIBILITY_SETTINGS)

/** Uygulama içi engel servisinin sınıf adı (engel/UygulamaIciServis; ui engel/'i doğrudan çağırmaz). */
private const val UYGULAMA_ICI_SERVIS = "com.opus.sayac.engel.UygulamaIciServis"

/** Uygulama içi engel (Erişilebilirlik servisi) kullanıcı tarafından açılmış mı? */
fun uygulamaIciEngelAcik(baglam: Context): Boolean {
    val liste = Settings.Secure.getString(baglam.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
    return liste.split(':').any { girdi ->
        val c = ComponentName.unflattenFromString(girdi.trim()) ?: return@any false
        c.packageName == baglam.packageName && c.className == UYGULAMA_ICI_SERVIS
    }
}

/**
 * Servis ayarda açık ama sistem ona bağlı değil (Ayarlar'da "hatalı çalışıyor"): süreç öldürüldükten / güncellemeden
 * sonra bazı telefonlar (Xiaomi) servisi yeniden başlatmaz. Sistemin bağlı servis listesine bakılır; liste
 * okunamazsa "çalışıyor" sayılır (boş yere uyarı yok).
 */
fun uygulamaIciEngelCalismiyor(baglam: Context): Boolean {
    if (!uygulamaIciEngelAcik(baglam)) return false
    val bagli = runCatching {
        val am = baglam.getSystemService(AccessibilityManager::class.java) ?: return false
        am.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK).any { b ->
            val si = b.resolveInfo?.serviceInfo
            si != null && si.packageName == baglam.packageName && si.name == UYGULAMA_ICI_SERVIS
        }
    }.getOrDefault(true)
    return !bagli
}

fun pilAyariniAc(baglam: Context) = ayarAc(baglam, Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS)

/**
 * VPN izni akışı: `EngelDenetleyici.izinNiyeti()` (VpnService.prepare) varsa sistem onay penceresini açar.
 * Dönen işlev tuşa bağlanır; [sonuc] pencere kapanınca (verilsin ya da verilmesin) çağrılır.
 */
@Composable
fun vpnIzniIsteyici(engel: EngelDenetleyici, sonuc: () -> Unit): () -> Unit {
    val guncelSonuc by rememberUpdatedState(sonuc)
    val baslatici = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { guncelSonuc() }
    return remember(engel) {
        {
            val niyet = engel.izinNiyeti()
            if (niyet != null) baslatici.launch(niyet) else guncelSonuc()
        }
    }
}

/** Ekran her öne geldiğinde artan sayaç: sistem durumlarını (DNS, pil, VPN izni) yeniden okumak için. */
@Composable
fun onPlanaGelis(): Int {
    var n by remember { mutableIntStateOf(0) }
    val sahip = LocalLifecycleOwner.current
    DisposableEffect(sahip) {
        val g = LifecycleEventObserver { _, olay -> if (olay == Lifecycle.Event.ON_RESUME) n++ }
        sahip.lifecycle.addObserver(g)
        onDispose { sahip.lifecycle.removeObserver(g) }
    }
    return n
}

@Composable
fun baglam(): Context = LocalContext.current
