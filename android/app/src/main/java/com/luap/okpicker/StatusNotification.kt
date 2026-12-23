package com.luap.okpicker

import android.app.Notification
import android.app.PendingIntent
import android.content.Context
import android.content.Intent

internal const val CHANNEL = "ok"

/** The notification that keeps the service alive: how the connection is ([state]), Show or Hide, and Quit. */
internal fun Context.statusNotification(state: String, cspFront: Boolean, hidden: Boolean): Notification {
    fun action(label: String, a: String): Notification.Action {
        val intent = Intent(this, OverlayService::class.java).setAction(a)
        val pending = PendingIntent.getService(this, a.hashCode(), intent, PendingIntent.FLAG_IMMUTABLE)
        return Notification.Action.Builder(null, label, pending).build()
    }
    val text = when {
        !cspFront -> "Shows when Clip Studio is in front"
        state == "connected" -> "Connected to Clip Studio"
        state == "unpaired" -> "Not paired: tap the icon, then Pair"
        else -> state.replaceFirstChar { it.uppercase() }
    }
    return Notification.Builder(this, CHANNEL)
        .setSmallIcon(android.R.drawable.ic_menu_edit)
        .setContentTitle("OK Picker")
        .setContentText(text)
        .setOngoing(true)
        .addAction(
            if (hidden) action("Show", OverlayService.ACTION_SHOW) else action("Hide", OverlayService.ACTION_HIDE)
        )
        .addAction(action("Quit", OverlayService.ACTION_STOP))
        .build()
}
