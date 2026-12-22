package ru.memepop.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.*
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.bumptech.glide.Glide
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.memepop.R
import ru.memepop.data.MemeItem
import ru.memepop.data.Providers
import ru.memepop.data.Store
import ru.memepop.util.SendHelper
import java.io.File
import java.io.FileOutputStream
import java.util.UUID
import kotlin.math.abs

/**
 * Редактор: фон + стикер (вторая картинка/GIF) + текст сверху/снизу/свой.
 * Стикер и свой текст тянутся пальцем по холсту. Экспорт — PNG 1080px
 * (для аспектов 1:1, 4:5, 16:9), сохраняется в папку или уходит файлом.
 */
class EditorFragment : Fragment() {
    private lateinit var store: Store
    private var baseItem: MemeItem? = null
    private var stickerItem: MemeItem? = null
    private var stickerBitmap: Bitmap? = null
    private var baseBitmap: Bitmap? = null

    private lateinit var ivBase: ImageView
    private lateinit var ivSticker: ImageView
    private lateinit var tvTop: TextView
    private lateinit var tvBottom: TextView
    private lateinit var tvCustom: TextView
    private lateinit var previewBox: FrameLayout
    private lateinit var etTop: EditText
    private lateinit var etBottom: EditText
    private lateinit var etCustom: EditText
    private lateinit var seekTextSize: SeekBar
    private lateinit var seekStroke: SeekBar
    private lateinit var seekScale: SeekBar
    private lateinit var seekRot: SeekBar
    private lateinit var spinnerAspect: Spinner

    private enum class PickTarget { BASE, STICKER }
    private var pickTarget = PickTarget.BASE

    private val pickOwnImage = registerForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        uri ?: return@registerForActivityResult
        val ctx = requireContext()
        lifecycleScope.launch {
            val file = withContext(Dispatchers.IO) { store.importImage(ctx, uri, "edit") } ?: return@launch
            val item = MemeItem(
                id = "upload-${UUID.randomUUID()}", title = "Моё фото",
                preview = file.absolutePath, full = file.absolutePath,
                type = "image", source = "upload", sourceLabel = "Моё фото",
                localPath = file.absolutePath, custom = true,
            )
            if (pickTarget == PickTarget.BASE) setBase(item) else setSticker(item)
        }
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflater.inflate(R.layout.fragment_editor, container, false)

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val ctx = requireContext()
        store = Store(ctx)
        ivBase = view.findViewById(R.id.ivBase)
        ivSticker = view.findViewById(R.id.ivSticker)
        tvTop = view.findViewById(R.id.tvTop)
        tvBottom = view.findViewById(R.id.tvBottom)
        tvCustom = view.findViewById(R.id.tvCustom)
        previewBox = view.findViewById(R.id.previewBox)
        etTop = view.findViewById(R.id.etTop)
        etBottom = view.findViewById(R.id.etBottom)
        etCustom = view.findViewById(R.id.etCustom)
        seekTextSize = view.findViewById(R.id.seekTextSize)
        seekStroke = view.findViewById(R.id.seekStroke)
        seekScale = view.findViewById(R.id.seekStickerScale)
        seekRot = view.findViewById(R.id.seekStickerRot)
        spinnerAspect = view.findViewById(R.id.spinnerAspect)
        spinnerAspect.adapter = ArrayAdapter(ctx, android.R.layout.simple_spinner_dropdown_item,
            listOf("1:1 — квадрат", "4:5 — лента", "16:9 — широкий"))

        val initial = arguments?.getString("editorItemJson")?.let { SearchFragment.itemFromJson(it) }
        if (initial != null) setBase(initial) else loadTrendingBase()

