package com.opus.sayac.ui

import com.opus.sayac.esit
import com.opus.sayac.test
import com.opus.sayac.arkaplan.PeriyodikIsKarari
import com.opus.sayac.arkaplan.PeriyodikIsKarari.Kurulu

/*
 * Periyodik arka plan eşitlemesi kalıcı bir iş: "zaten kurulu" görülünce dokunulmadığından sonraki sürümde değişen
 * dönem / ağ şartı kurulu telefona hiç ulaşmıyordu (ölçülü işaretli Wi-Fi'de periyodik eşitleme hiç koşmuyordu).
 */
fun periyodikIsTestleri() {
    val donem = 15 * 60 * 1000L
    test("periyodik iş: hiç kurulmamışsa kurulur") {
        esit(true, PeriyodikIsKarari.yenidenKurulmali(null, 2, donem))
    }
    test("periyodik iş: sürümsüz (eski sürümün) ölçülmeyen ağ şartlı işi yenisiyle değiştirilir") {
        esit(true, PeriyodikIsKarari.yenidenKurulmali(Kurulu(null, donem, wifiTasiyici = false), 2, donem))
        esit(true, PeriyodikIsKarari.yenidenKurulmali(Kurulu(null, donem, wifiTasiyici = true), 2, donem))
    }
    test("periyodik iş: sürüm ya da dönem farklıysa yeniden kurulur; aynıysa dokunulmaz (dönem sayacı sıfırlanmaz)") {
        esit(true, PeriyodikIsKarari.yenidenKurulmali(Kurulu(1, donem, true), 2, donem))
        esit(true, PeriyodikIsKarari.yenidenKurulmali(Kurulu(2, 30 * 60 * 1000L, true), 2, donem))
        esit(true, PeriyodikIsKarari.yenidenKurulmali(Kurulu(2, donem, false), 2, donem))
        esit(false, PeriyodikIsKarari.yenidenKurulmali(Kurulu(2, donem, true), 2, donem))
    }
}
