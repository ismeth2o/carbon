package com.opus.sayac.veri

import com.opus.sayac.veri.KaliciYerelDepo.Companion.KUYRUK_BASLIGI
import com.opus.sayac.veri.KaliciYerelDepo.Companion.GUN_MOLASI_EN_COK
import com.opus.sayac.veri.KaliciYerelDepo.Companion.SAKLAMA_GUN
import com.opus.sayac.veri.KaliciYerelDepo.Companion.AZAMI_GONDERILMIS
import com.opus.sayac.veri.KaliciYerelDepo.Companion.REDDEDILEN_SAKLAMA_GUN
import com.opus.sayac.veri.KaliciYerelDepo.Companion.AZAMI_REDDEDILEN
import java.net.URLDecoder
import java.net.URLEncoder
import java.time.LocalDate
import java.time.OffsetDateTime

/** [KaliciYerelDepo] kayıtlarının metin biçimi (kodla / çöz) ve saklama kuralları. Saf işlevler; Android'e bağlı değil. */
internal abstract class DepoKayitlari {
    /** Son iki takvim gününün molaları, en çok [GUN_MOLASI_EN_COK] (en yeniler), başlangıca göre sıralı. */
    fun gunMolasiSakla(l: List<Aralik>, bugun: LocalDate): List<Aralik> {
        val sinir = bugun.minusDays(1)
        return l.filter { !it.basladi.toLocalDate().isBefore(sinir) && it.basladi.isBefore(it.bitti) }
            .distinct().sortedBy { it.basladi.toInstant() }.takeLast(GUN_MOLASI_EN_COK)
    }

    /** Adı kaybolmuş geçici dersin yer tutucu adı (PC ad kuralına uyar, kimlikle benzersiz). */
    fun kurtarilanDersAdi(geciciKimlik: Long): String = "Kurtarılan ders ${-geciciKimlik}"

    /** Red nedeni yalnız kısa küçük harf kod olarak saklanır (PC'den gelir; kayıt biçimini bozmasın). */
    fun redNedeniTemizle(n: String): String =
        n.lowercase(java.util.Locale.ROOT).filter { it in 'a'..'z' || it == '_' }.take(24).ifEmpty { "gecersiz" }

    /**
     * Saklama sınırlarının sayıldığı gün (tur 3, B7): [bugun] ile kuyruktaki EN GEÇ oturumun günü arasındaki
     * erken olanı. Telefon saati ileri alınıp bir kuyruk yazımı olsa da (bugün yıl sonra görünür) kayıtlar silinmez:
     * sınır kaydedilmiş en yeni dersten geriye sayılır. Saat geri alınırsa bugün esastır (daha az silinir).
     */
    fun saklamaGunu(l: List<Pair<Oturum, Boolean>>, bugun: LocalDate): LocalDate {
        val enGec = l.maxOfOrNull { it.first.basladi.toLocalDate() } ?: return bugun
        return if (enGec.isBefore(bugun)) enGec else bugun
    }

    /**
     * Saklama kuralı: gönderilmemişler hep kalır; gönderilmişler süre ve sayı sınırıyla; reddedilenler kendi
     * (daha uzun) süre ve sayı sınırıyla. Sıra korunur.
     */
    fun saklananlar(l: List<Pair<Oturum, Boolean>>, bugun: LocalDate): List<Pair<Oturum, Boolean>> {
        val sinir = bugun.minusDays(SAKLAMA_GUN - 1)
        val redSinir = bugun.minusDays(REDDEDILEN_SAKLAMA_GUN - 1)
        fun red(p: Pair<Oturum, Boolean>) = p.second && p.first.redNedeni != null
        val sureli = l.filter { p ->
            val gun = p.first.basladi.toLocalDate()
            !p.second || (if (red(p)) !gun.isBefore(redSinir) else !gun.isBefore(sinir))
        }
        fun fazlasi(secili: List<Pair<Oturum, Boolean>>, azami: Int): Set<String> =
            if (secili.size <= azami) emptySet()
            else secili.sortedBy { it.first.basladi.toInstant() }.take(secili.size - azami).mapTo(HashSet()) { it.first.uuid }
        val atilacak = fazlasi(sureli.filter { it.second && !red(it) }, AZAMI_GONDERILMIS) +
            fazlasi(sureli.filter { red(it) }, AZAMI_REDDEDILEN)
        if (atilacak.isEmpty()) return sureli
        return sureli.filterNot { it.second && it.first.uuid in atilacak }
    }

