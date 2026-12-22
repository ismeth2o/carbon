package com.opus.sayac

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import kotlinx.coroutines.launch
import com.opus.sayac.ui.AnaIskelet
import com.opus.sayac.ui.DepoTercihleri
import com.opus.sayac.ui.IzinAdimi
import com.opus.sayac.ui.izinAdimi
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.bildirim.PlanliHatirlatma
import com.opus.sayac.ui.gosterim.Gosterim
import com.opus.sayac.ui.tema.OpusTema
import com.opus.sayac.ui.tema.TemaTercihi

class AnaEtkinlik : ComponentActivity() {
    private lateinit var kapsam: UiKapsami

    private val bildirimIzni = registerForActivityResult(ActivityResultContracts.RequestPermission()) {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Tema: Ayarlar'daki seçim (aydınlık / karanlık / sistem); çubuk simgeleri de ona göre.
        TemaTercihi.uygula(this)
        val app = application as OpusUygulama
        // Gösterim verisi yalnız debug yapısında var (src/debug); release'de Gosterim hep null döner. Gösterim kapsamı
        // süreç geneline (UiKapsami.tek) YAZILMAZ: yoksa bildirim/widget tuşları ve arka plan eşitlemesi sahte veriye
        // düşerdi (dışa açık başlatıcı etkinliğe başka bir uygulama bu ekstrayı verebilir). Bildirim/widget çizmez.
        val gosterim = Gosterim.bagimliliklar(app, intent?.getStringExtra(Gosterim.ANAHTAR))
        kapsam = if (gosterim != null) UiKapsami(gosterim, DepoTercihleri(gosterim.depo)) else UiKapsami.gercek(app)
        // Tek kalıcı ders/engel bildirimi için (API 33+) izin ilk öne gelişte istenir ([izinleriDenetle]). Reddedilirse
        // engel yine çalışır, bildirim görünmez; B9: en çok haftada bir yeniden sorulur.
        setContent {
            OpusTema {
                AnaIskelet(kapsam)
            }
        }
        if (savedInstanceState == null) planliDersiAc(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        planliDersiAc(intent)
    }

    /**
     * Planlı saat bildirimine dokunuldu: Ana sayfa açılır, ders (telefonun listesinde varsa ve sayaç duruyorsa)
     * seçili gelir, başlatılmaz. Başlatıcı dışa açık olduğundan ders yalnız bildirimin jetonuyla kabul edilir.
     */
    private fun planliDersiAc(i: Intent?) {
        val id = PlanliHatirlatma.niyettenDers(this, i) ?: return
        kapsam.anaSekmeIstegi.value++
        kapsam.kapsam.launch { PlanliHatirlatma.dersiSec(kapsam, id, basla = false) }
    }

    override fun onStart() {
        super.onStart()
        kapsam.gorunur.value = true
    }

    override fun onStop() {
        kapsam.gorunur.value = false
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        // İzin/ayar ekranından dönüş: VPN izni, Özel DNS, başka VPN durumu yeniden okunur (saatli engel alarmı da
        // yeniden kurulur: kesin alarm izni verildiyse artık kesin).
        kapsam.bag.engel.durumuYenile()
        runCatching { izinleriDenetle() }
    }

    /**
     * B9 (tur 2): reddedilmiş bildirim izni ve Android 14+'da kesin alarm izni için sistemin kendi penceresi / sayfası
     * (uygulama ekranında yeni öğe yok). Karar saf [izinAdimi]; aynı adım en çok haftada bir.
     */
    private fun izinleriDenetle() {
        if (Gosterim.ANAHTAR.let { intent?.getStringExtra(it) } != null) return
        val tercih = getSharedPreferences(IZIN_DOSYASI, Context.MODE_PRIVATE)
        val am = getSystemService(AlarmManager::class.java)
        val izinVar = checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        val saatliEngel = runCatching {
            com.opus.sayac.engel.EngelMerkezi.hali.value.takvimSiniri(com.opus.sayac.engel.EngelMerkezi.simdi()) != null
        }.getOrDefault(false)
        val adim = izinAdimi(
            bildirimAcik = izinVar && getSystemService(NotificationManager::class.java)?.areNotificationsEnabled() != false,
            bildirimIzniVar = izinVar,
            sorulabilir = shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS),
            sdk = Build.VERSION.SDK_INT,
            kesinAlarmVar = runCatching { am?.canScheduleExactAlarms() ?: true }.getOrDefault(true),
            saatliEngelVar = saatliEngel,
            sonSoru = { anahtar -> tercih.getLong(anahtar, -1L).takeIf { it >= 0 } },
            simdiMs = System.currentTimeMillis(),
        ) ?: return
        // Önce yazılır: sistem sayfasından dönüşte (onResume) aynı adım yeniden açılmaz.
        tercih.edit().putLong(adim.anahtar, System.currentTimeMillis()).apply()
        val paket = Uri.parse("package:$packageName")
        when (adim) {
            IzinAdimi.BILDIRIM_ISTE -> bildirimIzni.launch(Manifest.permission.POST_NOTIFICATIONS)
            IzinAdimi.BILDIRIM_AYARI -> sistemSayfasi(
                Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
            IzinAdimi.KESIN_ALARM_AYARI -> sistemSayfasi(Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, paket))
        }
    }

    private fun sistemSayfasi(niyet: Intent) {
        try {
            startActivity(niyet)
        } catch (_: android.content.ActivityNotFoundException) {
            runCatching { startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName"))) }
        }
    }

    override fun onDestroy() {
        // Uygulamadan çıkılıyorsa yarım eşleşme kalıcı olmaz (aday anahtar zaten yalnız bellekte; burada da silinir).
        if (isFinishing) kapsam.esle.vazgec()
        super.onDestroy()
    }

    private companion object {
        /** B9: izin adımlarının son soruluş anları (yedek/aktarım önemsiz: yeni cihazda bir kez daha sorulur). */
        const val IZIN_DOSYASI = "opus_izin"
    }
}
