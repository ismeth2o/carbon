package com.opus.sayac.ui.gosterim

import android.content.Context
import android.content.Intent
import android.net.VpnService
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.BugunOzeti
import com.opus.sayac.veri.Ders
import com.opus.sayac.veri.DersGunluk
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelGrubu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EngelSitesi
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.GecmisDers
import com.opus.sayac.veri.GecmisGun
import com.opus.sayac.veri.GecmisSayfasi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.ProgramDersi
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.SiteHedefi
import com.opus.sayac.veri.sahte.SahteProgramPc
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime
import java.time.temporal.ChronoUnit

/*
 * YALNIZ DEBUG: öykünücüde ekran görüntüsü ve elle deneme için örnek veri (onaylı tasarımın örnek verisi).
 * Açma: adb shell am start -n com.carbon.sayac/com.opus.sayac.AnaEtkinlik --es gosterim esli|eslesmemis|kurulum
 * Release yapısında bu dosya yok (src/release karşılığı null döner). Ağ yok, kalıcılık yok.
 */
object Gosterim {
    const val ANAHTAR = "gosterim"
    private const val PC = "masaüstü-ADA"

    fun bagimliliklar(baglam: Context, senaryo: String?): Bagimliliklar? {
        val ilk = when (senaryo) {
            "esli" -> BaglantiDurumu.Bagli(PC, simdi().minusMinutes(3))
            "eslesmemis" -> BaglantiDurumu.Eslesmemis
            "kurulum" -> BaglantiDurumu.Ulasilamiyor(PC, simdi().withHour(14).withMinute(20))
            else -> return null
        }
        val engelIlk = when (senaryo) {
            "kurulum" -> EngelDurumu.VpnIzniYok
            "esli" -> EngelDurumu.Hazir(true, simdi().plusMinutes(25), EngelNedeni.ELLE)
            else -> EngelDurumu.Hazir(false, null)
        }
        val depo = SahteYerelDepo()
        runBlocking {
            depo.dersleriYaz(DERSLER)
            if (senaryo != "eslesmemis") {
                depo.pcDurumOnbellegiYaz(pcDurumu())
                depo.engelOnbellegiYaz(ENGEL)
                depo.sonEsitlemeYaz(simdi().withHour(14).withMinute(20))
                depo.siteHedefiYaz(SiteHedefi("tiktok.com", "sosyal", telefonda = true, bilgisayarda = false))
                depo.siteHedefiYaz(SiteHedefi("eksisozluk.com", null, telefonda = false, bilgisayarda = true))
                GECMIS.forEach { (gun, ders, dk) -> depo.oturumKaydet(gecmisOturum(gun, ders, dk)) }
                // Telefonun kendi oturumları PC'ye gitmiş sayılır; PC geçmişi de onları içerir (t).
                depo.gonderildiIsaretle(GECMIS.map { (gun, ders, _) -> "gosterim-$gun-$ders" })
                depo.pcGecmisiYaz(pcGecmisi(), null, null, simdi())
            }
            depo.sonSecilenDersiYaz(3)
        }
        return Bagimliliklar(depo, GosterimEsitleme(ilk), GosterimEngel(baglam, engelIlk))
    }

    private fun simdi() = OffsetDateTime.now().truncatedTo(ChronoUnit.SECONDS)

    /** İstatistik için telefonda geçmiş günler (gün önce, ders, dk); yalnız eşli senaryolarda. */
    private val GECMIS = listOf(
        Triple(6L, 1L, 40L), Triple(6L, 3L, 25L), Triple(5L, 2L, 55L), Triple(5L, 1L, 30L), Triple(4L, 3L, 35L),
        Triple(3L, 1L, 50L), Triple(3L, 2L, 45L), Triple(2L, 4L, 30L), Triple(1L, 3L, 60L), Triple(1L, 5L, 20L),
        Triple(0L, 3L, 30L), Triple(0L, 1L, 25L),
    )

    private fun gecmisOturum(gunOnce: Long, ders: Long, dk: Long): Oturum {
        val bas = simdi().minusDays(gunOnce).withHour(8).withMinute(0).withSecond(0).plusHours(ders)
        val bit = bas.plusMinutes(dk)
        return Oturum("gosterim-$gunOnce-$ders", ders, bas, bit, dk * 60, listOf(com.opus.sayac.veri.Aralik(bas, bit)))
    }

