package com.opus.sayac.veri

/*
 * Mola hatırlatması (sözleşme "M"): mola bitince bildirim; mola 10 dk ya da daha uzunsa ek olarak bitmeden 1 dk önce.
 * Başka hatırlatma yok. Saf Kotlin: zamanlar telefonun tekdüze saatinde (SystemClock.elapsedRealtime, ms) verilir,
 * böylece duvar saati ileri/geri alınsa da kayma olmaz. Ceza / hak / seviye / mola süresi DEĞİŞMEZ: yalnız bildirim.
 *
 * İki kaynak: telefonun kendi molası (öncelikli) ve PC'nin molası (`/v2/durum` `mola`). Telefonda mola sürüyorsa PC
 * molası için ayrıca hatırlatılmaz.
 */

enum class MolaUyariTuru { BIR_DK_KALDI, BITTI }

/**
 * İzlenen mola. [kimlik] molayı tekil tanır (aynı molaya iki kez bildirim gitmesin; telefon: molanın başı, PC: bitiş
 * dizgesi). [bitisMs] tekdüze saatte bitiş, [sureSn] toplam mola süresi, [pc] PC molası mı.
 */
data class IzlenenMola(val kimlik: String, val bitisMs: Long, val sureSn: Long, val pc: Boolean)

data class MolaUyarisi(val mola: IzlenenMola, val tur: MolaUyariTuru, val anMs: Long) {
    /** Gösterildi kaydının anahtarı. */
    val anahtar: String get() = "${if (mola.pc) "pc" else "tel"}|${mola.kimlik}|${tur.name}"
}

object MolaHatirlatmasi {
    /** Bu süreden (sn) uzun ya da eşit molalarda 1 dk kala da hatırlatılır. */
    const val UZUN_MOLA_SN = 10L * 60
    const val ONCE_MS = 60_000L
    /** "1 dk kaldı" uyarısı alarm geç gelse de en çok bu kadar gecikmeyle gösterilir; daha eskisi atlanır. */
    const val GEC_KALMA_MS = 10L * 60_000
    /**
     * Tur 3, B4: "Mola bitti" uyarısı Doze'da geç gelse de BİR KEZ gösterilir (molası uzayan kullanıcıya hâlâ gerekli);
     * yalnız bundan eskisi (ertesi gün açılan süreç gibi) atlanır.
     */
    const val GEC_KALMA_BITTI_MS = 2L * 3_600_000

    /** Telefonun molası varsa o, yoksa PC'ninki. */
    fun izlenecek(telefon: IzlenenMola?, pc: IzlenenMola?): IzlenenMola? = telefon ?: pc

    /** Molanın tüm uyarıları (zaman sırasıyla). */
    fun uyarilar(m: IzlenenMola): List<MolaUyarisi> = buildList {
        if (m.sureSn >= UZUN_MOLA_SN) add(MolaUyarisi(m, MolaUyariTuru.BIR_DK_KALDI, m.bitisMs - ONCE_MS))
        add(MolaUyarisi(m, MolaUyariTuru.BITTI, m.bitisMs))
    }

    /**
     * Henüz gösterilmemiş ve zamanı geçmemiş (ya da az gecikmiş: "1 dk kaldı" [GEC_KALMA_MS], "bitti"
     * [GEC_KALMA_BITTI_MS]) uyarılar.
     */
    fun bekleyenler(m: IzlenenMola?, simdiMs: Long, gosterilen: Set<String>): List<MolaUyarisi> {
        if (m == null) return emptyList()
        val hepsi = uyarilar(m).filter {
            val pay = if (it.tur == MolaUyariTuru.BITTI) GEC_KALMA_BITTI_MS else GEC_KALMA_MS
            !gosterildiMi(it, gosterilen) && simdiMs - it.anMs <= pay
        }
        // 1 dk uyarısının zamanı geçtiyse ve bitiş de geldiyse yalnız "bitti" gösterilir.
        return if (hepsi.size == 2 && simdiMs >= hepsi[1].anMs) listOf(hepsi[1]) else hepsi
    }

    /** Zamanı gelmiş olan (gösterilecek) uyarı; yoksa null. */
    fun simdiGosterilecek(m: IzlenenMola?, simdiMs: Long, gosterilen: Set<String>): MolaUyarisi? =
        bekleyenler(m, simdiMs, gosterilen).lastOrNull { it.anMs <= simdiMs }

    /**
     * PC molasını tekdüze saate çevirir: kalan = bitis − PC'nin `simdi`si, cevap [alindiMs] anında alındı. Bitmiş
     * (kalan ≤ 0) mola için de döner; [bekleyenler] eskiyi atlar.
     */
    fun pcMolasi(mola: PcMola, pcSimdi: java.time.OffsetDateTime, alindiMs: Long): IzlenenMola {
        val kalanMs = java.time.Duration.between(pcSimdi, mola.bitis).toMillis()
        return IzlenenMola(mola.bitis.toString(), alindiMs + kalanMs, mola.sureSn, pc = true)
    }

    /** PC molasının bitişi bu kadar oynarsa (yuvarlama, ağ gecikmesi, eski PC sürümü) aynı mola sayılır. */
    const val AYNI_PC_MOLASI_MS = 5_000L

