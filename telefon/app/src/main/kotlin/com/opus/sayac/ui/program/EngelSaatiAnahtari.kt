package com.opus.sayac.ui.program

import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.opus.sayac.ui.Anahtar
import com.opus.sayac.ui.Simge
import com.opus.sayac.ui.UiKapsami
import com.opus.sayac.ui.ana.simdiAkisi
import com.opus.sayac.ui.tema.OpusRenk
import com.opus.sayac.ui.tema.OpusSekil
import com.opus.sayac.ui.tema.OpusYazi
import com.opus.sayac.veri.AgSonucu
import com.opus.sayac.veri.EngelSaatiKurali
import com.opus.sayac.veri.PlanliBlok
import com.opus.sayac.veri.ProgramGunu
import com.opus.sayac.veri.TakvimCizelgesi
import com.opus.sayac.veri.TakvimKurali
import com.opus.sayac.veri.YerelTakvimKurali
import kotlinx.coroutines.launch

/*
 * Aşama 3, fikir 3: planlı blok düzenleyicisinde "Bu ders saatini engel saati de yap" anahtarı (prototip T6). Açınca
 * o gün o saat aralığı saatli engel penceresi olur (her hafta; sıkılaştırma, hemen geçerli). Bilgisayara ulaşılamıyorsa
 * (2026-12-16) saat telefondan eklenen engel saatlerine girer (veri/YerelTakvim.kt): telefonda hemen geçerli, ilk 5
 * dakikadan sonra bilgisayara ekleme olarak gider. Kapatınca pencere kaldırılır: gevşetmedir, yalnız bilgisayara
 * ulaşılırken; PC yarından itibaren uygular (amber "Yarın 00:00'da geçerli" + "Vazgeç"). Kurallar: veri/OdakKurali.kt
 * `EngelSaatiKurali`. Son söz PC'nin (izin, sıkılık); telefon yalnız ön denetler.
 */

private const val BAGLANTI_YOK = "Bilgisayara ulaşılamadı; engel saati değişmedi."