    /** Örnek PC geçmişi: son ~5 ay, sabit tohumlu; bazı günler boş. Telefon günleri GECMIS'ten (t payı). */
    private fun pcGecmisi(): GecmisSayfasi {
        val r = java.util.Random(7)
        val bugun = simdi().toLocalDate()
        val gunler = (150 downTo 1).mapNotNull { once ->
            val g = bugun.minusDays(once.toLong())
            val tel = GECMIS.filter { it.first == once.toLong() }
            if (r.nextInt(10) < 2 && tel.isEmpty()) return@mapNotNull null
            val d = HashMap<Long, Long>()
            repeat(1 + r.nextInt(3)) { d.merge(1L + r.nextInt(5), (20L + r.nextInt(70)) * 60, Long::plus) }
            tel.forEach { (_, ders, dk) -> d.merge(ders, dk * 60, Long::plus) }
            val toplamDk = d.values.sum() / 60
            val s = MutableList(24) { 0L }
            var kalan = toplamDk
            var saat = 9 + r.nextInt(4)
            while (kalan > 0 && saat < 24) { val p = minOf(kalan, 20L + r.nextInt(40)); s[saat] = p * 60; kalan -= p; saat += 1 + r.nextInt(2) }
            val k = d.values.flatMap { sn -> if (sn > 3600) listOf(sn / 2, sn - sn / 2) else listOf(sn) }
            GecmisGun(g, d, s, k, tel.sumOf { it.third * 60 })
        } + bugunGecmisi(bugun)
        return GecmisSayfasi(0, 4, 190 * 60L, DERSLER.map { GecmisDers(it.id, it.ad, it.renk, false) }, gunler, null)
    }

    /** Bugünün PC özeti ([pcDurumu] ile aynı): telefondan Matematik 25 (09:00) + Kimya 30 (11:00), PC'de 25 dk. */
    private fun bugunGecmisi(bugun: java.time.LocalDate): GecmisGun {
        val s = MutableList(24) { 0L }.also { it[9] = 25 * 60L; it[11] = 30 * 60L; it[14] = 25 * 60L }
        return GecmisGun(bugun, mapOf(1L to 35 * 60L, 3L to 30 * 60L, 2L to 15 * 60L), s,
            listOf(25 * 60L, 30 * 60L, 10 * 60L, 15 * 60L), 55 * 60L)
    }

    private val DERSLER = listOf(
        Ders(1, "Matematik", "#FF8FB1", 45 * 60), Ders(2, "Fizik", "#6BA7FF", 50 * 60),
        Ders(3, "Kimya", "#B48CFF", 50 * 60), Ders(4, "Biyoloji", "#D9C26B", 40 * 60), Ders(5, "Türkçe", "#4DC8C0", 0),
    )

    private fun pcDurumu() = PcDurumu(
        pcAdi = PC, simdi = simdi(), dersAktif = null,
        bugun = BugunOzeti(80 * 60, 190 * 60, listOf(
            DersGunluk(1, "Matematik", "#FF8FB1", 35 * 60, 45 * 60), DersGunluk(3, "Kimya", "#B48CFF", 30 * 60, 50 * 60),
            DersGunluk(2, "Fizik", "#6BA7FF", 15 * 60, 50 * 60),
        )),
        dersler = DERSLER, molaBakiyeSn = 600,
    )

    private val ENGEL = EngelBilgisi(
        etkin = false, neden = null, bitis = null,
        siteler = listOf(
            EngelSitesi("Instagram", listOf("instagram.com"), "sosyal"), EngelSitesi("X", listOf("x.com"), "sosyal"),
            EngelSitesi("TikTok", listOf("tiktok.com"), "sosyal"), EngelSitesi("Facebook", listOf("facebook.com"), "sosyal"),
            EngelSitesi("YouTube", listOf("youtube.com"), "video"), EngelSitesi("Twitch", listOf("twitch.tv"), "video"),
            EngelSitesi("Reddit", listOf("reddit.com"), null), EngelSitesi("Ekşi", listOf("eksisozluk.com"), null),
        ),
        gruplar = listOf(EngelGrubu("sosyal", "Sosyal medya"), EngelGrubu("video", "Video"), EngelGrubu("haber", "Haber")),
        surum = "gosterim-1",
    )

