package com.opus.sayac.ui.ana

import com.opus.sayac.veri.SurecKapanisi
import java.time.OffsetDateTime

/*
 * Ders sürerken telefon yeniden başlatıldıysa açık aralığın nerede kapanacağı (saf Kotlin, birim testli).
 *
 * KURAL (sürecin kapanış anında canlı olup olmamasından BAĞIMSIZ; SAATLER.md "Yeniden başlatma"): açık aralık bu
 * açılışın ağ saatiyle doğrulanmış başlangıç anına dek sayılır, en çok [YENIDEN_BASLATMA_EN_COK_MS] ve en çok şimdi.
 * Yani telefonun kapalı kaldığı süre (en çok 6 saat) çalışma sayılır; sayaç o anda duraklar, Ana sayfada yumuşak not
 * çıkar, kullanıcı Devam'a basar. Dersi bitirmek isteyen telefonu kapatmadan önce Duraklat / Durdur'a basar.
 *
 * Neden tek kural: eskiden süreç kapanışı gördüyse (ACTION_SHUTDOWN) aralık kapanış anında kesiliyor, süreç daha önce
 * öldüyse (Xiaomi'de sık) açılış anına dek sayılıyordu. Kullanıcı için ikisi aynı olaydı ("dersi başlattım, telefonu
 * kapattım"), sonuç MIUI'nin süreci o an öldürmüş olup olmamasına bağlıydı. Kapanış anı yalnız süreç canlıyken bilinir,
 * süreç ölmüşse bilinmez; iki durumda da bilinen tek an doğrulanmış açılış anıdır. Aynı açılışta süreç ölümü de sayacı
 * durdurmaz: kural onunla da tutarlı.
 *
 * Saat oynatma koruması: açılış anı yalnız ağ saati sayaç saatiyle [ACILIS_UYUSMA_MS] içinde uyuşursa güvenilir
 * ([guvenilirAcilisAni]); kazanç üstten sınırlı. Ağ saati yokken karar ERTELENİR ([acilisKarariErtelenmeli]); ağ saati
 * hiç gelmezse cihaz saatinden tahmin edilen an daha küçük sınırla ([YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS]) kullanılır,
 * tahmin de yoksa sıkı kural: önceki açılışın son görülen anı. (Telefon saati ileri alınıp yeniden başlatılınca açık
 * aralık şişemez: 11 dk gerçek çalışma 311 dk olamaz.)
 *
 * Kapanış anı, kullanıcı kapanışı gibi [kapanisKarari]'na sözde bir kayıt olarak girer; aynı kurallar geçerli (açık
 * aralıktan önceki an yok sayılır, şimdiden çok ilerideyse aralık sayılmaz, mola kendiliğinden bittiyse dokunulmaz).
 * Duvar çerçevesine çevrilerek ([duvarFarkiMs]) eklenir, kapanisKarari onu geri çevirir. Bu sözde kayıt işlenen kapanış
 * kaydına yazılmaz (yalnız Android'in kapanışları orada tutulur); tek seferlik olması AnaModel'in kararı uyguladıktan
 * sonra önceki açılış kaydını sildirmesiyledir (EngelDenetleyici.oncekiAcilisIslendi).
 */
/** Yeniden başlatmada önceki açılışın son anından sonra, doğrulanmış açılış anına dek en çok bu kadar süre sayılır. */
const val YENIDEN_BASLATMA_EN_COK_MS = 6 * 3_600_000L

/**
 * Açılış anı ağ saatiyle doğrulanamadan (karar ertelendi, ağ saati hiç gelmedi) verilen kararda sayılabilecek en çok
 * süre. Açılış anı yalnız cihazın kendi saatinden (gerçek zamanlı saat yonga) tahmin edilir; saat oynatmaya karşı
 * güvence daha zayıf olduğundan sınır doğrulanmış kuraldan ([YENIDEN_BASLATMA_EN_COK_MS]) küçük.
 */
const val YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS = 2 * 3_600_000L

