package com.opus.sayac.ag

/*
 * Küçük JSON okuyucu/yazıcı (saf Kotlin). Neden org.json değil: JVM birim testlerinde android.jar taklidi org.json'u
 * gövdesiz verir ("not mocked"); protokol kodu testte de aynen koşsun diye burada. Değerler:
 * Map<String, Any?> (sıralı), List<Any?>, String, Long (tamsayı) / Double, Boolean, null.
 * Yazıcı Python `json.dumps(ensure_ascii=False, separators=(",", ":"))` ile aynı baytları üretir.
 */
internal object Json {
    class Hata(mesaj: String) : Exception(mesaj)

    private const val EN_DERIN = 32

    fun yaz(deger: Any?): String = StringBuilder().also { yaz(it, deger) }.toString()

    private fun yaz(sb: StringBuilder, d: Any?) {
        when (d) {
            null -> sb.append("null")
            is Boolean -> sb.append(if (d) "true" else "false")
            is Int, is Long, is Short, is Byte -> sb.append(d.toString())
            is Double -> { require(d.isFinite()) { "sonlu olmayan sayı" }; sb.append(d.toString()) }
            is String -> metinYaz(sb, d)
            is Map<*, *> -> {
                sb.append('{')
                var ilk = true
                for ((k, v) in d) {
                    if (!ilk) sb.append(',')
                    ilk = false
                    metinYaz(sb, k as String)
                    sb.append(':')
                    yaz(sb, v)
                }
                sb.append('}')
            }
            is List<*> -> {
                sb.append('[')
                d.forEachIndexed { i, v -> if (i > 0) sb.append(','); yaz(sb, v) }
                sb.append(']')
            }
            else -> throw IllegalArgumentException("JSON'a yazılamaz: ${d::class.java.simpleName}")
        }
    }

    private fun metinYaz(sb: StringBuilder, s: String) {
        sb.append('"')
        for (c in s) {
            when (c) {
                '"' -> sb.append("\\\"")
                '\\' -> sb.append("\\\\")
                '\n' -> sb.append("\\n")
                '\r' -> sb.append("\\r")
                '\t' -> sb.append("\\t")
                '\b' -> sb.append("\\b")
                '\u000c' -> sb.append("\\f")
                else -> if (c < ' ') sb.append(String.format(java.util.Locale.ROOT, "\\u%04x", c.code)) else sb.append(c)
            }
        }
        sb.append('"')
    }

    /** Metni çözer; bozuksa [Hata]. */
    fun oku(metin: String): Any? {
        val o = Okuyucu(metin)
        o.bosluk()
        val d = o.deger(0)
        o.bosluk()
        if (o.i != metin.length) throw Hata("fazla veri")
        return d
    }

    private class Okuyucu(val s: String) {
        var i = 0

        fun bosluk() {
            while (i < s.length && (s[i] == ' ' || s[i] == '\n' || s[i] == '\r' || s[i] == '\t')) i++
        }

        fun deger(derinlik: Int): Any? {
            if (derinlik > EN_DERIN) throw Hata("çok derin")
            if (i >= s.length) throw Hata("beklenmeyen son")
            return when (val c = s[i]) {
                '{' -> nesne(derinlik)
                '[' -> dizi(derinlik)
                '"' -> metin()
                't' -> sabit("true", true)
                'f' -> sabit("false", false)
                'n' -> sabit("null", null)
                else -> if (c == '-' || c in '0'..'9') sayi() else throw Hata("beklenmeyen '$c'")
            }
        }

        fun sabit(ad: String, d: Any?): Any? {
            if (!s.startsWith(ad, i)) throw Hata("bozuk sabit")
            i += ad.length
            return d
        }

