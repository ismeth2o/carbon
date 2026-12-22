import java.io.ByteArrayOutputStream
import java.security.SecureRandom
import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

// Sürüm numarası (tur 3, B11): SON COMMIT'in zamanından (git committer zamanı, UTC) 1 Ocak 2026'dan bu yana geçen dakika.
// Eskiden derleyen makinenin saatinden alınıyordu: PC saati gerideyse yeni APK "eski" sayılıp kurulmuyor, her
// yapılandırmada değer değiştiği için yapı yeniden üretilemiyordu. Bilgisayarda ve GitHub'da aynı commit aynı numarayı
// verir; yeni commit (rebase/birleştirme dahil) daha büyük numara. Aynı commit'ten iki yapı aynı numarayı taşır (Android
// eşit numarayı üzerine kurar). GECIS_PAYI: eski (derleme saatli) numarayla kurulmuş uygulamanın üzerine, en çok iki
// hafta önceki bir commit'ten derlenen APK da kurulabilsin. git yoksa (kaynak arşivi) eski kural: derleme saati.
val commitSaniyesi: Long? = runCatching {
    providers.exec {
        commandLine("git", "log", "-1", "--format=%ct")
        isIgnoreExitValue = true
    }.standardOutput.asText.get().trim().toLongOrNull()
}.getOrNull()
val GECIS_PAYI = 1_000L + 14L * 24 * 60
val surumKodu: Int = ((commitSaniyesi ?: (System.currentTimeMillis() / 1000L)) / 60L - 29_453_760L + GECIS_PAYI).toInt()

// Tur 2, B4: telefonda GÜNLÜK kullanılacak yapı hata ayıklanamaz olmalı (debug APK'da `adb shell run-as` ile engel ve
// süre kayıtları değiştirilebiliyordu). `gradlew installYayin` release yapısını (isDebuggable = false, R8) YEREL bir
// anahtarla imzalayıp kurar: telefon/yerel-imza.properties (depo dışı; .gitignore). Anahtar bir kez
// `gradlew yerelAnahtarUret` ile üretilir (README). İmza yalnız installYayin/assembleYayin istendiğinde eklenir: GitHub
// yayın işi release APK'yı eskisi gibi imzasız derleyip ayrı işte imzalar. `installDebug` geliştirme için aynen kalır.
// Tur 3, B8: anahtar yoksa installYayin artık bu bilgisayarın debug anahtarına DÜŞMEZ (aynı anahtarla imzalı debug APK
// üzerine kurulup run-as açılabildiği için koruma boşa çıkıyordu); açık talimatla durur. Bilerek eski yolla sürdürmek
// için: `-Pcarbon.debugAnahtariylaYayin=true` (zayıf koruma).
val yerelYayin: Boolean = gradle.startParameter.taskNames.any { it.substringAfterLast(':') in setOf("installYayin", "assembleYayin") }
val yerelImzaDosyasi: File = rootProject.file("yerel-imza.properties")
val debugAnahtariylaYayin: Boolean = providers.gradleProperty("carbon.debugAnahtariylaYayin").orNull == "true"
if (yerelYayin && !yerelImzaDosyasi.exists() && !debugAnahtariylaYayin) {
    throw GradleException(
        """
        |installYayin: yerel imza anahtarı yok (telefon/yerel-imza.properties).
        |Debug anahtarıyla imzalı yayın yapısının üzerine installDebug kurulup 'run-as' ile kayıtlar değiştirilebildiği için
        |artık varsayılan değil. BİR KEZ yapılacaklar (telefon klasöründe, PowerShell):
        |  1) Carbon'u bilgisayarla eşitle (gönderilmemiş ders kalmasın).
        |  2) .\gradlew yerelAnahtarUret
        |  3) adb uninstall com.carbon.sayac   (imza değiştiği için gerekir; telefondaki uygulama verisi silinir, PC ile
        |     yeniden eşleştirmen gerekir)
        |  4) .\gradlew installYayin
        |telefon/yerel-imza.jks ve telefon/yerel-imza.properties dosyalarını yedekle: kaybolursa yine kaldırıp kurmak gerekir.
        |GitHub'daki yayın da aynı anahtarla imzalanmalı (CARBON_IMZA_ANAHTARI / CARBON_IMZA_SIFRESI, ad: carbon).
        |Şimdilik eski yolla (bu bilgisayarın debug anahtarı, zayıf koruma) sürdürmek için:
        |  .\gradlew installYayin -Pcarbon.debugAnahtariylaYayin=true
        """.trimMargin()
    )
}

