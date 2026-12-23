package com.luap.okpicker

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.os.Handler
import android.webkit.JavascriptInterface
import androidx.core.content.FileProvider

/** The page's calls (panel/src/bridge.ts). They arrive on a WebView thread, so nearly all go over to the main one. */
class PanelBridge(private val service: OverlayService, private val main: Handler) {
    @JavascriptInterface fun ready() = main.post {
        service.pageReady()
    }.let {}

    @JavascriptInterface fun setColor(r: Int, g: Int, b: Int) {
        service.client?.setColor(r, g, b)
    }

    @JavascriptInterface fun copy(text: String) = main.post {
        service.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("colour", text))
    }.let {}

    @JavascriptInterface fun frame(action: String) = main.post {
        when (action) {
            "close" -> service.hideAll()

            "minimize", "restore" -> service.windows?.minimize(action == "minimize")

            "compact:on", "compact:off" -> service.windows?.compact(action == "compact:on")

            else -> if (action.startsWith("fit:")) {
                service.windows?.fit(action.removePrefix("fit:").toIntOrNull() ?: 0)
            }
        }
    }.let {}

    @JavascriptInterface fun dragTitle(phase: String, x: Double, y: Double) = main.post {
        if (phase == "start") service.windows?.startGesture("move")
    }.let {}

    @JavascriptInterface fun resize(edge: String, phase: String, x: Double, y: Double) = main.post {
        if (phase == "start") service.windows?.startGesture(edge)
    }.let {}

    // A file from the page (a palette) to the share sheet, via the cache + FileProvider.
    @JavascriptInterface fun share(name: String, mime: String, base64: String) = main.post {
        runCatching {
            val file = service.cacheFile(name, base64)
            val uri = FileProvider.getUriForFile(service, "${service.packageName}.files", file)
            val send = Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, uri)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            send.clipData = ClipData.newRawUri(file.name, uri) // carries the grant to the chosen app
            start(Intent.createChooser(send, "Share ${file.name}"))
        }.onFailure { service.failedFile("Not shared", it) }
    }.let {}

    // The same file to Android's Save dialog, so it lands on the tablet (SaveActivity writes it).
    @JavascriptInterface fun save(name: String, mime: String, base64: String) = main.post {
        runCatching {
            val file = service.cacheFile(name, base64)
            start(
                Intent(service, SaveActivity::class.java)
                    .putExtra(SaveActivity.EXTRA_NAME, file.name)
                    .putExtra(SaveActivity.EXTRA_MIME, mime)
                    .putExtra(SaveActivity.EXTRA_PATH, file.path)
            )
        }.onFailure { service.failedFile("Not saved", it) }
    }.let {}

    /** both come back through FetchActivity, as onFile and onPaste */
    @JavascriptInterface fun open() = fetch("open")

    @JavascriptInterface fun paste() = fetch(FetchActivity.PASTE)

    private fun fetch(what: String) = main.post {
        start(Intent(what, null, service, FetchActivity::class.java))
    }.let {}

    @JavascriptInterface fun setDisplay(mode: String) = main.post {
        service.windows?.display(mode)
    }.let {}

    @JavascriptInterface fun pair() = main.post {
        start(Intent(service, PairActivity::class.java))
    }.let {}

    // works unpaired too: that is when a report is wanted most
    @JavascriptInterface fun sendReport() = main.post {
        service.sendReport()
    }.let {}

    @JavascriptInterface fun focus(on: Boolean) = main.post { service.windows?.setFocusable(on) }.let {}

    // The panel's eyedropper: CSP's own, by holding Alt while the user taps the canvas.
    @JavascriptInterface fun eyedropper(on: Boolean) {
        service.altHeld = on
        service.client?.holdAlt(on)
    }

    private fun start(intent: Intent) = service.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
}
