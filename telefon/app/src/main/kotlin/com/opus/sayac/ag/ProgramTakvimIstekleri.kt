package com.opus.sayac.ag

import com.opus.sayac.veri.AcilSonucu
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSonucu
import com.opus.sayac.veri.YerelDepo
import java.time.LocalDate
import java.time.OffsetDateTime

/**
 * Saatli engel takvimi ve haftalık program istekleri ([WifiEsitleme] bunları aynen dışarı açar). Mühür, tekrar ve adres
 * bulma [istek]'tedir; burada yalnız uç, tekrar kuralı ve önbellek yazımı var.
 */
internal class ProgramTakvimIstekleri(
    private val depo: YerelDepo,
    private val simdi: () -> OffsetDateTime,
    private val gonder: suspend (metot: String, yol: String, duz: ByteArray?, tekrarli: Boolean) -> AgSonucu<MuhurluTasima.Cevap>,
) {
    // ------------------------------------------------------------ saatli engel (/v2/takvim-engel)
    suspend fun takvimAl(): AgSonucu<TakvimCizelgesi> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)
        return coz(gonder("GET", Protokol.YOL_TAKVIM, null, true)) { ProtokolTakvim.takvimCoz(it) }
    }

    /** Yazma isteği: [programDuzenle] gibi YENİ istek olarak yeniden gönderilmez (imza değiştiyse PC zaten reddeder). */
    suspend fun takvimDuzenle(pencereler: List<TakvimPenceresi>, imza: String): AgSonucu<TakvimSonucu> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)
        return coz(gonder("POST", Protokol.YOL_TAKVIM, ProtokolTakvim.takvimGovdesi(pencereler, imza), false)) {
            ProtokolTakvim.takvimSonucuCoz(it)
        }
    }

    /**
     * Acil hak (Aşama 3). İdempotent sayılmaz: ulaşılamama / doğrulanamayan cevapta yalnız AYNI istek tekrarlanır (PC günde
     * yalnız 1 hak verir; durum bir sonraki takvim okumasında görünür). PC ucu tanımıyorsa (404, istek işlenmemiştir)
     * yedek yol bir kez denenir. 409 `hak_yok` ayrı sonuçtur.
     */
    suspend fun takvimAcil(gun: LocalDate): AgSonucu<AcilSonucu> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)
        val govde = ProtokolTakvim.acilGovdesi(gun)
        var r = gonder("POST", Protokol.YOL_TAKVIM_ACIL, govde, false)
        if (r is AgSonucu.Hata && r.tur == AgHatasi.GECERSIZ && r.ayrinti == "bulunamadi") {
            r = gonder("POST", Protokol.YOL_TAKVIM_ACIL_YEDEK, govde, false)
        }
        if (r is AgSonucu.Hata && r.tur == AgHatasi.GECERSIZ && r.ayrinti == "hak_yok") return AgSonucu.Basarili(AcilSonucu.HakYok)
        return coz<AcilSonucu>(r) { AcilSonucu.Verildi(ProtokolTakvim.acilCevabiCoz(it)) }
    }

    // ------------------------------------------------------------ haftalık program
    suspend fun programAl(hafta: LocalDate?): AgSonucu<ProgramHaftasi> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)
        val r = coz(gonder("GET", ProtokolProgram.programYolu(hafta), null, true)) { ProtokolProgram.programHaftasiCoz(it) }
        if (r is AgSonucu.Basarili) {
            val p = r.deger.copy(alindi = simdi())
            sessizce { depo.programOnbellegiYaz(p) }
            // PC saatleri okuyamadıysa ekranda da önbellekte korunan saatler görünsün.
            if (p.saatlerOkunamadi) return AgSonucu.Basarili(runCatching { depo.programOnbellegi(p.hafta) }.getOrNull() ?: p)
            return AgSonucu.Basarili(p)
        }
        return r
    }

    /**
     * Yazma isteği idempotent DEĞİLDİR (ör. "bu haftadan itibaren" iki kez gitse de sonuç aynı olur ama iptal kaydı
     * ilkini korur): cevap kaybolursa yalnız AYNI istek bir kez tekrarlanır; olmadıysa kullanıcı programı yeniden
     * yükleyip (imza değişmişse PC zaten reddeder) tekrar dener.
     */
    suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> {
        if (!depo.esitlemeAcik.value) return AgSonucu.Hata(AgHatasi.GECERSIZ, WifiEsitleme.ESITLEME_KAPALI)
        val r = coz(gonder("POST", Protokol.YOL_PROGRAM, ProtokolProgram.programGovdesi(istek), false)) {
            ProtokolProgram.programSonucuCoz(it)
        }
        if (r is AgSonucu.Basarili) {
            val h = r.deger.hafta?.copy(alindi = simdi())
            if (h != null) sessizce { depo.programOnbellegiYaz(h) }
            // PC saatleri okuyamadıysa ekranda da önbellekte korunan saatler görünsün (programAl ile aynı).
            val goster = if (h != null && h.saatlerOkunamadi) runCatching { depo.programOnbellegi(h.hafta) }.getOrNull() ?: h else h
            return AgSonucu.Basarili(r.deger.copy(hafta = goster))
        }
        return r
    }
}
