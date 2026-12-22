package com.opus.sayac.ag

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.security.keystore.StrongBoxUnavailableException
import com.opus.sayac.veri.PcAdresi
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * K_kok, Android Keystore'daki (donanım destekli olabilir, dışa aktarılamaz) bir AES-256-GCM anahtarıyla sarılıp
 * uygulamaya özel SharedPreferences'ta saklanır (`allowBackup=false`). Sarma AAD'si sabit bir etikettir.
 * Kullanıcı kimlik doğrulaması istenmez: eşitleme arka planda, ekran kilitliyken de çalışabilmeli.
 */
internal class KeystoreKasasi(context: Context) : AnahtarKasasi {
    private val tercih = context.applicationContext.getSharedPreferences(DOSYA, Context.MODE_PRIVATE)

    @Synchronized
    override fun ozet(): EsKaydi? {
        if (tercih.getString(K_KOK, null) == null) return null
        val ip = tercih.getString(K_IP, null) ?: return null
        return EsKaydi(ByteArray(0), PcAdresi(ip, tercih.getInt(K_PORT, 0)), tercih.getString(K_PC_ADI, null),
            tercih.getLong(K_SON, -1L).takeIf { it >= 0 }, tercih.getBoolean(K_ADRES_BAGLI, false),
            tercih.getBoolean(K_TEYIT, false))
    }

    @Synchronized
    override fun oku(): EsKaydi? {
        val sarili = tercih.getString(K_KOK, null) ?: return null
        val ip = tercih.getString(K_IP, null) ?: return null
        val port = tercih.getInt(K_PORT, 0)
        // Kalıcı bozukluk (kayıt bozuk, Keystore anahtarı yok ya da kayıt başka anahtarla sarılı) "eşleşme yok" sayılır;
        // Keystore'un kendisi hata verirse (geçici olabilir: meşgul TEE, sağlayıcı hatası) istisna yukarı çıkar ve çağıran
        // bunu "eşleşme yok" diye önbelleğe almaz, sonraki istekte yeniden dener (tur 3 B6).
        val bayt = try { Base64.getDecoder().decode(sarili) } catch (e: IllegalArgumentException) { return null }
        val kok = try { ac(bayt) } catch (e: javax.crypto.AEADBadTagException) { null } ?: return null
        if (kok.size != KriptoV2.ANAHTAR_BAYT) return null
        return EsKaydi(kok, PcAdresi(ip, port), tercih.getString(K_PC_ADI, null),
            tercih.getLong(K_SON, -1L).takeIf { it >= 0 }, tercih.getBoolean(K_ADRES_BAGLI, false),
            tercih.getBoolean(K_TEYIT, false))
    }

    @Synchronized
    override fun yaz(kayit: EsKaydi) {
        val sarili = Base64.getEncoder().encodeToString(sar(kayit.kok))
        val ok = tercih.edit()
            .putString(K_KOK, sarili)
            .putString(K_IP, kayit.adres.ip)
            .putInt(K_PORT, kayit.adres.port)
            .putString(K_PC_ADI, kayit.pcAdi)
            .putLong(K_SON, kayit.sonEsitlemeMs ?: -1L)
            .putBoolean(K_ADRES_BAGLI, kayit.adresBagli)
            .putBoolean(K_TEYIT, kayit.teyitGerek)
            .commit()
        // Diske yazılamadıysa sessizce "kaydedildi" sayılmaz: çağıranlar hatayı yakalar (eşleşme başarısız gösterilir).
        if (!ok) throw IllegalStateException("eşleşme kaydı yazılamadı")
    }

    @Synchronized
    override fun sil() {
        tercih.edit().clear().commit()
        try {
            val ks = KeyStore.getInstance(SAGLAYICI).apply { load(null) }
            if (ks.containsAlias(TAKMA_AD)) ks.deleteEntry(TAKMA_AD)
        } catch (e: Exception) {
            // anahtar zaten yok
        }
    }

    private fun anahtar(): SecretKey {
        val ks = KeyStore.getInstance(SAGLAYICI).apply { load(null) }
        (ks.getKey(TAKMA_AD, null) as? SecretKey)?.let { return it }
        // StrongBox (ayrı güvenli çip) varsa orada; yoksa sessizce TEE destekli Keystore.
        return try {
            anahtarUret(strongBox = true)
        } catch (e: StrongBoxUnavailableException) {
            anahtarUret(strongBox = false)
        } catch (e: java.security.ProviderException) {
            anahtarUret(strongBox = false)                  // bazı cihazlar StrongBox yokluğunu böyle bildirir
        }
    }

    private fun anahtarUret(strongBox: Boolean): SecretKey {
        val kg = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, SAGLAYICI)
        kg.init(
            KeyGenParameterSpec.Builder(TAKMA_AD, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setIsStrongBoxBacked(strongBox)
                .build(),
        )
        return kg.generateKey()
    }

    /** iv(12) || şifreli || etiket(16). IV'yi Keystore üretir (rastgele). */
    private fun sar(duz: ByteArray): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, anahtar())
        c.updateAAD(SARMA_AAD)
        val iv = c.iv
        require(iv.size == KriptoV2.GCM_NONCE)
        return iv + c.doFinal(duz)
    }

    private fun ac(sarili: ByteArray): ByteArray? {
        if (sarili.size < KriptoV2.MUHUR_EN_KISA) return null
        val ks = KeyStore.getInstance(SAGLAYICI).apply { load(null) }
        val k = ks.getKey(TAKMA_AD, null) as? SecretKey ?: return null
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, k, GCMParameterSpec(128, sarili, 0, KriptoV2.GCM_NONCE))
        c.updateAAD(SARMA_AAD)
        return c.doFinal(sarili, KriptoV2.GCM_NONCE, sarili.size - KriptoV2.GCM_NONCE)
    }

    private companion object {
        const val SAGLAYICI = "AndroidKeyStore"
        const val TAKMA_AD = "opus_esitleme_kok_v2"
        const val DOSYA = "opus_esitleme_v2"
        const val K_KOK = "kok_sarili"
        const val K_IP = "pc_ip"
        const val K_PORT = "pc_port"
        const val K_PC_ADI = "pc_adi"
        const val K_SON = "son_esitleme_ms"
        const val K_ADRES_BAGLI = "adres_bagli"
        const val K_TEYIT = "teyit_gerek"
        val SARMA_AAD = "opus-v2 kok sarma".toByteArray(Charsets.US_ASCII)
    }
}
