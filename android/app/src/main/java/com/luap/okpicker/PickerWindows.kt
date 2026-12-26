package com.luap.okpicker

import android.annotation.SuppressLint
import android.content.Context
import android.content.SharedPreferences
import android.content.pm.ApplicationInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.LayerDrawable
import android.os.Build
import android.os.SystemClock
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.webkit.WebView
import android.widget.FrameLayout
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.roundToInt
import org.json.JSONObject

/**
 * The two overlay windows: the square that shows the colour, and the panel. Where they sit, how big they are, dragging and
 * resizing them, and the keyboard focus. Neither takes focus on its own, so CSP keeps the pen and the keyboard.
 *
 * [panelOpen] and [showPanel] are the service's: it decides what is on screen. [makeWeb] gives the panel's page.
 */
@SuppressLint("ClickableViewAccessibility")
class PickerWindows(
    private val context: Context,
    private val ui: SharedPreferences,
    private val panelOpen: () -> Boolean,
    private val showPanel: (Boolean) -> Unit,
    private val makeWeb: (onTouch: (MotionEvent) -> Unit, afterTouch: (() -> Unit) -> Unit) -> WebView
) {
    private val wm = context.getSystemService(WindowManager::class.java)
    private val dp get() = context.resources.displayMetrics.density

    private lateinit var icon: View
    private lateinit var iconLp: WindowManager.LayoutParams
    private lateinit var panel: FrameLayout
    private lateinit var panelLp: WindowManager.LayoutParams
    private lateinit var web: WebView
    private var pageReady = false

    // display: "popup" hides on a tap outside, "tab" is Keep open. A dragged panel floats where it was dropped,
    // until it is dropped on the square.
    var mode = ui.getString("display", "popup")!!
        private set
    private var floating = ui.getBoolean("floating", false)
    private var minimized = false
    private var compact = ui.getBoolean("compact", false)
    private var fitH = 0 // compact: the page's natural height, CSS px (= dp)
    private var outsideAt = 0L
    private var iconDownAt = 0L
    private var keyboardShows = false
    private var wantsKeys = false // a field is open in the page
    private val keyboardCheck = Runnable { keyboardGone() }
    private val keyboardLate = Runnable { if (takesKeys && !keyboardShows) askForKeyboard() }
    private var keyboardDue = 0L // the keyboard of a field just opened may be on its way until then
    private var keyboardAt = 0L // it came then
    private var keyboardLeft = 0L // it went then
    private var fieldAt = 0L // a field was opened then
    private var fieldFollows = false // right after another one
    private var keyboardTop = Int.MAX_VALUE // counted as panelLp.y is; known once the panel reaches below it

    // Title-bar drag and edge resize run on raw touch coordinates; the page only says which one started.
    private var gesture: String? = null
    private var touching = false // a finger is on the panel: a page "start" that arrives after its lift is dropped
    private var liftedAt = 0L
    private val waiting = mutableListOf<() -> Unit>() // for that finger to lift
    private var downX = 0f
    private var downY = 0f
    private var grabX = 0f // where the finger holds the panel, in the panel
    private var grabY = 0f
    private var startLp = IntArray(4)
    private var overIcon = false

    init {
        buildIcon()
        buildPanel()
        wm.addView(icon, iconLp) // after the panel, so the square shows above a panel dragged onto it
    }

    fun remove() {
        runCatching { wm.removeViewImmediate(panel) }
        panel.removeAllViews()
        web.destroy()
        runCatching { wm.removeViewImmediate(icon) }
    }

    // ---- what the service and the page ask for ----

    fun js(fn: String, arg: String) {
        if (pageReady) web.evaluateJavascript("window.cspPicker && cspPicker.$fn($arg)", null)
    }

    fun pageReady() {
        pageReady = true
        sendLayout()
    }

    fun show(square: Boolean, panel: Boolean) {
        if (!panel) left()
        icon.visibility = if (square) View.VISIBLE else View.GONE
        this.panel.visibility = if (panel) View.VISIBLE else View.GONE
    }

    /** the screen was turned, or has another size */
    fun turned() {
        keyboardTop = Int.MAX_VALUE
        placeIcon()
        placePanel()
    }

    /** the panel is about to open or close: a drag under way ends */
    fun endGesture() {
        gesture = null
        touching = false
        settle()
    }

    /** the page says what the finger that is down has hold of: "move", or an edge */
    fun startGesture(what: String) {
        if (touching) gesture = what
    }

    fun colour(c: Int) {
        ((icon.background as LayerDrawable).getDrawable(1) as GradientDrawable).setColor(c)
    }

    fun minimize(on: Boolean) {
        minimized = on
        placePanel()
    }

    fun compact(on: Boolean) {
        compact = on
        ui.edit().putBoolean("compact", on).apply()
        placePanel()
    }

    fun fit(height: Int) {
        fitH = height
        if (compact) afterTouch(::placePanel)
    }

    fun display(mode: String) {
        this.mode = mode
        ui.edit().putString("display", mode).apply()
        sendLayout()
    }

    // ---- the square ----

    private fun overlay(w: Int, h: Int) = WindowManager.LayoutParams(
        w, h, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
            WindowManager.LayoutParams.FLAG_WATCH_OUTSIDE_TOUCH or WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        noMoveAnimation(this)
    }

    // Android would let a moved window slide, and slide again from its old place when the keyboard goes: a finger on a
    // button at that moment would be lifted somewhere else.
    private fun noMoveAnimation(window: WindowManager.LayoutParams) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            window.setCanPlayMoveAnimation(false)
            return
        }
        runCatching { // the same on Android 13, where it has no public name yet
            val flags = WindowManager.LayoutParams::class.java.getField("privateFlags")
            flags.setInt(window, flags.getInt(window) or PRIVATE_FLAG_NO_MOVE_ANIMATION)
        }
    }

    // Window coordinates start below the status bar (the overlay's parent frame), so this rect starts at 0,0.
    private val screen get() = wm.currentWindowMetrics.let { m ->
        val bars = WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout()
        val i = m.windowInsets.getInsetsIgnoringVisibility(bars)
        Rect(0, 0, m.bounds.width() - i.left - i.right, m.bounds.height() - i.top - i.bottom)
    }

    private fun buildIcon() {
        val u = dp
        val frame = GradientDrawable().apply {
            setColor(ICON_FRAME)
            cornerRadius = 4 * u
            setStroke(u.roundToInt(), 0xFF252525.toInt())
        }
        val swatch = GradientDrawable().apply {
            setColor(Color.BLACK)
            cornerRadius = 3 * u
            setStroke(u.roundToInt(), 0xFFDFDFDF.toInt())
        }
        icon = View(context).apply {
            val edge = (8 * u).toInt()
            background = LayerDrawable(arrayOf(frame, swatch)).apply { setLayerInset(1, edge, edge, edge, edge) }
            contentDescription = "OK Picker"
            addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ ->
                v.systemGestureExclusionRects = listOf(Rect(0, 0, v.width, v.height))
            }
        }
        iconLp = overlay((40 * u).toInt(), (40 * u).toInt())
        placeIcon()
        // Drag it anywhere (an edge-only square felt stuck); dropped close to a side edge it docks there.
        // A tap shows or hides the panel.
        var sx = 0f
        var sy = 0f
        var ox = 0
        var oy = 0
        var moved = false
        fun follow(e: MotionEvent) {
            if (abs(e.rawX - sx) + abs(e.rawY - sy) > 10 * dp) moved = true
            if (!moved) return
            val s = screen // Android keeps it on screen: a place outside would only be remembered, for the next drag
            iconLp.x = (ox + (e.rawX - sx).toInt()).coerceIn(s.left, s.right - iconLp.width)
            iconLp.y = (oy + (e.rawY - sy).toInt()).coerceIn(s.top, s.bottom - iconLp.height)
            wm.updateViewLayout(icon, iconLp)
        }
        icon.setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    sx = e.rawX
                    sy = e.rawY
                    ox = iconLp.x
                    oy = iconLp.y
                    moved = false
                    iconDownAt = SystemClock.uptimeMillis()
                }

                MotionEvent.ACTION_MOVE -> follow(e)

                MotionEvent.ACTION_CANCEL -> placeIcon()

                MotionEvent.ACTION_UP -> {
                    follow(e) // a flick ends past its last move
                    if (moved) {
                        dropIcon()
                    } else if (outsideAt < iconDownAt - 50) { // else this press already closed it as an outside touch
                        showPanel(!panelOpen())
                    }
                }
            }
            true
        }
    }

    private fun dropIcon() {
        val s = screen
        val snap = 24 * dp
        val x = when {
            iconLp.x - s.left < snap -> 0f
            s.right - (iconLp.x + iconLp.width) < snap -> 1f
            else -> (iconLp.x - s.left).toFloat() / (s.width() - iconLp.width)
        }
        val y = (iconLp.y - s.top).toFloat() / (s.height() - iconLp.height)
        ui.edit().putFloat("iconX", x).putFloat("iconY", y).apply()
        placeIcon()
        placePanel()
    }

    // Stored as fractions of the free range, so it keeps its place across rotation.
    fun placeIcon() {
        val s = screen
        iconLp.x = (s.left + ui.getFloat("iconX", 1f) * (s.width() - iconLp.width)).roundToInt()
        iconLp.y = (s.top + ui.getFloat("iconY", 0.25f) * (s.height() - iconLp.height)).roundToInt()
        if (icon.isAttachedToWindow) wm.updateViewLayout(icon, iconLp)
    }

    // ---- the panel ----

    // The panel opens on the side of the square with more room.
    private val panelLeftOfIcon get() = iconLp.x + iconLp.width / 2 > screen.centerX()

    private fun buildPanel() {
        // Debug builds: chrome://inspect over adb, for driving and profiling the panel on the tablet.
        val debug = context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE != 0
        if (debug) WebView.setWebContentsDebuggingEnabled(true)
        web = makeWeb(::drag, ::afterTouch)
        panel = FrameLayout(context).apply {
            addView(web, FrameLayout.LayoutParams(-1, -1))
            visibility = View.GONE
            addOnLayoutChangeListener { v, _, _, _, _, _, _, _, _ -> v.systemGestureExclusionRects = sideGrips(v) }
            setOnTouchListener { _, e ->
                if (e.actionMasked == MotionEvent.ACTION_OUTSIDE) canvasTouched()
                false
            }
            setOnApplyWindowInsetsListener { _, insets ->
                keyboard(insets)
                insets
            }
        }
        panel.viewTreeObserver.addOnWindowFocusChangeListener { focused ->
            if (focused && takesKeys) {
                askForKeyboard()
            } else if (!focused) {
                dropFocus() // the user went back to CSP: it gets its keys back
            }
        }
        panelLp = overlay(0, 0)
        placePanel()
        wm.addView(panel, panelLp)
    }

    private fun canvasTouched() {
        if (mode == "popup" && !floating && gesture == null) {
            outsideAt = SystemClock.uptimeMillis()
            showPanel(false)
        } else {
            left()
        }
        // where the eyedropper finds the colour there already is, CSP has nothing to report, and Alt would stay held
        panel.postDelayed({ js("onPicked", "null") }, PICK_MS)
    }

    /** The hand is back on the canvas: what was typed is taken, an open menu closes, CSP has the keys. */
    private fun left() {
        dropFocus()
        js("onLeft", "null")
    }

    /** At the edge of the screen Android's Back gesture would take the finger away from the grips, and Back goes to CSP. */
    private fun sideGrips(panel: View): List<Rect> {
        val wide = (20 * dp).toInt()
        val middle = panel.height / 2
        val reach = (60 * dp).toInt() // Android leaves 200 dp of each edge to the windows, the square's 40 among them
        return listOf(
            Rect(0, middle - reach, wide, middle + reach),
            Rect(panel.width - wide, middle - reach, panel.width, middle + reach)
        )
    }

    fun rebuildWeb() {
        pageReady = false
        panel.removeView(web)
        web.destroy()
        web = makeWeb(::drag, ::afterTouch)
        panel.addView(web, FrameLayout.LayoutParams(-1, -1))
    }

    // Android keeps the whole window on screen. A place further down would only be remembered, not shown, and the next
    // drag would start from there.
    private fun lowest(s: Rect) = (s.bottom.coerceAtMost(keyboardTop) - panelLp.height).coerceAtLeast(s.top)

    // Anchored next to the icon, on the canvas side, unless it was dragged off to float.
    fun placePanel() {
        val s = screen
        val gap = (4 * dp).toInt()
        val width = if (compact) ui.getInt("compactW", 200) else ui.getInt("panelW", 320)
        panelLp.width = width.times(dp).toInt().coerceAtMost(s.width())
        panelLp.height = if (minimized) (34 * dp).toInt() else fullHeight(s)
        if (floating) {
            panelLp.x = ui.getInt("floatX", s.left).coerceIn(s.left, s.right - panelLp.width)
            panelLp.y = ui.getInt("floatY", s.top).coerceIn(s.top, lowest(s))
        } else {
            panelLp.x = if (panelLeftOfIcon) iconLp.x - gap - panelLp.width else iconLp.x + iconLp.width + gap
            panelLp.x = panelLp.x.coerceIn(s.left, s.right - panelLp.width)
            panelLp.y = iconLp.y.coerceIn(s.top, lowest(s))
        }
        if (panel.isAttachedToWindow) wm.updateViewLayout(panel, panelLp)
        keepIconClear()
        sendLayout()
    }

    // Compact follows its contents' height; the full panel keeps the height it was given.
    private fun fullHeight(s: Rect): Int {
        val height = if (compact && fitH > 0) fitH else ui.getInt("panelH", 640)
        val most = s.height().coerceAtMost(keyboardTop)
        return ceil(height * dp).toInt().coerceAtMost(most) // ceil: a px short shows a scrollbar
    }

    // The square keeps its place as a fraction of the screen, a floating panel in pixels, so after a rotation the
    // square could land under the panel, out of reach. It moves just beside it (until the next rotation).
    private fun keepIconClear() {
        if (!floating) return
        val p = Rect(panelLp.x, panelLp.y, panelLp.x + panelLp.width, panelLp.y + panelLp.height)
        val square = Rect(iconLp.x, iconLp.y, iconLp.x + iconLp.width, iconLp.y + iconLp.height)
        if (!Rect.intersects(p, square)) return
        val s = screen
        val gap = (4 * dp).toInt()
        val fitsRight = p.right + gap + iconLp.width <= s.right
        iconLp.x = if (fitsRight) p.right + gap else (p.left - gap - iconLp.width).coerceAtLeast(s.left)
        if (icon.isAttachedToWindow) wm.updateViewLayout(icon, iconLp)
    }

    private fun sendLayout() {
        // The page puts its resize grips on the side away from the square.
        val dock = if (floating) {
            "float"
        } else if (panelLeftOfIcon) {
            "right"
        } else {
            "left"
        }
        js("onLayout", JSONObject().put("dock", dock).put("display", mode).put("minimized", minimized).toString())
    }

    // ---- dragging and resizing ----

    // Raw-coordinate window moves for the page's title-bar drag and edge resize. A dragged panel stays exactly where
    // it is let go (it is kept on screen while it moves, so nothing jumps at the end); let go with the finger on the
    // square, which lights up, and it docks beside the square again.
    private fun drag(e: MotionEvent) {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                touching = true
                gesture = null
                downX = e.rawX
                downY = e.rawY
                grabX = e.x
                grabY = e.y
                startLp = intArrayOf(panelLp.x, panelLp.y, panelLp.width, panelLp.height)
            }

            MotionEvent.ACTION_MOVE -> follow(e)

            // the finger that has hold of the panel is up, another one is still down: what that one does moves nothing
            MotionEvent.ACTION_POINTER_UP -> if (e.actionIndex == 0) letGo(e)

            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                touching = false
                liftedAt = SystemClock.uptimeMillis()
                letGo(e)
                panel.postDelayed(::settle, CLICK_MS)
            }
        }
    }

    /** the end of a drag of the panel, if there is one */
    private fun letGo(e: MotionEvent) {
        if (gesture == null) return
        val lifted = e.actionMasked != MotionEvent.ACTION_CANCEL
        if (lifted) follow(e) // the lift can land past the last move
        if (gesture == "move" && floating && overIcon && lifted) floating = false
        lightIcon(false)
        keepPlace()
        gesture = null
        placePanel()
    }

    /**
     * What moves the panel or changes its size or its focus: with a finger on it the web view would drop the press, so it
     * waits for the lift, and for the click the page makes of it.
     */
    private fun afterTouch(then: () -> Unit) {
        if (touching) waiting += then else then()
    }

    private fun settle() {
        if (touching) return
        val due = waiting.toList()
        waiting.clear()
        due.forEach { it() }
    }

    private fun keepPlace() {
        val e = ui.edit().putBoolean("floating", floating).putInt("floatX", panelLp.x)
        e.putInt(if (compact) "compactW" else "panelW", (panelLp.width / dp).roundToInt())
        val pulled = gesture.orEmpty()
        // only what was pulled at: with the keyboard out the panel may be higher up and lower than it was made
        if (pulled == "move" || "top" in pulled) e.putInt("floatY", panelLp.y)
        val resized = "top" in pulled || "bottom" in pulled
        if (resized && !minimized && !compact) e.putInt("panelH", (panelLp.height / dp).roundToInt())
        e.apply()
    }

    private fun follow(e: MotionEvent) {
        val g = gesture ?: return
        val dx = (e.rawX - downX).toInt()
        val dy = (e.rawY - downY).toInt()
        val (x0, y0, w0, h0) = startLp.toList()
        val minW = (200 * dp).toInt()
        val minH = (200 * dp).toInt()
        if (g == "move") {
            if (!floating && abs(dx) + abs(dy) < 12 * dp) return
            floating = true
            val s = screen
            panelLp.x = (x0 + dx).coerceIn(s.left, s.right - panelLp.width)
            panelLp.y = (y0 + dy).coerceIn(s.top, lowest(s))
            lightIcon(onIcon(x0 + grabX + dx, y0 + grabY + dy))
        } else {
            if ("left" in g) {
                panelLp.width = (w0 - dx).coerceAtLeast(minW)
                panelLp.x = x0 + w0 - panelLp.width
            }
            if ("right" in g) panelLp.width = (w0 + dx).coerceAtLeast(minW)
            if (compact && !minimized) panelLp.height = fullHeight(screen)
            if ("bottom" in g && !compact) panelLp.height = (h0 + dy).coerceAtLeast(minH)
            if ("top" in g && !compact) { // the bottom stays put; the top may not leave the screen
                val bottom = y0 + h0
                panelLp.height = (h0 - dy).coerceIn(minH, (bottom - screen.top).coerceAtLeast(minH))
                panelLp.y = bottom - panelLp.height
            }
        }
        wm.updateViewLayout(panel, panelLp)
    }

    // The finger (in window coordinates) on the square, with a little room around it.
    private fun onIcon(x: Float, y: Float): Boolean {
        val m = 8 * dp
        return x >= iconLp.x - m && x <= iconLp.x + iconLp.width + m && y >= iconLp.y - m &&
            y <= iconLp.y + iconLp.height + m
    }

    private fun lightIcon(on: Boolean) {
        if (on == overIcon) return
        overIcon = on
        val frame = (icon.background as LayerDrawable).getDrawable(0) as GradientDrawable
        frame.setColor(if (on) ICON_LIT else ICON_FRAME)
    }

    // ---- the keyboard ----

    /**
     * The panel keeps clear of the keyboard, lower if it has to be. Not left to Android: it cuts off what does not fit
     * without a word to the page, and moves the panel back under a finger that has just left the field for a button.
     */
    private fun keyboard(insets: WindowInsets) {
        val shows = insets.isVisible(WindowInsets.Type.ime())
        if (shows && !keyboardShows) keyboardCame()
        if (keyboardShows && !shows) keyboardWent()
        val covered = insets.getInsets(WindowInsets.Type.ime()).bottom
        val top = when {
            !shows -> Int.MAX_VALUE
            covered > 0 && settled() -> panelLp.y + panelLp.height - covered
            else -> keyboardTop
        }
        if (shows == keyboardShows && top == keyboardTop) return
        keyboardShows = shows
        keyboardTop = top
        panel.post { afterTouch(::placePanel) }
    }

    /** the panel is where it was last told to be, and as high */
    private fun settled(): Boolean {
        val at = IntArray(2)
        panel.getLocationOnScreen(at)
        val statusBar = wm.currentWindowMetrics.windowInsets.getInsetsIgnoringVisibility(WindowInsets.Type.systemBars()).top
        return at[1] - statusBar == panelLp.y && panel.height == panelLp.height
    }

    private fun askForKeyboard() {
        val imm = context.getSystemService(InputMethodManager::class.java)
        imm.restartInput(web)
        @Suppress("DEPRECATION")
        imm.showSoftInput(web, InputMethodManager.SHOW_FORCED)
    }

    private fun keyboardCame() {
        panel.removeCallbacks(keyboardLate)
        keyboardAt = SystemClock.uptimeMillis()
        keyboardDue = 0
    }

    private fun keyboardWent() {
        panel.removeCallbacks(keyboardLate)
        val now = SystemClock.uptimeMillis()
        if (now < keyboardDue || blinked(now)) keyboardDue = now + KEYBOARD_COMES_MS
        keyboardLeft = now
        lookForKeyboard()
    }

    /**
     * Gone as soon as it had come, which Android 16 does when one field follows the other. In any other field that is Back.
     * Only while the field is new, or a keyboard that never stays would be asked for without end.
     */
    private fun blinked(now: Long): Boolean {
        val fieldIsNew = now < fieldAt + KEYBOARD_COMES_MS
        return fieldFollows && fieldIsNew && now < keyboardAt + KEYBOARD_BLINKS_MS
    }

    /** counted from the last time it went: while one keyboard follows the other it comes and goes for moments */
    private fun lookForKeyboard() {
        panel.removeCallbacks(keyboardCheck)
        panel.postDelayed(keyboardCheck, KEYBOARD_GONE_MS)
    }

    /**
     * Back put the keyboard away: the next keys are CSP's. It may also be the one of the field before that went, while the
     * one of the next field is still on its way. Android 16 forgets that one if it was asked for too soon: asked for again.
     * A press may be about to open a field: decided after it.
     */
    private fun keyboardGone() {
        if (keyboardShows || !takesKeys) return
        val clickDue = touching || SystemClock.uptimeMillis() < liftedAt + CLICK_MS
        if (clickDue) return lookForKeyboard()
        if (SystemClock.uptimeMillis() > keyboardDue) return dropFocus()
        askForKeyboard()
        lookForKeyboard()
    }

    private val takesKeys get() = panelLp.flags and WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE == 0

    private fun dropFocus() {
        if (!takesKeys) return
        leaveField()
        setFocusable(false)
    }

    private fun leaveField() = web.evaluateJavascript("document.activeElement && document.activeElement.blur()", null)

    /** The last word counts: what was said under a finger is carried out late, when the lift may have opened a field. */
    fun setFocusable(on: Boolean) {
        wantsKeys = on
        if (on) {
            fieldAt = SystemClock.uptimeMillis()
            fieldFollows = keyboardShows || fieldAt < keyboardLeft + FIELD_FOLLOWS_MS
            keyboardDue = fieldAt + keyboardWait()
            panel.removeCallbacks(keyboardLate)
            panel.postDelayed(keyboardLate, KEYBOARD_LATE_MS) // Android may have dropped the first request: once more
        }
        afterTouch { focusable(wantsKeys) }
    }

    /** The keyboard of the field before serves the next one too, unless Back is just putting it away. */
    private fun keyboardWait() = if (keyboardShows && takesKeys) KEYBOARD_GOES_MS else KEYBOARD_COMES_MS

    private fun focusable(on: Boolean) {
        if (on && panel.visibility != View.VISIBLE) {
            leaveField() // tapped just before the panel went: it would come back with the keyboard, and take CSP's keys
            return
        }
        if (takesKeys == on) return
        val f = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
        panelLp.flags = if (on) panelLp.flags and f.inv() else panelLp.flags or f
        panelLp.softInputMode = if (on) {
            WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE or WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING
        } else {
            WindowManager.LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED
        }
        wm.updateViewLayout(panel, panelLp)
        if (on) web.requestFocus() // the keyboard follows in the window-focus listener
    }

    private companion object {
        const val PRIVATE_FLAG_NO_MOVE_ANIMATION = 1 shl 6
        const val CLICK_MS = 150L
        const val FIELD_FOLLOWS_MS = 1000L
        const val KEYBOARD_BLINKS_MS = 500L
        const val KEYBOARD_LATE_MS = 1500L
        const val KEYBOARD_GONE_MS = 400L
        const val KEYBOARD_GOES_MS = 600L
        const val KEYBOARD_COMES_MS = 4000L
        const val PICK_MS = 600L // a pick is over by then; the end of a touch on the canvas is not reported here
        const val ICON_FRAME = 0xFF3D3D3D.toInt()
        const val ICON_LIT = 0xFF75809A.toInt() // CSP's selected-item blue-grey: let go here to dock
    }
}
