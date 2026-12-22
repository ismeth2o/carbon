package com.opus.sayac.engel

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.VpnService
import android.util.Log
import com.opus.sayac.ui.kapsamHataIsleyici
import com.opus.sayac.veri.BaglantiEngeli
import com.opus.sayac.veri.CihazAni
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelOlayi
import com.opus.sayac.veri.OncekiAcilis
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.YerelDepo
import com.opus.sayac.veri.YerelEk
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.time.OffsetDateTime

/**
 * veri.EngelDenetleyici'nin gerçek uygulaması. Bağlama (OpusUygulama.onCreate):
 *   `engel = GercekEngelDenetleyici(this, depo)`
 * İzni ui ister ([izinNiyeti]); izin gelince ui [durumuYenile]'yi çağırır. Taze PC cevapları eşitlemeden
 * [pcSaati] / [pcEngeliUygula] ile gelir; [depo] verilirse önbellek açılışta okunur (kira uzatılmadan).
 * Kendi kalıcı kopyası da tutulur (servis süreç ölümünden sonra da kirayı bilir).
 */
class GercekEngelDenetleyici(baglam: Context, private val depo: YerelDepo? = null) : EngelDenetleyici {
    private val uyg = baglam.applicationContext
    private val kapsam = CoroutineScope(SupervisorJob() + Dispatchers.Default +
        kapsamHataIsleyici { Log.w("OpusEngel", "Engel kapsamında yakalanmamış hata: ${it.javaClass.simpleName}") })

    init {
        EngelMerkezi.kur(uyg)
        // Süreç her açıldığında (uygulama, widget, alıcı): engel hâlâ etkinse VPN'i geri kur. Süreç öldürülünce
        // sistemin START_STICKY yeniden başlatması her zaman gelmiyor (öykünücüde kill -9 sonrası gelmedi).
        EngelMerkezi.servisiEsitle()
        pcOnbelleginiOku()
    }

    override val durum: StateFlow<EngelDurumu> get() = EngelMerkezi.durum

    override fun izinVar(): Boolean = EngelMerkezi.izinVar()

    override fun izinNiyeti(): Intent? = runCatching { VpnService.prepare(uyg) }.getOrNull()

    override fun baslat(neden: EngelNedeni, bitis: OffsetDateTime?) {
        val guvenliBitis = EngelMerkezi.cerceveye(bitis)          // ui duvar saatiyle hesaplar
        EngelMerkezi.guncelle { it.baslat(neden, guvenliBitis) }
        EngelMerkezi.servisiEsitle()
        pcOnbelleginiOku()
    }

    /**
     * Yalnız [neden]'i kaldırır: ders bitince `durdur(EngelNedeni.DERS)` (elle engel ve PC kiraları kalır),
     * Engel kartında elle kapatma `durdur(EngelNedeni.ELLE)` (+ PC elle kirası). PC ders kirası kapanmaz.
     */
    override fun durdur(neden: EngelNedeni) {
        EngelMerkezi.guncelle { it.durdur(neden) }
        EngelMerkezi.servisiEsitle()
    }

    /** PC'nin `/durum` `simdi`si (cevap gelir gelmez): kira kararları PC saatine göre verilir (saat kurcalamasına karşı). */
    override fun pcSaati(pcSimdi: OffsetDateTime) = EngelMerkezi.pcSaati(pcSimdi)

    /** Engel kararlarıyla aynı güvenli saat (EngelMerkezi tabanı: kalıcı, açılış sayacına bağlı, PC'ye çekilir). */
    override fun guvenliSimdi(): OffsetDateTime = EngelMerkezi.simdi()

    /** G15 K11/K12 (EngelMerkezi): sayaç çapası, önceki açılışın son anı, ders sürerken nabız. */
    override fun sayacSimdi(): OffsetDateTime = EngelMerkezi.sayacSimdi()
    override fun oncekiAcilis(): OncekiAcilis? = EngelMerkezi.oncekiAcilis()
    override fun oncekiAcilisIslendi() = EngelMerkezi.oncekiAcilisIslendi()
    override fun engelOlaylari(): List<EngelOlayi> = EngelMerkezi.engelOlaylari()
    override fun engelOlaylariGonderildi(kimlikler: Collection<String>) = EngelMerkezi.engelOlaylariGonderildi(kimlikler)
    override fun nabiz() = EngelMerkezi.nabiz()

