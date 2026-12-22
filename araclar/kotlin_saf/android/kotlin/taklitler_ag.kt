@file:Suppress("unused", "UNUSED_PARAMETER")
package com.opus.sayac.ag

// Keystore ve Android ağ bağlayıcısı JVM'de yok: uçtan uca denemesi bellek kasası ve bağlamasız soket kullanır.
internal class KeystoreKasasi(c: android.content.Context) : AnahtarKasasi {
    override fun ozet(): EsKaydi? = null
    override fun oku(): EsKaydi? = null
    override fun yaz(kayit: EsKaydi) {}
    override fun sil() {}
}

internal class AndroidAgBaglayici(c: android.content.Context) : AgBaglayici {
    override fun bagla(s: java.net.Socket) {}
    override fun bagla(s: java.net.DatagramSocket) {}
    override fun arayuzAdi(): String? = null
}
