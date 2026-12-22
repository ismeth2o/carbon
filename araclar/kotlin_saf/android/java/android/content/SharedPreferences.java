// Uçtan uca denemesi için Android taklidi (yalnız JVM; araclar/esitleme_kotlin_uctan_uca.py).
package android.content;
public interface SharedPreferences {
    java.util.Map<String, ?> getAll();
    String getString(String k, String d);
    long getLong(String k, long d);
    int getInt(String k, int d);
    boolean getBoolean(String k, boolean d);
    boolean contains(String k);
    Editor edit();
    interface Editor {
        Editor putString(String k, String v); Editor putLong(String k, long v); Editor putInt(String k, int v);
        Editor putBoolean(String k, boolean v); Editor remove(String k); Editor clear(); void apply(); boolean commit();
    }
}
