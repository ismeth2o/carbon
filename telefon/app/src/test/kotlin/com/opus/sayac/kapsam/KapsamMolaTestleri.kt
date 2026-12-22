package com.opus.sayac.kapsam

import com.opus.sayac.ag.DurumEkleri
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.Aralik
import com.opus.sayac.veri.MolaBakiyesi
import com.opus.sayac.veri.MolaKurali
import com.opus.sayac.veri.Oturum
import com.opus.sayac.veri.TAHMIN_EN_COK_NET_SN
import com.opus.sayac.veri.TAHMIN_EN_ESKI_GUN
import com.opus.sayac.veri.TAHMIN_GELECEK_PAYI_SN
import com.opus.sayac.veri.VARSAYILAN_MOLA_KURALI
import com.opus.sayac.veri.kural
import com.opus.sayac.veri.molaHakkiHesapla
import com.opus.sayac.veri.molaHakkiMetni
import com.opus.sayac.veri.tahminiKazanc
import java.time.OffsetDateTime

/*
 * 20 Aralık bağımsız inceleme: daha önce testi olmayan davranışlar için kapsam testleri.
 * Mola: hak metninin sınır değerleri, PC kuralının geçerlilik sınırları, tahmini kazancın tam sınırları (PC'nin kabul
 * ettiği uç değerler sayılır, bir saniye ötesi sayılmaz), eksi mola alanının hakkı şişirmemesi, kural çözümünün uç
 * değerleri.
 */

private val t0 = OffsetDateTime.parse("2026-12-20T14:00:00+03:00")
private fun sn(n: Long) = t0.plusSeconds(n)