    // Biçim: kayıtlar '\n' ile, alanlar ',' ile ayrılır; her alan URL kodlu (virgül/satır sonu kaçar).
    internal fun e(s: String): String = URLEncoder.encode(s, "UTF-8")
    internal fun c(s: String): String = URLDecoder.decode(s, "UTF-8")
    internal fun alanlar(vararg a: String): String = a.joinToString(",") { e(it) }
    internal fun ayir(k: String): List<String> = k.split(',').map { c(it) }

    internal fun <T> kodla(l: List<T>, f: (T) -> String): String = l.joinToString("\n") { e(f(it)) }

    /**
     * Kuyruk dosyası: başlık satırı, sonra her oturum bir satırda; alanlar YALNIZ BİR KEZ URL kodlu (eski biçim
     * satırı bir daha kodluyordu: dosya ~1,3 kat büyüyordu). Bozuk satır atlanır.
     */
    fun kuyrukKodla(l: List<Pair<Oturum, Boolean>>): String =
        (sequenceOf(KUYRUK_BASLIGI) + l.asSequence().map { kayitliOturumKodla(it) }).joinToString("\n")
    fun kuyrukCoz(metin: String): List<Pair<Oturum, Boolean>> = kuyrukOku(metin).liste

    /** Kuyruk dosyasının çözümü: çözülen oturumlar ve çözülemeyen ham satırlar ([bozuk], karantina için). */
    class KuyrukOkumasi(val liste: List<Pair<Oturum, Boolean>>, val bozuk: List<String>)

    fun kuyrukOku(metin: String): KuyrukOkumasi {
        // Başlık oturum değildir; başka bir başlık sürümü (ya da bozuk başlık) bozuk satır sayılır, kuyruk atılmaz.
        val liste = ArrayList<Pair<Oturum, Boolean>>()
        val bozuk = ArrayList<String>()
        for (satir in metin.split('\n')) {
            if (satir.isEmpty() || satir == KUYRUK_BASLIGI) continue
            val o = runCatching { kayitliOturumCoz(ayir(satir)) }.getOrNull()
            if (o != null) liste += o else bozuk += satir
        }
        return KuyrukOkumasi(liste, bozuk)
    }
    internal fun <T> coz(k: String?, f: (List<String>) -> T): List<T> =
        k?.takeIf { it.isNotEmpty() }?.split('\n')?.mapNotNull { runCatching { f(ayir(c(it))) }.getOrNull() } ?: emptyList()

    internal fun zamanOku(s: String): OffsetDateTime? = runCatching { OffsetDateTime.parse(s) }.getOrNull()
    internal fun zaman(s: String): OffsetDateTime = OffsetDateTime.parse(s)
    internal fun zamanN(s: String): OffsetDateTime? = s.takeIf { it.isNotEmpty() }?.let(::zaman)

    internal fun araliklarKodla(l: List<Aralik>) = l.joinToString(";") { "${it.basladi}~${it.bitti}" }
    internal fun araliklarCoz(s: String): List<Aralik> = if (s.isEmpty()) emptyList() else s.split(';').map {
        val (a, b) = it.split('~'); Aralik(zaman(a), zaman(b))
    }

    fun dersKodla(x: Ders) = alanlar(x.id.toString(), x.ad, x.renk, x.planSn.toString())
    fun dersCoz(a: List<String>) = Ders(a[0].toLong(), a[1], a[2], a[3].toLong())

    fun kayitliOturumKodla(p: Pair<Oturum, Boolean>): String {
        val o = p.first
        return alanlar(o.uuid, o.dersId.toString(), o.basladi.toString(), o.bitti.toString(), o.netSn.toString(),
            araliklarKodla(o.araliklar), if (p.second) "1" else "0", o.molaSn.toString(), o.redNedeni ?: "")
    }
    // 9. alan (red nedeni, 20 Aralık) eski kayıtta yok: null. Eski sürüm bu kaydı "gönderildi" diye okur.
    fun kayitliOturumCoz(a: List<String>): Pair<Oturum, Boolean> {
        val gonderildi = a[6] == "1"
        val red = a.getOrNull(8)?.takeIf { gonderildi && it.isNotEmpty() }?.let { redNedeniTemizle(it) }
        return Oturum(a[0], a[1].toLong(), zaman(a[2]), zaman(a[3]), a[4].toLong(), araliklarCoz(a[5]),
            molaSn = a.getOrNull(7)?.toLongOrNull()?.coerceAtLeast(0L) ?: 0L, redNedeni = red) to gonderildi
    }

