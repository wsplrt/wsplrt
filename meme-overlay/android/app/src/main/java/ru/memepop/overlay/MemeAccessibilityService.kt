package ru.memepop.overlay

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.os.Build
import android.view.accessibility.AccessibilityEvent
import ru.memepop.data.Store

/**
 * «Специальные возможности» в действии:
 * замечает момент, когда поле ввода в ЛЮБОМ приложении получило фокус
 * (TYPE_VIEW_FOCUSED у EditText) или когда появилось окно клавиатуры (IME),
 * и просит OverlayService показать плавающую кнопку. Когда окно сменилось
 * обратно на обычное приложение — прячет кнопку.
 *
 * Содержимое экрана сервис НЕ читает: в конфиге canRetrieveWindowContent=false.
 */
class MemeAccessibilityService : AccessibilityService() {

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val e = event ?: return
        // Не реагируем на собственные окна — иначе кнопка будет мигать поверх своей шторки
        if (e.packageName?.toString() == packageName) return

        val store = Store(this)
        if (!store.bubbleAuto) return

        when (e.eventType) {
            AccessibilityEvent.TYPE_VIEW_FOCUSED -> {
                val cls = e.className?.toString().orEmpty()
                if (cls.contains("EditText", true) || cls.contains("TextInput", true)) showBubble()
            }
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                val cls = e.className?.toString().orEmpty()
                val pkg = e.packageName?.toString().orEmpty()
                val isIme = cls.contains("InputMethod", true) ||
                    pkg.contains("inputmethod", true) ||
                    cls.contains("Keyboard", true)
                // Для большинства клавиатур окно IME приходит отдельным событием;
                // обычное окно приложения (не IME) означает, что клавиатуры уже нет.
                if (isIme) showBubble() else hideBubble()
            }
        }
    }

    override fun onInterrupt() { /* ничего */ }

    private fun showBubble() {
        val intent = Intent(this, OverlayService::class.java).setAction(OverlayService.ACTION_SHOW)
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(intent)
            else startService(intent)
        } catch (_: Exception) { /* система могла запретить старт — кнопка появится при следующем фокусе */ }
    }

    private fun hideBubble() {
        val intent = Intent(this, OverlayService::class.java).setAction(OverlayService.ACTION_HIDE)
        try { startService(intent) } catch (_: Exception) { }
    }
}