/** Bloğun altındaki anahtar satırı. [canli]: PC'den taze veri ve gönderim yok. */
@Composable
internal fun EngelSaatiAnahtari(k: UiKapsami, g: ProgramGunu, b: PlanliBlok, canli: Boolean) {
    val engel = k.bag.engel
    val takvim by engel.takvim.collectAsState()
    val yerel by engel.yerelTakvim.collectAsState()
    val zaman by simdiAkisi({ engel.guvenliSimdi() })
    val kapsam = rememberCoroutineScope()
    var mesgul by remember { mutableStateOf(false) }
    /** Son gönderimin kısa sonucu: metin + olumlu mu (yeşil). */
    var sonuc by remember(b) { mutableStateOf<Pair<String, Boolean>?>(null) }
    val an = zaman.toEpochSecond()
    val p = EngelSaatiKurali.pencere(g.tarih, b)
    val h = EngelSaatiKurali.hal(takvim, p, an, canli, g.gecmis, YerelTakvimKurali.pencereler(yerel))

    /** Bağlantısız açma: telefondan eklenen saatlere (hemen geçerli; 5 dk sonra bilgisayara ekleme olarak gider). */
    fun yereleEkle() {
        val istenen = TakvimKurali.istenen(takvim)
        val id = java.util.concurrent.ThreadLocalRandom.current().nextLong(1, Long.MAX_VALUE)
        val oldu = engel.yerelTakvimDegistir { l, a -> YerelTakvimKurali.ekle(l, istenen, id, listOf(p.gun), p.bas, p.bit, a) }
        sonuc = if (oldu) "Telefonda hemen geçerli. Bilgisayara bağlanınca oraya da eklenir." to true
        else (YerelTakvimKurali.eklemeHatasi(yerel, istenen, listOf(p)) ?: "Engel saati eklenemedi.") to false
    }

    /**
     * [ac]: pencereyi ekle (true) ya da kaldır (false). Güncel imza gerekirse PC'den alınır. Eklerken bilgisayara
     * ulaşılamıyorsa telefona eklenir.
     */
    fun gonder(ac: Boolean) {
        if (mesgul) return
        sonuc = null
        if (ac && !canli) { yereleEkle(); return }
        mesgul = true
        kapsam.launch {
            try {
                val c: TakvimCizelgesi = takvim?.takeIf { it.imza.isNotEmpty() }
                    ?: when (val r = k.bag.esitleme.takvimAl()) {
                        is AgSonucu.Basarili -> r.deger.also { engel.takvimUygula(it) }
                        is AgSonucu.Hata -> { if (ac) yereleEkle() else sonuc = BAGLANTI_YOK to false; return@launch }
                    }
                val istenen = TakvimKurali.istenen(c)
                val yeni = if (ac) EngelSaatiKurali.ekle(istenen, p) else EngelSaatiKurali.cikar(istenen, p)
                if (yeni == null) { sonuc = EngelSaatiKurali.NOT_PARCA to false; return@launch }
                TakvimKurali.dogrula(yeni)?.let { sonuc = it to false; return@launch }
                when (val r = k.bag.esitleme.takvimDuzenle(yeni, c.imza)) {
                    is AgSonucu.Hata -> if (ac) yereleEkle() else sonuc = BAGLANTI_YOK to false
                    is AgSonucu.Basarili -> {
                        r.deger.takvim?.let { engel.takvimUygula(it) }
                        sonuc = when (r.deger.kod) {
                            // Bildirim sözü yalnız Ayarlar › "Ders saatinden önce hatırlat" açıkken verilir.
                            "hemen" -> (if (k.tercih.hatirlatmaAcik.value) "Hemen geçerli. Başlamadan ~10 dk önce \"Başla\" bildirimi gelir." else "Hemen geçerli.") to true
                            "ertelendi", "degisiklik_yok" -> null       // amber rozet hâlden okunur
                            else -> (r.deger.mesaj ?: "Engel saati değişmedi.") to false
                        }
                    }
                }
            } finally {
                mesgul = false
            }
        }
    }

    val etkin = h.etkin && !mesgul
    Column(
        Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, bottom = 8.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(OpusSekil.tus)
                .toggleable(h.acik, enabled = etkin, role = Role.Switch) { gonder(it) },
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Icon(Simge.kalkan, null, Modifier.size(16.dp), tint = if (h.acik) OpusRenk.yaziYesil else OpusRenk.textSecondary)
            Text(
                "Bu ders saatini engel saati de yap", style = OpusYazi.etiket,
                color = if (h.etkin) OpusRenk.textPrimary else OpusRenk.textMuted, modifier = Modifier.weight(1f),
            )
            Anahtar(h.acik, degis = null, etkin = etkin)
        }
        val bekleyen = h.bekleyenAn
        if (bekleyen != null) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Icon(Simge.saat, null, Modifier.size(14.dp), tint = OpusRenk.yaziAmber)
                Text(
                    EngelSaatiKurali.rozet(bekleyen, an, takvim?.ofsetDk ?: TakvimKurali.VARSAYILAN_OFSET_DK),
                    style = OpusYazi.tarih, color = OpusRenk.yaziAmber, modifier = Modifier.weight(1f),
                )
                // Vazgeç = pencereyi geri eklemek (sıkılaştırma, hemen).
                TextButton({ gonder(true) }, enabled = !mesgul && takvim != null) {
                    Text("Vazgeç", style = OpusYazi.etiket, color = OpusRenk.yaziAmber)
                }
            }
        }
        h.not?.let { Text(it, style = OpusYazi.ipucu, color = OpusRenk.textSecondary) }
        sonuc?.let { (metin, olumlu) ->
            Text(metin, style = OpusYazi.ipucu, color = if (olumlu) OpusRenk.yaziYesil else OpusRenk.yaziAmber)
        }
    }
}
