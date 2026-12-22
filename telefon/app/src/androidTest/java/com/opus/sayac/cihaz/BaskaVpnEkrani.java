package com.opus.sayac.cihaz;

import android.app.Activity;
import android.content.Intent;
import android.net.VpnService;
import android.os.Bundle;

/** Deneme VPN'ini açar. Java: bu paketin kendi sürecinde Kotlin kitaplığı yoktur. */
public class BaskaVpnEkrani extends Activity {
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        boolean kapat = "kapat".equals(getIntent().getAction());
        if (kapat || VpnService.prepare(this) == null) {
            startService(new Intent(this, BaskaVpn.class).setAction(kapat ? "kapat" : null));
        }
        finish();
    }
}
