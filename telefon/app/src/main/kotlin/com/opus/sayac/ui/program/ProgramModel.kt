package com.opus.sayac.ui.program

import com.opus.sayac.ag.SaatFarki
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.UiTercihleri
import com.opus.sayac.ui.yerelProgramiGonder
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramKurallari
import com.opus.sayac.veri.YerelProgram
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate

/*
 * Program sekmesinin durumu (Android'e bağımlı değil; birim testli). Okuma: önce önbellek (anında, ev dışında da),
 * sonra PC (`programAl`). Yazma: PC'ye ulaşılıyorsa ([ProgramEkrani.canli]) doğrudan; her yazma PC'de aynı kurallarla
 * denetlenir, PC'nin sorusu (onay) ve ret mesajı aynen kullanıcıya gösterilir. Ulaşılamıyorsa (2026-12-16) değişiklik
 * telefonda hemen görünür ve sıraya girer (veri/YerelProgram.kt): düşürme / iptal sorusu telefonda sorulur, bilgisayara
 * bağlanınca yapıldığı anla gider ve "en yeni kazanır" kuralıyla uygulanır. Düzenleme yine PC'deki program düzenleme
 * iznine (son görülen hâliyle) bağlıdır.
 */

/** Ekranda gösterilen tek seferlik bildirim (pencere ya da kısa not). */
sealed interface ProgramBildirimi {
    /** Kısa başarı notu (snackbar). */
    data class Not(val metin: String) : ProgramBildirimi
    /** PC'nin açıklaması / reddi: pencerede gösterilir. */
    data class Bilgi(val baslik: String, val metin: String) : ProgramBildirimi
    /** PC onay istedi: kullanıcı "Devam" derse [istek] (onaylı) gönderilir. */
    data class Onay(val metin: String, val istek: ProgramIstegi, val tus: String) : ProgramBildirimi
}

data class ProgramEkrani(
    /** İstenen hafta (Pazartesi); null = PC'nin bu haftası. */
    val hafta: LocalDate? = null,
    val veri: ProgramHaftasi? = null,
    /** [veri] bu ekranda PC'den taze alındı (düzenleme yalnız o zaman). false: önbellekten (salt okunur). */
    val canli: Boolean = false,
    val yukleniyor: Boolean = false,
    val gonderiliyor: Boolean = false,
    /** Neden canlı olmadığı / gösterilemediği (nazik açıklama) ya da null. */
    val durumMetni: String? = null,
    val eslesmemis: Boolean = false,
    /** Bilgisayara gönderilmeyi bekleyen (bağlantısızken yapılmış) değişiklik sayısı. */
    val bekleyen: Int = 0,
    /** Bilgisayardan dönen son not (ör. bilgisayardaki daha yeni hâl kullanıldı) ya da null. */
    val sonNot: String? = null,
) {
    /**
     * Bu haftadaki günlerin düzenlenmesine izin var mı (PC izni + düzenlenebilir hafta ya da bugün). Bağlantı gerekmez:
     * ulaşılamıyorsa değişiklik sıraya girer.
     */
    val duzenlenebilir: Boolean
        get() = !gonderiliyor && veri != null && veri.duzenlemeIzni && (veri.duzenlenebilir || veri.bugunDuzenlenebilir)
}