        fun nesne(derinlik: Int): Map<String, Any?> {
            val m = LinkedHashMap<String, Any?>()
            i++
            bosluk()
            if (i < s.length && s[i] == '}') { i++; return m }
            while (true) {
                bosluk()
                if (i >= s.length || s[i] != '"') throw Hata("anahtar bekleniyor")
                val k = metin()
                bosluk()
                if (i >= s.length || s[i] != ':') throw Hata("':' bekleniyor")
                i++
                bosluk()
                m[k] = deger(derinlik + 1)
                bosluk()
                if (i >= s.length) throw Hata("beklenmeyen son")
                when (s[i++]) {
                    ',' -> continue
                    '}' -> return m
                    else -> throw Hata("',' ya da '}' bekleniyor")
                }
            }
        }

        fun dizi(derinlik: Int): List<Any?> {
            val l = ArrayList<Any?>()
            i++
            bosluk()
            if (i < s.length && s[i] == ']') { i++; return l }
            while (true) {
                bosluk()
                l += deger(derinlik + 1)
                bosluk()
                if (i >= s.length) throw Hata("beklenmeyen son")
                when (s[i++]) {
                    ',' -> continue
                    ']' -> return l
                    else -> throw Hata("',' ya da ']' bekleniyor")
                }
            }
        }

        fun metin(): String {
            i++
            val sb = StringBuilder()
            while (true) {
                if (i >= s.length) throw Hata("kapanmayan metin")
                val c = s[i++]
                when {
                    c == '"' -> return sb.toString()
                    c == '\\' -> {
                        if (i >= s.length) throw Hata("kapanmayan metin")
                        when (val e = s[i++]) {
                            '"' -> sb.append('"'); '\\' -> sb.append('\\'); '/' -> sb.append('/')
                            'b' -> sb.append('\b'); 'f' -> sb.append('\u000c'); 'n' -> sb.append('\n')
                            'r' -> sb.append('\r'); 't' -> sb.append('\t')
                            'u' -> {
                                if (i + 4 > s.length) throw Hata("bozuk \\u")
                                val dort = s.substring(i, i + 4)
                                if (!dort.all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }) throw Hata("bozuk \\u")
                                val h = dort.toInt(16)
                                sb.append(h.toChar()); i += 4
                            }
                            else -> throw Hata("bozuk kaçış '$e'")
                        }
                    }
                    c < ' ' -> throw Hata("metinde denetim karakteri")
                    else -> sb.append(c)
                }
            }
        }

        fun sayi(): Any {
            val bas = i
            if (s[i] == '-') i++
            while (i < s.length && (s[i] in '0'..'9' || s[i] in ".eE+-")) i++
            val t = s.substring(bas, i)
            if (t.length > 40) throw Hata("çok uzun sayı")
            if (t.none { it == '.' || it == 'e' || it == 'E' }) t.toLongOrNull()?.let { return it }
            return t.toDoubleOrNull()?.takeIf { it.isFinite() } ?: throw Hata("bozuk sayı")
        }
    }
}

// ---- Tür güvenli erişim yardımcıları (bozuk/eksik alan: Json.Hata)
@Suppress("UNCHECKED_CAST")
internal fun Any?.jNesne(): Map<String, Any?> = this as? Map<String, Any?> ?: throw Json.Hata("nesne bekleniyor")
internal fun Any?.jDizi(): List<Any?> = this as? List<Any?> ?: throw Json.Hata("dizi bekleniyor")
internal fun Map<String, Any?>.metin(k: String): String = this[k] as? String ?: throw Json.Hata("$k: metin bekleniyor")
internal fun Map<String, Any?>.metinYaDaNull(k: String): String? = this[k] as? String
internal fun Map<String, Any?>.tamsayi(k: String): Long = when (val v = this[k]) {
    is Long -> v
    is Double -> if (v % 1.0 == 0.0 && kotlin.math.abs(v) < 9.0e15) v.toLong() else throw Json.Hata("$k: tamsayı bekleniyor")
    else -> throw Json.Hata("$k: tamsayı bekleniyor")
}
internal fun Map<String, Any?>.tamsayiYaDa(k: String, v: Long): Long = if (this[k] == null) v else tamsayi(k)
internal fun Map<String, Any?>.mantiksal(k: String): Boolean = this[k] as? Boolean ?: throw Json.Hata("$k: bool bekleniyor")
