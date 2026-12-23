package com.luap.okpicker

import android.content.Context
import android.util.Base64
import java.io.File

private const val MAX_SHARE = 2 * 1024 * 1024

/** the page's bytes as a file in the cache; only the latest stays */
internal fun Context.cacheFile(name: String, base64: String): File {
    if (base64.length > MAX_SHARE * 4 / 3 + 8) error("the file is over ${MAX_SHARE / 1024} KB")
    val bytes = Base64.decode(base64, Base64.DEFAULT)
    if (bytes.size > MAX_SHARE) error("the file is over ${MAX_SHARE / 1024} KB")
    val dir = File(cacheDir, "share").apply {
        deleteRecursively()
        mkdirs()
    }
    val safe = name.replace(Regex("[^A-Za-z0-9._ -]"), "_").trimStart('.').ifEmpty { "file" }
    return File(dir, safe).apply { writeBytes(bytes) }
}
