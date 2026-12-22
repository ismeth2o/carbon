package com.opus.sayac.ag

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.veri.PcAdresi

/*
 * Saldırı benzetimi (2026-12-11): ağdaki kötü niyetli cihazın UDP keşif listesini sahte cevaplarla doldurması.
 * PC tarafının benzetimi: araclar/saldiri/ (tests/test_saldiri_benzetimi.py).
 */
internal fun saldiriTestleri() {
    test("keşif: tek IP farklı kapılarla listeyi dolduramaz, gerçek PC yine eklenir") {
        val b = LinkedHashMap<String, PcAdresi>()
        for (p in 47815..47830) UdpKesif.cevapEkle(b, "192.168.1.66", "OPUS!v2 $p Opus")
        esit(1, b.size)
        esit(PcAdresi("192.168.1.66", 47815), b["192.168.1.66"])         // ilk gelen kalır
        dogru(UdpKesif.cevapEkle(b, "192.168.1.5", "OPUS!v2 47815 Opus"), "gerçek PC eklenmeli")
        esit(listOf("192.168.1.66", "192.168.1.5"), b.keys.toList())
    }
    test("keşif: toplama en çok TOPLAMA_SINIRI, bozuk cevap eklenmez") {
        val b = LinkedHashMap<String, PcAdresi>()
        dogru(!UdpKesif.cevapEkle(b, "192.168.1.9", "OPUS!v2 80 Opus"), "1024 altı kapı")
        dogru(!UdpKesif.cevapEkle(b, "192.168.1.9", "OPUS!v1 47815 Opus"), "eski sürüm")
        dogru(!UdpKesif.cevapEkle(b, "192.168.1.9", "x".repeat(300)), "çöp")
        esit(0, b.size)
        for (i in 1..100) UdpKesif.cevapEkle(b, "10.0.0.$i", "OPUS!v2 47815 Opus")
        esit(UdpKesif.TOPLAMA_SINIRI, b.size)
        dogru(!UdpKesif.cevapEkle(b, "10.0.1.1", "OPUS!v2 47815 Opus"))
    }
    test("keşif (2. tur B3): 8 sahte IP'nin önce gelen cevabı gerçek PC'yi listeden atamaz; etiketli önce, sonra kesilir") {
        val ka = KriptoV2.kodAnahtari("ABCDEFGHJKLMNPQRSTUV")!!
        val b = LinkedHashMap<String, PcAdresi>()
        for (i in 1..UdpKesif.EN_COK_PC) dogru(UdpKesif.cevapEkle(b, "192.168.1.${100 + i}", "OPUS!v2 47815 Opus"))
        val gercek = PcAdresi("192.168.1.5", 47815)
        val etiket = KriptoV2.kesifEtiketi(ka, gercek.ip, gercek.port)
        dogru(UdpKesif.cevapEkle(b, gercek.ip, "OPUS!v2 47815 $etiket"), "gerçek PC 9. sırada da eklenir")
        val adaylar = b.values.map { it to (if (it == gercek) etiket else null) }
        esit(listOf(gercek), UdpKesif.etiketleSuz(adaylar, ka))
        // etiketsiz (eski PC): gelen sırayla, en çok EN_COK_PC
        val cok = (1..30).map { PcAdresi("192.168.2.$it", 47815) to null }
        esit(cok.take(UdpKesif.EN_COK_PC).map { it.first }, UdpKesif.etiketleSuz(cok, ka))
    }
}
