package com.luap.okpicker

import android.content.ClipboardManager
import android.content.Intent
import android.os.Bundle
import android.provider.OpenableColumns
import android.widget.Toast
import java.io.File

// What only an app's own screen may do, for the panel, which is an overlay: Android's file picker (Open), and reading
// the clipboard (Paste). Either goes back to the service, and from there to the page.
class FetchActivity : DialogActivity() {
    private val paste get() = intent.action == PASTE

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        if (b != null || paste) return // recreated while the picker was up; the clipboard waits for the focus
        // any type: Android knows none for .aco, .ase, .gpl and most of the others
        val ask = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
        startActivityForResult(ask, 1)
    }

    override fun onWindowFocusChanged(on: Boolean) {
        if (!on || !paste || isFinishing) return
        val text = getSystemService(ClipboardManager::class.java).primaryClip?.takeIf {
            it.itemCount > 0
        }?.getItemAt(0)?.coerceToText(this)
        // an Intent holds about 1 MB; no list of colours comes near this
        startService(
            Intent(this, OverlayService::class.java).setAction(OverlayService.ACTION_PASTED).putExtra(
                OverlayService.EXTRA_DATA,
                text?.take(100_000)?.toString() ?: ""
            )
        )
        finish()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        val uri = data?.data
        if (res == RESULT_OK && uri != null) {
            runCatching {
                val name =
                    contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                        if (it.moveToFirst()) it.getString(0) else null
                    }
                        ?: "file"
                val file = File(cacheDir, "opened")
                contentResolver.openInputStream(uri)!!.use { from -> file.outputStream().use { from.copyTo(it) } }
                if (file.length() > MAX) error("the file is over ${MAX / 1024 / 1024} MB")
                startService(
                    Intent(this, OverlayService::class.java).setAction(OverlayService.ACTION_OPENED)
                        .putExtra(OverlayService.EXTRA_NAME, name)
                        .putExtra(OverlayService.EXTRA_DATA, file.path)
                )
            }.onFailure {
                val why = it.message ?: it.javaClass.simpleName
                Toast.makeText(this, "Not opened: $why", Toast.LENGTH_LONG).show()
            }
        }
        finish()
    }

    companion object {
        const val PASTE = "paste"
        private const val MAX = 20L * 1024 * 1024
    }
}
