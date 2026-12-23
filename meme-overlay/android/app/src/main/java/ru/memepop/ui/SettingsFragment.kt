package ru.memepop.ui

import android.content.ComponentName
import android.content.Intent
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.*
import androidx.fragment.app.Fragment
import ru.memepop.R
import ru.memepop.data.Store
import ru.memepop.overlay.OverlayService

/**
 * Настройки: источники + ключи, размер/позиция/прозрачность плавающей кнопки
 * с живым превью, цвет кнопки, плотность сетки, разрешения системы.
 * UI собирается кодом — так проще держать все контролы и превью в одном месте.
 */
class SettingsFragment : Fragment() {
    private lateinit var store: Store

    private fun heading(text: String) = TextView(requireContext()).apply {
        this.text = text.uppercase()
        textSize = 12f
        typeface = Typeface.DEFAULT_BOLD
        setTextColor(0xFF71717A.toInt())
        letterSpacing = 0.12f
        setPadding(0, 44, 0, 14)
    }

    private fun checkRow(label: String, desc: String, initial: Boolean, onChange: (Boolean) -> Unit): View {
        val ctx = requireContext()
        val col = LinearLayout(ctx).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(0, 14, 0, 14)
        }
        val texts = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
            addView(TextView(ctx).apply { text = label; textSize = 15f; setTextColor(0xFF0A0A0A.toInt()); typeface = Typeface.DEFAULT_BOLD })
            if (desc.isNotBlank()) addView(TextView(ctx).apply { text = desc; textSize = 12.5f; setTextColor(0xFF71717A.toInt()) })
        }
        val cb = CheckBox(ctx).apply { isChecked = initial }
        cb.setOnCheckedChangeListener { _, v -> onChange(v) }
        col.addView(texts); col.addView(cb)
        return col
    }

    private fun seekRow(label: String, min: Int, max: Int, initial: Int, suffix: String = "", onChange: (Int) -> Unit): View {
        val ctx = requireContext()
        val col = LinearLayout(ctx).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 10, 0, 10) }
        val tv = TextView(ctx).apply { text = "$label · $initial$suffix"; textSize = 14f; typeface = Typeface.DEFAULT_BOLD; setTextColor(0xFF0A0A0A.toInt()) }
        val seek = SeekBar(ctx).apply {
            this.min = min; this.max = max; progress = initial
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(sb: SeekBar?, p: Int, fromUser: Boolean) {
                    tv.text = "$label · $p$suffix"; onChange(p)
                }
                override fun onStartTrackingTouch(sb: SeekBar?) {}
                override fun onStopTrackingTouch(sb: SeekBar?) {}
            })
        }
        col.addView(tv); col.addView(seek)
        return col
    }

    private fun divider(): View = View(requireContext()).apply {
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1)
        setBackgroundColor(0xFFE5E5E0.toInt())
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflater.inflate(R.layout.fragment_settings, container, false)

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val ctx = requireContext()
        store = Store(ctx)
        val root = view.findViewById<LinearLayout>(R.id.settingsRoot)

        root.addView(TextView(ctx).apply {
            text = "Настройки"; textSize = 24f; typeface = Typeface.DEFAULT_BOLD; setTextColor(0xFF0A0A0A.toInt())
        })
        root.addView(TextView(ctx).apply {
            text = "источники мемов · плавающая кнопка · внешний вид"
            textSize = 13f; setTextColor(0xFF71717A.toInt())
        })

        // ── Источники ───────────────────────────────────────────────────────
        root.addView(heading("Откуда берутся мемы и GIF"))
        val sources = listOf(
            Triple("giphy", "Giphy", "Самый большой каталог GIF. Демо-ключ уже вставлен, свой бесплатный — на developers.giphy.com"),
            Triple("tenor", "Tenor", "GIF из Google Клавиатуры. Нужен бесплатный ключ developers.google.com/tenor"),
            Triple("reddit", "Reddit", "Живые мемы r/memes, r/dankmemes, r/funny. Без ключа"),
            Triple("imgflip", "Imgflip", "Классические шаблоны мемов для редактора. Без ключа"),
            Triple("openverse", "Openverse", "Открытые картинки из интернета (CC). Без ключа"),
        )
        sources.forEach { (id, name, desc) ->
            root.addView(checkRow(name, desc, store.sourceEnabled(id)) { store.setSource(id, it) })
            if (id == "giphy" || id == "tenor") {
                val et = EditText(ctx).apply {
                    hint = "API-ключ $name"
                    setText(store.apiKey(id))
                    setSingleLine(true)
                    setPadding(28, 18, 28, 18)
                    background = ctx.getDrawable(R.drawable.rounded_field)
                }
                et.setOnFocusChangeListener { _, hasFocus ->
                    if (!hasFocus) { store.setApiKey(id, et.text.toString()); Toast.makeText(ctx, "Ключ $name сохранён", Toast.LENGTH_SHORT).show() }
                }
                val wrap = LinearLayout(ctx).apply { setPadding(0, 0, 0, 18); addView(et) }
                root.addView(wrap)
            }
            root.addView(divider())
        }

        val ratingSpinner = Spinner(ctx).apply {
            adapter = ArrayAdapter(ctx, android.R.layout.simple_spinner_dropdown_item,
                listOf("g — самый мягкий", "pg", "pg-13", "r — без фильтра"))
            setSelection(listOf("g", "pg", "pg-13", "r").indexOf(store.rating).coerceAtLeast(0))
            onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) {
                    store.rating = listOf("g", "pg", "pg-13", "r")[pos]
                }
                override fun onNothingSelected(p: AdapterView<*>?) {}
            }
        }
        root.addView(TextView(ctx).apply { text = "Фильтр контента"; textSize = 14f; typeface = Typeface.DEFAULT_BOLD; setTextColor(0xFF0A0A0A.toInt()); setPadding(0, 20, 0, 6) })
        root.addView(ratingSpinner)
        root.addView(seekRow("Результатов с каждого источника", 12, 48, store.limit) { store.limit = it })

        // ── Плавающая кнопка ────────────────────────────────────────────────
        root.addView(heading("Плавающая кнопка поверх чатов"))
        val previewBox = FrameLayout(ctx).apply {
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(132))
            background = ctx.getDrawable(R.drawable.card_bg)
        }
        val fakeMsg = TextView(ctx).apply {
            text = "Привет! Скинь мем 😄"
            setTextColor(0xFF0A0A0A.toInt())
            textSize = 13f
            setPadding(24, 16, 24, 16)
            background = ctx.getDrawable(R.drawable.card_bg)
        }
        val fakeMsgLp = FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        fakeMsgLp.gravity = Gravity.TOP or Gravity.START; fakeMsgLp.setMargins(dp(12), dp(12), 0, 0)
        fakeMsg.layoutParams = fakeMsgLp
        previewBox.addView(fakeMsg)

        val previewBubble = TextView(ctx).apply {
            text = "😀"; gravity = Gravity.CENTER
            setBackgroundResource(R.drawable.bubble_bg)
        }
        fun renderBubblePreview() {
            val size = dp(store.bubbleSizeDp)
            val lp = FrameLayout.LayoutParams(size, size)
            lp.gravity = (if (store.bubblePosRight) Gravity.END else Gravity.START) or Gravity.BOTTOM
            lp.setMargins(dp(14), 0, dp(14), dp(14))
            // Gravity с обоих краёв не работает — оставляем один и сбрасываем противоположный margin
            if (store.bubblePosRight) lp.leftMargin = 0 else lp.rightMargin = 0
            previewBubble.layoutParams = lp
            previewBubble.textSize = store.bubbleSizeDp * 0.42f
            previewBubble.alpha = store.bubbleOpacity / 100f
            if (store.bubbleColor != 0) try { previewBubble.background.setTint(store.bubbleColor) } catch (_: Exception) { }
        }
        previewBox.addView(previewBubble)
        root.addView(previewBox)
        renderBubblePreview()

        root.addView(seekRow("Размер кнопки", 44, 88, store.bubbleSizeDp, "dp") {
            store.bubbleSizeDp = it; renderBubblePreview(); sendUpdate()
        })
        root.addView(seekRow("Прозрачность", 45, 100, store.bubbleOpacity, "%") {
            store.bubbleOpacity = it; renderBubblePreview()
        })

        val posRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, 12, 0, 12) }
        val rightBtn = Button(ctx).apply { text = "Справа" }
        val leftBtn = Button(ctx).apply { text = "Слева" }
        fun paintPosButtons() {
            rightBtn.setTextColor(if (store.bubblePosRight) 0xFF7C3DFF.toInt() else 0xFF0A0A0A.toInt())
            leftBtn.setTextColor(if (!store.bubblePosRight) 0xFF7C3DFF.toInt() else 0xFF0A0A0A.toInt())
        }
        rightBtn.setOnClickListener { store.bubblePosRight = true; paintPosButtons(); renderBubblePreview(); sendUpdate() }
        leftBtn.setOnClickListener { store.bubblePosRight = false; paintPosButtons(); renderBubblePreview(); sendUpdate() }
        posRow.addView(rightBtn); posRow.addView(leftBtn); paintPosButtons()
        root.addView(TextView(ctx).apply { text = "Сторона экрана"; textSize = 14f; typeface = Typeface.DEFAULT_BOLD; setTextColor(0xFF0A0A0A.toInt()) })
        root.addView(posRow)

        // Цвет кнопки
        root.addView(TextView(ctx).apply { text = "Цвет кнопки"; textSize = 14f; typeface = Typeface.DEFAULT_BOLD; setTextColor(0xFF0A0A0A.toInt()); setPadding(0, 16, 0, 8) })
        val colorRow = LinearLayout(ctx).apply { orientation = LinearLayout.HORIZONTAL }
        val bubbleColors = listOf(
            0xFF7C3DFF.toInt() to "Фиолет", 0xFFFF5A8A.toInt() to "Розовый",
            0xFF0A0A0A.toInt() to "Чёрный", 0xFF0E7FB8.toInt() to "Океан",
            0xFFFF6A3D.toInt() to "Закат", 0xFF65A30D.toInt() to "Лайм",
        )
        bubbleColors.forEach { (color, name) ->
            val sw = View(ctx).apply {
                layoutParams = LinearLayout.LayoutParams(dp(40), dp(40)).apply { setMargins(0, 0, dp(10), 0) }
                background = android.graphics.drawable.GradientDrawable().apply {
                    shape = android.graphics.drawable.GradientDrawable.OVAL
                    setColor(color)
                }
                setOnClickListener { store.bubbleColor = color; renderBubblePreview(); sendUpdate(); Toast.makeText(ctx, "Цвет: $name", Toast.LENGTH_SHORT).show() }
            }
            colorRow.addView(sw)
        }
        root.addView(colorRow)

        root.addView(checkRow(
            "Показывать только при открытой клавиатуре",
            "Работает через «Специальные возможности»: сервис замечает фокус поля ввода в любом приложении",
            store.bubbleAuto,
        ) { store.bubbleAuto = it })
        root.addView(divider())
        root.addView(checkRow("Вибрация при тапе по кнопке", "Короткий отклик, как в Telegram", store.bubbleVibrate) { store.bubbleVibrate = it })

        // ── Внешний вид ─────────────────────────────────────────────────────
        root.addView(heading("Внешний вид"))
        root.addView(checkRow("Крупная сетка (2 колонки)", "Выключено — компактные 3 колонки", store.gridCols == 2) {
            store.gridCols = if (it) 2 else 3
        })

        // ── Системные разрешения ────────────────────────────────────────────
        root.addView(heading("Доступ поверх приложений"))
        val overlayBtn = Button(ctx).apply { text = "Разрешить показ поверх приложений" }
        overlayBtn.setOnClickListener {
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:${ctx.packageName}")))
        }
        root.addView(overlayBtn); root.addView(space())
        val accBtn = Button(ctx).apply { text = "Включить в специальных возможностях" }
        accBtn.setOnClickListener { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) }
        root.addView(accBtn); root.addView(space())
        val restrictedBtn = Button(ctx).apply {
            text = "Если «Недоступно»: разрешить ограниченные настройки"
        }
        restrictedBtn.setOnClickListener {
            Toast.makeText(ctx, "В инфо приложения нажми ⋮ → «Разрешить ограниченные настройки», затем возвращайся сюда", Toast.LENGTH_LONG).show()
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${ctx.packageName}")))
        }
        root.addView(restrictedBtn); root.addView(space())
        val testBtn = Button(ctx).apply { text = "Показать кнопку поверх приложений (тест)" }
        testBtn.setOnClickListener {
            val i = Intent(ctx, OverlayService::class.java).setAction(OverlayService.ACTION_SHOW)
            try {
                if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) ctx.startForegroundService(i)
                else ctx.startService(i)
                Toast.makeText(ctx, "Кнопка показана — она плавает поверх этого экрана", Toast.LENGTH_LONG).show()
            } catch (e: Exception) {
                Toast.makeText(ctx, "Сначала разреши показ поверх приложений: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
        root.addView(testBtn)
        root.addView(TextView(ctx).apply {
            text = "Сервис не читает и не отправляет ваши сообщения: доступ к окну нужен лишь чтобы вставить выбранный мем в активное поле ввода."
            textSize = 12f; setTextColor(0xFF71717A.toInt()); setPadding(0, 16, 0, 0)
        })

        root.addView(heading("Диагностика"))
        root.addView(TextView(ctx).apply {
            val acc = (activity as? ru.memepop.MainActivity)?.accessibilityEnabled() ?: false
            val ovl = Settings.canDrawOverlays(ctx)
            text = "Спец. возможности: ${if (acc) "✅ включено" else "❌ выключено"}\n" +
                "Поверх приложений: ${if (ovl) "✅ разрешено" else "❌ не разрешено"}\n" +
                "Пакет сервиса: ${ComponentName(ctx, "ru.memepop.overlay.MemeAccessibilityService").flattenToString()}"
            textSize = 13f
            setTextColor(0xFF0A0A0A.toInt())
        })
    }

    private fun space(): View = View(requireContext()).apply {
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(10))
    }

    private fun sendUpdate() {
        try {
            val i = Intent(requireContext(), OverlayService::class.java).setAction(OverlayService.ACTION_UPDATE)
            requireContext().startService(i)
        } catch (_: Exception) { /* кнопка не активна — обновится при следующем показе */ }
    }

    private fun dp(v: Int): Int = (v * resources.displayMetrics.density).toInt()
}
