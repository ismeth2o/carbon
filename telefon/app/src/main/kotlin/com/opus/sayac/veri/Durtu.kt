package com.opus.sayac.veri

import com.opus.sayac.ag.Json
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/*
 * Aşama 3 ortak sözleşmesi (fikir 1 dürtü kartı + fikir 4 haftalık ayna). Saf Kotlin, Android'siz; JVM testinde
 * BellekMetinDosyasi ile koşar.
 *
 * Dürtü: uygulama içi engel bir kısa video / engelli uygulama açılışını yakaladığı an. Yalnız an, kısa uygulama
 * etiketi ("youtube", "instagram", "tiktok", "diger") ve sonuç tutulur; ekran içeriği, başlık, adres TUTULMAZ.
 * Sonuç: varsayılan ENGELDE; dürtü kartında "5 dk başla" / "2 dk soru çöz" seçilirse DERSE_DONDU (direnç),
 * "10 dk sonra tekrar sor" seçilirse ERTELEDI.
 *
 * PC'ye giden özet (fikir 4) yalnız gün başına 24 saatlik sayılar + toplam + derse dönen sayısıdır (DurtuAyna.gunluk).
 */

enum class DurtuSonucu(val kod: String) {
    ENGELDE("engelde"), DERSE_DONDU("derse_dondu"), ERTELEDI("erteledi");

    companion object {
        fun koddan(k: String?): DurtuSonucu = entries.firstOrNull { it.kod == k } ?: ENGELDE
    }
}

data class Durtu(val zamanMs: Long, val uygulama: String, val sonuc: DurtuSonucu = DurtuSonucu.ENGELDE)

/** Uygulama paketinden kısa etiket (yalnız bilinen dört değer; paket adı saklanmaz). */
fun durtuEtiketi(paket: String?): String = when {
    paket == null -> "diger"
    paket.startsWith("com.google.android.youtube") -> "youtube"
    paket.startsWith("com.instagram") -> "instagram"
    paket.startsWith("com.zhiliaoapp.musically") || paket.startsWith("com.ss.android.ugc") -> "tiktok"
    else -> "diger"
}

/**
 * Kalıcı dürtü günlüğü. Erişilebilirlik servisi ve arayüz aynı süreçte çağırır: tüm erişim kilitli.
 * En çok [EN_COK] kayıt ve son [GUN_SAKLA] gün tutulur (yaşa göre budama yazım başına sınırlı). Bozuk dosya boş başlar.
 * Aynı uygulamanın [BIRLESTIR_MS] içindeki ikinci yakalaması yeni dürtü sayılmaz (servis art arda olay üretir).
 */
class DurtuGunlugu(
    private val dosya: MetinDosyasi = BellekMetinDosyasi(),
    private val saat: () -> Long = System::currentTimeMillis,
) {
    private val kilit = Any()
    /** Dosya var ama okunamadıysa true: okunamayan günlüğün üzerine yazılmaz, sonraki yazımda yeniden okunur. */
    private var okunamadi = false
    private var kayitlar: MutableList<Durtu> = oku() ?: mutableListOf<Durtu>().also { okunamadi = true }
    private val _surum = MutableStateFlow(0)

    /** Her değişiklikte artar; arayüz bunu izleyip [hepsi] ile yeniden okur. */
    val surum: StateFlow<Int> = _surum.asStateFlow()

    /** Yeni dürtü yazar ve döndürür; birleştirme penceresindeyse mevcut kaydı döndürür (yeni kayıt yok). */
    fun ekle(uygulama: String): Durtu = synchronized(kilit) {
        val simdi = saat()
        val son = kayitlar.lastOrNull()
        if (son != null && son.uygulama == uygulama && simdi - son.zamanMs in 0 until BIRLESTIR_MS) return son
        val d = Durtu(simdi, uygulama)
        kayitlar.add(d)
        budaVeYaz(simdi)
        d
    }

    /** [zamanMs] anındaki dürtünün sonucunu yazar (bulunamazsa sessizce geçer). DERSE_DONDU geri alınmaz. */
    fun sonuclandir(zamanMs: Long, sonuc: DurtuSonucu) = synchronized(kilit) {
        val i = kayitlar.indexOfLast { it.zamanMs == zamanMs }
        if (i < 0) return@synchronized
        if (kayitlar[i].sonuc == DurtuSonucu.DERSE_DONDU) return@synchronized
        kayitlar[i] = kayitlar[i].copy(sonuc = sonuc)
        budaVeYaz(saat())
    }

    fun hepsi(): List<Durtu> = synchronized(kilit) { kayitlar.toList() }

    /** [gun] (yerel) içindeki dürtüler, zamana göre. */
    fun gunun(gun: LocalDate, bolge: ZoneId = ZoneId.systemDefault()): List<Durtu> = hepsi().filter {
        Instant.ofEpochMilli(it.zamanMs).atZone(bolge).toLocalDate() == gun
    }

    private fun budaVeYaz(simdi: Long) {
        // Kayıt anı duvar saatinden: saat ileri alınıp yakalanan tek dürtü bütün geçmişi silmesin (güvenlik G01/G06).
        // Yaşa göre budama yazım başına en çok [BUDA_EN_COK] kayıt (en eskiden); olağan kullanımda her eklemede en az bir
        // yazım olduğu için eski kayıtlar yine düşer, boyut ayrıca [EN_COK] ile sınırlı.
        val sinir = simdi - GUN_SAKLA * 86_400_000L
        val dusen = kayitlar.withIndex().filter { it.value.zamanMs < sinir }.sortedBy { it.value.zamanMs }
            .take(BUDA_EN_COK).map { it.index }.toSet()
        if (dusen.isNotEmpty()) kayitlar = kayitlar.filterIndexed { i, _ -> i !in dusen }.toMutableList()
        while (kayitlar.size > EN_COK) kayitlar.removeAt(0)
        if (okunamadi) {
            // Açılışta okunamayan günlük yeniden okunur; okunursa bellekteki yeni kayıtlar onun üzerine eklenir.
            // Hâlâ okunamıyorsa yazılmaz (eski kayıtların üzerine yalnız yeniler yazılmasın); yeniler bellekte durur.
            val eski = oku() ?: run { _surum.value = _surum.value + 1; return }
            okunamadi = false
            kayitlar = (eski + kayitlar).distinctBy { it.zamanMs to it.uygulama }.sortedBy { it.zamanMs }
                .takeLast(EN_COK).toMutableList()
        }
        runCatching { dosya.yaz(Json.yaz(kayitlar.map { listOf(it.zamanMs, it.uygulama, it.sonuc.kod) })) }
            .gunlukle("durtu.yazim")
        _surum.value = _surum.value + 1
    }

    /** Günlük; dosya yoksa ya da bozuksa boş. Dosya var ama okunamıyorsa (G/Ç hatası) null. */
    private fun oku(): MutableList<Durtu>? {
        val ham = try { dosya.oku() } catch (e: Exception) { HataGunlugu.yaz("durtu.okuma", e); return null }
            ?: return mutableListOf()
        return runCatching { coz(ham) }.gunlukle("durtu.cozum").getOrDefault(mutableListOf())
    }

    private fun coz(ham: String): MutableList<Durtu> =
        (Json.oku(ham) as List<*>).mapNotNull { e ->
            val l = e as? List<*> ?: return@mapNotNull null
            val z = (l.getOrNull(0) as? Long) ?: return@mapNotNull null
            val u = (l.getOrNull(1) as? String)?.takeIf { it in ETIKETLER } ?: "diger"
            Durtu(z, u, DurtuSonucu.koddan(l.getOrNull(2) as? String))
        }.sortedBy { it.zamanMs }.takeLast(EN_COK).toMutableList()

    companion object {
        const val EN_COK = 2000
        const val GUN_SAKLA = 35L
        const val BIRLESTIR_MS = 30_000L
        private const val BUDA_EN_COK = 1
        val ETIKETLER = setOf("youtube", "instagram", "tiktok", "diger")
    }
}

