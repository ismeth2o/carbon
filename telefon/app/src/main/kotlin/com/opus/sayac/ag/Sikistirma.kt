package com.opus.sayac.ag

import java.io.ByteArrayOutputStream
import java.util.zip.DataFormatException
import java.util.zip.Inflater

/**
 * `GET /v2/gecmis` gövdesi (docs/sozlesme-esitleme.md §9): GCM şifresi çözüldükten SONRA zlib (RFC 1950) açılır. Yalnız JDK
 * `java.util.zip.Inflater` (dış kütüphane yok). Sıkıştırma bombasına karşı çıktı üst sınırı: aşan gövde HATA olur,
 * kısmen açılmış veri kullanılmaz. Eksik/bozuk akış, sözlük isteyen akış ve akış sonrası artık bayt da hatadır.
 */
internal object Sikistirma {
    /** Açılmış gövde üst sınırı (4 MiB). */
    const val EN_COK_ACIK = 4 * 1024 * 1024

    class Hata(mesaj: String) : Exception(mesaj)

    fun zlibAc(girdi: ByteArray, sinir: Int = EN_COK_ACIK): ByteArray {
        val inf = Inflater()                          // nowrap = false: zlib başlığı + Adler-32 denetimi
        try {
            inf.setInput(girdi)
            val cikti = ByteArrayOutputStream(minOf(sinir, maxOf(1024, girdi.size * 4)))
            val tampon = ByteArray(16 * 1024)
            while (!inf.finished()) {
                val n = try {
                    inf.inflate(tampon)
                } catch (e: DataFormatException) {
                    throw Hata("bozuk akış")
                }
                if (n == 0) {
                    if (inf.finished()) break
                    // Tüm girdi verildi; ilerlemiyorsa akış eksik ya da sözlük istiyor.
                    throw Hata(if (inf.needsDictionary()) "sözlük istendi" else "eksik akış")
                }
                if (cikti.size() + n > sinir) throw Hata("açılmış gövde çok büyük")
                cikti.write(tampon, 0, n)
            }
            if (inf.remaining > 0) throw Hata("akıştan sonra fazla veri")
            return cikti.toByteArray()
        } finally {
            inf.end()
        }
    }
}