        // Живые подписи сверху/снизу
        listOf(etTop to tvTop, etBottom to tvBottom).forEach { (et, tv) ->
            et.addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(s: Editable?) { tv.text = s?.toString().orEmpty() }
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        etCustom.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                tvCustom.text = s?.toString().orEmpty()
                tvCustom.visibility = if (s.isNullOrBlank()) View.GONE else View.VISIBLE
            }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })

        seekTextSize.setOnSeekBarChangeListener(simpleSeek { styleTexts() })
        seekStroke.setOnSeekBarChangeListener(simpleSeek { styleTexts() })
        seekScale.setOnSeekBarChangeListener(simpleSeek { applyStickerTransform() })
        seekRot.setOnSeekBarChangeListener(simpleSeek { applyStickerTransform() })
        styleTexts()

        view.findViewById<Button>(R.id.btnBaseSearch).setOnClickListener { pickTarget = PickTarget.BASE; showPicker() }
        view.findViewById<Button>(R.id.btnBaseUpload).setOnClickListener { pickTarget = PickTarget.BASE; pickOwnImage.launch("image/*") }
        view.findViewById<Button>(R.id.btnStickerSearch).setOnClickListener { pickTarget = PickTarget.STICKER; showPicker() }

        // Перетаскивание стикера и своего текста по холсту (свободные margins внутри FrameLayout)
        enableDrag(ivSticker)
        enableDrag(tvCustom)

        view.findViewById<Button>(R.id.btnSave).setOnClickListener { saveCreation() }
        view.findViewById<Button>(R.id.btnShare).setOnClickListener { shareCreation() }
    }

    private fun simpleSeek(onChange: () -> Unit) = object : SeekBar.OnSeekBarChangeListener {
        override fun onProgressChanged(sb: SeekBar?, p: Int, fromUser: Boolean) { onChange() }
        override fun onStartTrackingTouch(sb: SeekBar?) {}
        override fun onStopTrackingTouch(sb: SeekBar?) {}
    }

    private fun loadTrendingBase() {
        lifecycleScope.launch {
            val (items, _) = withContext(Dispatchers.IO) { Providers.searchAll("funny", store) }
            items.firstOrNull()?.let { setBase(it) }
        }
    }

    private fun setBase(item: MemeItem) {
        baseItem = item
        Glide.with(this).load(glideLoad(item)).centerCrop().into(ivBase)
        lifecycleScope.launch {
            baseBitmap = withContext(Dispatchers.IO) {
                try { Glide.with(requireContext()).asBitmap().load(glideLoad(item)).submit().get() } catch (_: Exception) { null }
            }
        }
    }

    private fun setSticker(item: MemeItem) {
        stickerItem = item
        Glide.with(this).load(glideLoad(item)).centerCrop().into(ivSticker)
        ivSticker.visibility = View.VISIBLE
        applyStickerTransform()
        lifecycleScope.launch {
            stickerBitmap = withContext(Dispatchers.IO) {
                try { Glide.with(requireContext()).asBitmap().load(glideLoad(item)).submit().get() } catch (_: Exception) { null }
            }
        }
        Toast.makeText(requireContext(), "Стикер добавлен — тяни его по картинке", Toast.LENGTH_SHORT).show()
    }

    private fun applyStickerTransform() {
        if (!::ivSticker.isInitialized) return
        val size = seekScale.progress
        val lp = ivSticker.layoutParams as FrameLayout.LayoutParams
        lp.width = size; lp.height = size
        ivSticker.layoutParams = lp
        ivSticker.rotation = (seekRot.progress - 90).toFloat()
    }

    private fun styleTexts() {
        if (!::tvTop.isInitialized) return
        val size = seekTextSize.progress.toFloat()
        val stroke = seekStroke.progress.toFloat()
        listOf(tvTop, tvBottom, tvCustom).forEach { tv ->
            tv.textSize = size
            tv.setTextColor(0xFFFFFFFF.toInt())
            tv.setShadowLayer(if (stroke > 0) stroke else 0f, 0f, 0f,
                if (stroke > 0) 0xFF000000.toInt() else 0x00000000)
            tv.paint.style = android.graphics.Paint.Style.FILL_AND_STROKE
            tv.paint.strokeWidth = if (stroke > 0) stroke * 0.55f else 0f
            tv.paint.strokeJoin = Paint.Join.ROUND
            tv.paint.typeface = Typeface.create("sans-serif-black", Typeface.NORMAL)
        }
        tvCustom.setTextColor(0xFFFFD400.toInt())
    }

    private fun enableDrag(target: View) {
        var downX = 0f; var downY = 0f; var startX = 0; var startY = 0
        target.setOnTouchListener { _, ev ->
            val lp = target.layoutParams as? FrameLayout.LayoutParams ?: return@setOnTouchListener false
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = ev.rawX; downY = ev.rawY
                    startX = lp.leftMargin; startY = lp.topMargin
                    target.parent?.requestDisallowInterceptTouchEvent(true)
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - downX).toInt(); val dy = (ev.rawY - downY).toInt()
                    // У зафиксированных gravity-лейаутов margins могут быть 0 — считаем от текущего положения на экране
                    val loc = IntArray(2); target.getLocationOnScreen(loc)
                    val boxLoc = IntArray(2); previewBox.getLocationOnScreen(boxLoc)
                    lp.gravity = android.view.Gravity.TOP or android.view.Gravity.START
                    lp.leftMargin = (loc[0] - boxLoc[0] + dx).coerceIn(0, maxOf(0, previewBox.width - target.width))
                    lp.topMargin = (loc[1] - boxLoc[1] + dy).coerceIn(0, maxOf(0, previewBox.height - target.height))
                    target.layoutParams = lp
                    true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> true
                else -> false
            }
        }
    }

    /** Диалог выбора картинки: поиск по источникам + свои из избранного. */
    private fun showPicker() {
        val ctx = requireContext()
        val et = EditText(ctx).apply { hint = "Поиск картинки…"; setSingleLine(true) }
        val rv = RecyclerView(ctx).apply { layoutManager = GridLayoutManager(ctx, 3) }
        val statusTv = TextView(ctx).apply { text = "Загружаю подборку…"; textSize = 12f }
        val adapterRef = arrayOfNulls<MemeAdapter>(1)
        lateinit var dialogRef: AlertDialog
        fun load(q: String) {
            statusTv.text = "Ищу «${q.ifBlank { "funny" }}»…"
            lifecycleScope.launch {
                val (items, _) = withContext(Dispatchers.IO) { Providers.searchAll(q, store) }
                val own = store.loadFavs().map { it.item }
                val pool = (own + items).distinctBy { it.id }
                val ad = MemeAdapter(
                    isFav = { false },
                    onClick = { picked ->
                        if (pickTarget == PickTarget.BASE) setBase(picked) else setSticker(picked)
                        dialogRef.dismiss()
                    },
                    onFav = { picked ->
                        if (pickTarget == PickTarget.BASE) setBase(picked) else setSticker(picked)
                        dialogRef.dismiss()
                    },
                )
                adapterRef[0] = ad
                ad.items = pool
                rv.adapter = ad
                statusTv.text = "Нашлось: ${pool.size}. Тап — выбрать."
            }
        }
        val layout = LinearLayout(ctx).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(40, 24, 40, 8)
            addView(et); addView(statusTv); addView(rv)
        }
        et.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                val q = s?.toString().orEmpty()
                if (q.length >= 2) load(q)
            }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        dialogRef = AlertDialog.Builder(ctx)
            .setTitle(if (pickTarget == PickTarget.BASE) "Фоновая картинка" else "Стикер / вторая картинка")
            .setView(layout)
            .setNegativeButton("Отмена", null)
            .create()
        dialogRef.show()
        rv.layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 700)
        load("")
        // Кнопка загрузки своего фото прямо в диалоге вынесена в основной экран (Своё фото / Стикер)
    }

    private fun aspectSize(): Pair<Int, Int> = when (spinnerAspect.selectedItemPosition) {
        1 -> 1080 to 1350
        2 -> 1280 to 720
        else -> 1080 to 1080
    }

    /** Рендерит мем на Bitmap 1080px с учётом положения стикера/текста на холсте. */
    private suspend fun renderBitmap(): Bitmap = withContext(Dispatchers.IO) {
        val (w, h) = aspectSize()
        val out = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val canvas = Canvas(out)
        canvas.drawColor(android.graphics.Color.WHITE)

        val base = baseBitmap ?: Glide.with(requireContext()).asBitmap().load(glideLoad(baseItem!!)).submit().get()
        // center-crop фона под формат
        val scale = maxOf(w.toFloat() / base.width, h.toFloat() / base.height)
        val matrix = Matrix().apply {
            postScale(scale, scale)
            postTranslate((w - base.width * scale) / 2f, (h - base.height * scale) / 2f)
        }
        canvas.drawBitmap(base, matrix, Paint(Paint.FILTER_BITMAP_FLAG))

        // Стикер: позиция — центр холста в превью -> в экспорте
        val sticker = stickerBitmap ?: stickerItem?.let {
            try { Glide.with(requireContext()).asBitmap().load(glideLoad(it)).submit().get() } catch (_: Exception) { null }
        }
        // Центр элемента на экране относительно холста превью (точный при любом gravity/перетаскивании)
        fun centerRel(v: View): Pair<Float, Float> {
            val loc = IntArray(2); v.getLocationOnScreen(loc)
            val bloc = IntArray(2); previewBox.getLocationOnScreen(bloc)
            return ((loc[0] - bloc[0] + v.width / 2f) / maxOf(1, previewBox.width)) to
                ((loc[1] - bloc[1] + v.height / 2f) / maxOf(1, previewBox.height))
        }

        if (sticker != null && ivSticker.visibility == View.VISIBLE) {
            val boxW = maxOf(1, previewBox.width)
            val (cx, cy) = centerRel(ivSticker)
            val targetW = w * (ivSticker.width.toFloat() / boxW)
            canvas.save()
            canvas.translate(cx * w, cy * h)
            canvas.rotate(ivSticker.rotation)
            canvas.scale(targetW / sticker.width, targetW / sticker.width)
            canvas.drawBitmap(sticker, -sticker.width / 2f, -sticker.height / 2f, Paint(Paint.FILTER_BITMAP_FLAG))
            canvas.restore()
        }

        val textSize = w * (seekTextSize.progress / 320f)
        fun memePaint(fill: Int): Paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            typeface = Typeface.create("sans-serif-black", Typeface.NORMAL)
            textSize = this@EditorFragment.run { textSize }
            textAlign = Paint.Align.CENTER
            style = Paint.Style.FILL_AND_STROKE
            strokeWidth = seekStroke.progress * (w / 1080f) * 1.4f
            strokeJoin = Paint.Join.ROUND
            color = fill
            if (seekStroke.progress > 0) { style = Paint.Style.STROKE; }
        }
        fun drawTwoPass(text: String, x: Float, y: Float, fill: Int) {
            if (text.isBlank()) return
            val strokePaint = memePaint(fill).apply { style = Paint.Style.STROKE; color = android.graphics.Color.BLACK }
            val fillPaint = memePaint(fill).apply { style = Paint.Style.FILL }
            text.uppercase().split("\n").forEachIndexed { i, line ->
                val ly = y + i * textSize * 1.15f
                if (seekStroke.progress > 0) canvas.drawText(line, x, ly, strokePaint)
                canvas.drawText(line, x, ly, fillPaint)
            }
        }

        drawTwoPass(etTop.text.toString(), w / 2f, h * 0.10f, android.graphics.Color.WHITE)
        drawTwoPass(etBottom.text.toString(), w / 2f, h * 0.96f - textSize, android.graphics.Color.WHITE)
        if (etCustom.text.isNotBlank() && tvCustom.visibility == View.VISIBLE) {
            val (cx, cy) = centerRel(tvCustom)
            drawTwoPass(etCustom.text.toString(), cx * w, cy * h, 0xFFFFD400.toInt())
        }
        out
    }

    private fun saveCreation() {
        val ctx = requireContext()
        val folders = store.loadFolders()
        val favs = store.loadFavs()
        AlertDialog.Builder(ctx)
            .setTitle("Сохранить мой мем в папку")
            .setItems(folders.map { "${it.emoji} ${it.name}" }.toTypedArray()) { _, which ->
                val folder = folders[which]
                lifecycleScope.launch {
                    try {
                        val bmp = renderBitmap()
                        val file = store.customFile(ctx, "creation-${UUID.randomUUID()}.png")
                        FileOutputStream(file).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                        val item = MemeItem(
                            id = "creation-${UUID.randomUUID()}",
                            title = etCustom.text.toString().ifBlank { etTop.text.toString().ifBlank { "Мой мем" } },
                            preview = file.absolutePath, full = file.absolutePath,
                            type = "image", source = "editor", sourceLabel = "Мой мем ✦",
                            localPath = file.absolutePath, custom = true,
                            w = bmp.width, h = bmp.height,
                        )
                        favs.add(0, ru.memepop.data.FavEntry("creation-${UUID.randomUUID()}", item, folder.id))
                        store.saveFavs(favs)
                        Toast.makeText(ctx, "Сохранено в «${folder.name}»", Toast.LENGTH_LONG).show()
                    } catch (e: Exception) {
                        Toast.makeText(ctx, "Ошибка сохранения: ${e.message}", Toast.LENGTH_LONG).show()
                    }
                }
            }
            .setNegativeButton("Отмена", null)
            .show()
    }

    private fun shareCreation() {
        val ctx = requireContext()
        lifecycleScope.launch {
            try {
                val bmp = renderBitmap()
                val dir = File(ctx.cacheDir, "exports").apply { mkdirs() }
                val file = File(dir, "memepop-meme.png")
                FileOutputStream(file).use { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }
                val fake = MemeItem("x", "Мой мем", "", file.absolutePath, "image", "editor", "Мой мем", localPath = file.absolutePath)
                SendHelper.shareFile(ctx, file, fake)
            } catch (e: Exception) {
                Toast.makeText(ctx, "Не удалось подготовить файл: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }
    }
}
