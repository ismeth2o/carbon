package com.opus.sayac.ag

/*
 * ag/ paketi: veri.EsitlemeIstemcisi'nin gerçek uygulaması (WifiEsitleme). UDP keşif ve soket üzerinden HTTP
 * (Tasima.kt), kripto v2 (KriptoV2.kt: P-384 + MODP-3072 eşleşme, AES-256-GCM mühür), Android Keystore ile anahtar
 * saklama (AnahtarKasasi.kt), protokol biçimleri (Protokol.kt) ve kendi JSON okuyucu/yazıcısı (Json.kt).
 * Dış kütüphane yok (OkHttp/Retrofit/BouncyCastle/org.json YOK). Tehdit modeli: PC eklentiler/telefon_esitleme/kimlik.py.
 */
internal const val AG_PAKETI = "ag"