    private class GosterimEsitleme(ilk: BaglantiDurumu) : EsitlemeIstemcisi {
        private val _b = MutableStateFlow(ilk)
        override val baglanti: StateFlow<BaglantiDurumu> = _b.asStateFlow()
        private val esli get() = _b.value !is BaglantiDurumu.Eslesmemis
        private val ulasilir get() = _b.value is BaglantiDurumu.Bagli

        override suspend fun kesfet(zamanAsimiMs: Long): List<PcAdresi> { delay(800); return listOf(PcAdresi("192.168.1.20", 47815)) }
        override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> = flow {
            emit(EslestirmeAdimi.Gonderiliyor); delay(800)
            emit(EslestirmeAdimi.DogrulamaKodu("482 913"))
            emit(EslestirmeAdimi.OnayBekleniyor); delay(6000)
            _b.value = BaglantiDurumu.Bagli(PC, null)
            emit(EslestirmeAdimi.Tamam(PC))
        }
        override suspend fun eslesmeyiOnayla(): Boolean = true
        override suspend fun eslesmeyiIptal() {}
        override suspend fun eslesmeyiKaldir() { _b.value = BaglantiDurumu.Eslesmemis }
        override suspend fun durumAl(): AgSonucu<PcDurumu> = if (ulasilir) AgSonucu.Basarili(pcDurumu()) else hata()
        override suspend fun engelAl(): AgSonucu<EngelBilgisi> = if (ulasilir) AgSonucu.Basarili(ENGEL) else hata()
        override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> =
            if (ulasilir) AgSonucu.Basarili(OturumGonderimSonucu(oturumlar.map { it.uuid }, emptyList())) else hata()
        override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> = if (ulasilir) AgSonucu.Basarili(Unit) else hata()
        override suspend fun gecmisiCek(bas: java.time.LocalDate?): AgSonucu<Int> {
            delay(1200); return if (ulasilir) AgSonucu.Basarili(120) else hata()
        }
        override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> =
            if (ulasilir) AgSonucu.Basarili(EsitlemeOzeti(pcDurumu(), ENGEL)) else hata()
        /** Örnek haftalık program (PC kurallarının sadeleştirilmiş taklidi; bellekte). */
        private val program by lazy {
            SahteProgramPc.gosterim(java.time.LocalDate.now(), DERSLER.map { ProgramDersi(it.id, it.ad, it.renk) })
        }
        override suspend fun programAl(hafta: java.time.LocalDate?): AgSonucu<ProgramHaftasi> {
            delay(400)
            return if (ulasilir) AgSonucu.Basarili(program.hafta(hafta).copy(alindi = simdi())) else hata()
        }
        override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> {
            delay(400)
            return if (ulasilir) AgSonucu.Basarili(program.duzenle(istek).let { s -> s.copy(hafta = s.hafta?.copy(alindi = simdi())) })
            else hata()
        }
        private fun hata() = AgSonucu.Hata(
            if (esli) com.opus.sayac.veri.AgHatasi.ULASILAMIYOR else com.opus.sayac.veri.AgHatasi.ESLESMEMIS)
    }

    /** VPN izni sorusu gerçek sistem penceresiyle (VpnService.prepare); süzgeç yok. */
    private class GosterimEngel(private val baglam: Context, ilk: EngelDurumu) : EngelDenetleyici {
        private val _d = MutableStateFlow(ilk)
        override val durum: StateFlow<EngelDurumu> = _d.asStateFlow()
        override fun izinNiyeti(): Intent? {
            val n = VpnService.prepare(baglam)
            if (n == null && _d.value == EngelDurumu.VpnIzniYok) _d.value = EngelDurumu.Hazir(false, null)
            return n
        }
        override fun izinVar(): Boolean = _d.value != EngelDurumu.VpnIzniYok
        override fun baslat(neden: EngelNedeni, bitis: OffsetDateTime?) {
            _d.value = if (VpnService.prepare(baglam) != null) EngelDurumu.VpnIzniYok else EngelDurumu.Hazir(true, bitis, neden)
        }
        override fun durdur(neden: EngelNedeni) { if (_d.value is EngelDurumu.Hazir) _d.value = EngelDurumu.Hazir(false, null) }
        override fun listeGuncelle(alanAdlari: Set<String>) {}
        override fun pcSaati(pcSimdi: OffsetDateTime) {}
        override fun pcEngeliUygula(bilgi: EngelBilgisi) {}
        override fun durumuYenile() {}
    }
}
