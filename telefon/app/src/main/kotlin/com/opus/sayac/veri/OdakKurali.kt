package com.opus.sayac.veri

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset

/*
 * Aşama 3, fikir 3: "Engel penceresi = ders başlangıcı" (SOZLESME-KOD "Saatli engel", "Planlı saatler"). Saf Kotlin
 * (Android'siz, birim testli: test/.../asama3/A3Testleri.kt). Android tarafı ui/bildirim/OdakBaslangici.kt,
 * Program sekmesindeki anahtar ui/program/EngelSaatiAnahtari.kt.
 *
 * Zamanlar epoch saniyedir ve takvimin güvenli saatiyle (EngelDenetleyici.guvenliSimdi) okunur: telefon saatini
 * değiştirmek sorunun zamanını kaydırmaz. Gün / dakika takvimin sabit ofsetiyle (TakvimKurali) hesaplanır.
 *
 * "Yeni odak başlangıcı": önceki [OdakKurali.ONCE_DK] dakikada hiçbir pencerenin açık olmadığı pencere başı. Böylece
 * gece yarısını aşan pencerenin 00:00 devamı (takvimde ayrı gün penceresi) ve art arda gelen pencereler (araları
 * 10 dk'dan kısa) ikinci kez sorulmaz.
 */
object OdakKurali {
    /** Soru pencere başından bu kadar önce (yaklaşık; kesin alarm yok, bkz. [ALARM_ONCE_DK]). */
    const val ONCE_DK = 10L
    /** Alarm pencere başından bu kadar önceye kurulur; Android'in en kısa alarm penceresi (10 dk) ile soru
     *  başlangıçtan 15–5 dk önce (ortalama ~10 dk) gelir. */
    const val ALARM_ONCE_DK = 15L
    /** Alarm penceresi (Android 12+ inexact alarmda en kısa pencere). */
    const val PENCERE_DK = 10L
    /** Alarm biraz erken gelirse de sorulur. */
    const val ERKEN_PAY_DK = 1L
    /** "17:15'te sor": pencere başından bu kadar sonra bir kez daha. */
    const val ERTELE_DK = 15L
    /** İkinci soru en geç bu kadar gecikmeyle gösterilir (Doze); daha geç olursa atlanır. */
    const val IKINCI_GEC_DK = 15L
    /** Planlı ders hatırlatmasıyla çakışma: başlangıçlar arasında en çok bu kadar fark varsa yalnız biri gösterilir. */
    const val CAKISMA_DK = 15L
    /** Sıradaki başlangıç en çok bu kadar ileride aranır (takvim haftalıktır). */
    const val UFUK_SN = 8 * TakvimKurali.GUN_SN
    private const val DK = 60L

    // ---------------------------------------------------------------- sıradaki pencere başlangıcı
    /** [basSn]'den önceki [ONCE_DK] dakikada (ve hemen bir saniye önce) hiçbir pencere açık değil mi? */
    fun yeniBaslangicMi(c: TakvimCizelgesi?, basSn: Long): Boolean =
        (listOf(1L) + (1..ONCE_DK).map { it * DK }).none { TakvimKurali.aktif(c, basSn - it) != null }

    /** [an]dan SONRA başlayan ilk yeni odak başlangıcı (pencere) | null. */
    fun siradakiBaslangic(c: TakvimCizelgesi?, an: Long): AktifPencere? {
        c ?: return null
        var imlec = an
        repeat(64) {
            val kalan = an + UFUK_SN - imlec
            if (kalan <= 0) return null
            val s = TakvimKurali.siradaki(c, imlec, kalan) ?: return null
            if (yeniBaslangicMi(c, s.basSn)) return s
            imlec = s.basSn
        }
        return null
    }

    /**
     * Saklanan "son sorulan başlangıç" en çok [ALARM_ONCE_DK] + [ERKEN_PAY_DK] dk ileridedir. Bir günden çok ilerideyse
     * (bozuk tercih, saat tabanı değişti) yok sayılır; yoksa o güne dek hiç sorulmazdı.
     */
    fun gecerliSon(son: Long?, an: Long): Long? = son?.takeIf { it <= an + TakvimKurali.GUN_SN }

    /** Sorulacak sıradaki pencere: başlangıcı [an]dan ve [son]dan sonra (aynı pencere iki kez sorulmaz). */
    fun siradakiSoru(c: TakvimCizelgesi?, an: Long, son: Long?): AktifPencere? =
        siradakiBaslangic(c, maxOf(an, gecerliSon(son, an) ?: an))

    /** Bir pencerenin sorusunun alarm anı (en erken [an]). */
    fun soruTetigi(p: AktifPencere, an: Long): Long = maxOf(an, p.basSn - ALARM_ONCE_DK * DK)

