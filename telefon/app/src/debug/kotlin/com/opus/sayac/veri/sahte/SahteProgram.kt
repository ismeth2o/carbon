package com.opus.sayac.veri.sahte

import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.PlanliSaatKurallari
import com.opus.sayac.veri.ProgramDersi
import com.opus.sayac.veri.ProgramGunu
import com.opus.sayac.veri.ProgramHaftasi
import com.opus.sayac.veri.ProgramIstegi
import com.opus.sayac.veri.ProgramKalemi
import com.opus.sayac.veri.ProgramKapsami
import com.opus.sayac.veri.ProgramKurallari
import com.opus.sayac.veri.ProgramSonucu
import com.opus.sayac.veri.SaatKurallari
import java.time.LocalDate
import java.util.TreeMap

/*
 * Bellekte sahte "PC programı": gösterim (debug) ve birim testleri için. PC'nin services/program_uzak.py kurallarını
 * sadeleştirerek taklit eder (geçmiş hafta, yalnız bugün, bugünü düşürme onayı, "bu haftadan itibaren" bugünü
 * sabitler, iptal sebep + onay, 24 saat, imza). Ağ ve kalıcılık yok.
 */
class SahteProgramPc(
    var bugun: LocalDate,
    val dersler: List<ProgramDersi>,
    /** Her haftada tekrarlanan şablon {(gün, ders): dk}. */
    sablon: Map<Pair<Int, Long>, Int> = emptyMap(),
    var izin: Boolean = true,
    /** false: eski PC (planlı saat yok; `saat_kurallari` gönderilmez). */
    val saatDestegi: Boolean = true,
) {
    /** Geçerlilik başı (Pazartesi) -> şablon sürümü (PC program_sablon gibi; eski sürümler değişmez). */
    private val sablonlar = TreeMap<LocalDate, Map<Pair<Int, Long>, Int>>().apply { put(LocalDate.MIN, sablon) }
    private val istisnalar = mutableMapOf<LocalDate, Map<Long, Int>>()
    private val iptaller = mutableMapOf<LocalDate, String>()
    val sebepler = listOf("Hastalık", "Sınav", "Plan değişti", "Diğer")
    var yazmaSayisi = 0
        private set
    /** Gün (0-6) -> geçerlilik başı -> bloklar (PC planli_saat sürümleri gibi). */
    private val saatSurumleri = mutableMapOf<Int, TreeMap<LocalDate, List<PlanliBlok>>>()
    /** Yapılan çalışma {gün: {ders: dk}} (yalnız bugün ve geçmiş gönderilir). */
    val yapilan = mutableMapOf<LocalDate, Map<Long, Int>>()

    fun gunSaatleri(t: LocalDate): List<PlanliBlok> =
        (saatSurumleri[t.dayOfWeek.value - 1]?.floorEntry(t)?.value ?: emptyList()).filter { b -> dersler.any { it.id == b.dersId } }

    /** Testte doğrudan blok yazar ([t] gününden itibaren). */
    fun saatleriYaz(t: LocalDate, bloklar: List<PlanliBlok>) {
        saatSurumleri.getOrPut(t.dayOfWeek.value - 1) { TreeMap() }[t] = PlanliSaatKurallari.sirala(bloklar)
    }

    private fun gunPlani(t: LocalDate): Map<Long, Int> = istisnalar[t] ?: run {
        val s = sablonlar.floorEntry(t)?.value ?: emptyMap()
        s.filterKeys { it.first == t.dayOfWeek.value - 1 }.mapKeys { it.key.second }
    }.filterValues { it > 0 }.filterKeys { k -> dersler.any { it.id == k } }

    fun hafta(gun: LocalDate? = null): ProgramHaftasi {
        val bu = ProgramKurallari.pazartesi(bugun)
        val h = ProgramKurallari.pazartesi(gun ?: bugun)
        val gunler = (0..6).map { i ->
            val t = h.plusDays(i.toLong())
            ProgramGunu(t, i, ProgramKurallari.GUN_ADLARI[i],
                gunPlani(t).entries.sortedBy { e -> dersler.indexOfFirst { it.id == e.key } }.map { ProgramKalemi(it.key, it.value) },
                t in iptaller, iptaller[t], t.isBefore(bugun), t == bugun,
                saatler = if (saatDestegi) gunSaatleri(t) else emptyList(),
                yapilan = if (saatDestegi && !t.isAfter(bugun)) yapilan[t] ?: emptyMap() else null)
        }
        val bugunG = gunler.firstOrNull { it.bugun }
        return ProgramHaftasi(
            hafta = h, bugun = bugun, dersler = dersler, gunler = gunler,
            duzenlenebilir = !h.isBefore(bu) && dersler.isNotEmpty(),
            bugunDuzenlenebilir = h == bu && dersler.isNotEmpty(),
            bugunIptalEdilebilir = bugunG != null && bugunG.plan.isNotEmpty() && !bugunG.iptal,
            duzenlemeIzni = izin,
            not = if (h.isBefore(bu)) "Geçmiş haftalar değiştirilemez." else if (dersler.isEmpty()) "Önce ders ekle." else null,
            kapsamlar = ProgramKapsami.entries.toList(), iptalSebepleri = sebepler,
            gunlukAzamiDk = ProgramKurallari.GUNLUK_AZAMI_DK, imza = imza(h),
            saatKurallari = if (saatDestegi) SaatKurallari() else null,
        )
    }

    private fun imza(h: LocalDate): String {
        val ozet = (0..6).map { i ->
            val t = h.plusDays(i.toLong()); gunPlani(t).toSortedMap().toString() + (t in iptaller) + gunSaatleri(t)
        }
        return String.format(java.util.Locale.ROOT, "%016x", (ozet.joinToString("|") + bugun).hashCode().toLong() and 0xffffffffL)
    }

    private fun red(kod: String, mesaj: String, onay: Boolean = false, h: LocalDate = bugun) =
        ProgramSonucu(false, kod, mesaj, onay, hafta(h))

    fun duzenle(istek: ProgramIstegi): ProgramSonucu {
        val bu = ProgramKurallari.pazartesi(bugun)
        val h = (istek as? ProgramIstegi.Hafta)?.hafta
            ?: (istek as? ProgramIstegi.Saat)?.let { ProgramKurallari.pazartesi(it.tarih) } ?: bu
        if (!izin) return red("izin_yok", "Programı telefondan düzenleme izni kapalı.", h = h)
        when (istek) {
            is ProgramIstegi.Hafta -> if (h.isBefore(bu)) return red("gecmis", "Geçmiş haftalar değiştirilemez.", h = h)
            is ProgramIstegi.Bugun -> if (istek.tarih != bugun) return red("gun", "Telefondan yalnızca bugünün planı ayrıca düzenlenebilir.")
            is ProgramIstegi.Iptal -> if (istek.tarih != bugun) return red("gun", "Yalnızca bugün iptal edilebilir.")
            is ProgramIstegi.Saat -> {
                if (!saatDestegi) return red("desteklenmiyor", "Bu bilgisayardaki Carbon planlı saatleri henüz desteklemiyor.", h = h)
                if (istek.tarih.isBefore(bugun)) return red("gecmis", "Geçmiş günlerin saatleri değiştirilemez.", h = h)
            }
        }
        if (istek.imza != imza(h)) return red("degisti", "Program bu arada bilgisayarda değişmiş; güncel hâli yüklendi.", h = h)
        val gun = bugun.dayOfWeek.value - 1
        when (istek) {
            is ProgramIstegi.Hafta -> {
                ProgramKurallari.planHatasi(istek.hedefler)?.let { return red("plan", it, h = h) }
                val suanki = h == bu
                if (istek.kapsam == ProgramKapsami.ITIBAREN) {
                    val eski = gunPlani(bugun)
                    sablonlar[h] = istek.hedefler
                    var mesaj = "Program kaydedildi."
                    if (suanki && bugun !in istisnalar && ProgramKurallari.dusuruyorMu(eski, gunPlani(bugun))) {
                        istisnalar[bugun] = eski
                        mesaj = "Bugünün hedefleri düşürülmedi; yeni plan yarından itibaren geçerli."
                    }
                    yazmaSayisi++
                    return ProgramSonucu(true, null, mesaj, false, hafta(h))
                }
                val yeniBugun = istek.hedefler.filterKeys { it.first == gun }.mapKeys { it.key.second }.filterValues { it > 0 }
                if (suanki && ProgramKurallari.dusuruyorMu(gunPlani(bugun), yeniBugun) && !istek.onay) {
                    return red("onay", DUSURME, onay = true, h = h)
                }
                val bas = if (suanki) bugun else h
                for (i in 0..6) {
                    val t = h.plusDays(i.toLong())
                    if (t.isBefore(bas)) continue
                    istisnalar[t] = istek.hedefler.filterKeys { it.first == i }.mapKeys { it.key.second }.filterValues { it > 0 }
                }
            }
            is ProgramIstegi.Bugun -> {
                val yeni = istek.plan.filterValues { it > 0 }
                ProgramKurallari.planHatasi(yeni.mapKeys { 0 to it.key })?.let { return red("plan", it) }
                if (ProgramKurallari.dusuruyorMu(gunPlani(bugun), yeni) && !istek.onay) return red("onay", DUSURME, onay = true)
                istisnalar[bugun] = yeni
            }
            is ProgramIstegi.Iptal -> {
                if (bugun in iptaller || gunPlani(bugun).isEmpty()) return red("iptal_yok", "Bugün için iptal edilecek bir program yok.")
                if (istek.sebep !in sebepler) return red("gecersiz", "Geçersiz iptal sebebi.")
                if (!istek.onay) {
                    return red("onay", "Bugün iptal edilecek ve mola kilidi açılacak.\nSebep: ${istek.sebep}\nBu kayıt geri alınamaz.", onay = true)
                }
                iptaller[bugun] = istek.sebep
                yazmaSayisi++
                return ProgramSonucu(true, null, "Bugün iptal edildi.", false, hafta(h))
            }
            is ProgramIstegi.Saat -> {
                PlanliSaatKurallari.hata(istek.bloklar)?.let { return red("saat", it, h = h) }
                saatleriYaz(istek.tarih, istek.bloklar)
                yazmaSayisi++
                return ProgramSonucu(true, null, "Saatler kaydedildi.", false, hafta(h))
            }
        }
        yazmaSayisi++
        return ProgramSonucu(true, null, "Program kaydedildi.", false, hafta(h))
    }

    companion object {
        const val DUSURME = "Bugünün hedeflerini düşürüyorsun. Bu değişiklik kaydedilir ve mola kilidini açabilir. Devam edilsin mi?"

        /** Gösterim verisi: hafta içi Matematik/Fizik/Kimya, hafta sonu hafif. */
        fun gosterim(bugun: LocalDate, dersler: List<ProgramDersi>): SahteProgramPc {
            val s = mutableMapOf<Pair<Int, Long>, Int>()
            val id = dersler.map { it.id }
            for (g in 0..4) {
                id.getOrNull(0)?.let { s[g to it] = 45 }
                id.getOrNull(1)?.let { s[g to it] = if (g % 2 == 0) 50 else 30 }
                id.getOrNull(2)?.let { s[g to it] = if (g % 2 == 1) 50 else 25 }
            }
            id.getOrNull(3)?.let { s[5 to it] = 40 }
            id.getOrNull(4)?.let { s[6 to it] = 30 }
            return SahteProgramPc(bugun, dersler, s)
        }
    }
}
