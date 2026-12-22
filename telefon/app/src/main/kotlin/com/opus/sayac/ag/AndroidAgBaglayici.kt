package com.opus.sayac.ag

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import java.io.IOException
import java.net.DatagramSocket
import java.net.Socket

/**
 * Eşitleme soketlerini Wi-Fi ya da Ethernet ağına bağlar (`Network.bindSocket`). Telefon mobil verideyken PC'nin
 * özel adresi (ör. 10.x) operatör ağına gitmez; böyle bir ağ yoksa IOException -> `AgHatasi.ULASILAMIYOR`.
 * Etkin ağ VPN (engel/ DNS süzgeci) olsa bile alttaki Wi-Fi seçilir. İzin: ACCESS_NETWORK_STATE (manifestte var).
 */
internal class AndroidAgBaglayici(context: Context) : AgBaglayici {
    private val cm = context.applicationContext.getSystemService(ConnectivityManager::class.java)

    private fun yerelAg(): Network {
        val adaylar = buildList {
            cm.activeNetwork?.let { add(it) }
            @Suppress("DEPRECATION")
            addAll(cm.allNetworks)
        }
        for (n in adaylar) {
            val y = cm.getNetworkCapabilities(n) ?: continue
            if (y.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue
            if (y.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || y.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) {
                return n
            }
        }
        throw IOException("Wi-Fi / Ethernet ağı yok")
    }

    override fun bagla(s: Socket) = yerelAg().bindSocket(s)

    override fun bagla(s: DatagramSocket) = yerelAg().bindSocket(s)

    override fun arayuzAdi(): String? = try {
        cm.getLinkProperties(yerelAg())?.interfaceName
    } catch (e: Exception) {
        null
    }
}
