package com.luap.okpicker

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.graphics.Color
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.util.Base64
import android.util.Log
import android.widget.Toast
import com.luap.cspremote.ColorState
import com.luap.cspremote.ConnectionState
import com.luap.cspremote.CspClient
import com.luap.cspremote.CspListener
import com.luap.cspremote.QrConfig
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import org.json.JSONObject

internal const val TAG = "OkPicker"

// Keeps the CSP connection and decides what is on screen. The square and the panel are in PickerWindows.kt, what the page
// asks for comes through PanelBridge.kt.
class OverlayService :
    Service(),
    CspListener {
    private lateinit var store: PairStore
    private val ui by lazy { getSharedPreferences("ui", MODE_PRIVATE) }
    private val main = Handler(Looper.getMainLooper())

    /** null without the permission to draw over other apps */
    internal var windows: PickerWindows? = null
        private set

    @Volatile internal var client: CspClient? = null
    private var status = JSONObject().put("state", "unpaired")
    private var color: ColorState? = null
    private var spec: String? = null

    private var hidden = false // Close: both windows away until Show
    private var panelOpen = false // the panel is out (the square always shows, when anything does)
    private var cspFront = true // Clip Studio is on screen; stays true without Usage access
    private var capturing = false // reading CSP's QR: nothing of ours on screen
    private var pairNote: String? = null // why the last pairing failed, shown while unpaired
    private val events = ArrayDeque<String>() // pairing and connection changes, for Send report
    private var watch: CspWatch? = null
    private var destroyed = false

    @Volatile private var altHeld = false

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        store = PairStore(this)
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CHANNEL, "OK Picker", NotificationManager.IMPORTANCE_LOW))
        foreground(ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        if (!Settings.canDrawOverlays(this)) {
            stopSelf()
            return
        }
        val bridge = PanelBridge(this, main)
        val made = PickerWindows(this, ui, { panelOpen }, ::showPanel) { onTouch ->
            panelWeb(this, bridge, onTouch) { main.post { if (!destroyed) windows?.rebuildWeb() } }
        }
        windows = made
        connect()
        panelOpen = made.mode == "tab" // started with the tablet: Keep open shows the panel, pop-up just the square
        startWatch()
        DialogActivity.changed = ::applyVisibility
        applyVisibility()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_SHOW -> if (windows != null) {
                hidden = false
                startWatch()
                showPanel(true)
                notifyStatus()
            }

            ACTION_HIDE -> hideAll()

            ACTION_STOP -> stopSelf()

            ACTION_PAIRED -> {
                pairNote = null
                connect()
            }

            ACTION_PAIR_FAILED -> {
                pairFailed(intent.getStringExtra(EXTRA_WHY) ?: "no reason given")
                connect()
            }

            ACTION_PASTED -> js("onPaste", JSONObject.quote(intent.getStringExtra(EXTRA_DATA) ?: ""))

            ACTION_OPENED -> File(intent.getStringExtra(EXTRA_DATA) ?: "").takeIf { it.isFile }?.let {
                js(
                    "onFile",
                    JSONObject.quote(intent.getStringExtra(EXTRA_NAME) ?: it.name) + ",\"" +
                        Base64.encodeToString(it.readBytes(), Base64.NO_WRAP) +
                        "\""
                )
                it.delete()
            }

            ACTION_PAIR_CAPTURE -> capture(
                intent.getIntExtra(EXTRA_CODE, 0),
                intent.getParcelableExtra(EXTRA_DATA, Intent::class.java)
            )
        }
        return START_STICKY
    }

    override fun onDestroy() {
        destroyed = true
        DialogActivity.changed = null
        watch?.stop()
        client?.close()
        main.removeCallbacksAndMessages(null)
        windows?.remove()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        windows?.placeIcon()
        windows?.placePanel()
    }

    // ---- CSP ----

    private fun connect() {
        client?.close()
        client = null
        status = JSONObject().put("state", "connecting")
        if (!store.paired) {
            onConnection(ConnectionState.Unpaired)
            return
        }
        client = CspClient(
            store.ips, store.port, store.generation, store.qrPassword, store.savedPassword, this,
            pollMs = pollMs()
        ).also { it.start() }
    }

    override fun onConnection(state: ConnectionState) = main.post {
        if (destroyed) return@post
        // tried again every few seconds while CSP is away: the reason stays on screen, and the panel keeps its height
        if (state == ConnectionState.Connecting && status.optString("state") == "disconnected") return@post
        if (state == ConnectionState.Connected) pairNote = null
        // the last pairing's failure stays on screen until a pairing works, also where an older, void one is still saved
        status = when (state) {
            ConnectionState.Unpaired -> JSONObject().put("state", "unpaired")
                .apply { pairNote?.let { put("detail", it) } }

            ConnectionState.Connecting -> JSONObject().put("state", "connecting")

            ConnectionState.Connected -> JSONObject().put("state", "connected")

            is ConnectionState.Refused -> JSONObject().put("state", "unpaired")
                .put(
                    "detail",
                    pairNote ?: "CSP refused the login (${state.reason}). " +
                        "Open Connect to smartphone in CSP and Pair again."
                )

            is ConnectionState.Disconnected -> JSONObject().put("state", "disconnected")
                .put("detail", pairNote ?: lost(state.reason))
        }
        Log.i(TAG, "connection: $status")
        event("${status.optString("state")}${status.optString("detail").let { if (it.isEmpty()) "" else ": $it" }}")
        js("onStatus", status.toString())
        notifyStatus()
    }.let {}

    /** a lost or failed connection in words, with the system's own message kept for reports */
    private fun lost(raw: String) = when {
        "ECONNREFUSED" in raw ->
            "CSP isn't accepting the picker (connection refused on port ${store.port}). " +
                "Is CSP open? After a restart of CSP, open Connect to smartphone once."

        raw.startsWith("login") -> "CSP isn't ready for the picker yet ($raw)"

        "ETIMEDOUT" in raw || "timed out" in raw || "after 3000ms" in raw -> "CSP didn't answer in time ($raw)"

        "ENETUNREACH" in raw || "EHOSTUNREACH" in raw -> "No network route to CSP ($raw)"

        "reset" in raw || "closed" in raw || "EOF" in raw ->
            "CSP closed the connection ($raw). " +
                "Tapping the phone icon in CSP does this; then Pair again."

        else -> "Lost CSP: $raw"
    }

    private fun event(what: String) {
        val time = SimpleDateFormat("HH:mm:ss", Locale.ROOT).format(Date())
        events.addLast("$time $what")
        while (events.size > 40) events.removeFirst()
    }

    internal fun failedFile(what: String, e: Throwable) {
        val msg = "$what: ${e.message ?: e.javaClass.simpleName}"
        Log.w(TAG, msg)
        event(msg)
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
    }

    private fun pairFailed(why: String) {
        pairNote = "Pairing failed: $why."
        Log.w(TAG, pairNote!!)
        event(pairNote!!)
    }

    override fun onColor(state: ColorState) = main.post {
        if (destroyed) return@post
        color = state
        windows?.colour(if (state.transparent) Color.TRANSPARENT else Color.rgb(state.r, state.g, state.b))
        sendColor()
    }.let {}

    override fun onPasswordRotated(password: String) {
        store.saveRotated(password)
    }

    override fun onServerSpec(version: String) {
        spec = version
    }

    private fun sendColor() {
        val s = color ?: return
        js(
            "onCspColor",
            JSONObject().put("r", s.r).put("g", s.g).put("b", s.b).put("index", s.index)
                .put("transparent", s.transparent).put("canSet", s.canSet).toString()
        )
        val sub = s.sub.rgb()
        val bytes = JSONObject().put("r", Color.red(sub)).put("g", Color.green(sub)).put("b", Color.blue(sub))
        js("onSubColor", bytes.toString())
    }

    // ---- pairing: one frame of the screen while CSP shows its QR ----

    private fun capture(code: Int, data: Intent?) {
        if (data == null) return
        client?.close()
        client = null
        foreground(
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE or ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION
        )
        capturing = true // nothing of ours may cover the QR
        applyVisibility()
        main.postDelayed({
            QrCapture.capture(this, code, data) { result ->
                main.post {
                    if (destroyed) return@post
                    foreground(ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
                    capturing = false
                    if (hidden) applyVisibility() else showPanel(true)
                    when (result) {
                        is QrCapture.Result.Failed -> pairFailed(result.why)

                        is QrCapture.Result.Found -> runCatching { QrConfig.parse(result.url) }
                            .onSuccess {
                                store.saveQr(it)
                                pairNote = null
                                event("paired from CSP's QR (port ${it.port})")
                            }
                            .onFailure { pairFailed("CSP's QR code didn't decode (${it.message})") }
                    }
                    connect() // the new pairing, or the old one again, or Unpaired with the reason
                }
            }
        }, 400) // let the consent dialog fade out first
    }

    private fun showPanel(show: Boolean) {
        if (hidden) return
        panelOpen = show
        windows?.endGesture()
        applyVisibility()
        if (show) windows?.placePanel()
    }

    internal fun hideAll() {
        hidden = true
        applyVisibility()
        notifyStatus()
    }

    // What shows: nothing while Closed, while reading the QR, under one of Android's dialogs, or while CSP isn't in front;
    // else the square, and the panel if open.
    private fun applyVisibility() {
        val on = !hidden && cspFront && !capturing && !DialogActivity.showing
        if (!on && altHeld) js("onPicked", "null") // no pick is awaited any more
        windows?.show(square = on, panel = on && panelOpen)
        client?.setPollInterval(pollMs())
    }

    private fun pollMs() = when {
        hidden || !cspFront -> POLL_AWAY
        panelOpen -> POLL_OPEN
        else -> POLL_HIDDEN
    }

    // With Usage access, the picker shows only while Clip Studio is in front (granted later: picked up on Show).
    private fun startWatch() {
        if (watch != null || !CspWatch.allowed(this)) return
        watch = CspWatch(this) { front ->
            cspFront = front
            applyVisibility()
            notifyStatus()
        }.also { it.start() }
    }

    private fun js(fn: String, arg: String) {
        windows?.js(fn, arg)
    }

    // ---- what the page asks for (PanelBridge.kt) ----

    internal fun pageReady() {
        windows?.pageReady()
        if (altHeld) holdAlt(false) // a page made again after a crash awaits no pick
        js("onStatus", status.toString())
        sendColor()
    }

    /** The panel's eyedropper: CSP's own, by holding Alt while the user taps the canvas. */
    internal fun holdAlt(on: Boolean) {
        altHeld = on
        client?.holdAlt(on)
    }

    internal fun sendReport() = Report.share(this, client?.log, spec, status.toString(), events.toList())

    // ---- notification ----

    private fun foreground(type: Int) = startForeground(1, notification(), type)

    private fun notification() = statusNotification(status.optString("state"), cspFront, hidden)

    private fun notifyStatus() = getSystemService(NotificationManager::class.java).notify(1, notification())

    companion object {
        const val ACTION_SHOW = "com.luap.okpicker.SHOW"
        const val ACTION_HIDE = "com.luap.okpicker.HIDE"
        const val ACTION_STOP = "com.luap.okpicker.STOP"

        /** From PairActivity: the screen-capture consent, as [EXTRA_CODE] and [EXTRA_DATA]. */
        const val ACTION_PAIR_CAPTURE = "com.luap.okpicker.PAIR_CAPTURE"

        /** From PairActivity: PairStore already holds a QR read from a screenshot. */
        const val ACTION_PAIRED = "com.luap.okpicker.PAIRED"
        const val ACTION_PAIR_FAILED = "com.luap.okpicker.PAIR_FAILED"

        /**
         * From FetchActivity: a file picked, as [EXTRA_NAME] and its copy's path in [EXTRA_DATA]; the clipboard's text
         * in [EXTRA_DATA].
         */
        const val ACTION_OPENED = "com.luap.okpicker.OPENED"
        const val ACTION_PASTED = "com.luap.okpicker.PASTED"
        const val EXTRA_NAME = "name"
        const val EXTRA_WHY = "why"
        const val EXTRA_CODE = "code"
        const val EXTRA_DATA = "data"

        // Idle poll intervals; while CSP's colour moves, cspremote polls every 30 ms anyway.
        private const val POLL_OPEN = 100L
        private const val POLL_HIDDEN = 500L
        private const val POLL_AWAY = 2000L // CSP not on screen
    }
}