/** Tek günün PC'ye giden özeti: 24 saatlik sayılar, toplam, derse dönen sayısı. */
data class DurtuGunOzeti(val tarih: LocalDate, val saatler: IntArray, val derseDonen: Int) {
    val toplam: Int get() = saatler.sum()
    override fun equals(other: Any?): Boolean =
        other is DurtuGunOzeti && tarih == other.tarih && saatler.contentEquals(other.saatler) && derseDonen == other.derseDonen
    override fun hashCode(): Int = (tarih.hashCode() * 31 + saatler.contentHashCode()) * 31 + derseDonen
}

/** Haftalık ayna özeti (son 7 gün, bugün dahil). */
data class AynaOzeti(val toplam: Int, val engelde: Int, val derseDonen: Int, val enZorSaat: Int?)

/** Haftalık ayna hesapları (saf). Gün sırası: indeks 0 = 6 gün önce, indeks 6 = [bugun]. */
object DurtuAyna {
    fun gunluk(kayitlar: List<Durtu>, bugun: LocalDate, bolge: ZoneId, gunSayisi: Int = 7): List<DurtuGunOzeti> =
        (gunSayisi - 1 downTo 0).map { geri ->
            val gun = bugun.minusDays(geri.toLong())
            val saatler = IntArray(24)
            var donen = 0
            for (k in kayitlar) {
                val z = Instant.ofEpochMilli(k.zamanMs).atZone(bolge)
                if (z.toLocalDate() != gun) continue
                saatler[z.hour]++
                if (k.sonuc == DurtuSonucu.DERSE_DONDU) donen++
            }
            DurtuGunOzeti(gun, saatler, donen)
        }

    /** 7×24 ısı matrisi (yalnız sayı). */
    fun isi(kayitlar: List<Durtu>, bugun: LocalDate, bolge: ZoneId): Array<IntArray> =
        gunluk(kayitlar, bugun, bolge).map { it.saatler }.toTypedArray()

    /** En çok dürtünün geldiği saat (eşitlikte erken saat); hiç yoksa null. */
    fun enZorSaat(isi: Array<IntArray>): Int? {
        val toplam = IntArray(24)
        for (g in isi) for (h in 0 until 24) toplam[h] += g.getOrElse(h) { 0 }
        val en = toplam.maxOrNull() ?: 0
        return if (en <= 0) null else toplam.indexOfFirst { it == en }
    }

    fun ozet(kayitlar: List<Durtu>, bugun: LocalDate, bolge: ZoneId): AynaOzeti {
        val g = gunluk(kayitlar, bugun, bolge)
        val toplam = g.sumOf { it.toplam }
        val donen = g.sumOf { it.derseDonen }
        return AynaOzeti(toplam, toplam - donen, donen, enZorSaat(g.map { it.saatler }.toTypedArray()))
    }

    /** Suçlamayan tek cümle (prototip dili). */
    fun cumle(o: AynaOzeti): String = when {
        o.toplam == 0 -> "Son 7 günde yakalanan dürtü yok."
        else -> buildString {
            append("Son 7 günde ${o.toplam} dürtü. ${o.engelde} tanesi engelde kaldı, ${o.derseDonen} tanesi derse döndü.")
            o.enZorSaat?.let { append(" En zor saat: %02d–%02d.".format(it, (it + 1) % 24)) }
        }
    }
}
