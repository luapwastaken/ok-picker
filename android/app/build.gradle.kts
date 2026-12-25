import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
}

// Release signing: a properties file outside the repo (storeFile, storePassword, keyAlias, keyPassword), named by the
// Gradle property okpicker.signing, e.g. in ~/.gradle/gradle.properties. Without it the release APK comes out unsigned.
val signing = providers.gradleProperty("okpicker.signing").orNull?.let { f ->
    Properties().apply { file(f).inputStream().use { load(it) } }
}

android {
    namespace = "com.luap.okpicker"
    compileSdk = 37

    defaultConfig {
        applicationId = "com.luap.okpicker"
        minSdk = 33
        targetSdk = 36
        versionCode = 6
        versionName = "2.0.0-beta.4"
    }

    signingConfigs {
        if (signing != null) {
            create("release") {
                storeFile = file(signing.getProperty("storeFile"))
                storePassword = signing.getProperty("storePassword")
                keyAlias = signing.getProperty("keyAlias")
                keyPassword = signing.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        getByName("release") {
            signingConfig = signingConfigs.findByName("release")
        }
        // Device QA with WebView DevTools without uninstalling the release: same key, so it installs over it.
        create("qa") {
            initWith(getByName("release"))
            isDebuggable = true
            signingConfig = signingConfigs.findByName("release")
            matchingFallbacks += "release"
        }
    }

    // The panel, built first: npm run build at the top of the repository.
    sourceSets.getByName("main").assets.srcDir("../../panel/dist")

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

dependencies {
    implementation(project(":cspremote"))
    implementation(libs.zxing.core)
    implementation(libs.androidx.core)
}
