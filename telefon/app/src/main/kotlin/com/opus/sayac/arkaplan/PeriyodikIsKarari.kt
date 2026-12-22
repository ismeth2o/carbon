package com.opus.sayac.arkaplan

/**
 * Periyodik arka plan eşitlemesinin ([EsitlemeIsi]) kurulu hâli yeniden kurulmalı mı? İş kalıcıdır (yeniden
 * başlatmada sürer); eskiden "zaten kurulu" görülünce hiç dokunulmuyordu ve sonraki bir sürümde değişen dönem ya da ağ
 * şartı kurulu telefona hiç ulaşmıyordu. Kurulan işe [EsitlemeIsi.KURULUM_SURUMU] eklenir; sürüm ya da dönem farklıysa
 * (ya da iş yoksa) yeniden kurulur. Aynıysa dokunulmaz: her açılışta yeniden kurmak dönem sayacını sıfırlar.
 * Saf: birim testli.
 */
object PeriyodikIsKarari {
    /** Kurulu işin özeti; [surum] null: sürüm bilgisi olmadan kurulmuş (eski sürüm). */
    data class Kurulu(val surum: Int?, val donemMs: Long, val wifiTasiyici: Boolean)

    fun yenidenKurulmali(kurulu: Kurulu?, surum: Int, donemMs: Long): Boolean =
        kurulu == null || kurulu.surum != surum || kurulu.donemMs != donemMs || !kurulu.wifiTasiyici
}
