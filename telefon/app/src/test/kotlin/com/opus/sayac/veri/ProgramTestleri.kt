package com.opus.sayac.veri

import com.opus.sayac.ag.BellekKasasi
import com.opus.sayac.ag.EsKaydi
import com.opus.sayac.ag.HamCevap
import com.opus.sayac.ag.HttpTasiyici
import com.opus.sayac.ag.Json
import com.opus.sayac.ag.KriptoV2
import com.opus.sayac.ag.Protokol
import com.opus.sayac.ag.ProtokolProgram
import com.opus.sayac.ag.WifiEsitleme
import com.opus.sayac.ag.jDizi
import com.opus.sayac.ag.jNesne
import com.opus.sayac.ag.metin
import com.opus.sayac.dogru
import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.ui.Bagimliliklar
import com.opus.sayac.ui.BellekTercihleri
import com.opus.sayac.ui.program.ProgramBildirimi
import com.opus.sayac.ui.program.ProgramModel
import com.opus.sayac.veri.sahte.SahteEngelDenetleyici
import com.opus.sayac.veri.sahte.SahteEsitlemeIstemcisi
import com.opus.sayac.veri.sahte.SahteProgramPc
import com.opus.sayac.veri.sahte.SahteYerelDepo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.runBlocking
import java.io.IOException
import java.security.SecureRandom
import java.time.LocalDate
import java.time.LocalTime
import java.time.OffsetDateTime

/*
 * Haftalık program (telefon tarafı): kural aynaları, kapsam seçenekleri, önbellek biçimi, protokol çözme/gövde,
 * sahte PC kuralları, ProgramModel akışları ve mühürlü ağ üzerinden okuma/yazma.
 */

private val BUGUN: LocalDate = LocalDate.parse("2026-12-09")           // Çarşamba
private val PZT: LocalDate = LocalDate.parse("2026-12-07")
private val DERSLER = listOf(ProgramDersi(1, "Matematik", "#FF8FB1"), ProgramDersi(2, "Fizik", "#6BA7FF"), ProgramDersi(3, "Kimya", "#B48CFF"))

/** Her gün Matematik 60 + Fizik 30. */
private fun temelPc(izin: Boolean = true) =
    SahteProgramPc(BUGUN, DERSLER, (0..6).flatMap { g -> listOf((g to 1L) to 60, (g to 2L) to 30) }.toMap(), izin)

private fun ProgramHaftasi.gun(i: Int) = gunler[i]

/** Test tarafında PC cevabı (services/program_uzak.py hafta_ozeti biçimi). */
private fun haftaJson(h: ProgramHaftasi): LinkedHashMap<String, Any?> = linkedMapOf(
    "surum" to 1L, "hafta" to h.hafta.toString(), "bugun" to h.bugun.toString(),
    "dersler" to h.dersler.map { linkedMapOf("id" to it.id, "ad" to it.ad, "renk" to it.renk) },
    "gunler" to h.gunler.map { g ->
        linkedMapOf(
            "tarih" to g.tarih.toString(), "gun" to g.gun.toLong(), "ad" to g.ad,
            "plan" to g.plan.map { linkedMapOf("ders_id" to it.dersId, "dk" to it.dk.toLong()) },
            "toplam_dk" to g.toplamDk.toLong(), "iptal" to g.iptal, "iptal_sebebi" to g.iptalSebebi,
            "gecmis" to g.gecmis, "bugun" to g.bugun,
            "saatler" to g.saatler.map { linkedMapOf("ders_id" to it.dersId, "bas" to saatYaz(it.bas), "bit" to saatYaz(it.bit)) },
        ).also { m -> g.yapilan?.let { y -> m["yapilan"] = y.map { (d, dk) -> linkedMapOf("ders_id" to d, "dk" to dk.toLong()) } } }
    },
    "duzenlenebilir" to h.duzenlenebilir, "bugun_duzenlenebilir" to h.bugunDuzenlenebilir,
    "bugun_iptal_edilebilir" to h.bugunIptalEdilebilir, "duzenleme_izni" to h.duzenlemeIzni, "not" to h.not,
    "kapsamlar" to h.kapsamlar.map { it.anahtar }, "iptal_sebepleri" to h.iptalSebepleri,
    "gunluk_azami_dk" to h.gunlukAzamiDk.toLong(), "imza" to h.imza,
).also { m ->
    h.saatKurallari?.let { k ->
        m["saat_kurallari"] = linkedMapOf("en_kisa_dk" to k.enKisaDk.toLong(), "en_uzun_dk" to k.enUzunDk.toLong(), "en_fazla_blok" to k.enFazlaBlok.toLong())
    }
}

private fun sonucJson(s: ProgramSonucu): LinkedHashMap<String, Any?> = linkedMapOf(
    "tamam" to s.tamam, "kod" to s.kod, "mesaj" to s.mesaj, "onay_gerekli" to s.onayGerekli,
    "hafta" to s.hafta?.let(::haftaJson),
)

