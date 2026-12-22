package com.opus.sayac.ui

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/**
 * Kalıcı yazımların tek sıralı yürütücüsü (tur 3, B1). Her iş [yaz] ÇAĞRILDIĞI sırayla, bir öncekinin tamamı (askıya
 * alındığı disk yazımları dahil) bittikten sonra koşar. Sıra yapıyla garanti edilir: iş çağıranın iş parçacığında
 * hemen başlatılır (UNDISPATCHED) ve ilk adımı adil (FIFO) kilidi istemektir; kapsamın dağıtıcısı (Main.immediate ya
 * da olay döngüsü) ve önceki işin nerede askıya alındığı sırayı değiştirmez.
 *
 * Eskiden her yazım ayrı bir `launch` idi: Durdur'un "kuyruğa yaz, sonra süren kaydı sil" işi disk yazımında askıya
 * alınınca arada başlatılan dersin kaydı yazılıyor, sonra silme onu da siliyordu.
 */
class SiraliYazici(private val kapsam: CoroutineScope) {
    private val kilit = Mutex()

    /** [is_] sıraya girer; döndürülen iş beklenebilir. İstisna kapsamın hata işleyicisine gider, sırayı bozmaz. */
    fun yaz(is_: suspend () -> Unit): Job = kapsam.launch(start = CoroutineStart.UNDISPATCHED) { kilit.withLock { is_() } }
}
