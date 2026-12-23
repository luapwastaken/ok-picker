package com.luap.okpicker

import android.graphics.Color
import com.luap.cspremote.Swatch
import kotlin.math.abs
import kotlin.math.roundToInt

// CSP's main/sub swatches come as HLS or HSV (docs/PROTOCOL.md); the page wants bytes.
internal fun Swatch.rgb(): Int {
    if (hsv) return Color.HSVToColor(floatArrayOf(h, x, y))
    val c = (1 - abs(2 * x - 1)) * y
    val hp = h / 60f
    val m = x - c / 2
    val k = c * (1 - abs(hp % 2 - 1))
    val (r, g, b) = when (hp.toInt()) {
        0 -> Triple(c, k, 0f)
        1 -> Triple(k, c, 0f)
        2 -> Triple(0f, c, k)
        3 -> Triple(0f, k, c)
        4 -> Triple(k, 0f, c)
        else -> Triple(c, 0f, k)
    }
    return Color.rgb(((r + m) * 255).roundToInt(), ((g + m) * 255).roundToInt(), ((b + m) * 255).roundToInt())
}
