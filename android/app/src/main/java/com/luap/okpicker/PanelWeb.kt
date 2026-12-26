package com.luap.okpicker

import android.annotation.SuppressLint
import android.content.Context
import android.util.Log
import android.view.ContextThemeWrapper
import android.view.MotionEvent
import android.view.View
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebView
import android.webkit.WebViewClient

// Text fields need a focusable window for the keyboard; everything else stays non-focusable. The click is for a field that
// has the caret already. Not the finger going down: it may only scroll the page from there.
private val FIELD_FOCUS =
    """
    (function () {
      const field = (t) => t && t.matches && t.matches('input, textarea, [contenteditable="true"]');
      document.addEventListener('click', (e) => { if (field(e.target)) AndroidBridge.focus(true); }, true);
      document.addEventListener('focusin', (e) => { if (field(e.target)) AndroidBridge.focus(true); });
      document.addEventListener('focusout', (e) => {
        if (field(e.target) && !field(e.relatedTarget)) AndroidBridge.focus(false);
      });
      // the panel gets lower for the keyboard: the field being typed in stays in sight
      window.addEventListener('resize', () => {
        if (field(document.activeElement)) document.activeElement.scrollIntoView({ block: 'center' });
      });
    })();
    """.trimIndent()

/**
 * A web view ends the touch when its window loses the keyboard. The panel gives that back a moment after a field was left,
 * and by then a finger can be on the next button: the page hears of it after that press.
 */
@SuppressLint("ViewConstructor")
private class PanelView(context: Context, private val afterTouch: (() -> Unit) -> Unit) : WebView(context) {
    override fun onWindowFocusChanged(focused: Boolean) = afterTouch { super.onWindowFocusChanged(hasWindowFocus()) }
}

/**
 * The web view that shows the panel. [onTouch] is told each touch, [afterTouch] runs a thing once no finger is down.
 * [onGone]: its renderer died and it has to be made again.
 */
@SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
internal fun panelWeb(
    context: Context,
    bridge: PanelBridge,
    onTouch: (MotionEvent) -> Unit,
    afterTouch: (() -> Unit) -> Unit,
    onGone: () -> Unit
): WebView = PanelView(ContextThemeWrapper(context, android.R.style.Theme_Material), afterTouch).apply {
    settings.javaScriptEnabled = true
    settings.domStorageEnabled = true
    settings.textZoom = 100
    settings.setSupportZoom(false)
    overScrollMode = View.OVER_SCROLL_NEVER
    defaultFocusHighlightEnabled = false // a pale veil over every colour while a field is typed in
    isLongClickable = false
    isHapticFeedbackEnabled = false
    setOnLongClickListener { true }
    setBackgroundColor(0xFF535353.toInt())
    addJavascriptInterface(bridge, "AndroidBridge")
    webViewClient = object : WebViewClient() {
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            Log.w(TAG, "panel renderer gone (crash: ${detail.didCrash()}), rebuilding")
            onGone()
            return true
        }

        override fun onPageFinished(view: WebView, url: String) {
            view.evaluateJavascript(FIELD_FOCUS, null)
        }
    }
    setOnTouchListener { _, e ->
        onTouch(e)
        false
    }
    loadUrl("file:///android_asset/index.html")
}
