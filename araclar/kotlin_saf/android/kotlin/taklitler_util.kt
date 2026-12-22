@file:Suppress("unused", "UNUSED_PARAMETER")
package android.util

class AtomicFile(f: java.io.File) {
    fun readFully(): ByteArray = ByteArray(0)
    fun startWrite(): java.io.FileOutputStream = throw UnsupportedOperationException()
    fun finishWrite(s: java.io.FileOutputStream) {}
    fun failWrite(s: java.io.FileOutputStream) {}
    fun delete() {}
}
