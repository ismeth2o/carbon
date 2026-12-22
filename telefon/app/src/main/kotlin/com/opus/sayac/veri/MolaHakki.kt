package com.opus.sayac.veri

import java.time.OffsetDateTime

/*
 * Mola kartı (20 Aralık): telefonda mola hakkını göstermek ve "Mola kullan" ile kullanmak için. Saf Kotlin.
 *
 * Mola hakkı PC'de tutulur (mola defteri; çalıştıkça kazanılır). Telefon PC'nin son bildirdiğini ([MolaBakiyesi])
 * kalıcı saklar ve PC'ye henüz gitmemiş derslerde kullandığı molayı ([Oturum.molaSn]) ondan düşer. Ders PC'ye gidince
 * PC `mola_sn` kadarını bakiyeden bir kez düşer; telefon kuyruktan çıkan dersi artık düşmez, PC'nin yeni bakiyesi
 * gelir (eşitlemede önce oturumlar, sonra durum gider).
 *
 * Telefonda çalışarak kazanılan mola (20 Aralık): PC ile bağlantı yokken PC'nin ders başına kuralıyla ([MolaKurali])
 * TAHMİN edilip hakka eklenir. Yalnız PC'ye henüz gitmemiş derslerden ve süren dersten: PC'ye giden ders kuyrukta
 * "gönderildi" olur, kazancı artık PC bakiyesinin içindedir (eşitlemede PC'nin bakiyesi tahminin yerini alır, üstüne
 * eklenmez). Eksi bakiye (borç) toplamda kendiliğinden önce kapanır.
 *
 * Gönderim ile durum arasındaki pencere (bulgu 2): ders "gönderildi" işaretlendiği hâlde PC bakiyesi o gönderimden
 * sonra henüz okunmadıysa (POST'tan sonra ağ koptu, 503, imza hatası) bakiye bayattır. O ders hesaba yine girer
 * ([YerelDepo.molaHesabindakiOturumlar]); yoksa kullanılan mola düşülmez (hak şişer) ya da kazancı eklenmezdi.
 */

/**
 * [sn]: kullanılabilecek mola hakkı (sn; PC bakiyesi − gönderilmemiş derslerin kullandığı + onların tahmini kazancı;
 * eksi olabilir: borç). Süren ders dahil değil. [alindi]: PC bakiyesinin alındığı an (telefon saati; bilinmiyorsa null).
 * [bekleyenSn]: düşülen, henüz PC'ye gitmemiş kullanım. [tahminiSn]: gönderilmemiş derslerin tahmini kazancı.
 * [bakiye]: kuralların kaynağı (süren dersin kazancı için). [pcBilinmiyor]: PC bakiyesi hiç gelmedi (güncellemeden
 * sonra henüz eşitlenmedi): hak yalnız telefonun tahmini, PC kuralı yerine varsayılan kural.
 */
data class MolaHakki(
    val sn: Long,
    val alindi: OffsetDateTime?,
    val bekleyenSn: Long,
    val tahminiSn: Long = 0,
    val bakiye: MolaBakiyesi? = null,
    val pcBilinmiyor: Boolean = false,
)

/**
 * [simdi]: sayacın tekdüze saati (tahmin sınırları için; bkz. [tahminiKazanc]). PC bakiyesi bilinmiyorsa ([bakiye]
 * null) taban 0 sayılır: hak yalnız telefonda kazanılan tahmin (PC'deki birikmiş hak eşitleyince gelir).
 */
fun molaHakkiHesapla(bakiye: MolaBakiyesi?, gonderilmemis: List<Oturum>, simdi: OffsetDateTime): MolaHakki? {
    if (bakiye == null) {
        val h = molaHakkiHesapla(MolaBakiyesi(0, null), gonderilmemis, simdi) ?: return null
        return h.copy(pcBilinmiyor = true)
    }
    val bekleyen = gonderilmemis.sumOf { it.molaSn.coerceAtLeast(0L) }
    // Aynı ders iki kez sayılmasın (kuyrukta uuid tekil; yine de).
    val tahmin = gonderilmemis.distinctBy { it.uuid }.sumOf { tahminiKazanc(it.araliklar, bakiye.kural(it.dersId), simdi) }
    return MolaHakki(bakiye.sn - bekleyen + tahmin, bakiye.alindi, bekleyen, tahmin, bakiye)
}

