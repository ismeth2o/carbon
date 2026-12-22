package com.opus.sayac.engel

/*
 * Güvenlik G15 K11 (Android'siz, birim testli): ders sayacının çapa anı ve kapanış kararının çerçevesi.
 *
 * Sayaç oturum etiketlerini eskiden yalnız karar saatiyle ([EngelMerkezi.simdi]) çapalıyordu. Karar saati iki yoldan
 * geri gidebiliyordu: PC saati geri alınınca (taban PC'ye çekilir; Z2) ve telefon saati geri alınıp telefon yeniden
 * başlatılınca (yeni açılışta taban duvar saatinden kurulur; D07-2). Oturum "dün" diye etiketlenip PC'deki bugünkü
 * oturumla çakışmadan iki kez sayılıyordu.
 *
 * Çapa = max(karar saati, min(görülen en geç an, telefonun kendi saati)). Alt sınırın iki parçası da bu iki yoldan
 * geri gitmez: görülen en geç an hiç geri gitmez (GorulenEnGec); kendi saat yeni açılışta en az son görülen andan
 * kurulur ve yalnız duvar saati ile bu açılışın ilk PC saati uyuşunca geri çekilir (GuvenliSaat.kendiTabanGuncelle).
 * İkisinin ERKENİ alınır: biri tek başına gerçek saatin önüne geçmişse (ör. PC ve telefon saati birlikte ileri alınıp
 * yeniden başlatıldı: görülen en geç an ileride kalır) öteki onu sınırlar ve oturumlar kalıcı olarak "gelecek"
 * etiketlenmez (kendi saat, saatler düzelince sonraki açılışta geri çekilir). Olağan durumda üçü de gerçek saattir:
 * çapa = karar saati (davranış değişmez).
 */
object SayacCapasi {
    /** Çapa anı (epoch ms). [enGecMs] / [kendiMs] bilinmiyorsa (null) yalnız karar saati. */
    fun capaMs(kararMs: Long, enGecMs: Long?, kendiMs: Long?): Long {
        if (enGecMs == null || kendiMs == null) return kararMs
        return maxOf(kararMs, minOf(enGecMs, kendiMs))
    }
}
