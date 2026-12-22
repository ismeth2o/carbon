package com.opus.sayac.veri

/*
 * `POST /v2/oturumlar` için PC'nin uyguladığı kuralların telefondaki aynası (docs/sozlesme-esitleme.md §8, PC servis.py).
 * Saf Kotlin; Android'e bağımlı değil (JVM birim testleri koşar).
 */

/** PC'nin varsayılan gün başlangıç saati (`general.day_start_hour`; core/gun.py). */
const val VARSAYILAN_GUN_BASLANGICI = 4

/**
 * Telefonun günlük hesaplarında oturumun yazıldığı gün: PC ile AYNI kural (bulgu 9, 20 Aralık): oturumun BAŞLADIĞI
 * mantıksal gün; gün [gunBaslangicSaati]'nde döner (core/gun.py `mantiksal_gun_araligi`: started_at ∈ [D hh:00,
 * D+1 hh:00)). Gece yarısından önce (ya da 04:00'ten önce) başlayan oturum önceki güne sayılır. Eskiden telefon
 * oturumu BİTTİĞİ takvim gününe yazıyordu: 23:00'te başlayıp gece biten, henüz gönderilmemiş ders 00:00-04:00 arası
 * "Bugün"den düşüyor, 01:00'de çalışılan ders 04:00'ten sonra yeni güne sayılıp eşitlemede toplamdan çıkıyordu.
 */
fun oturumGunu(oturum: Oturum, gunBaslangicSaati: Int = VARSAYILAN_GUN_BASLANGICI): java.time.LocalDate =
    YerelProgram.mantiksalGun(oturum.basladi, gunBaslangicSaati)

/** Bir istekteki tüm oturumların aralık sayısı toplamı en çok bu kadar olabilir. */
const val ISTEK_BASINA_EN_COK_ARALIK = 500

/** Oturum PC'nin kabul edeceği biçimde mi? Hata yoksa null, varsa nedeni ("zaman" | "sure"). */
fun oturumHatasi(oturum: Oturum): String? = araliklarHatasi(oturum, ISTEK_BASINA_EN_COK_ARALIK)

/**
 * Aralık sayısından bağımsız biçim denetimi (tur 2, B7): Durdur'da oturum bununla sınanır. 500'den çok aralıklı ders
 * (çok sık Duraklat/Devam) geçerlidir; gönderimde [oturumuBol] onu PC sınırına sığan parçalara böler. Eskiden
 * Durdur [oturumHatasi] ile sınadığı için böyle bir ders kuyruğa hiç girmeden atılıyordu.
 */
fun oturumBicimHatasi(oturum: Oturum): String? = araliklarHatasi(oturum, Int.MAX_VALUE)

/** [oturumHatasi]'nın aralık sayısı sınırı verilebilen hâli ([oturumuBol] sayıdan bağımsız biçim denetimi için). */
private fun araliklarHatasi(oturum: Oturum, enCokAralik: Int): String? {
    val a = oturum.araliklar
    if (a.isEmpty() || a.size > enCokAralik) return "zaman"
    if (oturum.bitti.isBefore(oturum.basladi)) return "zaman"
    var onceki: Aralik? = null
    for (r in a) {
        if (!r.basladi.isBefore(r.bitti)) return "zaman"
        if (r.basladi.isBefore(oturum.basladi) || r.bitti.isAfter(oturum.bitti)) return "zaman"
        if (onceki != null && r.basladi.isBefore(onceki.bitti)) return "zaman"   // sırasız ya da üst üste
        onceki = r
    }
    val toplam = a.sumOf { it.sureSn }
    if (kotlin.math.abs(toplam - oturum.netSn) > a.size) return "sure"         // aralık başına 1 sn pay
    return null
}

/**
 * Oturumları, her parçanın aralık toplamı [enCok]'u aşmayacak şekilde sırayı koruyarak böler.
 * Tek başına sınırı aşan oturum (zaten geçersiz) kendi parçasında kalır.
 */
fun oturumlariBol(oturumlar: List<Oturum>, enCok: Int = ISTEK_BASINA_EN_COK_ARALIK): List<List<Oturum>> {
    val parcalar = mutableListOf<List<Oturum>>()
    var parca = mutableListOf<Oturum>()
    var sayi = 0
    for (o in oturumlar) {
        val n = o.araliklar.size
        if (parca.isNotEmpty() && sayi + n > enCok) {
            parcalar += parca
            parca = mutableListOf()
            sayi = 0
        }
        parca += o
        sayi += n
    }
    if (parca.isNotEmpty()) parcalar += parca
    return parcalar
}

// ------------------------------------------------------------ uzun oturumu bölme (20 Aralık)
/** PC `dis_oturum_ekle` sınırları (core/durum_api.py DIS_EN_UZUN_SN, DIS_EN_UZUN_NET_SN, DIS_EN_FAZLA_ARALIK). */
const val PC_OTURUM_EN_UZUN_SN = 48L * 3600
const val PC_OTURUM_EN_UZUN_NET_SN = 16L * 3600
const val PC_OTURUM_EN_COK_ARALIK = 500

/** Telefonun gönderemediği (kırpılan) çalışmanın yerel red nedeni: PC'nin "sure" koduyla aynı. */
const val KIRPILAN_RED_NEDENI = "sure"