/** Kartta gösterilecek süre: "1 sa 05 dk", "37 dk", "45 sn", hak yoksa "0 dk". Eksi (borç) 0 gösterilir. */
fun molaHakkiMetni(sn: Long): String {
    val s = sn.coerceAtLeast(0L)
    return when {
        s >= 3600 -> "${s / 3600} sa ${"%02d".format((s % 3600) / 60)} dk"
        s >= 60 -> "${s / 60} dk"
        s > 0 -> "$s sn"
        else -> "0 dk"
    }
}

/**
 * PC'nin mola kuralı (ders ayarı; services/work_service._award + core/engine.earned_break_seconds): [calismaDk] dakika
 * çalışmaya [molaDk] dakika mola, [carpan] ile çarpılır.
 */
data class MolaKurali(val calismaDk: Double, val molaDk: Double, val carpan: Double) {
    /** PC'nin ders ayarı sınırları içinde mi (aşırı değer tahmini şişirmesin). */
    fun gecerli(): Boolean = calismaDk in 1.0..1440.0 && molaDk in 0.0..1440.0 && carpan in 0.0..10.0

    /** [sn] saniye çalışmanın kazandırdığı mola (sn): PC ile aynı formül ve yuvarlama (yarımda çifte; Python round). */
    fun kazanc(sn: Long): Long {
        if (sn <= 0 || calismaDk <= 0 || molaDk <= 0) return 0
        return kotlin.math.round(sn * (molaDk / calismaDk) * maxOf(0.0, carpan)).toLong()
    }
}

/** Kuralı bilinmeyen ders (telefonda eklenen ya da PC'den hiç gelmemiş) için PC'nin varsayılan ders ayarı (60 dk -> 10 dk). */
val VARSAYILAN_MOLA_KURALI = MolaKurali(60.0, 10.0, 1.0)

/** PC'nin telefon dersinde kabul ettiği en uzun net çalışma (core/durum_api DIS_EN_UZUN_NET_SN). */
const val TAHMIN_EN_COK_NET_SN = 16L * 3600
/** PC'nin kabul ettiği en eski telefon dersi (gün; DIS_EN_ESKI_GUN). */
const val TAHMIN_EN_ESKI_GUN = 30L
/** PC'nin saat farkı payı (sn; DIS_GELECEK_TOLERANS_SN). */
const val TAHMIN_GELECEK_PAYI_SN = 120L

/**
 * Bir dersin (henüz PC'ye gitmemiş ya da süren) tahmini mola kazancı (sn): PC'nin reddedeceği ders sayılmaz (geçersiz
 * aralıklar, 16 saati aşan net, 30 günden eski ya da [simdi]'den ileri bitiş). Aralık başına PC gibi yuvarlanır.
 * [simdi] sayacın tekdüze saati (duvar saati ileri/geri alınsa da kaymaz).
 */
fun tahminiKazanc(araliklar: List<Aralik>, kural: MolaKurali, simdi: OffsetDateTime): Long {
    if (araliklar.isEmpty()) return 0
    val ilk = araliklar.minOf { it.basladi.toInstant() }
    val son = araliklar.maxOf { it.bitti.toInstant() }
    if (ilk.isBefore(simdi.toInstant().minusSeconds(TAHMIN_EN_ESKI_GUN * 86_400))) return 0
    if (son.isAfter(simdi.toInstant().plusSeconds(TAHMIN_GELECEK_PAYI_SN))) return 0
    if (araliklar.any { it.sureSn <= 0 } || araliklar.sumOf { it.sureSn } > TAHMIN_EN_COK_NET_SN) return 0
    return araliklar.sumOf { kural.kazanc(it.sureSn) }
}

fun MolaBakiyesi.kural(dersId: Long): MolaKurali = kurallar[dersId] ?: VARSAYILAN_MOLA_KURALI
