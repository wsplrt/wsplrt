package ru.memepop.overlay

import android.app.Notification
import android.app.PendingIntent
import android.app.Notification
import android.app.PendingIntentChannel
import android.app.Notification
import android.app.PendingIntentManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.PixelFormat
import android.os.Build
import android.os.IBinder
import android.os.VibrationEffect
import android.os.Vibrator
import android.provider.Settings
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import ru.memepop.R
import ru.memepop.data.Store
import kotlin.math.abs

/**
 * Плавающая кнопка поверх других приложений (WindowManager + TYPE_APPLICATION_OVERLAY).
 * Перетаскивается пальцем; простой тап открывает шторку OverlayMenuActivity.
 * Размер/позиция/прозрачность/цвет берутся из настроек пользователя.
 */
class OverlayService : Service() {
    companion object {
        const val ACTION_SHOW = "ru.memepop.SHOW"
        const val ACTION_HIDE = "ru.memepop.HIDE"
        const val ACTION_UPDATE = "ru.memepop.UPDATE"
        private const val CHANNEL_ID = "memepop_bubble"
        private const val NOTIF_ID = 42
    }

    private var windowManager: WindowManager? = null
    private var bubbleView: View? = null
    private val store by lazy { Store(this) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_HIDE -> { removeBubble(); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(); return START_NOT_STICKY }
            ACTION_UPDATE -> { if (bubbleView != null) { removeBubble(); showBubble() } ; return START_STICKY }
            else -> showBubble()
        }
        return START_STICKY
    }

    private fun showBubble() {
        if (bubbleView != null) return
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "MemePop: разрешите показ поверх приложений в настройках", Toast.LENGTH_LONG).show()
            stopSelf()
            return
        }
        startBubbleForeground()

        val wm = getSystemService(WINDOW_SERVICE) as WindowManager
        windowManager = wm
        val sizePx = (store.bubbleSizeDp * resources.displayMetrics.density).toInt()
        val bgRes = R.drawable.bubble_bg

        val view = TextView(this).apply {
            text = "😀"
            textSize = (store.bubbleSizeDp * 0.42f)
            gravity = Gravity.CENTER
            setBackgroundResource(bgRes)
            alpha = store.bubbleOpacity / 100f
            // Если в настройках выбран свой цвет — перекрашиваем градиент через tint сплюсом
            if (store.bubbleColor != 0) try { background.setTint(store.bubbleColor) } catch (_: Exception) { }
        }

        val gravity = if (store.bubblePosRight) Gravity.END or Gravity.BOTTOM else Gravity.START or Gravity.BOTTOM
        val params = WindowManager.LayoutParams(
            sizePx, sizePx,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT,
        ).apply {
            this.gravity = gravity
            x = dp(14); y = dp(90)
        }

        var downX = 0f; var downY = 0f; var startX = 0; var startY = 0; var moved = false
        view.setOnTouchListener { _, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = ev.rawX; downY = ev.rawY; startX = params.x; startY = params.y; moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - downX).toInt(); val dy = (ev.rawY - downY).toInt()
                    if (abs(dx) > dp(6) || abs(dy) > dp(6)) moved = true
                    // params.x растёт влево при Gravity.END — учитываем сторону
                    params.x = if (store.bubblePosRight) startX - dx else startX + dx
                    params.y = startY - dy
                    try { wm.updateViewLayout(view, params) } catch (_: Exception) { }
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) openMenu()
                    true
                }
                else -> false
            }
        }

        try {
            wm.addView(view, params)
            bubbleView = view
        } catch (e: Exception) {
            Toast.makeText(this, "Не удалось показать кнопку: ${e.message}", Toast.LENGTH_LONG).show()
            stopSelf()
        }
    }

    private fun openMenu() {
        if (store.bubbleVibrate) {
            try {
                val vib = getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O)
                    vib.vibrate(VibrationEffect.createOneShot(12, VibrationEffect.DEFAULT_AMPLITUDE))
                else @Suppress("DEPRECATION") vib.vibrate(12)
            } catch (_: Exception) { }
        }
        // Отдельная задача шторки (taskAffinity в манифесте) + PendingIntent:
        // раньше CLEAR_TOP тянул на передний план главное приложение — фикс именно этого.
        val intent = Intent(this, OverlayMenuActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        try {
            val pi = PendingIntent.getActivity(
                this, 7001, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            pi.send()
        } catch (_: Exception) {
            try { startActivity(intent) } catch (_: Exception) { }
        }
    }

    private fun removeBubble() {
        bubbleView?.let { v ->
            try { windowManager?.removeView(v) } catch (_: Exception) { }
        }
        bubbleView = null
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()

    private fun startBubbleForeground() {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Кнопка MemePop", NotificationManager.IMPORTANCE_LOW)
            )
        }
        val notif: Notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_smile)
            .setContentTitle("MemePop — кнопка мемов активна")
            .setContentText("Нажми на плавающую кнопку поверх чата, чтобы найти мем")
            .setOngoing(true)
            .build()
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(NOTIF_ID, notif)
            }
        } catch (_: Exception) {
            try { startForeground(NOTIF_ID, notif) } catch (_: Exception) { }
        }
    }

    override fun onDestroy() {
        removeBubble()
        super.onDestroy()
    }
}
