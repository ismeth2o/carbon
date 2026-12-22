package com.opus.sayac.engel

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.util.Log
import java.net.InetAddress

/** Uygulamanın (bizim uid'in) varsayılan ağı. Kendi VPN'imizden muaf olduğumuz için bu, alttaki gerçek ağdır. */
internal data class AgBilgisi(
    val ag: Network? = null,
    val ustDns: List<InetAddress> = emptyList(),
    /** Katı Özel DNS (DoT ana makine adı) açık: sistem çözücüsü VPN DNS'ini atlar. */
    val ozelDns: Boolean = false,
    /** Varsayılan ağ bir VPN (bizimki değil: biz kendimizi kendi VPN'imizden çıkarırız). */
    val vpn: Boolean = false,
)

/** Ağ değişimlerini izler ve süzgecin kullanacağı gerçek ağı / üst DNS'i seçer (itme tabanlı, yoklama yok). */
internal class AgIzleyici(private val baglam: Context, private val degisti: (AgBilgisi) -> Unit) {
    private class AgKaydi(var yetenek: NetworkCapabilities? = null, var baglanti: LinkProperties? = null)

    private val agKilidi = Any()
    private var varsayilan: Network? = null
    private val varsayilanKaydi = AgKaydi()
    /** VPN olmayan, internetli ağlar. Kendi VPN'imiz açıkken uygulamanın varsayılan ağı VPN görünebilir
     *  (öykünücüde görüldü); üst DNS bu yüzden gerçek ağlardan seçilir. */
    private val gercekAglar = LinkedHashMap<Network, AgKaydi>()

    private fun puan(k: AgKaydi): Int {
        val y = k.yetenek ?: return 0
        var p = 0
        if (y.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) p += 4
        if (y.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || y.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) p += 2
        if (k.baglanti?.dnsServers?.isNotEmpty() == true) p += 1
        return p
    }

    private fun yayinla() {
        val bilgi = synchronized(agKilidi) {
            val vpn = varsayilanKaydi.yetenek?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true
            val aday: Pair<Network?, AgKaydi>? = if (!vpn && varsayilan != null) {
                varsayilan to varsayilanKaydi
            } else {
                gercekAglar.entries.maxByOrNull { puan(it.value) }?.let { it.key to it.value }
            }
            val lp = aday?.second?.baglanti
            AgBilgisi(
                ag = aday?.first,
                ustDns = lp?.dnsServers.orEmpty()
                    .filterNot { it.isAnyLocalAddress || it.isLoopbackAddress || it.hostAddress == OpusVpnServisi.SANAL_DNS },
                ozelDns = varsayilanKaydi.baglanti?.privateDnsServerName != null || lp?.privateDnsServerName != null,
                vpn = vpn,
            )
        }
        degisti(bilgi)
    }

    fun basla() {
        val cm = baglam.getSystemService(ConnectivityManager::class.java) ?: return
        try {
            cm.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                    synchronized(agKilidi) { varsayilan = network; varsayilanKaydi.yetenek = caps }
                    yayinla()
                }
                override fun onLinkPropertiesChanged(network: Network, lp: LinkProperties) {
                    synchronized(agKilidi) { varsayilan = network; varsayilanKaydi.baglanti = lp }
                    yayinla()
                }
                override fun onLost(network: Network) {
                    synchronized(agKilidi) {
                        if (network == varsayilan) { varsayilan = null; varsayilanKaydi.yetenek = null; varsayilanKaydi.baglanti = null }
                    }
                    yayinla()
                }
            })
            val istek = NetworkRequest.Builder()
                .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
                .build()
            cm.registerNetworkCallback(istek, object : ConnectivityManager.NetworkCallback() {
                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                    synchronized(agKilidi) { gercekAglar.getOrPut(network) { AgKaydi() }.yetenek = caps }
                    yayinla()
                }
                override fun onLinkPropertiesChanged(network: Network, lp: LinkProperties) {
                    synchronized(agKilidi) { gercekAglar.getOrPut(network) { AgKaydi() }.baglanti = lp }
                    yayinla()
                }
                override fun onLost(network: Network) {
                    synchronized(agKilidi) { gercekAglar.remove(network) }
                    yayinla()
                }
            })
        } catch (e: RuntimeException) {
            Log.w("OpusEngel", "Ağ izlenemiyor: ${e.javaClass.simpleName}")
        }
    }
}