android {
    namespace = "com.opus.sayac"
    compileSdk = 37

    defaultConfig {
        // Carbon (16 Aralık 2026): uygulama kimliği yeni ad. Kod paketi (namespace) com.opus.sayac kalır.
        applicationId = "com.carbon.sayac"
        // minSdk 33: kullanıcının tek hedef cihazı Android 13 (API 33). Daha eskisi için uyumluluk kodu
        // (bildirim izni, VpnService/ön plan servisi ayrıntıları) yazmamak için alt sınır bu cihazda tutuldu.
        minSdk = 33
        targetSdk = 37
        versionCode = surumKodu
        versionName = "0.1.$surumKodu"
        testInstrumentationRunner = "com.opus.sayac.cihaz.CihazKosucusu"      // src/androidTest: JUnit'siz, yalnız öykünücü
    }

    signingConfigs {
        if (yerelYayin && yerelImzaDosyasi.exists()) {
            val p = Properties().apply { yerelImzaDosyasi.inputStream().use { load(it) } }
            create("yerel") {
                storeFile = rootProject.file(p.getProperty("storeFile") ?: error("yerel-imza.properties: storeFile yok"))
                storePassword = p.getProperty("storePassword")
                keyAlias = p.getProperty("keyAlias")
                keyPassword = p.getProperty("keyPassword") ?: p.getProperty("storePassword")
            }
        }
    }

    buildTypes {
        // Yayın APK'sı (Ayarlar › Sürümü güncelle): GitHub'da imzasız derlenir, imza ayrı bir işte, depo kodu
        // çalıştırılmadan atılır (.github/workflows/telefon.yml › yayinla). Yayın işi varsayılan olarak BU APK'yı imzalar
        // (debug APK yalnız vars.CARBON_YAYIN_TURU=debug açıkça verilirse); imzalı dosya hata ayıklanabilir görünürse
        // yayın durur. Bilgisayardan günlük kurulum: `installYayin` (bu yapı, yerel anahtarla). `installDebug` ile
        // kurulan APK hata ayıklanabilir: yalnız geliştirme içindir.
        release {
            isDebuggable = false
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (yerelYayin) {
                signingConfig = signingConfigs.findByName("yerel")
                    ?: signingConfigs.getByName("debug").takeIf { debugAnahtariylaYayin }
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
    }
    testOptions {
        unitTests.all {
            // Üçüncü taraf test çatısı (JUnit) onaylı değil; birim testler aşağıdaki `birimTest` görevinde
            // düz Kotlin ile koşar. Standart Test görevi test bulamayınca hata vermesin.
            it.failOnNoDiscoveredTests.set(false)
        }
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.foundation)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.activity.compose)
    implementation(libs.kotlinx.coroutines.android)
}

// Birim testler: src/test/kotlin altındaki `com.opus.sayac.TestKosucuKt` düz Kotlin main'i (JUnit yok).
// Çalıştırma: gradlew birimTest  (testDebugUnitTest de bunu tetikler).
val birimTest = tasks.register<JavaExec>("birimTest") {
    group = "verification"
    description = "veri/ paketinin JVM birim testlerini (JUnit'siz) çalıştırır."
    mainClass.set("com.opus.sayac.TestKosucuKt")
    jvmArgs("-Dstdout.encoding=UTF-8", "-Dfile.encoding=UTF-8")
}
afterEvaluate {
    val testGorevi = tasks.named<Test>("testDebugUnitTest")
    // Standart Test görevinin sınıf yolu (test + uygulama sınıfları + bağımlılıklar + taklit android.jar) aynen kullanılır.
    birimTest.configure { classpath = testGorevi.get().classpath }
    testGorevi.configure { dependsOn(birimTest) }
}

// B4: yerel, hata ayıklanamaz kurulum (yukarıdaki açıklama). Kullanım (telefon/ içinde): `.\gradlew installYayin`.
tasks.register("installYayin") {
    group = "install"
    description = "Hata ayıklanamaz release yapısını yerel anahtarla imzalayıp bağlı telefona kurar (günlük kullanım)."
    dependsOn("installRelease")
}
// Tur 3, B8: installYayin'in yerel imza anahtarını bir kez üretir (JDK'nın keytool'u; şifre rastgele, yalnız
// telefon/yerel-imza.properties'e yazılır; ikisi de .gitignore'da). Var olan anahtarın üzerine yazmaz.
tasks.register("yerelAnahtarUret") {
    group = "install"
    description = "installYayin için yerel imza anahtarını bir kez üretir (telefon/yerel-imza.jks + yerel-imza.properties)."
    val ozellik = yerelImzaDosyasi
    val ks = rootProject.file("yerel-imza.jks")
    doLast {
        if (ozellik.exists() || ks.exists()) {
            throw GradleException("yerel-imza.properties / yerel-imza.jks zaten var: üzerine yazılmaz (eski anahtar kaybolurdu).")
        }
        val harfler = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        val r = SecureRandom()
        val sifre = (1..32).map { harfler[r.nextInt(harfler.length)] }.joinToString("")
        val windows = System.getProperty("os.name").lowercase().contains("win")
        val keytool = File(System.getProperty("java.home"), "bin/keytool" + if (windows) ".exe" else "")
        val p = ProcessBuilder(
            keytool.path, "-genkeypair", "-keystore", ks.path, "-storetype", "PKCS12", "-alias", "carbon",
            "-keyalg", "RSA", "-keysize", "4096", "-validity", "36500", "-dname", "CN=Carbon yerel",
            "-storepass:env", "CARBON_YEREL_SIFRE", "-keypass:env", "CARBON_YEREL_SIFRE",
        ).apply { environment()["CARBON_YEREL_SIFRE"] = sifre; inheritIO() }.start()
        if (p.waitFor() != 0) throw GradleException("keytool başarısız oldu; anahtar üretilmedi.")
        ozellik.writeText("storeFile=yerel-imza.jks\nstorePassword=$sifre\nkeyAlias=carbon\nkeyPassword=$sifre\n")
        println("Anahtar üretildi: ${ks.path}. Bu iki dosyayı yedekle. Sonraki adım (bir kez): adb uninstall com.carbon.sayac, sonra installYayin.")
    }
}
tasks.register("assembleYayin") {
    group = "build"
    description = "Hata ayıklanamaz, yerel anahtarla imzalı release APK'sını derler (app/build/outputs/apk/release)."
    dependsOn("assembleRelease")
}

// VPN süzgecinin öykünücü testi (src/androidTest; ek kütüphane yok). Açık bir öykünücü ister, gerçek telefonda bir şey yapmaz.
tasks.register<Exec>("vpnCihazTesti") {
    group = "verification"
    description = "Açık öykünücüde VPN süzgecini gerçek Android üzerinde dener."
    dependsOn("assembleDebug", "assembleDebugAndroidTest")
    val adb = androidComponents.sdkComponents.adb.get().asFile.path
    val apk = layout.buildDirectory.dir("outputs/apk").get().asFile
    val cikti = ByteArrayOutputStream()
    standardOutput = cikti
    doFirst {
        for (f in listOf("debug/app-debug.apk", "androidTest/debug/app-debug-androidTest.apk")) {
            val s = ProcessBuilder(adb, "-e", "install", "-r", "-t", apk.resolve(f).path).redirectErrorStream(true).start()
            val metin = s.inputStream.bufferedReader().readText()
            check(s.waitFor() == 0) { "Öykünücüye kurulamadı: $metin" }
        }
    }
    commandLine(adb, "-e", "shell", "am", "instrument", "-w", "com.carbon.sayac.test/com.opus.sayac.cihaz.CihazKosucusu")
    doLast {
        println(cikti.toString("UTF-8"))
        check("CIHAZ-TESTI TAMAM" in cikti.toString("UTF-8")) { "VPN cihaz testi geçmedi" }
    }
}
