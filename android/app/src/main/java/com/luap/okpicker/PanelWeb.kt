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

// Text fields need a focusable window for the keyboard; everything else stays non-focusable.
private val FIELD_FOCUS =
    """
    (function () {
      const field = (t) => t && t.matches && t.matches('input, textarea, [contenteditable="true"]');
      document.addEventListener('pointerdown', (e) => { if (field(e.target)) AndroidBridge.focus(true); }, true);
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

/** The web view that shows the panel. [onGone]: its renderer died and it has to be made again. */
@SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
internal fun panelWeb(context: Context, bridge: PanelBridge, onTouch: (MotionEvent) -> Unit, onGone: () -> Unit) =
    WebView(ContextThemeWrapper(context, android.R.style.Theme_Material)).apply {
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
