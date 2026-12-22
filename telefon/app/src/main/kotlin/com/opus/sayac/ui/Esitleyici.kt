package com.opus.sayac.ui

import com.opus.sayac.ui.engel.telefonAlanlari
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * ui'nin eşitleme rolü (bkz. veri/Arayuzler.kt "Eşitleme rolleri"): NE ZAMAN eşitleneceğine karar verir ve taze PC
 * cevaplarını telefondaki engele uygular. Ağ ve önbellek yazımı (durum, dersler, engel listesi, oturum gönderimi ve
 * "gönderildi" işareti, son eşitleme) EsitlemeIstemcisi'nin işidir.
 *  - [tazele]: `simdiEsitle` -> pcSaati + pcEngeliUygula + listeGuncelle + takvimUygula (saatli engel).
 *  - [oturumlariGonder]: ders bitince telefonda biten oturumları hemen PC'ye yollar (PC'de ders sonu soruları açılmaz).
 * Eşitleme kapalıysa ya da eşleşme yoksa hiçbir şey yapmaz. Hata metni/istisna yok: sonraki denemede yeniden gider.
 */
class Esitleyici(
    private val b: Bagimliliklar,
    private val tercih: UiTercihleri,
    /**
     * Her [tazele] denemesinden sonra (başarılı ya da değil, kilit dışında): sonraki hızlı eşitlemeyi kurar
     * (sözleşme "2"; uygulamada arkaplan/HizliEsitleme.planla). Argüman: true başarılı, false PC'ye ulaşılamadı,
     * null denenmedi (kapalı / eşleşme yok) ya da başka hata (K-TEL-8). Testlerde boş.
     */
    private val sonra: suspend (Boolean?) -> Unit = {},
) {
    private val kilit = Mutex()

    private fun kapali() = !tercih.esitlemeAcik.value || b.esitleme.baglanti.value is BaglantiDurumu.Eslesmemis

    /** Önbellekteki engel listesini telefondaki süzgece verir (açılışta, ağ beklemeden). */
    suspend fun listeyiUygula() {
        val bilgi = b.depo.engelOnbellegi() ?: return
        b.engel.listeGuncelle(telefonAlanlari(bilgi, b.depo.siteHedefleri.first()))
    }

    suspend fun tazele(): Boolean {
        val sonuc = tazeleKilitli()
        try { sonra(sonuc) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
        return sonuc == true
    }

    /** true: başarılı; false: PC'ye ulaşılamadı; null: kapalı / eşleşme yok / başka hata. */
    private suspend fun tazeleKilitli(): Boolean? = kilit.withLock {
        if (kapali()) return null
        when (val r = b.esitleme.simdiEsitle()) {
            is AgSonucu.Hata -> if (r.tur == AgHatasi.ULASILAMIYOR) false else null
            is AgSonucu.Basarili -> {
                // B6 (tur 2): her uygulama adımı ayrı sarılır. PC verisinden türeyen bir değer bir adımda istisna atarsa
                // diğerleri yine uygulanır ve istisna ana iş parçacığındaki kapsamı (uygulamayı) çökertmez; aynı veri
                // her eşitlemede geldiği için eskiden açılıp kapanma döngüsü olurdu.
                adim { b.engel.pcSaati(r.deger.durum.simdi) }
                r.deger.engel?.let { e ->
                    adim { b.engel.pcEngeliUygula(e) }
                    adim { b.engel.listeGuncelle(telefonAlanlari(e, b.depo.siteHedefleri.first())) }
                }
                r.deger.takvim?.let { adim { b.engel.takvimUygula(it) } }      // saatli engel: PC'siz de uygulansın
                yerelTakvimiSessizGonder()                             // telefondan eklenen saatler (5 dk sonra)
                yerelProgramiSessizGonder()                            // bağlantısızken yapılan program değişiklikleri
                engelOlaylariniSessizGonder()                          // bulgu 5: engel kırılmaları
                true
            }
        }
    }

    /** Bir uygulama adımı: iptal dışındaki istisna yutulur (sonraki eşitlemede yeniden denenir). */
    private suspend fun adim(f: suspend () -> Unit) {
        try { f() } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
    }

    /** "Geçmişi yenile": PC ders geçmişinin tümünü yeniden çeker. Eşitleme kapalı / eşleşme yoksa null. */
    suspend fun gecmisiYenile(): AgSonucu<Int>? = kilit.withLock {
        if (kapali()) return null
        b.esitleme.gecmisiCek(null)
    }

    /**
     * Telefondan eklenip kilitlenen saatleri hemen PC'ye yollar ("Şimdi gönder" / süre bitince). true: bekleyen
     * kalmadı; false: PC'ye ulaşılamadı ya da reddetti (saat telefonda uygulanmaya devam eder).
     */
    suspend fun yerelTakvimiGonder(): Boolean = kilit.withLock {
        if (kapali()) return false
        try { yerelKuyruguGonder(b.esitleme, b.engel) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { false }
    }

    private suspend fun yerelTakvimiSessizGonder() {
        try { yerelKuyruguGonder(b.esitleme, b.engel) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
    }

    /**
     * Bulgu 5: engel kırılmaları (zorla durdurma, VPN kesilmesi, Özel DNS) PC'ye; PC'nin aldıkları defterden düşer.
     * Desteklemeyen istemci / eski PC: olaylar sırada kalır (sonraki eşitlemede yeniden denenir). Eşitlemeyi bozmaz.
     */
    private suspend fun engelOlaylariniSessizGonder() {
        try {
            val olaylar = b.engel.engelOlaylari()
            if (olaylar.isEmpty()) return
            val r = b.esitleme.engelOlaylariGonder(olaylar)
            if (r is AgSonucu.Basarili) b.engel.engelOlaylariGonderildi(r.deger)
        } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
    }

    private suspend fun yerelProgramiSessizGonder() {
        try { yerelProgramiGonder(b.esitleme, b.depo) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) {}
    }

    /** Program sekmesinden: sıradaki program değişikliklerini hemen yollar. true: sırada bir şey kalmadı. */
    suspend fun programSirasiniGonder(): Boolean = kilit.withLock {
        if (kapali()) return false
        try { yerelProgramiGonder(b.esitleme, b.depo) } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (_: Exception) { false }
    }

    suspend fun oturumlariGonder(): Boolean = kilit.withLock {
        if (kapali()) return false
        // "Geri al" penceresi açık oturum gitmez (bkz. YerelDepo.gonderilecekOturumlar).
        val bekleyen = b.depo.gonderilecekOturumlar()
        if (bekleyen.isEmpty()) return true
        b.esitleme.oturumlariGonder(bekleyen) is AgSonucu.Basarili
    }
}
