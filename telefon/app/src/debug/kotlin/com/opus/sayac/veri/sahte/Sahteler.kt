package com.opus.sayac.veri.sahte

import android.content.Intent
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.BaglantiDurumu
import com.opus.sayac.veri.DurtuGunOzeti
import com.opus.sayac.veri.ElleEngelIstegi
import com.opus.sayac.veri.EngelBilgisi
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EngelDurumu
import com.opus.sayac.veri.EngelNedeni
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.EsitlemeOzeti
import com.opus.sayac.veri.BellekDepolama
import com.opus.sayac.veri.KaliciYerelDepo
import com.opus.sayac.veri.EslestirmeAdimi
import com.opus.sayac.veri.EslestirmeHatasi
import com.opus.sayac.veri.KapanisGecmisi
import com.opus.sayac.veri.SurecKapanisi
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.OturumGonderimSonucu
import com.opus.sayac.veri.PcAdresi
import com.opus.sayac.veri.PcDurumu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.YerelDepo
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.flowOf
import java.time.OffsetDateTime

/*
 * İskelet sahteleri: gerçek gövdeler gelene dek uygulama bunlarla açılır; ui geliştirme ve testlerde de kullanılır.
 * Ağ yok, kalıcılık yok (bellekte).
 */

class SahteEsitlemeIstemcisi : EsitlemeIstemcisi {
    override val baglanti: StateFlow<BaglantiDurumu> = MutableStateFlow(BaglantiDurumu.Eslesmemis)
    override suspend fun kesfet(zamanAsimiMs: Long): List<PcAdresi> = emptyList()
    override fun eslestir(adres: PcAdresi, kod: String, cihazAdi: String): Flow<EslestirmeAdimi> =
        flowOf(EslestirmeAdimi.Basarisiz(EslestirmeHatasi.ULASILAMIYOR))
    override suspend fun eslesmeyiOnayla(): Boolean = false
    override suspend fun eslesmeyiIptal() {}
    override suspend fun eslesmeyiKaldir() {}
    override suspend fun durumAl(): AgSonucu<PcDurumu> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun engelAl(): AgSonucu<EngelBilgisi> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun oturumlariGonder(oturumlar: List<Oturum>): AgSonucu<OturumGonderimSonucu> =
        AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun elleEngel(istek: ElleEngelIstegi): AgSonucu<Unit> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun simdiEsitle(): AgSonucu<EsitlemeOzeti> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun programAl(hafta: java.time.LocalDate?): AgSonucu<ProgramHaftasi> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)
    override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> = AgSonucu.Hata(AgHatasi.ESLESMEMIS)

    /** Gönderilen dürtü özetleri (testler okur); sahte her zaman kabul eder. */
    val gonderilenDurtuler = mutableListOf<List<DurtuGunOzeti>>()
    override suspend fun durtuleriGonder(gunler: List<DurtuGunOzeti>): AgSonucu<Unit> {
        gonderilenDurtuler += gunler
        return AgSonucu.Basarili(Unit)
    }
}

class SahteEngelDenetleyici : EngelDenetleyici {
    private val _durum = MutableStateFlow<EngelDurumu>(EngelDurumu.Hazir(acik = false, bitis = null))
    override val durum: StateFlow<EngelDurumu> = _durum.asStateFlow()
    var liste: Set<String> = emptySet()
        private set
    override fun izinNiyeti(): Intent? = null
    override fun izinVar(): Boolean = true
    /** Süren nedenler (sahte: bitiş yalnız gösterim için). */
    private val nedenler = mutableMapOf<EngelNedeni, OffsetDateTime?>()
    var pcSaatleri = mutableListOf<OffsetDateTime>()
        private set
    var pcCevaplari = mutableListOf<EngelBilgisi>()
        private set
    override fun baslat(neden: EngelNedeni, bitis: OffsetDateTime?) { nedenler[neden] = bitis; yayinla() }
    override fun durdur(neden: EngelNedeni) { nedenler.remove(neden); yayinla() }
    override fun listeGuncelle(alanAdlari: Set<String>) { liste = alanAdlari }
    override fun pcSaati(pcSimdi: OffsetDateTime) { pcSaatleri += pcSimdi }
    override fun pcEngeliUygula(bilgi: EngelBilgisi) { pcCevaplari += bilgi }
    override fun durumuYenile() {}
    private fun yayinla() {
        _durum.value = if (nedenler.isEmpty()) EngelDurumu.Hazir(false, null)
        else EngelDurumu.Hazir(
            true,
            if (nedenler.values.any { it == null }) null else nedenler.values.filterNotNull().max(),
            if (EngelNedeni.DERS in nedenler) EngelNedeni.DERS else EngelNedeni.ELLE,
        )
    }
}

/** Bellekte: kalıcı depo gövdesinin kendisi, yalnız saklama bellekte (testler gerçek kod yolunu sınar). */
class SahteYerelDepo : YerelDepo by KaliciYerelDepo(BellekDepolama())

/** Bellekte kapanış geçmişi (testler): [kapanislar] Android'in listesi gibi, [kayit] işlenenler (null: hiç yazılmadı). */
class SahteKapanisGecmisi(
    var kapanislar: List<SurecKapanisi> = emptyList(),
    var kayit: Set<Long>? = emptySet(),
) : KapanisGecmisi {
    var okumaSayisi = 0
        private set
    override suspend fun sonKapanislar(): List<SurecKapanisi> { okumaSayisi++; return kapanislar }
    override suspend fun islenenler(): Set<Long>? = kayit
    override suspend fun islenenleriYaz(zamanlar: Set<Long>) { kayit = zamanlar }
}
