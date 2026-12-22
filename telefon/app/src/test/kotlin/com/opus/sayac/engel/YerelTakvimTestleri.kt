package com.opus.sayac.engel

import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.yerelKuyruguGonder
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.CihazAni
import com.opus.sayac.veri.EngelDenetleyici
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.TakvimPenceresi
import com.opus.sayac.veri.TakvimSonucu
import com.opus.sayac.veri.TakvimSurumu
import com.opus.sayac.veri.YerelEk
import com.opus.sayac.veri.YerelTakvimKurali
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.runBlocking
import java.time.OffsetDateTime

/*
 * Telefondan bağlantısız eklenen saatli engel saatleri (veri/YerelTakvim.kt): hemen uygulanır, ilk 5 dk değiştirilip
 * kaldırılabilir (telefon saati / güvenli saat oynatılarak ya da yeniden başlatılarak uzatılamaz), sonra PC'ye yalnız
 * EKLEME olarak gider. TestKosucu.main çağırır.
 */

private const val CRS = 2                                        // 2026-12-09 Çarşamba
private fun an(gun: Int, sa: Int, dk: Int = 0): OffsetDateTime =
    OffsetDateTime.parse(String.format("2026-12-%02dT%02d:%02d:00+03:00", gun, sa, dk))
private fun sn(gun: Int, sa: Int, dk: Int = 0) = an(gun, sa, dk).toEpochSecond()
private fun p(g: Int, b: Int, e: Int) = TakvimPenceresi(g, b, e)
private const val DK = 60_000L
private val S0 = sn(9, 16, 30)                                   // Çarşamba 16:30
private val A0 = CihazAni(1_000_000L, 7, S0)
private fun sonra(ms: Long, acilis: Int = 7, saatSn: Long = ms / 1000) = CihazAni(A0.gecenMs + ms, acilis, S0 + saatSn)
private fun ek(id: Long = 1, pencere: TakvimPenceresi = p(CRS, 990, 1080), a: CihazAni = A0, kilitli: Boolean = false) =
    YerelEk(id, listOf(pencere), a.gecenMs, a.acilis, a.sn, kilitli)
private fun cizelge(vararg s: TakvimSurumu) = TakvimCizelgesi(180, s.toList(), "0123456789abcdef", false)

