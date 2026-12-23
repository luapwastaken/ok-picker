package com.luap.okpicker

import android.app.Activity
import android.os.Bundle

// A screen that only brings up one of Android's own dialogs. An overlay sits above those too, so the picker steps
// aside until this one is gone.
abstract class DialogActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        up(1)
    }

    override fun onDestroy() {
        up(-1)
        super.onDestroy()
    }

    private fun up(by: Int) {
        count += by
        changed?.invoke()
    }

    companion object {
        private var count = 0
        val showing get() = count > 0

        /** the service's, while it runs */
        var changed: (() -> Unit)? = null
    }
}
