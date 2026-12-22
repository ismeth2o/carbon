// Uçtan uca denemesi için en küçük Android taklitleri (yalnız JVM'de derlenir; uygulamaya girmez).
@file:Suppress("unused", "UNUSED_PARAMETER")
package android.os

object SystemClock { @JvmStatic fun elapsedRealtime(): Long = throw RuntimeException("taklit") }
