package com.opus.sayac.ui

import kotlinx.coroutines.CoroutineExceptionHandler

/**
 * Uzun ömürlü kapsamların hata işleyicisi (tur 2, B6). Kapsamda yakalanmamış bir istisna (ör. PC verisinden türeyen
 * bir değerle engel güncellemesi) süreci ÇÖKERTMEZ: [kaydet] ile kaydedilir, kapsam ve diğer işler sürer
 * (SupervisorJob ile birlikte kullanılır). Eskiden işleyici yoktu: ana iş parçacığındaki istisna uygulamayı
 * kapatıyor, aynı veri her eşitlemede geldiği için açılıp kapanma döngüsü oluyordu. Saf: birim testli.
 * [kaydet] kendisi istisna atarsa yutulur.
 */
fun kapsamHataIsleyici(kaydet: (Throwable) -> Unit): CoroutineExceptionHandler =
    CoroutineExceptionHandler { _, e -> runCatching { kaydet(e) } }
