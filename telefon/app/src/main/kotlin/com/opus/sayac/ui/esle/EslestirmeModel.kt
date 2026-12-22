package com.opus.sayac.ui.esle

import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.PcAdresi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/**
 * Eşleştirme ekranının yan etkileri (keşif, eşleştirme akışı, iptal). Uygulama kapsamında yaşar: ekran
 * döndürülünce akış kesilmez. Kod yalnız bellekte ve yalnız akış sürerken tutulur.
 */
class EslestirmeModel(
    private val e: EsitlemeIstemcisi,
    private val kapsam: CoroutineScope,
    private val cihazAdi: String,
) {
    private val _evre = MutableStateFlow<EsleEvre>(EsleEvre.KodGir)
    val evre: StateFlow<EsleEvre> = _evre.asStateFlow()
    private var kod: String? = null
    private var is_: Job? = null
    /**
     * Son gönderilen iptal (eslesmeyiIptal). Yeni eşleştirme akışı bunun bitmesini bekleyip başlar: gecikmiş iptal
     * (güvenlik incelemesi, birleştirme düşük 2) yeni akışın adayını/akışını bitiremez.
     */
    private var iptalIsi: Job? = null

    /** Ekran açılırken / "Yeniden dene": yarım eşleşmeyi iptal eder, kod girişine döner. */
    fun sifirla() {
        vazgec()
    }

    /**
     * Geri / ekrandan çıkış / uygulamadan çıkış: süren eşleşme kesilir ve aday anahtar silinir (kalıcı olmaz).
     * Tamamlanmış eşleşmeye ve önceki eşleşmeye dokunmaz.
     */
    fun vazgec() {
        val surdu = _evre.value.let { it !is EsleEvre.KodGir && it !is EsleEvre.Tamam }
        val eski = is_
        eski?.cancel()
        is_ = null
        kod = null
        _evre.value = EsleEvre.KodGir
        if (surdu) iptalGonder(eski)
    }

    /** Eski akış durduktan sonra iptali gönderir; yeni akış [iptalIsi]'ni bekler. */
    private fun iptalGonder(eskiAkis: Job?) {
        val onceki = iptalIsi
        iptalIsi = kapsam.launch {
            onceki?.join()
            eskiAkis?.cancelAndJoin()
            e.eslesmeyiIptal()
        }
    }

    /** Kod geçersizse false (ekran uyarır). Geçerliyse PC'yi aramaya başlar. */
    fun kodGir(girdi: String): Boolean {
        val k = kodNormal(girdi) ?: return false
        is_?.cancel()
        kod = k
        _evre.value = EsleEvre.Araniyor
        is_ = kapsam.launch {
            val bulunan = e.eslestirmeIcinKesfet(k)          // kodla imzalı keşif etiketi sahte PC'leri ayıklar
            _evre.value = when (bulunan.size) {
                0 -> EsleEvre.AdresGir
                1 -> { baglan(bulunan[0]); return@launch }
                else -> EsleEvre.AdresSec(bulunan)
            }
        }
        return true
    }

    /** Elle girilen adres; geçersizse false. */
    fun adresGir(girdi: String): Boolean {
        val a = adresCoz(girdi) ?: return false
        baglan(a)
        return true
    }

    fun baglan(adres: PcAdresi) {
        val k = kod ?: return
        _evre.value = EsleEvre.Gonderiliyor
        val onceki = is_
        val bekleyenIptal = iptalIsi
        is_ = kapsam.launch {
            onceki?.takeIf { it != coroutineContext[Job] }?.cancel()
            bekleyenIptal?.join()                                  // gecikmiş iptal bu akışı bitirmesin
            // Tamam adımı = PC onayladı ve ağ katmanı anahtarı yazdı (bulgu 2): ekran doğrudan Tamam'a geçer.
            e.eslestir(adres, k, cihazAdi).collect { a -> _evre.value = _evre.value.adim(a) }
            // Akış sonuç bildirmeden bittiyse (Tamam/Basarisiz yok) güvenli tarafta kal.
            when (val s = _evre.value) {
                EsleEvre.Gonderiliyor -> _evre.value = EsleEvre.Hata(EslestirmeHatasi.ULASILAMIYOR)
                is EsleEvre.Karsilastir -> if (s.pcAdi == null) _evre.value = EsleEvre.Hata(EslestirmeHatasi.ULASILAMIYOR)
                else -> Unit
            }
            if (_evre.value !is EsleEvre.Karsilastir) kod = null
        }
    }

    /**
     * Doğrulama ekranının yanıtı. Tamam (ayni=true): "bilgisayara yazdım"; ekran PC onayını bekler (anahtarı akış PC
     * onaylayınca kendisi yazar). Vazgeç: akış kesilir (eslesmeyiIptal); önceki eşleşme korunur, PC de onaylamışsa
     * yeni anahtar kullanılmadığından önceki eşleşmeye döner.
     */
    fun yanit(ayni: Boolean) {
        val simdiki = _evre.value as? EsleEvre.Karsilastir ?: return
        if (!ayni) {
            _evre.value = EsleEvre.Vazgecildi
            kod = null
            iptalGonder(is_)
            return
        }
        // PC onayı geldiyse de sonuç ancak anahtar yazılınca gösterilir.
        _evre.value = simdiki.copy(telefonOnayi = true)
        val akis = is_                                                       // bu onay yalnız bu denemeye ait
        kapsam.launch {
            val tamam = e.eslesmeyiOnayla()
            if (is_ !== akis) return@launch                                 // bu arada vazgeçildi / yeni deneme başladı
            val s = _evre.value as? EsleEvre.Karsilastir ?: return@launch    // akış bu arada sonuçlandı
            _evre.value = when {
                !tamam -> EsleEvre.Hata(EslestirmeHatasi.IPTAL)
                s.pcAdi != null -> EsleEvre.Tamam(s.pcAdi)
                else -> s                                                // PC onayı bekleniyor; akış Tamam yayar
            }
            if (_evre.value !is EsleEvre.Karsilastir) kod = null
        }
    }

    fun eslesmeyiKaldir(): Job = kapsam.launch { e.eslesmeyiKaldir() }
}
