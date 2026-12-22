package com.opus.sayac.ag

import com.opus.sayac.ag.Protokol.YOL_PROGRAM
import com.opus.sayac.ag.Protokol.negatifOlmayan
import com.opus.sayac.ag.Protokol.renk
import com.opus.sayac.ag.Protokol.tarih
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.SaatKurallari
import com.opus.sayac.veri.ProgramDersi
import com.opus.sayac.veri.ProgramGunu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramKalemi
import com.opus.sayac.veri.ProgramKapsami
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.saatYaz
import java.time.LocalDate
import java.time.LocalTime

/** Protokol v2: Haftalık program: okuma, düzenleme isteği ve sonucu (`/v2/program`). Ortak doğrulayıcılar [Protokol]'de. */
internal object ProtokolProgram {
    // ------------------------------------------------------------ haftalık program (services/program_uzak.py)
    private const val PROGRAM_SURUMU = 1L
    private const val PROGRAM_EN_COK_DERS = 500
    internal val IMZA_PROGRAM_RE = Regex("[0-9a-f]{16}")
    private val SAAT_RE = Regex("([01][0-9]|2[0-3]):[0-5][0-9]")
    /** Gün başına kabul edilen en çok planlı saat bloğu (PC 12 gönderir; pay bırakılır, fazlası biçim hatası). */
    private const val PROGRAM_EN_COK_BLOK = 48

    private fun saat(v: Any?, ad: String): LocalTime {
        val m = v as? String ?: throw Json.Hata("$ad: metin bekleniyor")
        if (!SAAT_RE.matches(m)) throw Json.Hata("$ad: SS:DD bekleniyor")
        return LocalTime.parse(m)
    }

    /** Gündeki isteğe bağlı `saatler` ([{ders_id, bas, bit}]); yoksa boş. Varsa katı: bozuksa Json.Hata. */
    private fun saatlerCoz(v: Any?): List<PlanliBlok> {
        if (v == null) return emptyList()
        val l = v.jDizi()
        if (l.size > PROGRAM_EN_COK_BLOK) throw Json.Hata("çok blok")
        return l.map {
            val b = it.jNesne()
            val bas = saat(b["bas"], "bas")
            val bit = saat(b["bit"], "bit")
            if (!bit.isAfter(bas)) throw Json.Hata("blok: bitiş başlangıçtan sonra olmalı")
            PlanliBlok(b.tamsayi("ders_id"), bas, bit)
        }.sortedWith(compareBy({ it.bas }, { it.bit }))
    }

    /** Gündeki isteğe bağlı `yapilan` ([{ders_id, dk}]); yoksa null. */
    private fun yapilanCoz(v: Any?): Map<Long, Int>? {
        if (v == null) return null
        val l = v.jDizi()
        if (l.size > PROGRAM_EN_COK_DERS) throw Json.Hata("çok ders")
        return l.associate { val y = it.jNesne(); y.tamsayi("ders_id") to dakika(y["dk"], "dk", 2L * 24 * 60) }
    }

    /** Üstteki isteğe bağlı `saat_kurallari`; yoksa null (PC planlı saatleri desteklemiyor). */
    private fun saatKurallariCoz(v: Any?): SaatKurallari? {
        if (v == null) return null
        val k = v.jNesne()
        val kisa = k.tamsayi("en_kisa_dk")
        val uzun = k.tamsayi("en_uzun_dk")
        val n = k.tamsayi("en_fazla_blok")
        if (kisa !in 1L..60L || uzun !in kisa..1440L || n !in 1L..PROGRAM_EN_COK_BLOK.toLong()) throw Json.Hata("saat_kurallari")
        return SaatKurallari(kisa.toInt(), uzun.toInt(), n.toInt())
    }

    /** `/v2/program` ya da `/v2/program?hafta=YYYY-MM-DD` (mühür AAD'si bu TAM yolu kullanır). */
    fun programYolu(hafta: LocalDate?): String = if (hafta == null) YOL_PROGRAM else "$YOL_PROGRAM?hafta=$hafta"

    internal fun dakika(v: Any?, ad: String, azami: Long): Int {
        val n = negatifOlmayan(v, ad)
        if (n > azami) throw Json.Hata("$ad: aralık dışı")
        return n.toInt()
    }