/** Test tarafında PC'nin istek çözümü (gövde telefondan geldiği gibi). */
private fun istekCoz(b: ByteArray): ProgramIstegi {
    val m = Json.oku(String(b, Charsets.UTF_8)).jNesne()
    val imza = m.metin("imza")
    val onay = m["onay"] as Boolean
    return when (m.metin("islem")) {
        "hafta" -> ProgramIstegi.Hafta(
            LocalDate.parse(m.metin("hafta")), ProgramKapsami.coz(m.metin("kapsam"))!!,
            m["hedefler"].jDizi().associate { val l = it.jDizi(); ((l[0] as Long).toInt() to l[1] as Long) to (l[2] as Long).toInt() },
            imza, onay,
        )
        "bugun" -> ProgramIstegi.Bugun(LocalDate.parse(m.metin("tarih")),
            m["plan"].jDizi().associate { val l = it.jDizi(); (l[0] as Long) to (l[1] as Long).toInt() }, imza, onay)
        "iptal" -> ProgramIstegi.Iptal(LocalDate.parse(m.metin("tarih")), m.metin("sebep"), imza, onay)
        "saat" -> ProgramIstegi.Saat(LocalDate.parse(m.metin("tarih")),
            m["bloklar"].jDizi().map { val l = it.jDizi(); PlanliBlok(l[0] as Long, LocalTime.parse(l[1] as String), LocalTime.parse(l[2] as String)) },
            imza, onay)
        else -> throw AssertionError("islem")
    }
}

/** Sahte istemci: ağ yok, doğrudan sahte PC. */
private class ProgramIstemcisi(val pc: SahteProgramPc, ilk: BaglantiDurumu = BaglantiDurumu.Bagli("PC", null)) :
    EsitlemeIstemcisi by SahteEsitlemeIstemcisi() {
    val b = MutableStateFlow(ilk)
    override val baglanti: StateFlow<BaglantiDurumu> get() = b
    var hata: AgSonucu.Hata? = null
    var alma = 0
    var yazma = 0
    override suspend fun programAl(hafta: LocalDate?): AgSonucu<ProgramHaftasi> {
        alma++; return hata ?: AgSonucu.Basarili(pc.hafta(hafta))
    }
    override suspend fun programDuzenle(istek: ProgramIstegi): AgSonucu<ProgramSonucu> {
        yazma++; return hata ?: AgSonucu.Basarili(pc.duzenle(istek))
    }
}

private class ModelOrtami(pc: SahteProgramPc = temelPc(), ilk: BaglantiDurumu = BaglantiDurumu.Bagli("PC", null)) {
    val depo = SahteYerelDepo()
    val ist = ProgramIstemcisi(pc, ilk)
    val tercih = BellekTercihleri(true)
    val model = ProgramModel(Bagimliliklar(depo, ist, SahteEngelDenetleyici()), tercih, CoroutineScope(Dispatchers.Unconfined)) { BUGUN }
}

/** Mühürlü sahte PC (kimlik.py gibi): GET mührünü TAM yolla (sorgu dahil) açar; /v2/program'ı SahteProgramPc'ye verir. */
private class ProgramPcTasiyici(val kok: ByteArray, val pc: SahteProgramPc) : HttpTasiyici {
    val istekler = mutableListOf<Pair<String, String>>()
    var durumZorla: Int? = null
    var ucYok = false
    var kapali = false
    private val r = SecureRandom()

    override fun gonder(adres: PcAdresi, metot: String, yol: String, basliklar: Map<String, String>, govde: ByteArray,
                        zamanAsimiMs: Int): HamCevap {
        if (kapali) throw IOException("kapalı")
        istekler += metot to yol
        val z = basliklar.getValue(Protokol.BASLIK_ZAMAN); val n = basliklar.getValue(Protokol.BASLIK_NONCE)
        val cz = (System.currentTimeMillis() / 1000).toString()
        val (t2p, p2t) = KriptoV2.yonAnahtarlari(kok)
        val muhur = if (metot == "GET") KriptoV2.hexCoz(basliklar[Protokol.BASLIK_MUHUR]) else govde
        val duzIstek = KriptoV2.muhurAc(t2p, muhur, KriptoV2.istekAad(metot, yol, z, n))
            ?: return HamCevap(401, emptyMap(), ByteArray(0))
        val taban = yol.substringBefore('?')
        val (durum, nesne) = when {
            durumZorla != null -> durumZorla!! to mapOf("hata" to "mesgul")
            taban != Protokol.YOL_PROGRAM || ucYok -> 404 to mapOf("hata" to "bulunamadi")
            metot == "GET" -> {
                val hafta = yol.substringAfter("?hafta=", "").takeIf { it.isNotEmpty() }?.let(LocalDate::parse)
                200 to haftaJson(pc.hafta(hafta))
            }
            else -> 200 to sonucJson(pc.duzenle(istekCoz(duzIstek)))
        }
        val veri = KriptoV2.muhurle(p2t, Json.yaz(nesne).toByteArray(), KriptoV2.cevapAad(metot, yol, durum, cz, n), r)
        return HamCevap(durum, mapOf(Protokol.BASLIK_ZAMAN to cz, Protokol.BASLIK_NONCE to n), veri)
    }
}