fun yerelTakvimTestleri() {
    test("yerel takvim: 5 dk içinde değiştirilebilir, kalan süre doğru") {
        val e = ek()
        dogru(YerelTakvimKurali.duzenlenebilir(e, sonra(4 * DK)))
        esit(DK, YerelTakvimKurali.kalanMs(e, sonra(4 * DK)))
        dogru(!YerelTakvimKurali.duzenlenebilir(e, sonra(5 * DK)), "5. dakikada kapanmalı")
        dogru(!YerelTakvimKurali.duzenlenebilir(e, sonra(60 * DK)))
    }
    test("yerel takvim: telefon saati geri alınsa da süre uzamaz (açılıştan geçen süre ölçülür)") {
        // 6 dk geçti ama güvenli saat geri alınmış gibi aynı: yine kapalı
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(), sonra(6 * DK, saatSn = 0)))
        // 2 dk geçti ama güvenli saat 1 saat geri gitti / 1 saat ileri gitti: şüphede kapalı
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(), sonra(2 * DK, saatSn = -3600)))
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(), sonra(2 * DK, saatSn = 3600)))
        // küçük sapma (PC saatine çekilme) payı içinde açık
        dogru(YerelTakvimKurali.duzenlenebilir(ek(), sonra(2 * DK, saatSn = 100)))
    }
    test("yerel takvim: yeniden başlatınca (açılış değişti / geçen süre geri gitti) süre kapanır") {
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(), sonra(1 * DK, acilis = 8)))
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(), CihazAni(A0.gecenMs - 1, 7, S0)))
        // açılış sayacı okunamıyorsa (−1) hiç açılmaz
        val e = ek(a = A0.copy(acilis = -1))
        dogru(!YerelTakvimKurali.duzenlenebilir(e, A0.copy(acilis = -1, gecenMs = A0.gecenMs + DK)))
    }
    test("yerel takvim: kilitli (Şimdi kesinleştir) bir daha açılmaz; süresi geçen kalıcı kilitlenir") {
        dogru(!YerelTakvimKurali.duzenlenebilir(ek(kilitli = true), sonra(DK)))
        val l = YerelTakvimKurali.suresiGecenleriKilitle(listOf(ek(1), ek(2, a = sonra(4 * DK))), sonra(6 * DK))
        esit(listOf(true, false), l.map { it.kilitli })
        // sonradan "geçen süre" küçük görünse de (ör. kayıt bozulup yeniden okunsa) kilit kalır
        dogru(!YerelTakvimKurali.duzenlenebilir(l[0], sonra(DK)))
    }
    test("yerel takvim: değiştir ekleme anını korur (süre uzamaz), süre bitince değiştir/kaldır reddedilir") {
        val l = listOf(ek())
        val d = YerelTakvimKurali.degistir(l, emptyList(), 1, listOf(CRS, 3), 1080, 1140, sonra(3 * DK))!!
        esit(A0.gecenMs, d[0].gecenMs)
        esit(listOf(p(CRS, 1080, 1140), p(3, 1080, 1140)), d[0].pencereler)
        esit(null, YerelTakvimKurali.degistir(d, emptyList(), 1, listOf(CRS), 1080, 1140, sonra(5 * DK)))
        esit(null, YerelTakvimKurali.kaldir(d, 1, sonra(5 * DK)))
        esit(emptyList<YerelEk>(), YerelTakvimKurali.kaldir(d, 1, sonra(4 * DK)))
        esit(null, YerelTakvimKurali.kaldir(d, 99, sonra(DK)))
    }
    test("yerel takvim: ekleme kuralları (en az 15 dk, günlük 6, kuyruk sınırı)") {
        esit(null, YerelTakvimKurali.ekle(emptyList(), emptyList(), 1, listOf(CRS), 600, 610, A0))
        val gunlukAlti = (0 until 6).map { p(CRS, it * 60, it * 60 + 30) }
        esit(null, YerelTakvimKurali.ekle(emptyList(), gunlukAlti, 1, listOf(CRS), 1200, 1260, A0))
        val dolu = (1..YerelTakvimKurali.EN_FAZLA).map { ek(it.toLong(), p(it % 7, 0, 15)) }
        esit(null, YerelTakvimKurali.ekle(dolu, emptyList(), 99, listOf(CRS), 1200, 1260, A0))
        dogru(YerelTakvimKurali.ekle(emptyList(), emptyList(), 1, listOf(CRS), 1200, 0, A0)!![0].pencereler == listOf(p(CRS, 1200, 1440)))
    }
    test("yerel takvim: kalıcı kayıt gidiş-dönüş; bozuk girdi atılır") {
        val l = listOf(ek(1), ek(2, p(4, 0, 1440), kilitli = true).copy(pencereler = listOf(p(4, 0, 1440), p(5, 60, 120))))
        esit(l, YerelTakvimKurali.kayittan(YerelTakvimKurali.kayda(l)))
        esit(l, YerelTakvimKurali.kayittan(YerelTakvimKurali.kayda(l) + ";bozuk,1,2"))
        esit(emptyList<YerelEk>(), YerelTakvimKurali.kayittan("y9;1,2,3,4,0,2-0-60"))
        esit(emptyList<YerelEk>(), YerelTakvimKurali.kayittan("y1;1,2,3,4,0,2-0-5"))   // 15 dk altı
        esit(emptyList<YerelEk>(), YerelTakvimKurali.kayittan(null))
    }
    test("yerel takvim: PC takvimi olmadan da hemen uygulanır; PC takvimine eklenir") {
        val h = EngelHali(yerelEkler = listOf(ek()))
        dogru(h.etkin(an(9, 16, 45)), "16:30–18:00 içinde engel açık olmalı")
        dogru(!h.etkin(an(9, 18, 30)))
        val pc = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1200, 1260))))
        val h2 = EngelHali(takvim = pc, yerelEkler = listOf(ek()))
        dogru(h2.etkin(an(9, 17)) && h2.etkin(an(9, 20, 30)))
        esit(sn(9, 18), h2.takvimSiniri(an(9, 17)))
    }
    test("yerel takvim: süre içinde kaldırınca engel gerçekten kalkar (kalıcı kalan süreye yazılmaz)") {
        val h = EngelHali(yerelEkler = listOf(ek()), acikEkIdleri = setOf(1L))
        dogru(h.takvimPenceresi(an(9, 16, 45)) != null)
        esit(null, h.korumaPenceresi(an(9, 16, 45)))
        // süre bitince (kilitli) koruma da yazılır
        val k = EngelHali(yerelEkler = listOf(ek(kilitli = true)))
        dogru(k.korumaPenceresi(an(9, 16, 45)) != null)
        // kaldırıldıktan sonra
        val bos = h.copy(yerelEkler = YerelTakvimKurali.kaldir(h.yerelEkler, 1, sonra(DK))!!)
        dogru(!bos.etkin(an(9, 16, 45)))
    }
    test("yerel takvim: düzeltme süresinin bittiği an alarm sınırıdır (kesinleşip kalıcı korumaya girer)") {
        val h = EngelHali(yerelEkler = listOf(ek()), acikEkIdleri = setOf(1L), ekSiniri = S0 + 301)
        esit(S0 + 301, h.takvimSiniri(an(9, 16, 31)))                  // 16:35:01, pencere sonu 18:00'dan önce
        esit(sn(9, 18), EngelHali(yerelEkler = listOf(ek())).takvimSiniri(an(9, 16, 31)))   // sınır yoksa yalnız pencere
        esit(sn(9, 18), h.takvimSiniri(an(9, 16, 40)))                 // geçmiş sınır yok sayılır
    }
    test("yerel takvim: EngelHali kaydı kuyruğu korur") {
        val h = EngelHali(yerelEkler = listOf(ek(), ek(2, p(0, 60, 120), kilitli = true)))
        esit(h.yerelEkler, EngelHali.kayittan(h.kayda()).yerelEkler)
        esit(emptyList<YerelEk>(), EngelHali.kayittan(EngelHali().kayda()).yerelEkler)
    }
    test("yerel takvim: PC'ye yalnız ekleme gider; PC'nin saatlerinden hiçbiri çıkmaz") {
        val pc = cizelge(TakvimSurumu(sn(1, 0), listOf(p(CRS, 1200, 1260), p(0, 60, 120))))
        val y = YerelTakvimKurali.gonderimTakvimi(pc, listOf(ek()))!!
        dogru(TakvimKurali.kapsar(y, TakvimKurali.istenen(pc)), "PC saatleri korunmalı")
        dogru(TakvimKurali.kapsar(y, listOf(p(CRS, 990, 1080))))
        dogru(!TakvimKurali.gevsetirMi(pc, y, sn(9, 16)), "gönderim gevşetme sayılmamalı")
        // zaten kapsıyorsa gönderilecek yok
        esit(null, YerelTakvimKurali.gonderimTakvimi(cizelge(TakvimSurumu(0, listOf(p(CRS, 900, 1100)))), listOf(ek())))
    }
    test("yerel takvim: PC kapsayınca kuyruktan düşer, kapsamazsa kalır") {
        val l = listOf(ek(1), ek(2, p(4, 60, 120)))
        val pc = cizelge(TakvimSurumu(0, listOf(p(CRS, 900, 1100))))
        esit(listOf(2L), YerelTakvimKurali.pcKapsayanlariDus(l, pc, S0, setOf(1L, 2L)).map { it.id })
        esit(listOf(1L, 2L), YerelTakvimKurali.pcKapsayanlariDus(l, pc, S0, setOf(2L)).map { it.id })
        // PC'nin bekleyen azaltması (istenen) kapsamıyorsa düşmez
        val azalan = cizelge(TakvimSurumu(0, listOf(p(CRS, 900, 1100))), TakvimSurumu(S0 + 3600, emptyList()))
        esit(listOf(1L, 2L), YerelTakvimKurali.pcKapsayanlariDus(l, azalan, S0, setOf(1L, 2L)).map { it.id })
    }
    test("yerel takvim: gönderim süresi açık olanı göndermez, süresi geçeni gönderir ve düşer") { runBlocking {
        val e = SahteGonderimEngeli(listOf(ek(1), ek(2, p(4, 60, 120), a = sonra(4 * DK))), sonra(6 * DK))
        val ag = SahteTakvimAgi(cizelge(TakvimSurumu(0, listOf(p(0, 60, 120)))))
        dogru(yerelKuyruguGonder(ag, e))
        esit(1, ag.gonderilen.size)
        val g = ag.gonderilen[0]
        dogru(TakvimKurali.kapsar(g, listOf(p(0, 60, 120), p(CRS, 990, 1080))))
        dogru(!TakvimKurali.kapsar(g, listOf(p(4, 60, 120))), "süresi açık olan gönderilmemeli")
        esit(listOf(2L), e.yerelTakvim.value.map { it.id })
    } }
    test("yerel takvim: imza değiştiyse bir kez yeniden dener; PC reddederse saat telefonda kalır") { runBlocking {
        val e = SahteGonderimEngeli(listOf(ek(1)), sonra(6 * DK))
        val ag = SahteTakvimAgi(cizelge(TakvimSurumu(0, emptyList())), ilkKod = "degisti")
        dogru(yerelKuyruguGonder(ag, e))
        esit(2, ag.gonderilen.size)
        val e2 = SahteGonderimEngeli(listOf(ek(1)), sonra(6 * DK))
        val red = SahteTakvimAgi(cizelge(TakvimSurumu(0, emptyList())), ilkKod = "kural", hepRed = true)
        dogru(!yerelKuyruguGonder(red, e2))
        esit(1, e2.yerelTakvim.value.size)
        dogru(e2.yerelTakvim.value[0].hata != null)
        // ulaşılamıyorsa kalır
        val e3 = SahteGonderimEngeli(listOf(ek(1)), sonra(6 * DK))
        dogru(!yerelKuyruguGonder(SahteTakvimAgi(null), e3))
        esit(1, e3.yerelTakvim.value.size)
    } }
}

