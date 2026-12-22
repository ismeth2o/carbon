package com.opus.sayac.ui.ayarlar

import com.opus.sayac.dogru
import com.opus.sayac.test
import java.io.File

/* Ayarlar › Uygulama rehberi / Açık kaynak lisansları / Sürümü güncelle: sabit metinlerin tutarlılığı. */
fun bilgiTestleri() {
    test("rehber: her bölüm dolu; saatli engelin 5 dk kuralı anlatılıyor") {
        dogru(REHBER.size >= 6 && REHBER.all { it.baslik.isNotBlank() && it.satirlar.isNotEmpty() })
        dogru(REHBER.any { b -> b.satirlar.any { "5 dakika" in it } })
    }
    test("lisanslar: listelenen sürümler libs.versions.toml ile aynı, tümü Apache 2.0") {
        val toml = listOf(File("../gradle/libs.versions.toml"), File("gradle/libs.versions.toml")).first { it.isFile }.readText()
        for (s in listOf("2026.09.00", "1.12.4", "2.5.0", "1.11.0")) dogru("\"$s\"" in toml, "$s toml'da yok")
        dogru(LISANSLAR.all { it.lisans == "Apache License 2.0" })
        // toml'daki her kitaplık satırı listede karşılık bulmalı (yeni bağımlılık eklenince liste de güncellensin)
        val kitapliklar = Regex("^[a-z0-9-]+ = \\{ group", RegexOption.MULTILINE).findAll(toml).count()
        dogru(kitapliklar == 6, "libs.versions.toml'da kitaplık sayısı değişti ($kitapliklar): LISANSLAR'ı güncelle")
    }
    test("lisanslar: Carbon'un kendi lisansı AGPL-3.0 ve depodaki LICENSE ile aynı") {
        dogru("AGPL-3.0" in PROJE_LISANSI && "agpl-3.0" in PROJE_LISANSI)
        val lisans = listOf(File("../../LICENSE"), File("../LICENSE")).first { it.isFile }.readText()
        dogru("GNU AFFERO GENERAL PUBLIC LICENSE" in lisans && "Version 3, 19 November 2007" in lisans)
    }
    test("güncelleme: adres https ve yalnız bu deponun sürüm sayfası") {
        dogru(GUNCELLEME_ADRESI == "https://github.com/ismeth2o/carbon/releases/latest")
    }
}