    /**
     * Alarm geldiğinde şimdi sorulacak pencere: başlangıca en çok [ALARM_ONCE_DK] + [ERKEN_PAY_DK] dk kalmış ve henüz
     * başlamamış (başladıysa sorulmaz). Erken gelen alarmda null (yeniden kurulur).
     */
    fun simdiSorulacak(c: TakvimCizelgesi?, an: Long, son: Long?): AktifPencere? =
        siradakiSoru(c, an, son)?.takeIf { an >= it.basSn - (ALARM_ONCE_DK + ERKEN_PAY_DK) * DK }

    // ---------------------------------------------------------------- erteleme ("17:15'te sor")
    /** İkinci sorunun anı: pencere başı + [ERTELE_DK]. */
    fun ertelemeAni(basSn: Long): Long = basSn + ERTELE_DK * DK

    /** Bekleyen erteleme hâlâ geçerli mi (süresi geçmemiş, saklanan değer makul). */
    fun ertelemeGecerli(ertelenen: Long?, an: Long): Long? = ertelenen?.takeIf {
        it <= an + TakvimKurali.GUN_SN && an < ertelemeAni(it) + IKINCI_GEC_DK * DK
    }

    enum class IkinciSoru { BEKLE, GOSTER, SIL }

    /**
     * Ertelenen pencere için alarm geldi: [IkinciSoru.GOSTER] (zamanı geldi, pencere sürüyor), [IkinciSoru.BEKLE]
     * (erken) ya da [IkinciSoru.SIL] (süresi geçti / pencere bitti / bozuk). Ertelenen yoksa null. Ders sürüyorsa
     * çağıran göstermez ama yine siler (ikinci soru bir kez).
     */
    fun ikinciSoru(c: TakvimCizelgesi?, an: Long, ertelenen: Long?): IkinciSoru? {
        val e = ertelenen ?: return null
        if (ertelemeGecerli(e, an) == null) return IkinciSoru.SIL
        if (an < ertelemeAni(e) - ERKEN_PAY_DK * DK) return IkinciSoru.BEKLE
        // Aynı odak süresi sürüyor mu: şimdiki pencere ertelenenle başladı ya da onun devamı (gece yarısı / kısa ara).
        // Arada biten ve sonra yeni başlayan pencere kendi sorusunu alır; ikinci soru düşer.
        val a = TakvimKurali.aktif(c, an) ?: return IkinciSoru.SIL
        return if (a.basSn <= e || !yeniBaslangicMi(c, a.basSn)) IkinciSoru.GOSTER else IkinciSoru.SIL
    }

    /**
     * Alarm geldiğinde ne yapılacağı: gösterilecek ilk soru ([soru]) ve ikinci soru ([ikinci]; `basSn` ertelenen
     * pencerenin başı), sonra saklanacak [son] ve [ertelenen] (null: silinir).
     */
    data class AlarmKarari(val soru: AktifPencere?, val ikinci: AktifPencere?, val son: Long?, val ertelenen: Long?)

    /**
     * Ders sürüyorsa ([dersSuruyor]) hiçbir şey gösterilmez ama zamanı gelen soru "soruldu" sayılır ve erteleme düşer:
     * ders bitince aynı pencere yeniden sorulmaz.
     */
    fun alarmKarari(c: TakvimCizelgesi?, an: Long, son: Long?, ertelenen: Long?, dersSuruyor: Boolean): AlarmKarari {
        var e = ertelenen
        var ikinci: AktifPencere? = null
        if (ertelenen != null) when (ikinciSoru(c, an, ertelenen)) {
            IkinciSoru.GOSTER -> {
                e = null
                val a = TakvimKurali.aktif(c, an)
                if (!dersSuruyor && a != null) ikinci = a.copy(basSn = ertelenen)
            }
            IkinciSoru.SIL -> e = null
            IkinciSoru.BEKLE, null -> Unit
        }
        val p = simdiSorulacak(c, an, son)
        return AlarmKarari(p?.takeIf { !dersSuruyor }, ikinci, p?.basSn ?: son, e)
    }

    /** Bir sonraki alarm anı: sıradaki sorunun ve bekleyen ertelemenin erkeni | null (hiçbiri yok). */
    fun sonrakiTetik(c: TakvimCizelgesi?, an: Long, son: Long?, ertelenen: Long?): Long? {
        val a = siradakiSoru(c, an, son)?.let { soruTetigi(it, an) }
        val b = ertelemeGecerli(ertelenen, an)?.let { maxOf(an, ertelemeAni(it)) }
        return listOfNotNull(a, b).minOrNull()
    }

    // ---------------------------------------------------------------- ders seçimi
    /** Planlı bir blok, epoch sn aralığıyla. */
    data class PlanAraligi(val dersId: Long, val basSn: Long, val bitSn: Long)

