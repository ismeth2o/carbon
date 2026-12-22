package com.opus.sayac.veri.sahte

import com.opus.sayac.veri.AcilHak
import com.opus.sayac.veri.AcilSonucu
import com.opus.sayac.veri.AgHatasi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.EsitlemeIstemcisi
import com.opus.sayac.veri.TakvimCizelgesi
import java.time.LocalDate

/**
 * Saatli engel + günde 1 acil hak için bellek içi sahte PC (Aşama 3, veri/AcilHak.kt). Diğer çağrılar [taban]a gider.
 * PC kuralları: hak günde 1 (kullanılınca `kalan` 0, `gun` o gün), istek günü PC'nin bugünü değilse red, bağlantı
 * yoksa [AgHatasi.ULASILAMIYOR] (telefon çevrimdışıyken hak yok). [eskiPc]: uç ve alan yok (eski PC sürümü).
 */
class SahteAcilIstemcisi(
    var takvim: TakvimCizelgesi?,
    var pcBugun: () -> LocalDate,
    private val taban: EsitlemeIstemcisi = SahteEsitlemeIstemcisi(),
) : EsitlemeIstemcisi by taban {
    var bagli = true
    var eskiPc = false
    /** PC'de acil hakkın son kullanıldığı gün. */
    var kullanilan: LocalDate? = null
    val istenenGunler = mutableListOf<LocalDate>()

    private fun cevap(): TakvimCizelgesi? = takvim?.let { t ->
        if (eskiPc) t.copy(acil = null) else t.copy(acil = AcilHak(if (kullanilan == pcBugun()) 0 else 1, kullanilan))
    }

    override suspend fun takvimAl(): AgSonucu<TakvimCizelgesi> {
        if (!bagli) return AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        return cevap()?.let { AgSonucu.Basarili(it) } ?: AgSonucu.Hata(AgHatasi.GECERSIZ, "desteklenmiyor")
    }

    override suspend fun takvimAcil(gun: LocalDate): AgSonucu<AcilSonucu> {
        if (!bagli) return AgSonucu.Hata(AgHatasi.ULASILAMIYOR)
        if (eskiPc) return AgSonucu.Hata(AgHatasi.GECERSIZ, "bulunamadi")
        istenenGunler += gun
        if (gun != pcBugun()) return AgSonucu.Hata(AgHatasi.GECERSIZ, "gecersiz")
        if (kullanilan == gun) return AgSonucu.Basarili(AcilSonucu.HakYok)
        kullanilan = gun
        return cevap()?.let { AgSonucu.Basarili(AcilSonucu.Verildi(it)) } ?: AgSonucu.Hata(AgHatasi.GECERSIZ, "takvim yok")
    }
}
