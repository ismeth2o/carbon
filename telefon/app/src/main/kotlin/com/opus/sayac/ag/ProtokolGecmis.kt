package com.opus.sayac.ag

import com.opus.sayac.ag.Protokol.GECMIS_EN_COK_ADET
import com.opus.sayac.ag.Protokol.YOL_GECMIS
import com.opus.sayac.ag.Protokol.negatifOlmayan
import com.opus.sayac.ag.Protokol.renk
import com.opus.sayac.ag.Protokol.tarih
import com.opus.sayac.veri.GecmisDers
import com.opus.sayac.veri.GecmisGun
import com.opus.sayac.veri.GecmisSayfasi
import java.time.LocalDate

/** Protokol v2: PC ders geçmişi sayfaları (`/v2/gecmis`). Ortak doğrulayıcılar [Protokol]'de. */
internal object ProtokolGecmis {
    // ------------------------------------------------------------ geçmiş (docs/sozlesme-esitleme.md §9)
    /** `/v2/gecmis?bas=YYYY-MM-DD&adet=N` ([bas] null: en eski veri). Mühür AAD'si bu TAM yolu (sorgu dahil) kullanır. */
    fun gecmisYolu(bas: LocalDate?, adet: Int = GECMIS_EN_COK_ADET): String {
        require(adet in 1..GECMIS_EN_COK_ADET)
        return if (bas == null) "$YOL_GECMIS?adet=$adet" else "$YOL_GECMIS?bas=$bas&adet=$adet"
    }

    private const val GECMIS_SURUMU = 1L
    private const val EN_COK_GUN = 400              // sayfa başına (adet ≤ 120; savunma payı)
    private const val EN_COK_BLOK = 2000            // gün başına
    private const val EN_COK_DERS = 5000

    /** Dakika (tamsayı ya da kesirli) -> sn. */
    private fun dakikaSn(v: Any?): Long {
        val dk = when (v) {
            is Long -> v.toDouble()
            is Double -> v
            else -> throw Json.Hata("s: sayı bekleniyor")
        }
        if (dk < 0 || dk > 60.0 * 24) throw Json.Hata("s: aralık dışı")
        return Math.round(dk * 60)
    }

    /** Şifresi çözülüp zlib'i açılmış `/v2/gecmis` gövdesi. Biçim bozuksa Json.Hata (veri kullanılmaz). */
    fun gecmisSayfasiCoz(kok: Any?): GecmisSayfasi {
        val m = kok.jNesne()
        if (m.tamsayi("surum") != GECMIS_SURUMU) throw Json.Hata("geçmiş sürümü")
        val saat = m.tamsayiYaDa("gun_baslangic_saati", 4)
        if (saat !in 0..23) throw Json.Hata("gun_baslangic_saati")
        val hedef = m["gunluk_hedef_sn"]?.let { negatifOlmayan(it, "gunluk_hedef_sn") }
        val dersler = (m["dersler"]?.jDizi() ?: emptyList()).also { if (it.size > EN_COK_DERS) throw Json.Hata("çok ders") }.map {
            val d = it.jNesne()
            GecmisDers(d.tamsayi("id"), d.metinYaDaNull("ad") ?: "", renk(d["renk"]), d["arsiv"] as? Boolean ?: false)
        }
        val gunListesi = m["gunler"]?.jDizi() ?: emptyList()
        if (gunListesi.size > EN_COK_GUN) throw Json.Hata("çok gün")
        val gunler = gunListesi.map {
            val g = it.jNesne()
            val gun = tarih(g["g"], "g")
            val ders = (g["d"]?.jNesne() ?: emptyMap()).entries.associate { (k, v) ->
                (k.toLongOrNull() ?: throw Json.Hata("d: ders kimliği")) to negatifOlmayan(v, "d")
            }
            val s = g["s"]?.jDizi()?.map { dakikaSn(it) } ?: List(24) { 0L }
            if (s.size != 24) throw Json.Hata("s: 24 eleman bekleniyor")
            val k = (g["k"]?.jDizi() ?: emptyList()).also { b -> if (b.size > EN_COK_BLOK) throw Json.Hata("çok blok") }
                .map { negatifOlmayan(it, "k") }
            // İsteğe bağlı "sd": ders -> 24 saatlik dakika; eski PC göndermez (grafik o gün tek renk kalır).
            val sd = (g["sd"]?.jNesne() ?: emptyMap()).also { if (it.size > EN_COK_DERS) throw Json.Hata("çok ders") }
                .entries.associate { (kim, v) ->
                    val l = v.jDizi().map { dakikaSn(it) }
                    if (l.size != 24) throw Json.Hata("sd: 24 eleman bekleniyor")
                    (kim.toLongOrNull() ?: throw Json.Hata("sd: ders kimliği")) to l
                }
            GecmisGun(gun, ders, s, k, if (g["t"] == null) 0L else negatifOlmayan(g["t"], "t"), sd)
        }
        return GecmisSayfasi(
            uretim = m.tamsayiYaDa("uretim", 0),
            gunBaslangicSaati = saat.toInt(),
            gunlukHedefSn = hedef,
            dersler = dersler,
            gunler = gunler,
            sonraki = m["sonraki"]?.let { tarih(it, "sonraki") },
        )
    }
}