    fun surenKodla(s: SurenOturum) = alanlar(s.evre.name, dersKodla(s.ders), s.uuid, s.basladi.toString(),
        araliklarKodla(s.araliklar), s.acikBasi?.toString() ?: "", s.molaBasi?.toString() ?: "",
        s.bakiyeMolaSn?.toString() ?: "", s.harcananMolaSn.toString(), if (s.molaBitti) "1" else "0")
    fun surenCoz(k: String): SurenOturum {
        val a = ayir(k)
        // 8. ve 9. alanlar (mola hakkı, 20 Aralık) eski kayıtta yok: kısa mola, harcanan 0.
        return SurenOturum(SurenEvre.valueOf(a[0]), dersCoz(ayir(a[1])), a[2], zaman(a[3]), araliklarCoz(a[4]),
            zamanN(a[5]), zamanN(a[6]), bakiyeMolaSn = a.getOrNull(7)?.toLongOrNull()?.takeIf { it > 0 },
            harcananMolaSn = a.getOrNull(8)?.toLongOrNull()?.coerceAtLeast(0L) ?: 0L,
            // 10. alan (B12) eski kayıtta yok: false.
            molaBitti = a.getOrNull(9) == "1")
    }

    // "sn,alindi[,id:calisma:mola:carpan;...]" (kurallar 20 Aralık; eski kayıtta yok). Bozuk kural atlanır.
    fun molaBakiyeKodla(m: MolaBakiyesi) = "${m.sn},${m.alindi?.toString() ?: ""}" +
        if (m.kurallar.isEmpty()) "" else "," + m.kurallar.entries.joinToString(";") { (id, k) ->
            "$id:${k.calismaDk}:${k.molaDk}:${k.carpan}"
        }
    fun molaBakiyeCoz(k: String): MolaBakiyesi {
        val a = k.split(',', limit = 3)
        val kurallar = a.getOrNull(2).orEmpty().split(';').mapNotNull { p ->
            val x = p.split(':')
            if (x.size != 4) return@mapNotNull null
            val id = x[0].toLongOrNull() ?: return@mapNotNull null
            val kural = MolaKurali(x[1].toDoubleOrNull() ?: return@mapNotNull null,
                x[2].toDoubleOrNull() ?: return@mapNotNull null, x[3].toDoubleOrNull() ?: return@mapNotNull null)
            if (kural.gecerli()) id to kural else null
        }.take(200).toMap()
        return MolaBakiyesi(a[0].toLong(), zamanN(a[1]), kurallar)
    }

    fun molaBekleyenKodla(m: Map<String, Long>): String? =
        m.entries.joinToString(";") { "${e(it.key)}@${it.value}" }.ifEmpty { null }
    fun molaBekleyenCoz(k: String?): Map<String, Long> = k?.split(';')?.mapNotNull { p ->
        val i = p.lastIndexOf('@')
        if (i <= 0) return@mapNotNull null
        val an = p.substring(i + 1).toLongOrNull() ?: return@mapNotNull null
        runCatching { c(p.substring(0, i)) }.getOrNull()?.let { it to an }
    }?.toMap() ?: emptyMap()

    fun eslesmeKodla(m: Map<Long, Long>): String? = m.entries.joinToString(",") { "${it.key}:${it.value}" }.ifEmpty { null }
    fun eslesmeCoz(k: String?): Map<Long, Long> = k?.split(',')?.mapNotNull { p ->
        val a = p.split(':')
        val e = a.getOrNull(0)?.toLongOrNull()
        val y = a.getOrNull(1)?.toLongOrNull()
        if (a.size == 2 && e != null && y != null && e < 0 && y > 0) e to y else null
    }?.toMap() ?: emptyMap()

    fun siteKodla(s: SiteHedefi) = alanlar(s.alan, s.grup ?: "\u0000", if (s.telefonda) "1" else "0", if (s.bilgisayarda) "1" else "0")
    fun siteCoz(a: List<String>) = SiteHedefi(a[0], a[1].takeIf { it != "\u0000" }, a[2] == "1", a[3] == "1")
}
