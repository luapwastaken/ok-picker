package com.luap.okpicker

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import android.util.Base64
import java.io.File

private const val MAX_SHARE = 2 * 1024 * 1024

/** what a file name cannot hold; letters of any script stay */
private val NOT_IN_A_NAME = Regex("[\\\\/:*?\"<>|\\x00-\\x1f]")

/** what Android calls the file, which may be another name than the one that was offered */
internal fun Context.nameOf(uri: Uri): String? =
    contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
        if (it.moveToFirst()) it.getString(0) else null
    }

/** the page's bytes as a file in the cache; only the latest stays */
internal fun Context.cacheFile(name: String, base64: String): File {
    if (base64.length > MAX_SHARE * 4 / 3 + 8) error("the file is over ${MAX_SHARE / 1024} KB")
    val bytes = Base64.decode(base64, Base64.DEFAULT)
    if (bytes.size > MAX_SHARE) error("the file is over ${MAX_SHARE / 1024} KB")
    val dir = File(cacheDir, "share").apply {
        deleteRecursively()
        mkdirs()
    }
    val safe = name.replace(NOT_IN_A_NAME, "_").trimStart('.').ifEmpty { "file" }
    return File(dir, safe).apply { writeBytes(bytes) }
}
