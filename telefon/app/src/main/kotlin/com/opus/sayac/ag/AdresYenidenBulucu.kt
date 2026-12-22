package com.opus.sayac.ag

import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.PcAdresi
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * PC'nin yeni adresini güvenle bulur (PC'nin IP'si / kapısı değişti). Güvenlik: keşif cevabını ağdaki herkes
 * gönderebilir, tek başına benimsenmez. Kısa UDP keşfi ([kesfet]); kayıtlıdan farklı her yerel aday adrese eşleşme
 * anahtarıyla mühürlü `GET /v2/durum` gider ([dene]). Cevabı yalnız gerçek PC (aynı K_kok) mühürleyebilir; nonce'a bağlı
 * olduğundan eski cevabın tekrarı da geçmez. Doğrulanan ilk aday kalıcı kayda yazılır (anahtar, PC adı, son eşitleme
 * korunur). En çok [aralikMs]'de bir ve aynı anda tek keşif; adaylar toplam [butceMs] içinde denenir (ağdaki çok sayıda
 * sahte aday keşfi uzun tutmasın). Kayıt PC'nin adres bağladığını biliyorsa ([EsKaydi.adresBagli]) aday adresten gelen
 * cevap o adrese bağlı olmalıdır (bunu [dene] denetler): gerçek PC'ye aktaran başka bir cihaz benimsenmez.
 *
 * Taşıma kilidini TUTMAZ ([dene] onu kendisi alır); eşitleme kilidine de dokunmaz (eşitleme içinden çağrılır).
 */
internal class AdresYenidenBulucu(
    private val kayitlar: EslesmeKaydiOnbellegi,
    private val kesfet: suspend (EsKaydi, Long) -> List<PcAdresi>,
    private val dene: suspend (EsKaydi, PcAdresi) -> AgSonucu<MuhurluTasima.Cevap>,
    private val saatMs: () -> Long,
    private val kesifSuresiMs: Long = WifiEsitleme.YENIDEN_KESIF_SURESI_MS,
    private val aralikMs: Long = WifiEsitleme.YENIDEN_KESIF_ARALIGI_MS,
    private val butceMs: Long = WifiEsitleme.YENIDEN_KESIF_BUTCESI_MS,
) {
    private val kilit = Mutex()
    /** Son yeniden keşfin başladığı an (saatMs). */
    @Volatile private var sonKesifMs: Long? = null

    /**
     * Benimsenen kayıt | null. Bekleyen başka istek bu arada adresi zaten bulduysa keşif yapılmaz, güncel kayıt döner.
     * Doğrulama sürerken eşleşme kaldırıldıysa / değiştiyse hiçbir şey yazılmaz.
     */
    suspend fun bul(eski: EsKaydi): EsKaydi? = kilit.withLock {
        val guncel = kayitlar.oku() ?: return null
        if (!guncel.kok.contentEquals(eski.kok)) return null          // eşleşme kaldırıldı / değişti
        if (guncel.adres != eski.adres) return guncel                  // başka istek az önce buldu
        val simdi = saatMs()
        val son = sonKesifMs
        if (son != null && simdi - son in 0 until aralikMs) return null
        sonKesifMs = simdi
        val adaylar = kesfet(eski, kesifSuresiMs).filter { it != eski.adres && YerelAg.gecerliAdres(it) }
        val butce = saatMs() + butceMs
        for (aday in adaylar) {
            if (saatMs() >= butce) break
            val r = dene(eski, aday)
            if (r !is AgSonucu.Basarili) continue
            val son2 = kayitlar.oku() ?: return null
            if (!son2.kok.contentEquals(eski.kok)) return null
            val yeni = son2.ile(adres = aday, adresBagli = son2.adresBagli || r.deger.bagli)
            kayitlar.yazYaDaBellekte(yeni)                             // yazılamasa da bu süreçte yeni adres
            return yeni
        }
        return null
    }
}