/** Gönderim testi için: kuyruk + takvim + sabit cihaz anı. */
private class SahteGonderimEngeli(ilk: List<YerelEk>, private val a: CihazAni) : EngelDenetleyici by SahteEngelDenetleyici() {
    private val _yerel = MutableStateFlow(ilk)
    private val _takvim = MutableStateFlow<TakvimCizelgesi?>(null)
    override val yerelTakvim: StateFlow<List<YerelEk>> get() = _yerel
    override val takvim: StateFlow<TakvimCizelgesi?> get() = _takvim
    override fun cihazAni(): CihazAni = a
    override fun guvenliSimdi(): OffsetDateTime = OffsetDateTime.ofInstant(java.time.Instant.ofEpochSecond(a.sn), java.time.ZoneOffset.ofHours(3))
    override fun takvimUygula(takvim: TakvimCizelgesi) { _takvim.value = takvim }
    override fun yerelTakvimDegistir(degis: (List<YerelEk>, CihazAni) -> List<YerelEk>?): Boolean {
        val y = degis(_yerel.value, a) ?: return false
        _yerel.value = y
        return true
    }
}

/** PC takvim ucu: GET takvimi verir, POST'u kaydeder ve (kabul edince) takvime yazar. [takvim] null: ulaşılamıyor. */
private class SahteTakvimAgi(
    private var takvim: TakvimCizelgesi?,
    private var ilkKod: String = "hemen",
    private val hepRed: Boolean = false,
) : EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
    val gonderilen = mutableListOf<List<TakvimPenceresi>>()
    override suspend fun takvimAl(): AgSonucu<TakvimCizelgesi> =
        takvim?.let { AgSonucu.Basarili(it) } ?: AgSonucu.Hata(com.opus.sayac.veri.AgHatasi.ULASILAMIYOR)
    override suspend fun takvimDuzenle(pencereler: List<TakvimPenceresi>, imza: String): AgSonucu<TakvimSonucu> {
        gonderilen += pencereler
        val kod = ilkKod.also { if (!hepRed) ilkKod = "hemen" }
        if (kod != "hemen") return AgSonucu.Basarili(TakvimSonucu(false, kod, "Kurala uymuyor.", null, null))
        val y = takvim!!.copy(surumler = listOf(TakvimSurumu(0, pencereler)), imza = "yeni")
        takvim = y
        return AgSonucu.Basarili(TakvimSonucu(true, kod, null, 0, y))
    }
}
