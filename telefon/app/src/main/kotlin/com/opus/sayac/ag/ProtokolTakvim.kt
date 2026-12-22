package com.opus.sayac.ag

import com.opus.sayac.ag.Protokol.negatifOlmayan
import com.opus.sayac.ag.ProtokolProgram.IMZA_PROGRAM_RE
import com.opus.sayac.ag.ProtokolProgram.dakika
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSonucu
import com.opus.sayac.veri.TakvimSurumu
import java.time.LocalDate

/** Protokol v2: Saatli engel takvimi ve acil hak (`/v2/takvim-engel`, `/v2/takvim/acil`). Ortak doğrulayıcılar [Protokol]'de. */
internal object ProtokolTakvim {
    // ---------------------------------------------------------------- saatli engel (/v2/takvim-engel)
    private const val TAKVIM_SURUMU = 1L
    /** Cevapta kabul edilen en çok sürüm (PC en çok 8 gönderir; pay bırakılır). */
    private const val TAKVIM_EN_COK_SURUM = 16

    /** `GET /v2/takvim-engel` cevabı (ve POST cevabındaki `takvim`). Yapıca geçersiz pencere (aralık dışı, 15 dk'dan
     *  kısa) ya da 2100'den sonraki sürüm anı biçim hatasıdır. */
    fun takvimCoz(kok: Any?): TakvimCizelgesi {
        val m = kok.jNesne()
        if (m.tamsayi("surum") != TAKVIM_SURUMU) throw Json.Hata("takvim sürümü")
        val ofset = m.tamsayi("ofset_dk")
        if (ofset !in -840L..840L) throw Json.Hata("ofset_dk")
        val surumler = m["surumler"].jDizi().also { if (it.size > TAKVIM_EN_COK_SURUM) throw Json.Hata("çok sürüm") }.map {
            val v = it.jNesne()
            // Yapı sınırı (günlük 6 / toplam 60 değil): PC'nin "hemen" sürümü eski ∪ yeni birleşimidir ve bunları aşabilir.
            val pencereler = v["pencereler"].jDizi().also { p -> if (p.size > TakvimKurali.EN_FAZLA_KAYIT_PENCERE) throw Json.Hata("çok pencere") }
                .map { p ->
                    val d = p.jDizi()
                    if (d.size != 3) throw Json.Hata("pencere")
                    TakvimPenceresi(
                        dakika(d[0], "gun", 6), dakika(d[1], "bas", 1439), dakika(d[2], "bit", 1440),
                    )
                }
            if (!TakvimKurali.yapiGecerli(pencereler)) throw Json.Hata("pencere kuralı")
            val gecerli = negatifOlmayan(v["gecerli"], "gecerli")
            if (gecerli > TakvimKurali.EN_GEC_GECERLI) throw Json.Hata("gecerli: aralık dışı")
            TakvimSurumu(gecerli, pencereler)
        }
        val imza = m.metin("imza")
        if (!IMZA_PROGRAM_RE.matches(imza)) throw Json.Hata("imza")
        return TakvimCizelgesi(
            ofsetDk = ofset.toInt(), surumler = TakvimKurali.surumleriNormallestir(surumler), imza = imza,
            gevsetmeIzni = m["gevsetme_izni"] as? Boolean ?: false,
            acil = AcilCozucu.coz(m["acil"], m["simdi"], ofset),
        )
    }

    /** `POST /v2/takvim-engel` cevabı. `takvim` okunamazsa null (sonuç yine kullanılır). */
    fun takvimSonucuCoz(kok: Any?): TakvimSonucu {
        val m = kok.jNesne()
        return TakvimSonucu(
            tamam = m.mantiksal("tamam"), kod = m.metinYaDaNull("kod") ?: "", mesaj = m.metinYaDaNull("mesaj"),
            gecerli = (m["gecerli"] as? Number)?.toLong(),
            takvim = m["takvim"]?.let { runCatching { AcilCozucu.ustAcilla(takvimCoz(it), m) }.getOrNull() },
        )
    }

    /** `POST /v2/takvim/acil` gövdesi: yalnız {gun: "YYYY-MM-DD"} (telefonun bugünü; PC kendi bugünüyle karşılaştırır). */
    fun acilGovdesi(gun: LocalDate): ByteArray = Json.yaz(linkedMapOf("gun" to gun.toString())).toByteArray(Charsets.UTF_8)

    /**
     * `POST /v2/takvim/acil` başarı cevabı: sözleşmeye göre `GET /v2/takvim-engel` ile aynı biçim. PC takvimi `takvim`
     * altında gönderirse (POST takvim cevabı gibi) o da kabul edilir. Okunamazsa Json.Hata.
     */
    fun acilCevabiCoz(kok: Any?): TakvimCizelgesi {
        val m = kok.jNesne()
        return if (m.containsKey("surumler")) takvimCoz(m) else AcilCozucu.ustAcilla(takvimCoz(m["takvim"]), m)
    }

    /** `POST /v2/takvim-engel` gövdesi: yalnız {pencereler, imza} (PC fazlasını 400 ile reddeder). */
    fun takvimGovdesi(pencereler: List<TakvimPenceresi>, imza: String): ByteArray = Json.yaz(
        linkedMapOf(
            "pencereler" to TakvimKurali.normallestir(pencereler).map { listOf(it.gun.toLong(), it.bas.toLong(), it.bit.toLong()) },
            "imza" to imza,
        ),
    ).toByteArray(Charsets.UTF_8)
}
