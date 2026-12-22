package com.opus.sayac.ui.ana

import java.time.OffsetDateTime

/**
 * [AnaModel]'in saatle ilgili bütün bağımlılıkları tek arayüzde. Üyelerin varsayılanı yoktur: üretimdeki uygulama
 * (UiKapsami'deki MonotonSayacSaatleri) birini unutursa derlenmez. Testler [BasitSayacSaatleri] ile aynı kurucudan geçer.
 */
interface SayacSaatleri {
    /** Süre ölçen saat (uygulamada tekdüze: duvar saati geri/ileri alınsa da süre bozulmaz). */
    fun simdi(): OffsetDateTime

    /** Sayaç dururken çağrılır: yeni oturum güncel duvar saatiyle etiketlensin. */
    fun capala()

    /** (güvenli saat − duvar saati) ms: Android'in duvar saatli kapanış zamanlarını [simdi] çerçevesine çevirmek için. */
    fun duvarFarkiMs(): Long

    /** Ders başlarken çapa dersin kimliğiyle kalıcı yazılır. */
    fun sabitle(uuid: String)

    /**
     * Süreç yeniden açılınca (ya da Geri al'da) aynı açılışta AYNI ders için kayıtlı çapa sürdürülür; yoksa yeniden
     * çapalanır.
     */
    fun surdur(uuid: String?)

    /** Saat verilen andan gerideyse ileri alınır. */
    fun enAz(an: OffsetDateTime)

    /**
     * Bu açılışın başladığı an (sayaç çerçevesinde, epoch ms), yalnız güvenilir bir saatle (ağ saati)
     * doğrulanabiliyorsa; yoksa null. Yeniden başlatmada açık aralık en çok bu ana dek sayılır.
     */
    fun guvenilirAcilisMs(): Long?

    /**
     * Bu açılışın başladığı an, yalnız cihazın kendi saatinden (doğrulanmamış). Ağ saati hiç gelmeden çözülmesi gereken
     * ertelenmiş açılış kararında küçük bir üst sınırla kullanılır. null: bilinmiyor (sıkı kural).
     */
    fun tahminiAcilisMs(): Long?
}

/**
 * Çapası olmayan basit saatler: [saat] doğrudan okunur, çapa işlemleri bir şey yapmaz. Birim testler ve önizleme için;
 * açılış anları verilmezse yeniden başlatma kararı sıkı kurala (önceki açılışın son anı) düşer.
 */
class BasitSayacSaatleri(
    private val saat: () -> OffsetDateTime,
    private val duvarFarki: () -> Long = { 0L },
    private val guvenilirAcilis: () -> Long? = { null },
    private val tahminiAcilis: () -> Long? = { null },
) : SayacSaatleri {
    override fun simdi(): OffsetDateTime = saat()
    override fun capala() {}
    override fun duvarFarkiMs(): Long = duvarFarki()
    override fun sabitle(uuid: String) {}
    override fun surdur(uuid: String?) {}
    override fun enAz(an: OffsetDateTime) {}
    override fun guvenilirAcilisMs(): Long? = guvenilirAcilis()
    override fun tahminiAcilisMs(): Long? = tahminiAcilis()
}