/**
 * [parcalar]: PC'nin kabul edeceği, sırası korunmuş oturumlar (deterministik uuid'li). [kirpilan]: tek başına
 * [PC_OTURUM_EN_UZUN_NET_SN]'i aşan kesintisiz aralıkların fazlası (açık unutulmuş sayaç); PC'ye GİTMEZ, telefonda
 * "reddedildi" olarak kalır ([Oturum.redNedeni] = [KIRPILAN_RED_NEDENI]). Yoksa null.
 */
data class OturumBolumu(val parcalar: List<Oturum>, val kirpilan: Oturum?)

/** Oturum PC'nin süre/aralık sınırları içinde mi (bölmeye gerek yok)? */
fun pcSinirinda(o: Oturum): Boolean =
    java.time.Duration.between(o.basladi, o.bitti).seconds <= PC_OTURUM_EN_UZUN_SN &&
        o.netSn <= PC_OTURUM_EN_UZUN_NET_SN && o.araliklar.size <= PC_OTURUM_EN_COK_ARALIK

/** [o]'nun [i]. parçasının kimliği: aynı oturum her bölündüğünde aynı (PC uuid ile tekrarı atlar; yeniden gönderim güvenli). */
fun parcaKimligi(o: Oturum, ek: String): String =
    java.util.UUID.nameUUIDFromBytes("${o.uuid.lowercase(java.util.Locale.ROOT)}#$ek".toByteArray(Charsets.UTF_8)).toString()

/**
 * PC sınırını aşan oturumu (ör. Cuma duraklatılıp Pazartesi bitirilen ders, 16 saatten uzun net çalışma) PC'nin kabul
 * edeceği parçalara böler. Eskiden PC "sure" diye reddediyor, telefon da kalıcı red sayıp oturumu SİLİYORDU.
 *
 * Kurallar:
 *  - Sınır içindeki ya da biçimi bozuk oturum bölünmez: null (bozuk oturum [oturumHatasi] ile ayrıca ele alınır).
 *  - Çalışma aralıkları sırayla, açgözlü biçimde parçalara toplanır: parçanın baş-son arası ≤ 48 sa, net ≤ 16 sa,
 *    aralık sayısı ≤ 500. Aralık bölünmez; yalnız TEK aralık 16 saati aşarsa ilk 16 saati kalır, fazlası [kirpilan]'a.
 *  - Gün kuralı değişmez: ilk parça oturumun kendi başlangıcını korur (04:00'ten önce başlayan ders önceki güne sayılır;
 *    sınıra sığdığı sürece). Son parça sığarsa oturumun kendi bitişini korur. Diğer parçalar ilk aralığının başından
 *    son aralığının sonuna. PC her parçayı kendi başladığı mantıksal güne yazar.
 *  - Mola hakkı ([Oturum.molaSn]) parçalara, her parçanın çalışma dışı süresi kadar sırayla dağıtılır (PC parça başına
 *    en çok bunu kabul eder); sığmayan kalan düşülmez (kullanıcı aleyhine değil).
 */
fun oturumuBol(o: Oturum): OturumBolumu? {
    if (pcSinirinda(o) || araliklarHatasi(o, Int.MAX_VALUE) != null) return null
    val enUzunNet = PC_OTURUM_EN_UZUN_NET_SN
    val duz = ArrayList<Aralik>(o.araliklar.size)
    val kesilen = ArrayList<Aralik>()
    for (a in o.araliklar) {
        if (a.sureSn > enUzunNet) {
            val sinir = a.basladi.plusSeconds(enUzunNet)
            duz += Aralik(a.basladi, sinir)
            kesilen += Aralik(sinir, a.bitti)
        } else {
            duz += a
        }
    }
    val gruplar = ArrayList<List<Aralik>>()
    var grup = ArrayList<Aralik>()
    var net = 0L
    for (a in duz) {
        val sigmaz = grup.isNotEmpty() && (
            java.time.Duration.between(grup.first().basladi, a.bitti).seconds > PC_OTURUM_EN_UZUN_SN ||
                net + a.sureSn > enUzunNet || grup.size >= PC_OTURUM_EN_COK_ARALIK)
        if (sigmaz) {
            gruplar += grup
            grup = ArrayList()
            net = 0L
        }
        grup += a
        net += a.sureSn
    }
    if (grup.isNotEmpty()) gruplar += grup
    var kalanMola = o.molaSn.coerceAtLeast(0L)
    val parcalar = gruplar.mapIndexed { i, g ->
        fun sigar(b: java.time.OffsetDateTime, e: java.time.OffsetDateTime) =
            java.time.Duration.between(b, e).seconds <= PC_OTURUM_EN_UZUN_SN
        val bas = if (i == 0 && sigar(o.basladi, g.last().bitti)) o.basladi else g.first().basladi
        val bit = if (i == gruplar.size - 1 && sigar(bas, o.bitti)) o.bitti else g.last().bitti
        val n = g.sumOf { it.sureSn }
        val mola = minOf(kalanMola, (java.time.Duration.between(bas, bit).seconds - n).coerceAtLeast(0L))
        kalanMola -= mola
        Oturum(parcaKimligi(o, "parca$i"), o.dersId, bas, bit, n, g, molaSn = mola)
    }
    val kirpilan = if (kesilen.isEmpty()) null else Oturum(
        parcaKimligi(o, "kirpilan"), o.dersId, kesilen.first().basladi, kesilen.last().bitti, kesilen.sumOf { it.sureSn },
        kesilen, redNedeni = KIRPILAN_RED_NEDENI,
    )
    return OturumBolumu(parcalar, kirpilan)
}
