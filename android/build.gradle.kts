plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.jvm) apply false
}

// ./gradlew ktlint checks the Kotlin, ./gradlew ktlintFormat also puts it in shape
val ktlint by configurations.creating {
    attributes { attribute(Bundling.BUNDLING_ATTRIBUTE, objects.named(Bundling.SHADOWED)) }
}
dependencies { ktlint("com.pinterest.ktlint:ktlint-cli:1.8.0") }
for ((name, extra) in listOf("ktlint" to emptyList(), "ktlintFormat" to listOf("-F"))) {
    tasks.register<JavaExec>(name) {
        group = "verification"
        classpath = ktlint
        mainClass = "com.pinterest.ktlint.Main"
        jvmArgs("--add-opens=java.base/java.lang=ALL-UNNAMED")
        args(extra + listOf("**/src/**/*.kt", "**/*.gradle.kts", "!**/build/**"))
    }
}