/**
 * Telefon yeniden başlatıldı ve açılış anı henüz ağ saatiyle doğrulanamıyor: karar ERTELENİR (önceki açılış kaydı
 * silinmez, sayaç kayıttaki hâliyle sürer). Karar ağ saati gelince verilir; ekranı kapalı geçen gerçek çalışma,
 * ağ saati gelmeden sıkı kuralla silinmez.
 */
fun acilisKarariErtelenmeli(oncekiVar: Boolean, guvenilirAcilisMs: Long?): Boolean =
    oncekiVar && guvenilirAcilisMs == null

/** Ağ saati ile sayaç saati en çok bu kadar ayrıksa açılış anı güvenilir sayılır (GuvenliSaat.UYUSMA_MS ile aynı). */
const val ACILIS_UYUSMA_MS = 120_000L

/**
 * Açık aralığın kapandığı an (epoch ms, sayaç çerçevesi): doğrulanmış açılış anı [guvenilirAcilisMs], [sonAnMs]
 * (önceki açılışta son görülen sayaç anı) ile `min(simdi, sonAnMs + enCokMs)` arasına kırpılır. Açılış anı bilinmiyorsa
 * ya da üst sınır son anın gerisindeyse (saat geride) [sonAnMs].
 */
fun yenidenBaslatmaKapanisi(
    sonAnMs: Long, guvenilirAcilisMs: Long?, simdi: OffsetDateTime, enCokMs: Long = YENIDEN_BASLATMA_EN_COK_MS,
): Long {
    if (guvenilirAcilisMs == null) return sonAnMs
    val ust = minOf(simdi.toInstant().toEpochMilli(), doyumlu(sonAnMs, enCokMs.coerceAtLeast(0L)))
    return if (ust <= sonAnMs) sonAnMs else guvenilirAcilisMs.coerceIn(sonAnMs, ust)
}

/**
 * Açılış anı (sayaç çerçevesi), yalnız ağ saati ([agMs]) sayaç saatiyle ([sayacMs]) [ACILIS_UYUSMA_MS] içinde
 * uyuşuyorsa; [gecenMs]: açılıştan geçen süre. Ağ saati yoksa ya da uyuşmuyorsa null.
 */
fun guvenilirAcilisAni(sayacMs: Long, agMs: Long?, gecenMs: Long): Long? {
    if (agMs == null || gecenMs < 0) return null
    if (Math.abs(sayacMs - agMs) > ACILIS_UYUSMA_MS) return null
    return sayacMs - gecenMs
}

private fun doyumlu(a: Long, b: Long): Long = if (a > Long.MAX_VALUE - b) Long.MAX_VALUE else a + b

fun acilisliKapanisKarari(
    s: Sayac, kapanislar: List<SurecKapanisi>, islenenler: Set<Long>?, simdi: OffsetDateTime, duvarFarkiMs: Long,
    oncekiSonAnMs: Long?,
    /** Bu açılışın doğrulanmış (ya da ertelemenin sonunda tahmin edilen) başlangıç anı; null: bilinmiyor (sıkı kural). */
    guvenilirAcilisMs: Long? = null,
    /** Açılış anına dek sayılabilecek en çok süre (doğrulanmamış tahminde [YENIDEN_BASLATMA_GUVENSIZ_EN_COK_MS]). */
    enCokMs: Long = YENIDEN_BASLATMA_EN_COK_MS,
): KapanisKarari {
    if (oncekiSonAnMs == null) return kapanisKarari(s, kapanislar, islenenler, simdi, duvarFarkiMs)
    val kapanisMs = yenidenBaslatmaKapanisi(oncekiSonAnMs, guvenilirAcilisMs, simdi, enCokMs)
    val sahte = try { Math.subtractExact(kapanisMs, duvarFarkiMs) } catch (e: ArithmeticException) {
        return kapanisKarari(s, kapanislar, islenenler, simdi, duvarFarkiMs)
    }
    val karar = kapanisKarari(s, kapanislar + SurecKapanisi(sahte, kullaniciDurdurdu = true), islenenler, simdi, duvarFarkiMs)
    val gercek = kapanislar.any { it.kullaniciDurdurdu && it.zamanMs == sahte }
    return if (gercek) karar else karar.copy(islenenler = karar.islenenler - sahte)
}