fun programTestleri() {
    // ------------------------------------------------------------ kural aynaları
    test("program: Pazartesi bulma, hedefler, günü değiştir diğer günleri korur") {
        esit(PZT, ProgramKurallari.pazartesi(BUGUN))
        esit(PZT, ProgramKurallari.pazartesi(PZT))
        esit(PZT, ProgramKurallari.pazartesi(PZT.plusDays(6)))
        val h = temelPc().hafta()
        esit(14, ProgramKurallari.hedefler(h).size)
        esit(mapOf(1L to 60, 2L to 30), ProgramKurallari.gunPlani(h.gun(2)))
        val y = ProgramKurallari.gunuDegistir(h, 2, mapOf(1L to 90, 2L to 0, 3L to 15))
        esit(90, y[2 to 1L]); esit(15, y[2 to 3L]); dogru((2 to 2L) !in y, "0 dk ders gönderilmez")
        esit(60, y[0 to 1L]); esit(30, y[6 to 2L])
        esit(14, y.size)
    }
    test("program: plan doğrulama (PC plan_dogrula aynası)") {
        esit(null, ProgramKurallari.planHatasi(mapOf((0 to 1L) to 1440)))
        dogru(ProgramKurallari.planHatasi(mapOf((0 to 1L) to 1441)) != null, "1441 dk")
        dogru(ProgramKurallari.planHatasi(mapOf((0 to 1L) to -5)) != null, "negatif")
        val m = ProgramKurallari.planHatasi(mapOf((3 to 1L) to 800, (3 to 2L) to 700, (4 to 1L) to 100))
        dogru(m != null && m.startsWith("Perşembe") && "1500" in m, "gün toplamı: $m")
    }
    test("program: düşürme denetimi (PC dusuruyor_mu aynası)") {
        val eski = mapOf(1L to 60, 2L to 30)
        dogru(ProgramKurallari.dusuruyorMu(eski, mapOf(1L to 55, 2L to 30)), "azaltma")
        dogru(ProgramKurallari.dusuruyorMu(eski, mapOf(1L to 60)), "ders kaldırma")
        dogru(!ProgramKurallari.dusuruyorMu(eski, mapOf(1L to 60, 2L to 45, 3L to 10)), "artırma/ekleme düşürme değil")
        dogru(!ProgramKurallari.dusuruyorMu(emptyMap(), mapOf(1L to 5)), "boş plan")
    }
    test("program: −/+ adımı 60'a kadar 5, üstü 15; 0..azami") {
        esit(5, ProgramKurallari.dokun(0, true)); esit(0, ProgramKurallari.dokun(0, false))
        esit(60, ProgramKurallari.dokun(55, true)); esit(75, ProgramKurallari.dokun(60, true))
        esit(60, ProgramKurallari.dokun(75, false)); esit(55, ProgramKurallari.dokun(60, false))
        esit(52, ProgramKurallari.dokun(47, true)); esit(1440, ProgramKurallari.dokun(1440, true))
        esit(100, ProgramKurallari.dokun(95, true, azami = 100))
    }
    test("program: gün kapsamları PC'nin sunduklarıyla aynı") {
        val pc = temelPc()
        val bu = pc.hafta()
        esit(listOf(GunKapsami.YALNIZ_BUGUN, GunKapsami.SADECE_BU_HAFTA, GunKapsami.ITIBAREN), gunKapsamlari(bu, bu.gun(2)))
        esit(listOf(GunKapsami.SADECE_BU_HAFTA, GunKapsami.ITIBAREN), gunKapsamlari(bu, bu.gun(4)))
        esit(emptyList<GunKapsami>(), gunKapsamlari(bu, bu.gun(1)))                  // geçmiş gün
        val gecen = pc.hafta(PZT.minusWeeks(1))
        esit(emptyList<GunKapsami>(), gunKapsamlari(gecen, gecen.gun(5)))            // geçmiş hafta
        val sonraki = pc.hafta(PZT.plusWeeks(1))
        esit(listOf(GunKapsami.SADECE_BU_HAFTA, GunKapsami.ITIBAREN), gunKapsamlari(sonraki, sonraki.gun(0)))
        val izinsiz = temelPc(izin = false).hafta()
        esit(emptyList<GunKapsami>(), gunKapsamlari(izinsiz, izinsiz.gun(2)))
    }
    test("program: gün isteği kapsamına göre (yalnız bugün / tüm hafta)") {
        val h = temelPc().hafta()
        val yeni = mapOf(1L to 45, 2L to 0)
        val b = gunIstegi(h, h.gun(2), yeni, GunKapsami.YALNIZ_BUGUN) as ProgramIstegi.Bugun
        esit(BUGUN, b.tarih); esit(mapOf(1L to 45), b.plan); esit(h.imza, b.imza); dogru(!b.onay)
        val s = gunIstegi(h, h.gun(4), yeni, GunKapsami.SADECE_BU_HAFTA) as ProgramIstegi.Hafta
        esit(ProgramKapsami.SADECE, s.kapsam); esit(PZT, s.hafta); esit(45, s.hedefler[4 to 1L]); esit(60, s.hedefler[0 to 1L])
        val i = gunIstegi(h, h.gun(4), yeni, GunKapsami.ITIBAREN) as ProgramIstegi.Hafta
        esit(ProgramKapsami.ITIBAREN, i.kapsam)
        dogru(i.onayli().onay && !i.onay, "onayli kopya")
    }

    // ------------------------------------------------------------ önbellek biçimi
    test("program önbelleği: gidiş-dönüş, özel karakterler, bozuk girdi") {
        val pc = SahteProgramPc(BUGUN, listOf(ProgramDersi(1, "Mat|e:m;a%t\nik", "#FF8FB1"), ProgramDersi(2, "Fizik", "")),
            mapOf((2 to 1L) to 45))
        pc.duzenle(ProgramIstegi.Iptal(BUGUN, "Hastalık", pc.hafta().imza, onay = true))
        val h = pc.hafta().copy(alindi = OffsetDateTime.parse("2026-12-09T10:00:00+03:00"), not = "Not | 1\nsatır")
        val geri = ProgramBicimi.coz(ProgramBicimi.kodla(listOf(h)))
        esit(listOf(h), geri)
        dogru(geri[0].gun(2).iptal && geri[0].gun(2).iptalSebebi == "Hastalık", "iptal korunur")
        esit(emptyList<ProgramHaftasi>(), ProgramBicimi.coz(null))
        esit(emptyList<ProgramHaftasi>(), ProgramBicimi.coz("P9\nH|x\n-\n"))
        esit(emptyList<ProgramHaftasi>(), ProgramBicimi.coz("rastgele"))
        // bozuk blok atlanır, sağlamı kalır
        val iki = ProgramBicimi.kodla(listOf(h, h.copy(hafta = PZT.plusWeeks(1))))
        val bozuk = iki.replaceFirst("G|0|", "G|x|")
        esit(listOf(PZT.plusWeeks(1)), ProgramBicimi.coz(bozuk).map { it.hafta })
    }
    test("program önbelleği: aynı hafta yerine geçer, en çok 8 hafta") {
        val pc = temelPc()
        var l = emptyList<ProgramHaftasi>()
        for (i in 0 until 10) l = ProgramBicimi.ekle(l, pc.hafta(PZT.plusWeeks(i.toLong())))
        esit(ProgramBicimi.EN_COK_HAFTA, l.size)
        esit(listOf(0L, 1L, 2L, 3L, 4L, 5L, 6L, 9L).map { PZT.plusWeeks(it) }, l.map { it.hafta })   // bugüne en uzaklar düşer, açılan kalır
        val yeni = pc.hafta(PZT.plusWeeks(5)).copy(not = "güncel")
        l = ProgramBicimi.ekle(l, yeni)
        esit(8, l.size); esit("güncel", l.last().not); esit(1, l.count { it.hafta == PZT.plusWeeks(5) })
    }
    test("program önbelleği: depo hafta bazında okur, siler") { runBlocking {
        val d = SahteYerelDepo()
        val pc = temelPc()
        d.programOnbellegiYaz(pc.hafta())
        d.programOnbellegiYaz(pc.hafta(PZT.plusWeeks(1)))
        esit(PZT, d.programOnbellegi(PZT)?.hafta)
        esit(PZT.plusWeeks(1), d.programOnbellegi(PZT.plusWeeks(1))?.hafta)
        esit(null, d.programOnbellegi(PZT.minusWeeks(1)))
        d.programOnbellegiSil()
        esit(null, d.programOnbellegi(PZT))
    } }

    // ------------------------------------------------------------ protokol
    test("program protokol: hafta çözme gidiş-dönüş ve yol") {
        val h = temelPc().hafta()
        esit(h, ProtokolProgram.programHaftasiCoz(Json.oku(Json.yaz(haftaJson(h)))))
        esit("/v2/program", ProtokolProgram.programYolu(null))
        esit("/v2/program?hafta=2026-12-14", ProtokolProgram.programYolu(LocalDate.parse("2026-12-14")))
    }
    test("program protokol: bozuk hafta reddedilir") {
        val iyi = haftaJson(temelPc().hafta())
        fun bozuk(f: (LinkedHashMap<String, Any?>) -> Unit) =
            runCatching { ProtokolProgram.programHaftasiCoz(Json.oku(Json.yaz(LinkedHashMap(iyi).also(f)))) }.isFailure
        @Suppress("UNCHECKED_CAST")
        fun gunler(m: LinkedHashMap<String, Any?>) = (m["gunler"] as List<LinkedHashMap<String, Any?>>).map { LinkedHashMap(it) }
        dogru(!bozuk { }, "sağlam geçmeli")
        dogru(bozuk { it["surum"] = 2L }, "sürüm")
        dogru(bozuk { it["hafta"] = "2026-12-08" }, "Pazartesi değil")
        dogru(bozuk { it["gunler"] = gunler(it).take(6) }, "6 gün")
        dogru(bozuk { it["gunler"] = gunler(it).reversed() }, "gün sırası")
        dogru(bozuk { it["imza"] = "XYZ" }, "imza")
        dogru(bozuk { it["imza"] = null }, "imza yok")
        dogru(bozuk { it["gunluk_azami_dk"] = 5000L }, "azami")
        dogru(bozuk { m -> m["gunler"] = gunler(m).also { g -> g[0]["plan"] = listOf(mapOf("ders_id" to 1L, "dk" to 1441L)) } }, "dk>azami")
        dogru(bozuk { m -> m["gunler"] = gunler(m).also { g -> g[0]["plan"] = listOf(mapOf("ders_id" to 1L, "dk" to -1L)) } }, "negatif dk")
        dogru(bozuk { m -> m["gunler"] = gunler(m).also { g -> g[0]["tarih"] = "2026-12-08" } }, "tarih kayık")
    }
    test("program protokol: sonuç çözme; bozuk hafta sonucu düşürmez") {
        val h = temelPc().hafta()
        val s = ProtokolProgram.programSonucuCoz(Json.oku(Json.yaz(sonucJson(ProgramSonucu(false, "onay", "Emin misin?", true, h)))))
        esit(ProgramSonucu(false, "onay", "Emin misin?", true, h), s)
        val b = ProtokolProgram.programSonucuCoz(Json.oku("""{"tamam":true,"kod":null,"mesaj":"x","onay_gerekli":false,"hafta":{"surum":9}}"""))
        dogru(b.tamam && b.hafta == null, "bozuk hafta null")
        dogru(runCatching { ProtokolProgram.programSonucuCoz(Json.oku("""{"kod":"x"}""")) }.isFailure, "tamam zorunlu")
    }
    test("program protokol: gövdeler yalnız PC'nin beklediği anahtarlar, sıralı hedefler") {
        val h = ProgramIstegi.Hafta(PZT, ProgramKapsami.SADECE, mapOf((3 to 2L) to 30, (0 to 1L) to 60, (3 to 1L) to 15), "0123456789abcdef")
        val m = Json.oku(String(ProtokolProgram.programGovdesi(h))).jNesne()
        esit(setOf("islem", "hafta", "kapsam", "hedefler", "imza", "onay"), m.keys)
        esit(listOf(listOf(0L, 1L, 60L), listOf(3L, 1L, 15L), listOf(3L, 2L, 30L)), m["hedefler"])
        esit(false, m["onay"]); esit("sadece", m["kapsam"])
        esit(h, istekCoz(ProtokolProgram.programGovdesi(h)))
        val b = ProgramIstegi.Bugun(BUGUN, mapOf(2L to 30, 1L to 45), "0123456789abcdef", onay = true)
        esit(setOf("islem", "tarih", "plan", "imza", "onay"), Json.oku(String(ProtokolProgram.programGovdesi(b))).jNesne().keys)
        esit(b, istekCoz(ProtokolProgram.programGovdesi(b)))
        val i = ProgramIstegi.Iptal(BUGUN, "Sınav", "0123456789abcdef")
        esit(setOf("islem", "tarih", "sebep", "imza", "onay"), Json.oku(String(ProtokolProgram.programGovdesi(i))).jNesne().keys)
        esit(i, istekCoz(ProtokolProgram.programGovdesi(i)))
    }

    // ------------------------------------------------------------ sahte PC kuralları (PC ile aynı sıra)
    test("sahte PC: geçmiş hafta, başka gün, izin, eski imza reddedilir; hiçbiri yazmaz") {
        val pc = temelPc()
        val gecen = pc.hafta(PZT.minusWeeks(1))
        esit("gecmis", pc.duzenle(ProgramIstegi.Hafta(gecen.hafta, ProgramKapsami.SADECE, emptyMap(), gecen.imza)).kod)
        val h = pc.hafta()
        esit("gun", pc.duzenle(ProgramIstegi.Bugun(BUGUN.plusDays(1), mapOf(1L to 90), h.imza)).kod)
        esit("degisti", pc.duzenle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), "0000000000000000")).kod)
        val izinsiz = temelPc(izin = false)
        esit("izin_yok", izinsiz.duzenle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), izinsiz.hafta().imza)).kod)
        esit(0, pc.yazmaSayisi + izinsiz.yazmaSayisi)
    }
    test("sahte PC: bugünü düşürmek onay ister, onayla kaydolur") {
        val pc = temelPc()
        val ist = ProgramIstegi.Bugun(BUGUN, mapOf(1L to 30), pc.hafta().imza)
        val s = pc.duzenle(ist)
        dogru(!s.tamam && s.onayGerekli && s.kod == "onay", "onay sorusu")
        esit(0, pc.yazmaSayisi)
        val t = pc.duzenle(ist.onayli())
        dogru(t.tamam, "onaylı kayıt")
        esit(listOf(ProgramKalemi(1, 30)), t.hafta!!.gun(2).plan)
        esit(listOf(ProgramKalemi(1, 60), ProgramKalemi(2, 30)), t.hafta!!.gun(3).plan)   // yalnız bugün
    }
    test("sahte PC: 'bu haftadan itibaren' bugünü düşürmez, sonraki haftaları değiştirir") {
        val pc = temelPc()
        val h = pc.hafta()
        val s = pc.duzenle(gunIstegi(h, h.gun(2), mapOf(1L to 20), GunKapsami.ITIBAREN))
        dogru(s.tamam && s.mesaj!!.startsWith("Bugünün hedefleri düşürülmedi"), "sabitlendi: ${s.mesaj}")
        esit(listOf(ProgramKalemi(1, 60), ProgramKalemi(2, 30)), s.hafta!!.gun(2).plan)
        esit(listOf(ProgramKalemi(1, 20)), pc.hafta(PZT.plusWeeks(1)).gun(2).plan)
        esit(listOf(ProgramKalemi(1, 60), ProgramKalemi(2, 30)), pc.hafta(PZT.minusWeeks(1)).gun(2).plan)   // geçmiş aynı
    }
    test("sahte PC: iptal sebep + onay, ikinci kez yapılamaz") {
        val pc = temelPc()
        val ist = ProgramIstegi.Iptal(BUGUN, "Sınav", pc.hafta().imza)
        val s = pc.duzenle(ist)
        dogru(s.onayGerekli && "geri alınamaz" in s.mesaj!!, "onay metni")
        dogru(pc.duzenle(ist.onayli()).tamam, "iptal")
        dogru(pc.hafta().gun(2).iptal, "gün iptal")
        esit("iptal_yok", pc.duzenle(ProgramIstegi.Iptal(BUGUN, "Sınav", pc.hafta().imza, onay = true)).kod)
    }

    // ------------------------------------------------------------ ProgramModel
    test("model: eşleşme yoksa PC'ye gitmez, nazik metin") { runBlocking {
        val o = ModelOrtami(ilk = BaglantiDurumu.Eslesmemis)
        o.model.yukleBekle(null)
        val e = o.model.ekran.value
        dogru(e.eslesmemis && !e.canli && !e.yukleniyor && e.veri == null, "eşleşmemiş: $e")
        esit(ProgramModel.ESLESMEMIS_METNI, e.durumMetni)
        esit(0, o.ist.alma)
    } }
    test("model: Wi-Fi eşitlemesi kapalıysa PC'ye gitmez") { runBlocking {
        val o = ModelOrtami()
        o.tercih.esitlemeAcikYaz(false)
        o.model.yukleBekle(null)
        esit(ProgramModel.ESITLEME_KAPALI_METNI, o.model.ekran.value.durumMetni); esit(0, o.ist.alma)
    } }
    test("model: canlı yükleme düzenlenebilir; ulaşılamazsa önbellekten düzenlenir, değişiklik sıraya girer") { runBlocking {
        val o = ModelOrtami()
        o.model.yukleBekle(null)
        var e = o.model.ekran.value
        dogru(e.canli && e.duzenlenebilir && e.durumMetni == null && e.veri?.hafta == PZT, "canlı: $e")
        o.depo.programOnbellegiYaz(e.veri!!)
        o.ist.hata = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        o.model.yukleBekle(null)
        e = o.model.ekran.value
        dogru(!e.canli && e.duzenlenebilir && e.veri?.hafta == PZT, "önbellek: $e")
        esit(ProgramModel.ULASILAMIYOR_KAYITLI, e.durumMetni)
        // bağlantısız gönderim PC'ye gitmez: telefonda hemen görünür, sıraya girer
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90, 2L to 30), e.veri!!.imza))
        esit(0, o.ist.yazma)
        esit(ProgramBildirimi.Not(YerelProgram.SAKLANDI), o.model.bildirim.value)
        esit(listOf(ProgramKalemi(1, 90), ProgramKalemi(2, 30)), o.model.ekran.value.veri!!.gun(2).plan)
        esit(1, o.model.ekran.value.bekleyen)
        esit(1, o.depo.programKuyrugu().bekleyen.size)
        dogru(o.depo.programKuyrugu().bekleyen[0].sn > 0, "yapıldığı an saklanır")
        // düşürme: telefonda sorulur, "Devam" ile sıraya girer
        o.model.bildirimOkundu()
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 30), e.veri!!.imza))
        val soru = o.model.bildirim.value as ProgramBildirimi.Onay
        esit(YerelProgram.DUSURME_SORUSU, soru.metin)
        esit(1, o.depo.programKuyrugu().bekleyen.size)
        o.model.gonderBekle(soru.istek)
        esit(2, o.depo.programKuyrugu().bekleyen.size)
        esit(listOf(ProgramKalemi(1, 30)), o.model.ekran.value.veri!!.gun(2).plan)
        // yeniden yükleme (hâlâ bağlantısız): sıradakiler önbelleğin üstünde görünür
        o.model.yukleBekle(null)
        esit(listOf(ProgramKalemi(1, 30)), o.model.ekran.value.veri!!.gun(2).plan)
        esit(0, o.ist.yazma)
        // geçmiş gün / başka günün "yalnız bugün"ü telefonda da reddedilir
        o.model.bildirimOkundu()
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN.minusDays(1), mapOf(1L to 90), e.veri!!.imza))
        dogru(o.model.bildirim.value is ProgramBildirimi.Bilgi, "dünün planı değişmez")
        esit(2, o.depo.programKuyrugu().bekleyen.size)
    } }
    test("model: sırada bekleyen varken bağlanınca yeni değişiklik onların arkasından gider (eskiler ezilmez)") { runBlocking {
        val o = ModelOrtami()
        o.model.yukleBekle(null)
        val h = o.model.ekran.value.veri!!
        o.depo.programKuyruguDegistir { YerelProgram.ekle(it, 7, ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90, 2L to 30), h.imza), 1000) }
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 120, 2L to 30), h.imza))
        esit(2, o.ist.yazma)
        esit(0, o.depo.programKuyrugu().bekleyen.size)
        esit(listOf(ProgramKalemi(1, 120), ProgramKalemi(2, 30)), o.model.ekran.value.veri!!.gun(2).plan)
        esit(ProgramBildirimi.Not(ProgramModel.KAYDEDILDI), o.model.bildirim.value)
        dogru(o.model.ekran.value.canli && !o.model.ekran.value.gonderiliyor, "canlı kalır")
    } }
    test("model: izin kapalı (son görülen hâliyle) bağlantısız da düzenlenmez") { runBlocking {
        val o = ModelOrtami(pc = temelPc(izin = false))
        o.model.yukleBekle(null)
        o.depo.programOnbellegiYaz(o.model.ekran.value.veri!!)
        o.ist.hata = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        o.model.yukleBekle(null)
        dogru(!o.model.ekran.value.duzenlenebilir, "izin yok")
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90, 2L to 30), o.model.ekran.value.veri!!.imza))
        esit(0, o.depo.programKuyrugu().bekleyen.size)
    } }
    test("model: başka hafta; önbellekte yoksa eski hafta gösterilmez") { runBlocking {
        val o = ModelOrtami()
        o.model.yukleBekle(null)
        o.ist.hata = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        o.model.yukleBekle(PZT.plusWeeks(1).plusDays(3))
        val e = o.model.ekran.value
        esit(PZT.plusWeeks(1), e.hafta); esit(null, e.veri); esit(ProgramModel.ULASILAMIYOR_BOS, e.durumMetni)
    } }
    test("model: eski PC (uç yok) nazik metin") { runBlocking {
        val o = ModelOrtami()
        o.ist.hata = AgSonucu.Hata(AgHatasi.GECERSIZ, "bulunamadi")
        o.model.yukleBekle(null)
        esit(ProgramModel.ESKI_PC_METNI, o.model.ekran.value.durumMetni)
    } }
    test("model: düşürme onayı akışı (soru -> Devam -> kaydedildi)") { runBlocking {
        val o = ModelOrtami()
        o.model.yukleBekle(null)
        val h = o.model.ekran.value.veri!!
        o.model.gonderBekle(gunIstegi(h, h.gun(2), mapOf(1L to 30), GunKapsami.YALNIZ_BUGUN))
        val soru = o.model.bildirim.value as ProgramBildirimi.Onay
        dogru(soru.istek.onay, "onaylı istek hazır")
        esit(0, o.ist.pc.yazmaSayisi)
        o.model.bildirimOkundu()
        o.model.gonderBekle(soru.istek)
        esit(ProgramBildirimi.Not(ProgramModel.KAYDEDILDI), o.model.bildirim.value)
        esit(listOf(ProgramKalemi(1, 30)), o.model.ekran.value.veri!!.gun(2).plan)
        esit(1, o.ist.pc.yazmaSayisi)
    } }
    test("model: PC açıklaması (sabitlendi) ve reddi pencerede, iptal iki adımlı") { runBlocking {
        val o = ModelOrtami()
        o.model.yukleBekle(null)
        var h = o.model.ekran.value.veri!!
        o.model.gonderBekle(gunIstegi(h, h.gun(2), mapOf(1L to 20), GunKapsami.ITIBAREN))
        val b = o.model.bildirim.value as ProgramBildirimi.Bilgi
        dogru(b.metin.startsWith("Bugünün hedefleri düşürülmedi"), b.metin)
        // eski imzayla gönderim (arada PC'de değişmiş): PC reddeder, güncel hafta gelir
        o.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), "0000000000000000"))
        esit(ProgramModel.KAYDEDILEMEDI, (o.model.bildirim.value as ProgramBildirimi.Bilgi).baslik)
        h = o.model.ekran.value.veri!!
        o.model.gonderBekle(ProgramIstegi.Iptal(BUGUN, "Sınav", h.imza))
        val soru = o.model.bildirim.value as ProgramBildirimi.Onay
        esit("Bugünü iptal et", soru.tus)
        o.model.gonderBekle(soru.istek)
        esit(ProgramBildirimi.Not(ProgramModel.IPTAL_EDILDI), o.model.bildirim.value)
        dogru(o.model.ekran.value.veri!!.gun(2).iptal, "iptal görünür")
    } }
    test("model: izin kapalı ekranda düzenlenemez; yazma ağ hatasında salt okunura düşer") { runBlocking {
        val o = ModelOrtami(pc = temelPc(izin = false))
        o.model.yukleBekle(null)
        dogru(o.model.ekran.value.canli && !o.model.ekran.value.duzenlenebilir, "izin yok")
        val p = ModelOrtami()
        p.model.yukleBekle(null)
        p.ist.hata = AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        p.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), p.model.ekran.value.veri!!.imza))
        dogru(!p.model.ekran.value.canli, "salt okunur")
        dogru((p.model.bildirim.value as ProgramBildirimi.Bilgi).metin.contains("kaydedilmemiş olabilir"), "belirsiz sonuç açıklanır")
        esit(0, p.depo.programKuyrugu().bekleyen.size)      // düşürme sorusu gerektiren değişiklik sıraya girmez
        // soru gerektirmeyen değişiklik: cevap gelmezse sıraya girer (PC uyguladıysa ikinci kez uygulamaz)
        p.model.bildirimOkundu()
        p.model.gonderBekle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90, 2L to 30), p.model.ekran.value.veri!!.imza))
        esit(ProgramBildirimi.Not(YerelProgram.SAKLANDI), p.model.bildirim.value)
        esit(1, p.depo.programKuyrugu().bekleyen.size)
    } }

    // ------------------------------------------------------------ mühürlü ağ (WifiEsitleme)
    val kok = ByteArray(32).also { SecureRandom().nextBytes(it) }
    fun kur(t: ProgramPcTasiyici): Pair<WifiEsitleme, SahteYerelDepo> {
        val depo = SahteYerelDepo()
        val kasa = BellekKasasi(EsKaydi(kok, PcAdresi("192.168.1.5", 47815), "PC", null))
        return WifiEsitleme(kasa, depo, http = t, bekle = {}) to depo
    }
    test("ağ: program okunur (sorgu mühre dahil), önbelleğe yazılır") { runBlocking {
        val t = ProgramPcTasiyici(kok, temelPc())
        val (ist, depo) = kur(t)
        val r = ist.programAl(PZT.plusWeeks(1)) as AgSonucu.Basarili
        esit(PZT.plusWeeks(1), r.deger.hafta)
        dogru(r.deger.alindi != null, "alındı zamanı")
        esit(listOf("GET" to "/v2/program?hafta=2026-12-14"), t.istekler)
        esit(r.deger, depo.programOnbellegi(PZT.plusWeeks(1)))
        val bu = ist.programAl(null) as AgSonucu.Basarili
        esit(PZT, bu.deger.hafta); esit("/v2/program", t.istekler.last().second)
    } }
    test("ağ: yazma gövdesi PC'de aynı isteğe çözülür; sonuç haftası önbelleğe") { runBlocking {
        val pc = temelPc()
        val t = ProgramPcTasiyici(kok, pc)
        val (ist, depo) = kur(t)
        val h = (ist.programAl(null) as AgSonucu.Basarili).deger
        val s = (ist.programDuzenle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90, 2L to 30), h.imza)) as AgSonucu.Basarili).deger
        dogru(s.tamam, "kaydedildi")
        esit(listOf(ProgramKalemi(1, 90), ProgramKalemi(2, 30)), depo.programOnbellegi(PZT)!!.gun(2).plan)
        esit(1, pc.yazmaSayisi)
    } }
    test("ağ: yazma meşgul/ulaşılamazsa YENİDEN GÖNDERİLMEZ; okuma bir kez yeniden dener") { runBlocking {
        val t = ProgramPcTasiyici(kok, temelPc())
        val (ist, _) = kur(t)
        val h = (ist.programAl(null) as AgSonucu.Basarili).deger
        t.istekler.clear(); t.durumZorla = 503
        esit(AgHatasi.MESGUL, (ist.programDuzenle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), h.imza)) as AgSonucu.Hata).tur)
        esit(1, t.istekler.count { it.first == "POST" })
        t.istekler.clear()
        esit(AgHatasi.MESGUL, (ist.programAl(null) as AgSonucu.Hata).tur)
        esit(2, t.istekler.size)
        t.durumZorla = null; t.kapali = true; t.istekler.clear()
        esit(AgHatasi.ULASILAMIYOR, (ist.programDuzenle(ProgramIstegi.Bugun(BUGUN, mapOf(1L to 90), h.imza)) as AgSonucu.Hata).tur)
    } }
    test("ağ: uç yoksa (eski PC) GECERSIZ/bulunamadi; eşitleme kapalıysa istek yok") { runBlocking {
        val t = ProgramPcTasiyici(kok, temelPc()).also { it.ucYok = true }
        val (ist, depo) = kur(t)
        val r = ist.programAl(null) as AgSonucu.Hata
        esit(AgHatasi.GECERSIZ, r.tur); esit("bulunamadi", r.ayrinti)
        esit(null, depo.programOnbellegi(PZT))
        depo.esitlemeAcikYaz(false); t.istekler.clear()
        dogru(ist.programAl(null) is AgSonucu.Hata, "kapalı")
        esit(0, t.istekler.size)
    } }
}
