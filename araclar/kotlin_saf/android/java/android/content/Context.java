// Uçtan uca denemesi için Android taklidi (yalnız JVM; araclar/esitleme_kotlin_uctan_uca.py).
package android.content;
public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public abstract Context getApplicationContext();
    public abstract android.content.pm.PackageManager getPackageManager();
    public abstract String getPackageName();
    public abstract java.io.File getFilesDir();
    public abstract SharedPreferences getSharedPreferences(String n, int m);
}
