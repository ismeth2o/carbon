package com.opus.sayac.engel

/*
 * Güvenlik düzeltme (G11-1, telefon tarafı; Android'siz, birim testli): telefonun "görülen en geç an"ı.
 *
 * Telefonun kendi saati (GuvenliSaat kendi tabanı) duvar saati ile PC saati uyuşunca geri çekilebilir ve kalıcı
 * "son an" da o geri çekilmiş değerle ezilir. Telefon acil gününün sonunu kendi saatiyle hiç görmeden (gece kapalı,
 * saatler açılmadan önce geri alınmış) PC + telefon saati birlikte acil gününe alınırsa dünkü acil hak her gün yeniden
 * kullanılabiliyordu. Bu taban HİÇ geri gitmez ve yalnız acil gününün "sonu görüldü" işaretinde kullanılır
 * (AcilKurali.gecenGunuIsle); pencere ve süre kararlarına girmez.
 * - Açılışta: önceki kaydın son değeri + bu açılıştan geçen süre (kapalı kalınan süre bilinmez, eklenmez). Duvar
 *   saati tek başına onu ileri ALMAZ: telefon saatini tek başına ileri almak (hata ya da hile) acil hakkı bozmasın.
 * - Aynı açılışta açılıştan geçen süreyle ilerler (kayıt her yazımda bu ana taşınır, bkz. [yazilacak]).
 * - Duvar saati ile PC saati [GuvenliSaat.UYUSMA_MS] içinde uyuşursa (iki bağımsız kaynak) ileri çekilir: kapalı
 *   kalınan süreyi yakalar. İkisi birlikte geri alınınca geri gitmez.
 * Sınır: telefon acil gününü hiç görmeden kapatılıp saatler geri alınırsa dünkü hak en çok "son görülen andan gece
 * yarısına" kadarlık açık kalma süresince kullanılabilir (üçüncü tanık yok).
 */
object GorulenEnGec {
    /**
     * Açılışta taban. [kayitli]: kalıcı kayıt ([yazilacak] ile yazılmış); [ilkMs]: kayıt yoksa (ilk kurulum) başlangıç
     * anı (telefonun kendi saati).
     */
    fun acilista(kayitli: SaatTabani?, acilis: Int, gecenMs: Long, ilkMs: Long): SaatTabani = when {
        GuvenliSaat.ayniAcilis(kayitli, acilis, gecenMs) -> kayitli!!
        kayitli == null -> SaatTabani(ilkMs, gecenMs, acilis)
        else -> SaatTabani(kayitli.duvarMs + gecenMs, gecenMs, acilis)
    }

    /**
     * Duvar saati ([duvarMs]) ile PC'ye çekilmiş karar saati ([pcMs]; bu açılışta PC'den alınmamışsa null) uyuşuyorsa
     * taban ikisinin erkenine ileri çekilir; hiç geri gitmez.
     */
    fun uyusunca(e: SaatTabani, duvarMs: Long, pcMs: Long?, gecenMs: Long, acilis: Int): SaatTabani {
        val pc = pcMs ?: return e
        if (Math.abs(duvarMs - pc) > GuvenliSaat.UYUSMA_MS) return e
        val an = minOf(duvarMs, pc)
        return if (an > e.simdiMs(gecenMs)) SaatTabani(an, gecenMs, acilis) else e
    }

    /** Kalıcı kayda yazılacak hâli: bu ana taşınmış taban (yeni açılışta [acilista] buradan sürer). */
    fun yazilacak(e: SaatTabani, gecenMs: Long, acilis: Int): SaatTabani = SaatTabani(e.simdiMs(gecenMs), gecenMs, acilis)
}