    /** `GET /v2/program` cevabı (ve POST cevabındaki `hafta`). Biçim bozuksa Json.Hata (veri kullanılmaz). */
    fun programHaftasiCoz(kok: Any?): ProgramHaftasi {
        val m = kok.jNesne()
        if (m.tamsayi("surum") != PROGRAM_SURUMU) throw Json.Hata("program sürümü")
        val azami = m.tamsayiYaDa("gunluk_azami_dk", 1440L)
        if (azami !in 1L..1440L) throw Json.Hata("gunluk_azami_dk")
        val hafta = tarih(m["hafta"], "hafta")
        if (hafta.dayOfWeek != java.time.DayOfWeek.MONDAY) throw Json.Hata("hafta Pazartesi değil")
        val dersler = (m["dersler"]?.jDizi() ?: emptyList()).also { if (it.size > PROGRAM_EN_COK_DERS) throw Json.Hata("çok ders") }
            .map { val d = it.jNesne(); ProgramDersi(d.tamsayi("id"), d.metinYaDaNull("ad") ?: "", renk(d["renk"])) }
        val gunler = m["gunler"].jDizi().mapIndexed { i, it ->
            val g = it.jNesne()
            val tarih = tarih(g["tarih"], "tarih")
            if (g.tamsayi("gun") != i.toLong() || tarih != hafta.plusDays(i.toLong())) throw Json.Hata("gün sırası")
            val plan = g["plan"].jDizi().also { p -> if (p.size > PROGRAM_EN_COK_DERS) throw Json.Hata("çok ders") }.map { p ->
                val k = p.jNesne(); ProgramKalemi(k.tamsayi("ders_id"), dakika(k["dk"], "dk", azami))
            }
            ProgramGunu(
                tarih = tarih, gun = i, ad = g.metinYaDaNull("ad") ?: "", plan = plan,
                iptal = g["iptal"] as? Boolean ?: false, iptalSebebi = g.metinYaDaNull("iptal_sebebi"),
                gecmis = g["gecmis"] as? Boolean ?: false, bugun = g["bugun"] as? Boolean ?: false,
                saatler = saatlerCoz(g["saatler"]), yapilan = yapilanCoz(g["yapilan"]),
            )
        }
        if (gunler.size != 7) throw Json.Hata("7 gün bekleniyor")
        val imza = m.metin("imza")
        if (!IMZA_PROGRAM_RE.matches(imza)) throw Json.Hata("imza")
        return ProgramHaftasi(
            hafta = hafta, bugun = tarih(m["bugun"], "bugun"), dersler = dersler, gunler = gunler,
            duzenlenebilir = m["duzenlenebilir"] as? Boolean ?: false,
            bugunDuzenlenebilir = m["bugun_duzenlenebilir"] as? Boolean ?: false,
            bugunIptalEdilebilir = m["bugun_iptal_edilebilir"] as? Boolean ?: false,
            duzenlemeIzni = m["duzenleme_izni"] as? Boolean ?: false,
            not = m.metinYaDaNull("not"),
            kapsamlar = (m["kapsamlar"]?.jDizi() ?: emptyList()).mapNotNull { (it as? String)?.let(ProgramKapsami::coz) },
            iptalSebepleri = (m["iptal_sebepleri"]?.jDizi() ?: emptyList()).mapNotNull { it as? String },
            gunlukAzamiDk = azami.toInt(), imza = imza, saatKurallari = saatKurallariCoz(m["saat_kurallari"]),
            saatlerOkunamadi = m["saatler_okunamadi"] as? Boolean ?: false,
        )
    }

    /** `POST /v2/program` cevabı. `hafta` okunamazsa null (sonuç yine kullanılır). */
    fun programSonucuCoz(kok: Any?): ProgramSonucu {
        val m = kok.jNesne()
        return ProgramSonucu(
            tamam = m.mantiksal("tamam"), kod = m.metinYaDaNull("kod"), mesaj = m.metinYaDaNull("mesaj"),
            onayGerekli = m["onay_gerekli"] as? Boolean ?: false,
            hafta = m["hafta"]?.let { runCatching { programHaftasiCoz(it) }.getOrNull() },
            sira = m.metinYaDaNull("sira"),
        )
    }

    /** `POST /v2/program` gövdesi (PC yalnız bu anahtarları kabul eder; fazlası 400). */
    fun programGovdesi(istek: ProgramIstegi): ByteArray {
        val m: LinkedHashMap<String, Any?> = when (istek) {
            is ProgramIstegi.Hafta -> linkedMapOf(
                "islem" to "hafta", "hafta" to istek.hafta.toString(), "kapsam" to istek.kapsam.anahtar,
                "hedefler" to istek.hedefler.entries.sortedWith(compareBy({ it.key.first }, { it.key.second }))
                    .map { listOf(it.key.first.toLong(), it.key.second, it.value.toLong()) },
            )
            is ProgramIstegi.Bugun -> linkedMapOf(
                "islem" to "bugun", "tarih" to istek.tarih.toString(),
                "plan" to istek.plan.entries.sortedBy { it.key }.map { listOf(it.key, it.value.toLong()) },
            )
            is ProgramIstegi.Iptal -> linkedMapOf("islem" to "iptal", "tarih" to istek.tarih.toString(), "sebep" to istek.sebep)
            is ProgramIstegi.Saat -> linkedMapOf(
                "islem" to "saat", "tarih" to istek.tarih.toString(),
                "bloklar" to istek.bloklar.map { listOf(it.dersId, saatYaz(it.bas), saatYaz(it.bit)) },
            )
        }
        m["imza"] = istek.imza
        m["onay"] = istek.onay
        istek.zaman?.let { m["zaman"] = it }      // yalnız sıradan (bağlantısızken yapılmış) değişiklikte
        return Json.yaz(m).toByteArray(Charsets.UTF_8)
    }
}
