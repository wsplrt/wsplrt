package ru.memepop.overlay

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Toast
import ru.memepop.data.Store

/**
 * «Специальные возможности» в действии:
 * 1) замечает момент, когда поле ввода в ЛЮБОМ приложении получило фокус
 *    (TYPE_VIEW_FOCUSED у EditText) или когда появилось окно клавиатуры (IME),
 *    и просит OverlayService показать плавающую кнопку;
 * 2) запоминает пакет активного чата — чтобы выдать ему доступ к файлу в буфере;
 * 3) умеет сама вставить выбранный мем в активное поле ввода (ACTION_PASTE).
 *
 * Текст сообщений сервис не читает и не отправляет: доступ к окну нужен только
 * чтобы найти сфокусированное поле ввода и выполнить вставку выбранной картинки.
 */
class MemeAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile
        var instance: MemeAccessibilityService? = null

        /** Пакет приложения чата, которое сейчас на экране (не мы, не IME, не системный UI). */
        @Volatile
        var lastForegroundPackage: String? = null


        /** Через полсекунды (когда шторка закрылась и чат снова впереди) пытаемся вставить из буфера. */
        fun pasteIntoActiveChatSoon() {
            Handler(Looper.getMainLooper()).postDelayed({
                val svc = instance
                val ok = svc?.tryAutoPaste() ?: false
                if (!ok) {
                    svc?.let {
                        Toast.makeText(
                            it,
                            "Мем уже в буфере обмена — удержи поле ввода и нажми «Вставить»",
                            Toast.LENGTH_LONG,
                        ).show()
                    }
                }
            }, 500)
        }
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance = this
    }

    override fun onDestroy() {
        if (instance === this) instance = null
        super.onDestroy()
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val e = event ?: return
        val pkg = e.packageName?.toString().orEmpty()
        val cls = e.className?.toString().orEmpty()

        // Запоминаем чат под нами (для гранта на файл из буфера)
        if (pkg.isNotBlank() && pkg != packageName && pkg != "com.android.systemui" &&
            !pkg.contains("inputmethod", true) && !cls.contains("InputMethod", true)
        ) {
            lastForegroundPackage = pkg
        }
        if (pkg == packageName) return

        val store = Store(this)
        if (!store.bubbleAuto) return

        when (e.eventType) {
            AccessibilityEvent.TYPE_VIEW_FOCUSED -> {
                if (cls.contains("EditText", true) || cls.contains("TextInput", true)) showBubble()
            }
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                val isIme = cls.contains("InputMethod", true) ||
                    pkg.contains("inputmethod", true) ||
                    cls.contains("Keyboard", true)
                if (isIme) showBubble() else hideBubble()
            }
        }
    }

    override fun onInterrupt() { /* ничего */ }

    /** Ищет сфокусированное поле ввода в активном окне и выполняет PASTE (картинка — из буфера). */
    fun tryAutoPaste(): Boolean {
        return try {
            val root = rootInActiveWindow ?: return false
            val focused = try {
                root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT)
            } catch (_: Exception) { null }
            val target = focused?.takeIf { isEditableNode(it) } ?: findFocusedEditable(root)
            target?.performAction(AccessibilityNodeInfo.ACTION_PASTE) == true
        } catch (_: Exception) {
            false
        }
    }

    private fun isEditableNode(node: AccessibilityNodeInfo): Boolean {
        val cls = node.className?.toString().orEmpty()
        return try { node.isEditable } catch (_: Exception) { false } ||
            cls.contains("EditText", true) || cls.contains("TextInput", true)
    }

    private fun findFocusedEditable(root: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        val queue = ArrayDeque<AccessibilityNodeInfo>()
        queue.add(root)
        var steps = 0
        while (queue.isNotEmpty() && steps++ < 600) {
            val node = queue.removeFirst()
            if (node.isFocused && isEditableNode(node)) return node
            for (i in 0 until node.childCount) {
                node.getChild(i)?.let { queue.add(it) }
            }
        }
        return null
    }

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