    override val takvim: StateFlow<TakvimCizelgesi?> get() = EngelMerkezi.takvim

    /** A6: PC ders engeli ve bağlantı kopunca süreceği an (duvar saatinde). */
    override val baglantiEngeli: StateFlow<BaglantiEngeli?> get() = EngelMerkezi.baglanti

    /** PC'den gelen saatli engel takvimi (eşitleme / düzenleme cevabı): önbellekle birleştirilir (TakvimKurali). */
    override fun takvimUygula(takvim: TakvimCizelgesi) = EngelMerkezi.takvimUygula(takvim)

    /** Telefondan eklenen saatler (bağlantısız da; 5 dk değiştirme süresi): EngelMerkezi'de saklanır ve uygulanır. */
    override val yerelTakvim: StateFlow<List<YerelEk>> get() = EngelMerkezi.yerelTakvim
    override fun cihazAni(): CihazAni = EngelMerkezi.cihazAni()
    override fun yerelTakvimDegistir(degis: (List<YerelEk>, CihazAni) -> List<YerelEk>?): Boolean =
        EngelMerkezi.yerelTakvimDegistir(degis)

    override fun listeGuncelle(alanAdlari: Set<String>) {
        EngelMerkezi.guncelle { it.listeUygula(alanAdlari) }
        pcOnbelleginiOku()
    }

    /**
     * TAZE (bu eşitlemede alınmış) `/engel` cevabı: kira yeniden alınmış sayılır (`bitis` vermeyen PC kirası 30 dk
     * uzar). Tek istisna: telefonda kapatılmış PC elle kirası, PC aynı cevabı vermeyi sürdürdükçe yeniden açılmaz.
     */
    override fun pcEngeliUygula(bilgi: EngelBilgisi) {
        EngelMerkezi.pcCevabiAlindi(bilgi)                     // A6: bağlantı koruması (PC'nin sözü geçerli)
        EngelMerkezi.guncelle { it.tazePcUygula(bilgi, EngelMerkezi.simdi()) }
        EngelMerkezi.servisiEsitle()
    }

    /** İzin ekranından dönünce, uygulama öne gelince: durum satırını ve servisi hâle göre tazeler. */
    override fun durumuYenile() {
        EngelMerkezi.servisiEsitle()
        pcOnbelleginiOku()
    }

    /** Önbellekten (eski olabilir) okunan cevap: yalnız yeni bir cevapsa uygulanır, kira uzatılmaz. */
    private fun onbellektenUygula(b: EngelBilgisi) {
        EngelMerkezi.guncelle { if (it.ayniPcCevabiMi(b)) it else it.pcUygula(b, EngelMerkezi.simdi()) }
        EngelMerkezi.servisiEsitle()
    }

    private fun pcOnbelleginiOku() {
        val d = depo ?: return
        kapsam.launch {
            val b = runCatching { d.engelOnbellegi() }.getOrNull() ?: return@launch
            if (!EngelMerkezi.hali.value.ayniPcCevabiMi(b)) onbellektenUygula(b)
        }
    }
}

/**
 * Cihaz açılışı / uygulama güncellemesi sonrası: engel hâlâ etkinse (süresiz elle, ders, süren kira, saatli engel
 * penceresi) VPN'i yeniden kurar; saatli engelin sonraki sınırına alarmı yeniden kurar (servisiEsitle -> TakvimAlarmi). İzin (VpnService.prepare) açılışta korunur; yoksa bir şey yapmaz. Manifest kaydı yönetici isteğindedir.
 */
class AcilisAlicisi : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        EngelMerkezi.kur(context)
        EngelMerkezi.servisiEsitle()
    }
}
