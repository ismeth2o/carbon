package com.opus.sayac.cihaz;

import android.content.Intent;
import android.net.VpnService;
import android.os.ParcelFileDescriptor;

/** Kullanıcının başka bir VPN uygulaması yerine geçer: yalnız 10.9.9.0/24'ü tünele alır. */
public class BaskaVpn extends VpnService {
    private ParcelFileDescriptor tunel;

    @Override
    public int onStartCommand(Intent i, int bayrak, int kimlik) {
        if ("kapat".equals(i.getAction())) {
            onRevoke();
        } else if (tunel == null) {
            tunel = new Builder().setSession("Deneme").addAddress("10.9.9.1", 32).addRoute("10.9.9.0", 24)
                    .allowBypass().establish();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onRevoke() {
        try { if (tunel != null) tunel.close(); } catch (java.io.IOException e) { /* zaten kapalı */ }
        tunel = null;
        super.onRevoke();
    }
}
