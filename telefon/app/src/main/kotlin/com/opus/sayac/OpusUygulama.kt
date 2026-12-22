package com.opus.sayac

import android.app.Application
import android.util.Log
import com.opus.sayac.arkaplan.EsitlemeIsi
import com.opus.sayac.ui.UiKapsami
import kotlinx.coroutines.runBlocking
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.engel.GercekEngelDenetleyici
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.AndroidKapanisGecmisi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.KapanisGecmisi
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.DurtuGunlugu
import com.opus.sayac.veri.HataGunlugu
import com.opus.sayac.veri.UygulamaDosyasi
import java.io.File
import com.opus.sayac.veri.YerelDepo

/**
 * Bağımlılıkların tek bağlandığı yer (DI kütüphanesi yok). Sahibi: iskelet / yönetici.
 * Debug yapısında `--es gosterim esli|eslesmemis|kurulum` ile açılırsa ui bunların yerine gösterim sahtelerini
 * kullanır (AnaEtkinlik); gerçek nesneler yine kurulur (engel servisi toparlanması süreç açılışına bağlı).
 */
class OpusUygulama : Application() {
    lateinit var depo: YerelDepo
        private set
    lateinit var esitleme: EsitlemeIstemcisi
        private set
    lateinit var engel: EngelDenetleyici
        private set
    /** Süreç kapanış geçmişi: ders sürerken zorla durdurulursa sayaç o anda duraklar (ui/ana/Kapanis.kt). */
    lateinit var kapanislar: KapanisGecmisi
        private set

    /** Aşama 3: yakalanan dürtüler (dürtü kartı + haftalık ayna); `veri/Durtu.kt`. Dosya yedek/aktarma dışı. */
    lateinit var durtuler: DurtuGunlugu
        private set

    override fun onCreate() {
        super.onCreate()
        // Bilerek yutulan hatalar günlüğe (yalnız sabit yer etiketi + istisna türü; içerik yazılmaz).
        HataGunlugu.yazici = { yer, tur -> Log.w("Carbon", "Yutulan hata: $yer $tur") }
        durtuler = DurtuGunlugu(UygulamaDosyasi(File(filesDir, "durtuler.json")))
        depo = KaliciYerelDepo(this)
        kapanislar = AndroidKapanisGecmisi(this)
        esitleme = WifiEsitleme(this, depo, durtuler)
        engel = GercekEngelDenetleyici(this, depo)
        // Aşama 2: uygulama kapalıyken de yaklaşık 15 dakikada bir eşitle.
        EsitlemeIsi.kur(this)
        // Süreç ders sürerken öldüyse ve yeniden kurulduysa (ör. VPN servisi yeniden başladı): ders bildirimi
        // "Engel açık"a dönmesin diye ui kapsamı hemen kurulur (sayaç kayıttan gelir, bildirimi yeniden yazar).
        if (runCatching { runBlocking { depo.surenOturum() } }.getOrNull() != null) UiKapsami.gercek(this)
    }
}