fun kapsamMolaTestleri() {
    test("mola kapsam: hak metni sınırları (59 sn, 1 dk, 59 dk, 1 sa 00 dk, 0)") {
        esit("59 sn", molaHakkiMetni(59))
        esit("1 sn", molaHakkiMetni(1))
        esit("1 dk", molaHakkiMetni(60))
        esit("1 dk", molaHakkiMetni(119))
        esit("59 dk", molaHakkiMetni(3599))
        esit("1 sa 00 dk", molaHakkiMetni(3600))
        esit("6 sa 00 dk", molaHakkiMetni(6 * 3600))
        esit("0 dk", molaHakkiMetni(0))
    }

    test("mola kapsam: PC kuralının geçerlilik sınırları (uçlar dahil, ötesi değil)") {
        dogru(MolaKurali(1.0, 0.0, 0.0).gecerli())
        dogru(MolaKurali(1440.0, 1440.0, 10.0).gecerli())
        dogru(!MolaKurali(0.99, 10.0, 1.0).gecerli())
        dogru(!MolaKurali(1440.01, 10.0, 1.0).gecerli())
        dogru(!MolaKurali(60.0, -0.01, 1.0).gecerli())
        dogru(!MolaKurali(60.0, 1440.01, 1.0).gecerli())
        dogru(!MolaKurali(60.0, 10.0, -0.01).gecerli())
        dogru(!MolaKurali(60.0, 10.0, 10.01).gecerli())
        dogru(!MolaKurali(Double.NaN, 10.0, 1.0).gecerli())
    }

    test("mola kapsam: kazanç eksi çarpan / eksi süre / sıfır çalışma dk ile 0") {
        esit(0L, MolaKurali(60.0, 10.0, -2.0).kazanc(3600))
        esit(0L, MolaKurali(60.0, 10.0, 1.0).kazanc(-3600))
        esit(0L, MolaKurali(0.0, 10.0, 1.0).kazanc(3600))
        esit(0L, MolaKurali(60.0, 10.0, 0.0).kazanc(3600))
        esit(600L, VARSAYILAN_MOLA_KURALI.kazanc(3600))
    }

    test("mola kapsam: tahmini kazanç tam sınırlarda sayılır, bir saniye ötesinde sayılmaz") {
        val k = VARSAYILAN_MOLA_KURALI
        val saat = listOf(Aralik(sn(0), sn(3600)))
        // Bitiş "şimdi + 120 sn" pay sınırında: sayılır; 121 sn ilerideyse sayılmaz.
        esit(600L, tahminiKazanc(saat, k, sn(3600 - TAHMIN_GELECEK_PAYI_SN)))
        esit(0L, tahminiKazanc(saat, k, sn(3600 - TAHMIN_GELECEK_PAYI_SN - 1)))
        // Başlangıç tam 30 gün önce: sayılır; bir saniye daha eskiyse sayılmaz.
        val gun30 = TAHMIN_EN_ESKI_GUN * 86_400
        esit(600L, tahminiKazanc(saat, k, sn(gun30)))
        esit(0L, tahminiKazanc(saat, k, sn(gun30 + 1)))
        // Net tam 16 saat: sayılır; 16 sa + 1 sn: hiç sayılmaz.
        val tam = listOf(Aralik(sn(0), sn(TAHMIN_EN_COK_NET_SN)))
        esit(16L * 600, tahminiKazanc(tam, k, sn(TAHMIN_EN_COK_NET_SN)))
        val fazla = listOf(Aralik(sn(0), sn(8 * 3600)), Aralik(sn(9 * 3600), sn(17 * 3600 + 1)))
        esit(0L, tahminiKazanc(fazla, k, sn(18 * 3600)))
    }

    test("mola kapsam: sıfır/eksi uzunluklu aralık içeren ders tahmine girmez (PC reddederdi)") {
        val k = VARSAYILAN_MOLA_KURALI
        esit(0L, tahminiKazanc(listOf(Aralik(sn(0), sn(3600)), Aralik(sn(4000), sn(4000))), k, sn(5000)))
        esit(0L, tahminiKazanc(listOf(Aralik(sn(100), sn(0))), k, sn(5000)))
    }

    test("mola kapsam: eksi mola_sn hakkı şişirmez (bekleyen 0 sayılır)") {
        val o = Oturum("a", 4, t0, sn(60), 0, emptyList(), molaSn = -900)
        val h = molaHakkiHesapla(MolaBakiyesi(1200, sn(0)), listOf(o), sn(60))!!
        esit(1200L, h.sn); esit(0L, h.bekleyenSn)
    }

    test("mola kapsam: PC bakiyesi yokken taban 0, alındı bilinmez, varsayılan kuralla tahmin") {
        val o = Oturum("a", 99, t0, sn(3600), 3600, listOf(Aralik(t0, sn(3600))))
        val h = molaHakkiHesapla(null, listOf(o), sn(3600))!!
        esit(true, h.pcBilinmiyor); esit(null, h.alindi)
        esit(600L, h.sn); esit(600L, h.tahminiSn); esit(0L, h.bekleyenSn)
    }

    test("mola kapsam: borç (eksi bakiye) hak olarak eksi kalır, metin 0 dk gösterir") {
        val h = molaHakkiHesapla(MolaBakiyesi(-300, sn(0)), emptyList(), sn(60))!!
        esit(-300L, h.sn); esit("0 dk", molaHakkiMetni(h.sn))
    }

    test("mola kapsam: kuralı bilinmeyen ders varsayılan kurala düşer") {
        val b = MolaBakiyesi(0, null, mapOf(4L to MolaKurali(30.0, 10.0, 1.0)))
        esit(MolaKurali(30.0, 10.0, 1.0), b.kural(4))
        esit(VARSAYILAN_MOLA_KURALI, b.kural(-3))
    }

    test("mola kapsam: kural çözümü — kimlik sınırları, kesirli değerler, 200 öğe sınırı") {
        val k = DurumEkleri.molaKurali(mapOf(
            "0" to listOf(60L, 10L, 1L), "1" to listOf(60L, 10L, 1L),
            "2147483647" to listOf(60L, 10L, 1L), "2147483648" to listOf(60L, 10L, 1L), "-4" to listOf(60L, 10L, 1L),
            "3" to listOf(60L, 10L, 1L, 4L), "12" to listOf(45.5, 7.5, 0.5)))!!
        esit(setOf(1L, 2147483647L, 12L), k.keys)
        esit(MolaKurali(45.5, 7.5, 0.5), k[12L])
        val sinirda = (1..DurumEkleri.EN_COK_KURAL).associate { "$it" to listOf(60L, 10L, 1L) }
        esit(DurumEkleri.EN_COK_KURAL, DurumEkleri.molaKurali(sinirda)!!.size)
        esit(null, DurumEkleri.molaKurali(sinirda + ("999" to listOf(60L, 10L, 1L))))
        esit(emptyMap<Long, MolaKurali>(), DurumEkleri.molaKurali(emptyMap<String, Any?>()))
        esit(null, DurumEkleri.molaKurali(null))
    }

    test("mola kapsam: PC mola alanı başka tip ya da çok uzun metinde düşer; başlangıç payı sınırı") {
        val simdi = OffsetDateTime.parse("2026-12-12T15:00:00+03:00")
        esit(null, DurumEkleri.mola(null, simdi))
        esit(null, DurumEkleri.mola(listOf(1L), simdi))
        esit(null, DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:10:00" + " ".repeat(25) + "+03:00", "sure_sn" to 900L), simdi))
        esit(null, DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:10:00+03:00", "sure_sn" to "900"), simdi))
        // Başlangıç payı: bitiş ≤ şimdi + süre + 60 sn kabul, bir saniye ötesi değil.
        dogru(DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:11:00+03:00", "sure_sn" to 600L), simdi) != null)
        esit(null, DurumEkleri.mola(mapOf("bitis" to "2026-12-12T15:11:01+03:00", "sure_sn" to 600L), simdi))
    }
}