    /**
     * Sorudaki ders: (1) pencere başında süren planlı blok, (2) yoksa başlangıcı pencere başına en çok [CAKISMA_DK]
     * uzak en yakın blok, (3) yoksa son seçilen ders, (4) yoksa null ("Bir ders ile 5 dk?"). Yalnız telefonun ders
     * listesindeki ([mevcut]) dersler seçilir.
     */
    fun dersSec(bloklar: List<PlanAraligi>, basSn: Long, sonSecilen: Long?, mevcut: Set<Long>): Long? {
        val l = bloklar.filter { it.dersId in mevcut && it.bitSn > it.basSn }
        l.filter { it.basSn <= basSn && basSn < it.bitSn }.minByOrNull { it.basSn }?.let { return it.dersId }
        l.filter { Math.abs(it.basSn - basSn) <= CAKISMA_DK * DK }
            .minWithOrNull(compareBy({ Math.abs(it.basSn - basSn) }, { it.basSn }))?.let { return it.dersId }
        return sonSecilen?.takeIf { it in mevcut }
    }

    // ---------------------------------------------------------------- planlı hatırlatmayla çakışma
    /**
     * Planlı ders hatırlatması ([blokBasSn] bloğu için) gösterilmesin mi? Başlangıcı bloğa en çok [CAKISMA_DK] uzak
     * bir yeni odak başlangıcı varsa evet: o pencerenin sorusu bloğun dersini zaten sorar (ve "Başla" + erteleme
     * içerir), iki bildirim üst üste gelmez. Odak sorusu önce gelir (pencere başından 15–5 dk önce); yalnız çakışan
     * blokta planlı hatırlatma susar, diğer bloklarda aynen gelir.
     */
    fun planliyiKapsar(c: TakvimCizelgesi?, blokBasSn: Long): Boolean {
        val p = siradakiBaslangic(c, blokBasSn - CAKISMA_DK * DK - 1) ?: return false
        return Math.abs(p.basSn - blokBasSn) <= CAKISMA_DK * DK
    }

    // ---------------------------------------------------------------- metinler
    /** "17:00'de odak saati başlıyor." */
    fun baslik(p: AktifPencere): String = "${TakvimKurali.saatte(p.pencere.bas)} odak saati başlıyor."

    /** İkinci soru: "Odak saati 17:00'de başladı." */
    fun ikinciBaslik(p: AktifPencere): String = "Odak saati ${TakvimKurali.saatte(p.pencere.bas)} başladı."

    /** "Kimya ile 5 dk?" / "Bir ders ile 5 dk?" */
    fun soru(dersAdi: String?): String = "${dersAdi?.takeIf { it.isNotBlank() } ?: "Bir ders"} ile 5 dk?"

    /** Tam cümle (prototip): "17:00'de odak saati başlıyor. Kimya ile 5 dk?" */
    fun metin(p: AktifPencere, dersAdi: String?): String = "${baslik(p)} ${soru(dersAdi)}"

    /** Erteleme tuşu: "17:15'te sor" (gece yarısını aşarsa "00:05'te sor"). */
    fun ertelemeTusu(p: AktifPencere): String =
        "${TakvimKurali.saatte(((p.pencere.bas + ERTELE_DK.toInt()) % 1440))} sor"
}

/**
 * Program sekmesi: planlı bloğu "engel saati de yap" anahtarı (fikir 3). Blok haftalık saatli engel penceresine
 * çevrilir (planlı saatler de "her hafta o gün" geçerlidir). Açmak sıkılaştırmadır (hemen); kapatmak pencereyi
 * kaldırmaktır (gevşetme: PC yarından itibaren uygular).
 */
object EngelSaatiKurali {
    /** [tarih] gününün bloğu, haftalık pencere olarak (0 = Pazartesi). */
    fun pencere(tarih: LocalDate, b: PlanliBlok): TakvimPenceresi =
        TakvimPenceresi(tarih.dayOfWeek.value - 1, b.bas.toSecondOfDay() / 60, b.bit.toSecondOfDay() / 60)

    /** Anahtarın hâli. [etkin] değilse [not] nedenini söyler; [bekleyenAn]: kaldırma bekliyor (amber rozet + Vazgeç). */
    data class Hal(val acik: Boolean, val etkin: Boolean, val not: String?, val bekleyenAn: Long?)

    const val NOT_CEVRIMDISI = "Kaldırmak için bilgisayarla aynı Wi-Fi'da ol."
    const val NOT_TAKVIM_YOK = "Bilgisayardan engel saatleri henüz gelmedi; eşitlenince açabilirsin."
    const val NOT_KALDIRMA_IZNI = "Kaldırmak için bilgisayarda program düzenleme iznini açabilir ya da bilgisayardan kaldırabilirsin."
    const val NOT_KISA = "Engel saati en az ${TakvimKurali.EN_KISA_DK} dakika olmalı."
    const val NOT_GECMIS = "Geçmiş günlerin saatleri değiştirilemez."
    const val NOT_PARCA = "Bu saat daha geniş bir engel saatinin parçası; Engel sekmesinden düzenleyebilirsin."
    const val NOT_YEREL = "Telefonda eklendi, hemen geçerli. İlk 5 dakikada Engel sekmesinden kaldırabilirsin; sonra bilgisayara da geçer."

