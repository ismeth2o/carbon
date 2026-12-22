pluginManagement {
    repositories {
        // Yalnız resmî kaynaklar: Google Maven (AGP, AndroidX) ve Maven Central (JetBrains Kotlin yapıtları).
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "OpusSayac"
include(":app")