    /**
     * PC molası her eşitlemede yeniden okunur ve kimliği bitiş dizgesidir; bitiş 1-2 sn oynarsa aynı mola yeni mola
     * sayılıp gösterilmiş uyarı ("1 dk kaldı", "bitti") ikinci kez çıkıyordu. Bitişi [AYNI_PC_MOLASI_MS] içinde kalan
     * PC molası önceki kimliği korur (bitiş zamanı yenisinden alınır). Telefon molasına dokunmaz.
     */
    fun pcKimligiKoru(onceki: IzlenenMola?, yeni: IzlenenMola?): IzlenenMola? {
        if (onceki == null || yeni == null || !onceki.pc || !yeni.pc || onceki.kimlik == yeni.kimlik) return yeni
        val fark = onceki.bitisMs - yeni.bitisMs
        return if (fark in -AYNI_PC_MOLASI_MS..AYNI_PC_MOLASI_MS) yeni.copy(kimlik = onceki.kimlik) else yeni
    }

    /**
     * K-TEL-1: PC molası bu eşitlemede görünmüyor ([yeni] null). Süresi dolmuş (ya da [AYNI_PC_MOLASI_MS] içinde dolacak)
     * PC molası korunur: PC aşıma geçince `/v2/durum` `mola: null` döner ve bekleyen "PC'deki molan bitti" silinmesin.
     * Bitişi hâlâ ilerideyse (erken Devam) null: uyarılar iptal edilir. [yeni] doluysa [pcKimligiKoru].
     * Korunan mola [bekleyenler] içinde [GEC_KALMA_BITTI_MS] sonra kendiliğinden düşer.
     */
    fun pcSurdur(onceki: IzlenenMola?, yeni: IzlenenMola?, simdiMs: Long): IzlenenMola? {
        if (yeni == null && onceki != null && onceki.pc) {
            return if (onceki.bitisMs <= simdiMs + AYNI_PC_MOLASI_MS) onceki else null
        }
        return pcKimligiKoru(onceki, yeni)
    }

    /**
     * K-TEL-1/K-TEL-3: PC durumu BİLİNMİYOR mu (süreç yeni açıldı, PC önbelleği boş, telefonda ve bellekte mola yok)?
     * O zaman kurulu yedek alarmlara dokunulmaz (iptal edilmez). Eşleşme yoksa bilinmiyor değil, kesin "PC molası yok".
     */
    fun pcBilinmiyor(
        eslesmis: Boolean, telefon: IzlenenMola?, oncekiTelefon: IzlenenMola?, oncekiPc: IzlenenMola?, onbellekVar: Boolean,
    ): Boolean = eslesmis && telefon == null && oncekiTelefon == null && oncekiPc == null && !onbellekVar

    /** İzlenecek PC molası: eşleşme yoksa null (eski PC'nin alarmı çalmasın), varsa [pcSurdur]. */
    fun izlenecekPc(eslesmis: Boolean, onceki: IzlenenMola?, yeni: IzlenenMola?, simdiMs: Long): IzlenenMola? =
        if (!eslesmis) null else pcSurdur(onceki, yeni, simdiMs)

    /**
     * K-TEL-9: önbellekteki PC durumundan PC molası. [PcDurumu.alindiMono] (tekdüze saat) varsa ondan (duvar saati
     * ileri/geri alınsa da kaymaz); yoksa eski yol: duvar saatiyle geçen süre ([duvarMs] − alındı) [monoMs]'den düşülür.
     */
    fun pcMolasiDurumdan(pc: PcDurumu?, duvarMs: Long, monoMs: Long): IzlenenMola? {
        val mola = pc?.mola ?: return null
        pc.alindiMono?.let { return pcMolasi(mola, pc.simdi, it) }
        val alindi = pc.alindi ?: return null
        val gecenMs = duvarMs - alindi.toInstant().toEpochMilli()
        return pcMolasi(mola, pc.simdi, monoMs - gecenMs)
    }

    /**
     * K-TEL-6: uyarı daha önce gösterildi mi. Anahtar aynen kayıtlıysa evet; PC molasında ayrıca aynı türün kayıtlı
     * PC anahtarlarından bitişi [AYNI_PC_MOLASI_MS] içinde olan varsa da evet (süreç ölünce `sonPc` bellekten gider,
     * araya `null` girer; 1 sn oynayan bitiş ikinci sesli uyarı vermesin). Telefon anahtarlarına tolerans uygulanmaz.
     */
    fun gosterildiMi(u: MolaUyarisi, gosterilen: Set<String>): Boolean {
        if (u.anahtar in gosterilen) return true
        if (!u.mola.pc) return false
        val bu = runCatching { java.time.OffsetDateTime.parse(u.mola.kimlik) }.getOrNull() ?: return false
        val son = "|${u.tur.name}"
        return gosterilen.any { a ->
            if (!a.startsWith("pc|") || !a.endsWith(son)) return@any false
            val o = runCatching { java.time.OffsetDateTime.parse(a.substring(3, a.length - son.length)) }.getOrNull()
                ?: return@any false
            val fark = runCatching { java.time.Duration.between(o, bu).toMillis() }.getOrNull() ?: return@any false
            fark in -AYNI_PC_MOLASI_MS..AYNI_PC_MOLASI_MS
        }
    }

    fun baslik(u: MolaUyarisi): String = when (u.tur) {
        MolaUyariTuru.BIR_DK_KALDI -> if (u.mola.pc) "PC'deki molanın bitmesine 1 dk" else "Molanın bitmesine 1 dk"
        MolaUyariTuru.BITTI -> if (u.mola.pc) "PC'deki molan bitti" else "Mola bitti"
    }

    fun metin(u: MolaUyarisi, ders: String?): String {
        val ad = ders?.trim()?.takeIf { it.isNotEmpty() }
        return when (u.tur) {
            MolaUyariTuru.BIR_DK_KALDI -> "Toparlan, masaya dönmeye hazırlan."
            MolaUyariTuru.BITTI -> if (ad != null) "Derse dön: $ad." else "Derse dön."
        }
    }
}