    /**
     * [c]: telefondaki takvim (null: PC'den hiç gelmedi); [an]: güvenli saat; [canli]: PC'ye şu an ulaşılıyor;
     * [yerel]: telefondan eklenip PC'ye henüz ulaşmamış saatler (veri/YerelTakvim.kt). Eklemek (sıkılaştırma) her eşli
     * telefona açıktır, bağlantısız da (telefonda hemen geçerli, sonra PC'ye ekleme olarak gider). Kaldırmak yalnız
     * PC'ye ulaşılırken ve gevşetme izniyle (`gevsetmeIzni` = PC program yazma izni). Son söz PC'nindir.
     */
    fun hal(
        c: TakvimCizelgesi?, p: TakvimPenceresi, an: Long, canli: Boolean, gecmis: Boolean,
        yerel: List<TakvimPenceresi> = emptyList(),
    ): Hal {
        val istenen = TakvimKurali.normallestir(TakvimKurali.istenen(c))
        val pcAcik = c != null && TakvimKurali.kapsar(istenen, listOf(p))
        val acik = pcAcik || (yerel.isNotEmpty() && TakvimKurali.kapsar(TakvimKurali.normallestir(istenen + yerel), listOf(p)))
        val etkinKapsar = c != null && TakvimKurali.kapsar(TakvimKurali.normallestir(TakvimKurali.etkin(c.surumler, an)), listOf(p))
        val bekleyen = if (!acik && etkinKapsar) TakvimKurali.bekleyenAni(c, an) else null
        val not = when {
            gecmis -> NOT_GECMIS
            acik && !pcAcik -> NOT_YEREL
            c == null && canli -> NOT_TAKVIM_YOK
            acik && !canli -> NOT_CEVRIMDISI
            acik && !c!!.gevsetmeIzni -> NOT_KALDIRMA_IZNI
            acik && cikar(istenen, p) == null -> NOT_PARCA
            !acik && p.bit - p.bas < TakvimKurali.EN_KISA_DK -> NOT_KISA
            else -> null
        }
        return Hal(acik, not == null, not, bekleyen)
    }

    /** Açınca istenecek takvim. */
    fun ekle(istenen: List<TakvimPenceresi>, p: TakvimPenceresi): List<TakvimPenceresi> =
        TakvimKurali.ekle(istenen, listOf(p.gun), p.bas, p.bit)

    /**
     * Kapatınca istenecek takvim: [p] aralığı o günün pencerelerinden çıkarılır (daha geniş pencere bölünür). Kalan bir
     * parça [TakvimKurali.EN_KISA_DK]'dan kısa kalırsa null (kullanıcı istemediği bir saati de kaybetmesin).
     */
    fun cikar(istenen: List<TakvimPenceresi>, p: TakvimPenceresi): List<TakvimPenceresi>? {
        val sonuc = mutableListOf<TakvimPenceresi>()
        for (x in TakvimKurali.normallestir(istenen)) {
            if (x.gun != p.gun || x.bit <= p.bas || p.bit <= x.bas) { sonuc += x; continue }
            for (parca in listOf(TakvimPenceresi(x.gun, x.bas, p.bas), TakvimPenceresi(x.gun, p.bit, x.bit))) {
                if (parca.bit <= parca.bas) continue
                if (parca.bit - parca.bas < TakvimKurali.EN_KISA_DK) return null
                sonuc += parca
            }
        }
        return TakvimKurali.normallestir(sonuc)
    }

    /** Amber rozet: "Yarın 00:00'da geçerli" (ya da "Öbür gün …", "14 Aralık 00:00'da geçerli"). */
    fun rozet(gecerli: Long, an: Long, ofsetDk: Int): String {
        val ofset = ofsetDk * 60L
        return when (TakvimKurali.gunIndeksi(gecerli, ofset) - TakvimKurali.gunIndeksi(an, ofset)) {
            0L, 1L -> "Yarın 00:00'da geçerli"
            2L -> "Öbür gün 00:00'da geçerli"
            else -> {
                val t = Instant.ofEpochSecond(gecerli).atOffset(ZoneOffset.ofTotalSeconds(ofset.toInt()))
                "${t.dayOfMonth} ${AYLAR[t.monthValue - 1]} 00:00'da geçerli"
            }
        }
    }

    private val AYLAR = listOf("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül",
        "Ekim", "Kasım", "Aralık")
}