class ProgramModel(
    private val b: Bagimliliklar,
    private val tercih: UiTercihleri,
    private val kapsam: CoroutineScope,
    /** PC'den taze program alındı / yazıldı (önbellek değişti): planlı saat hatırlatması ve Ana sayfa kartı tazelenir. */
    private val degisti: () -> Unit = {},
    private val bugun: () -> LocalDate = LocalDate::now,
) {
    private val _ekran = MutableStateFlow(ProgramEkrani())
    val ekran: StateFlow<ProgramEkrani> = _ekran.asStateFlow()

    private val _bildirim = MutableStateFlow<ProgramBildirimi?>(null)
    val bildirim: StateFlow<ProgramBildirimi?> = _bildirim.asStateFlow()

    private var yukleme: Job? = null

    fun bildirimOkundu() { _bildirim.value = null }

    /** Son notu kapatır (bir daha gösterilmez). */
    fun notuKapat() {
        val not = _ekran.value.sonNot ?: return
        _ekran.update { it.copy(sonNot = null) }
        kapsam.launch { b.depo.programKuyruguDegistir { k -> k.copy(notlar = k.notlar.filterNot { it == not }) } }
    }

    /** Önbellek / PC hâli + telefonun bugünü + sıradaki değişiklikler (gösterilen hâl). */
    private suspend fun goster(h: ProgramHaftasi?): ProgramHaftasi? {
        h ?: return null
        val k = b.depo.programKuyrugu()
        return YerelProgram.uygula(YerelProgram.tazele(h, bugun()), k.bekleyen)
    }

    private suspend fun kuyrukBilgisi() {
        val k = b.depo.programKuyrugu()
        _ekran.update { it.copy(bekleyen = k.bekleyen.size, sonNot = k.notlar.lastOrNull()) }
    }

    fun yukle(hafta: LocalDate? = _ekran.value.hafta) {
        yukleme?.cancel()
        yukleme = kapsam.launch { yukleBekle(hafta) }
    }

    fun onceki() = yukle(kaydir(-1))
    fun sonraki() = yukle(kaydir(1))
    fun buHafta() = yukle(null)

    private fun kaydir(hafta: Long): LocalDate {
        val e = _ekran.value
        val taban = e.veri?.hafta ?: e.hafta ?: ProgramKurallari.pazartesi(bugun())
        return taban.plusWeeks(hafta)
    }

    /** Önce önbellek, sonra PC. */
    suspend fun yukleBekle(hafta: LocalDate?) {
        val h = hafta?.let { ProgramKurallari.pazartesi(it) }
        val onbellek = goster(onbellektenBul(h))
        kuyrukBilgisi()
        val hedef = h ?: ProgramKurallari.pazartesi(bugun())
        _ekran.update {
            it.copy(hafta = h, veri = onbellek ?: it.veri?.takeIf { v -> v.hafta == hedef }, canli = false,
                yukleniyor = true, durumMetni = null, eslesmemis = false)
        }
        if (!tercih.esitlemeAcik.value) return bitir(onbellek, ESITLEME_KAPALI_METNI)
        if (b.esitleme.baglanti.value is BaglantiDurumu.Eslesmemis) return bitir(onbellek, ESLESMEMIS_METNI, eslesmemis = true)
        when (val r = b.esitleme.programAl(h)) {
            is AgSonucu.Basarili -> {
                val v = goster(r.deger)
                _ekran.update { it.copy(veri = v, canli = true, yukleniyor = false, durumMetni = null) }
                degisti()
            }
            is AgSonucu.Hata -> bitir(onbellek ?: _ekran.value.veri, hataMetni(r, onbellek != null || _ekran.value.veri != null),
                eslesmemis = r.tur == AgHatasi.ESLESMEMIS)
        }
    }

    private fun bitir(veri: ProgramHaftasi?, metin: String, eslesmemis: Boolean = false) {
        _ekran.update { it.copy(veri = veri, canli = false, yukleniyor = false, durumMetni = metin, eslesmemis = eslesmemis) }
    }

    /** Bu hafta istenirken PC'nin günü (04:00'te başlar) telefonunkinden geride olabilir: bir önceki hafta da denenir. */
    private suspend fun onbellektenBul(h: LocalDate?): ProgramHaftasi? {
        if (h != null) return b.depo.programOnbellegi(h)
        val bu = ProgramKurallari.pazartesi(bugun())
        return b.depo.programOnbellegi(bu) ?: b.depo.programOnbellegi(bu.minusWeeks(1))?.takeIf { it.gunler.any { g -> g.bugun } }
    }

    fun gonder(istek: ProgramIstegi) { kapsam.launch { gonderBekle(istek) } }

    /**
     * PC'ye yazar (ulaşılamıyorsa telefonda sıraya alır); sonucu [bildirim] ile bildirir. Gönderim sürerken ikinci
     * gönderim yapılmaz.
     */
    suspend fun gonderBekle(istek: ProgramIstegi) {
        if (_ekran.value.gonderiliyor) return
        if (!_ekran.value.canli) {
            sirayaAl(istek)
            return
        }
        // Bağlantısızken yapılıp sırada bekleyenler varsa yeni değişiklik onların ARKASINA girer ve hepsi sırayla gider:
        // doğrudan yazılsaydı daha yeni sayılır, sıradaki eski değişiklikleri ("en yeni kazanır") düşürürdü.
        val once = b.depo.programKuyrugu().bekleyen.size
        if (once > 0) {
            sirayaAl(istek)
            if (b.depo.programKuyrugu().bekleyen.size > once) sirayiGonder()
            return
        }
        _ekran.update { it.copy(gonderiliyor = true) }
        val r = try {
            b.esitleme.programDuzenle(istek)
        } finally {
            _ekran.update { it.copy(gonderiliyor = false) }
        }
        when (r) {
            is AgSonucu.Hata -> {
                val ulasilamadi = r.tur == AgHatasi.ULASILAMIYOR || r.tur == AgHatasi.IMZA_GECERSIZ || r.tur == AgHatasi.MESGUL
                if (ulasilamadi) _ekran.update { it.copy(canli = false, durumMetni = ULASILAMIYOR_KAYITLI) }
                // Cevap gelmedi: değişiklik telefonda sıraya girer (PC az önce uyguladıysa aynısını ikinci kez uygulamaz).
                // Telefonda sorulması gereken bir soru varsa (düşürme, iptal) sıraya alınmaz: kullanıcı yeniden dener.
                val h = _ekran.value.veri
                if (ulasilamadi && h != null && YerelProgram.onaySorusu(h, istek) == null) sirayaAl(istek)
                else _bildirim.value = ProgramBildirimi.Bilgi(KAYDEDILEMEDI, yazmaHataMetni(r))
            }
            is AgSonucu.Basarili -> {
                val s = r.deger
                s.hafta?.let { h -> val v = goster(h); _ekran.update { it.copy(veri = v, canli = true, durumMetni = null) }; degisti() }
                _bildirim.value = when {
                    s.tamam && (s.mesaj == null || s.mesaj == KAYDEDILDI || s.mesaj == IPTAL_EDILDI || s.mesaj == SAAT_KAYDEDILDI) ->
                        ProgramBildirimi.Not(s.mesaj ?: KAYDEDILDI)
                    s.tamam -> ProgramBildirimi.Bilgi("Kaydedildi", s.mesaj!!)
                    s.onayGerekli && !istek.onay -> ProgramBildirimi.Onay(
                        s.mesaj ?: "Devam edilsin mi?", istek.onayli(),
                        if (istek is ProgramIstegi.Iptal) "Bugünü iptal et" else "Devam et",
                    )
                    else -> ProgramBildirimi.Bilgi(KAYDEDILEMEDI, s.mesaj ?: "Bilgisayar bu değişikliği kabul etmedi.")
                }
            }
        }
    }

    /** Bağlantısızken: ön denetim, gerekirse telefonda soru, sonra sıraya alıp hemen gösterir. */
    /** Sıradakileri PC'ye yollar, sonra haftayı PC'den yeniden yükler. */
    private suspend fun sirayiGonder() {
        val notOnce = b.depo.programKuyrugu().notlar
        _ekran.update { it.copy(gonderiliyor = true) }
        val bitti = try {
            yerelProgramiGonder(b.esitleme, b.depo)
        } catch (e: kotlinx.coroutines.CancellationException) {
            throw e
        } catch (_: Exception) {
            false
        } finally {
            _ekran.update { it.copy(gonderiliyor = false) }
        }
        yukleBekle(_ekran.value.hafta)
        if (bitti && b.depo.programKuyrugu().notlar == notOnce) _bildirim.value = ProgramBildirimi.Not(KAYDEDILDI)
    }

    private suspend fun sirayaAl(istek: ProgramIstegi) {
        val h = _ekran.value.veri
        if (h == null || !h.duzenlemeIzni) {
            _bildirim.value = ProgramBildirimi.Bilgi(KAYDEDILEMEDI, if (h == null) CANLI_DEGIL_METNI else IZIN_KAPALI_METNI)
            return
        }
        yerelHata(h, istek)?.let { _bildirim.value = ProgramBildirimi.Bilgi(KAYDEDILEMEDI, it); return }
        YerelProgram.onaySorusu(h, istek)?.let { soru ->
            _bildirim.value = ProgramBildirimi.Onay(soru, istek.onayli(), if (istek is ProgramIstegi.Iptal) "Bugünü iptal et" else "Devam et")
            return
        }
        val id = java.util.concurrent.ThreadLocalRandom.current().nextLong(1, Long.MAX_VALUE)
        val sn = b.engel.guvenliSimdi().toEpochSecond()
        if (!b.depo.programKuyruguDegistir { YerelProgram.ekle(it, id, istek, sn) }) {
            _bildirim.value = ProgramBildirimi.Bilgi(KAYDEDILEMEDI, YerelProgram.DOLU)
            return
        }
        val yeni = com.opus.sayac.veri.BekleyenProgram(id, istek, sn)
        _ekran.update { e -> e.copy(veri = e.veri?.let { YerelProgram.uygula(it, listOf(yeni)) }) }
        kuyrukBilgisi()
        degisti()
        _bildirim.value = ProgramBildirimi.Not(YerelProgram.SAKLANDI)
    }

    /** Telefondaki ön denetim (PC'nin kurallarının aynası; son söz yine PC'nin). */
    private fun yerelHata(h: ProgramHaftasi, istek: ProgramIstegi): String? {
        val bg = h.gunler.firstOrNull { it.bugun }
        return when (istek) {
            is ProgramIstegi.Hafta -> if (!h.duzenlenebilir || istek.hafta != h.hafta) GECMIS_HAFTA_METNI
                else ProgramKurallari.planHatasi(istek.hedefler, h.gunlukAzamiDk)
            is ProgramIstegi.Bugun -> if (bg == null || istek.tarih != bg.tarih || !h.bugunDuzenlenebilir) YALNIZ_BUGUN_METNI
                else ProgramKurallari.planHatasi(istek.plan.mapKeys { bg.gun to it.key }, h.gunlukAzamiDk)
            is ProgramIstegi.Iptal -> if (bg == null || istek.tarih != bg.tarih || bg.iptal || !h.bugunIptalEdilebilir) YALNIZ_BUGUN_METNI else null
            is ProgramIstegi.Saat -> {
                val g = h.gunler.firstOrNull { it.tarih == istek.tarih }
                if (g == null || g.gecmis) "Geçmiş günlerin saatleri değiştirilemez." else null
            }
        }
    }

    companion object {
        const val GECMIS_HAFTA_METNI = "Geçmiş haftalar değiştirilemez."
        const val YALNIZ_BUGUN_METNI = "Bu değişiklik yalnızca bugün için yapılabilir."
        const val KAYDEDILDI = "Program kaydedildi."
        const val IPTAL_EDILDI = "Bugün iptal edildi."
        const val SAAT_KAYDEDILDI = "Saatler kaydedildi."
        const val KAYDEDILEMEDI = "Kaydedilemedi"
        const val ESLESMEMIS_METNI = "Programın bilgisayarında. Görmek ve düzenlemek için bilgisayarla eşleştirmen yeterli."
        const val ESITLEME_KAPALI_METNI = "Wi-Fi eşitlemesi kapalı. Ayarlar'dan açınca programın burada güncellenir."
        const val ULASILAMIYOR_KAYITLI = "Bilgisayara şu an ulaşılamıyor; son görülen program gösteriliyor. Burada düzenleyebilirsin, bağlanınca bilgisayara da geçer."
        const val ULASILAMIYOR_BOS = "Bilgisayara şu an ulaşılamıyor. Aynı Wi-Fi'a bağlanınca programın burada görünür."
        const val ESKI_PC_METNI = "Bilgisayardaki Carbon programı henüz paylaşmıyor; bilgisayardaki uygulama güncellenince burada görünür."
        const val CEVAP_BUYUK_METNI = "Bilgisayarın cevabı telefonun okuyabileceğinden büyük geldi; eşitleme bağlantıda değil, veride takıldı. Bilgisayardaki uygulamayı güncellemek çözer."
        const val CANLI_DEGIL_METNI = "Bu hafta bilgisayardan henüz hiç gelmedi. Bir kez eşitlenince bağlantısız da düzenleyebilirsin."

        fun hataMetni(h: AgSonucu.Hata, onbellekVar: Boolean): String = when (h.tur) {
            AgHatasi.ESLESMEMIS -> ESLESMEMIS_METNI
            // Saat farkı (20 Aralık): PC telefonu tanıdı, yalnız saatler uyuşmuyor; yeniden eşleştirme çözmez.
            AgHatasi.YETKISIZ -> SaatFarki.ayrintidan(h.ayrinti)?.let { SaatFarki.metin(it) }
                ?: "Bilgisayar bu telefonu tanımadı; Ayarlar'dan yeniden eşleştirebilirsin."
            AgHatasi.ONAY_BEKLIYOR -> "Eşleşme bilgisayarda onay bekliyor."
            AgHatasi.GECERSIZ -> when (h.ayrinti) {
                "bulunamadi" -> ESKI_PC_METNI
                "esitleme_kapali" -> ESITLEME_KAPALI_METNI
                com.opus.sayac.ag.Protokol.HATA_CEVAP_BUYUK, com.opus.sayac.ag.MuhurluTasima.SIFRESIZ_BUYUK -> CEVAP_BUYUK_METNI
                else -> if (onbellekVar) "Program şu an alınamadı; son görülen hâli gösteriliyor." else "Program şu an alınamadı; birazdan yeniden dene."
            }
            else -> if (onbellekVar) ULASILAMIYOR_KAYITLI else ULASILAMIYOR_BOS
        }

        /** Yazma isteği PC'ye ulaşmadıysa / cevap doğrulanamadıysa. */
        fun yazmaHataMetni(h: AgSonucu.Hata): String = when (h.tur) {
            AgHatasi.ULASILAMIYOR, AgHatasi.MESGUL, AgHatasi.IMZA_GECERSIZ ->
                "Bilgisayardan cevap alınamadı. Değişiklik kaydedilmemiş olabilir; programı yenileyip kontrol edebilirsin."
            AgHatasi.GECERSIZ -> if (h.ayrinti == "bulunamadi") ESKI_PC_METNI else "Bilgisayar bu isteği anlayamadı; programı yenileyip yeniden dene."
            else -> hataMetni(h, true)
        }
    }
}
