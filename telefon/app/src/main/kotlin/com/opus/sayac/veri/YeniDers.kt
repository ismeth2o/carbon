package com.opus.sayac.veri

/** "+ Yeni ders" adı en çok bu kadar karakter (PC `core/durum_api.DIS_DERS_AD_EN_UZUN` ile aynı). */
const val DERS_ADI_EN_COK = 40

/** "Yeni ders" penceresindeki not: ders bilgisayarda da oluşur. */
const val YENI_DERS_NOTU = "Bilgisayarla eşitlenince bu ders orada da oluşur. Aynı adda bir ders varsa o kullanılır."

/**
 * "+ Yeni ders" adı PC'nin kuralıyla temizlenir (`core/durum_api.dis_ders_adi_temizle`; ders bir sonraki eşitlemede
 * PC'de bu adla oluşturulur ya da aynı adlı ders kullanılır): denetim ve görünmez yön karakterleri ile `<` `>` atılır
 * (PC arayüzünde ad zengin metin sanılmasın), boşluklar teke iner, baş/son kırpılır. Boş ya da [DERS_ADI_EN_COK]
 * karakterden uzunsa null.
 */
fun dersAdiTemizle(ad: String): String? {
    val sb = StringBuilder()
    var i = 0
    while (i < ad.length) {
        val cp = ad.codePointAt(i)
        i += Character.charCount(cp)
        when {
            Character.isWhitespace(cp) || Character.isSpaceChar(cp) -> sb.append(' ')
            cp == '<'.code || cp == '>'.code -> {}
            Character.getType(cp).toByte() in YAZILMAZ -> {}
            else -> sb.appendCodePoint(cp)
        }
    }
    val t = sb.toString().split(' ').filter { it.isNotEmpty() }.joinToString(" ")
    return t.takeIf { it.isNotEmpty() && it.codePointCount(0, it.length) <= DERS_ADI_EN_COK }
}

/** Python `str.isprintable()` false olan sınıflar (boşluklar yukarıda ayrıca ele alınır). */
private val YAZILMAZ = setOf(
    Character.CONTROL, Character.FORMAT, Character.SURROGATE, Character.PRIVATE_USE, Character.UNASSIGNED,
    Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR,
)

/** Aynı ders mi? (PC gibi: boşluk ve büyük/küçük harf farkı gözetilmez.) */
fun ayniDersAdi(a: String, b: String): Boolean {
    fun n(s: String) = s.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ").lowercase(java.util.Locale.ROOT)
    return n(a) == n(b)
}
