package ru.memepop.ui

import android.content.res.ColorStateList
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.TextWatcher
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import ru.memepop.R
import ru.memepop.data.MemeItem
import ru.memepop.data.Providers
import ru.memepop.data.Store
import ru.memepop.util.SendHelper
import java.util.UUID

class SearchFragment : Fragment() {
    private lateinit var store: Store
    private lateinit var adapter: MemeAdapter
    private lateinit var status: TextView
    private var allItems: List<MemeItem> = emptyList()
    private var typeFilter = "all"
    private var favsCache = mutableListOf<ru.memepop.data.FavEntry>()
    private val handler = Handler(Looper.getMainLooper())
    private var pending: Runnable? = null

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflater.inflate(R.layout.fragment_search, container, false)

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        val ctx = requireContext()
        store = Store(ctx)
        favsCache = store.loadFavs()
        status = view.findViewById(R.id.tvStatus)
        val rv = view.findViewById<RecyclerView>(R.id.rvItems)
        val et = view.findViewById<EditText>(R.id.etSearch)

        adapter = MemeAdapter(
            isFav = { item -> store.isFav(item.id, favsCache) },
            onClick = { item -> showItemActions(item) },
            onFav = { item -> toggleFav(item); adapter.notifyDataSetChanged() },
        )
        rv.layoutManager = GridLayoutManager(ctx, store.gridCols)
        rv.adapter = adapter

        fun applyFilter() {
            adapter.items = if (typeFilter == "all") allItems else allItems.filter { it.type == typeFilter }
            adapter.notifyDataSetChanged()
        }
        fun setChip(id: String) {
            typeFilter = id
            val ids = mapOf(
                "all" to R.id.chipAll, "gif" to R.id.chipGif,
                "meme" to R.id.chipMeme, "image" to R.id.chipImage,
            )
            ids.forEach { (key, resId) ->
                val b = view.findViewById<Button>(resId)
                b.backgroundTintList = ColorStateList.valueOf(if (key == id) 0xFF0A0A0A.toInt() else 0xFFF3F3F1.toInt())
                b.setTextColor(if (key == id) 0xFFFFFFFF.toInt() else 0xFF0A0A0A.toInt())
            }
            applyFilter()
        }
        view.findViewById<Button>(R.id.chipAll).setOnClickListener { setChip("all") }
        view.findViewById<Button>(R.id.chipGif).setOnClickListener { setChip("gif") }
        view.findViewById<Button>(R.id.chipMeme).setOnClickListener { setChip("meme") }
        view.findViewById<Button>(R.id.chipImage).setOnClickListener { setChip("image") }
        setChip("all")

        fun runSearch(q: String) {
            status.text = "Ищу в ${listOf("Giphy", "Tenor", "Reddit", "Imgflip", "Openverse").joinToString()}…"
            lifecycleScope.launch {
                val (items, errs) = withContext(Dispatchers.IO) { Providers.searchAll(q, store) }
                allItems = items
                applyFilter()
                val failed = errs.entries.filter { it.value != null }
                status.text = when {
                    items.isEmpty() -> "Пусто. Ошибки: " + failed.joinToString { "${it.key} — ${it.value}" }.ifBlank { "нет" } +
                        "\nПроверь ключи в настройках."
                    failed.isNotEmpty() -> "Показано ${items.size} · сбой: " + failed.joinToString { it.key }
                    else -> "Нашлось: ${items.size} · ${if (q.isBlank()) "тренды" else "«$q»"}. Тап — открыть."
                }
            }
        }
        runSearch("")

        et.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                pending?.let { handler.removeCallbacks(it) }
                val r = Runnable { runSearch(s?.toString().orEmpty()) }
                pending = r
                handler.postDelayed(r, if (s.isNullOrBlank()) 150 else 480)
            }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
    }

    private fun toggleFav(item: MemeItem) {
        val idx = favsCache.indexOfFirst { it.item.id == item.id }
        if (idx >= 0) {
            favsCache.removeAt(idx)
            Toast.makeText(requireContext(), "Убрано из избранного", Toast.LENGTH_SHORT).show()
        } else {
            favsCache.add(0, ru.memepop.data.FavEntry("${item.id}__${UUID.randomUUID()}", item, "fav"))
            Toast.makeText(requireContext(), "В папке «Избранное»", Toast.LENGTH_SHORT).show()
        }
        store.saveFavs(favsCache)
    }

    private fun showItemActions(item: MemeItem) {
        val ctx = requireContext()
        val actions = arrayOf("📤 Отправить как файл", "✏️ Открыть в редакторе", if (store.isFav(item.id, favsCache)) "💔 Убрать из избранного" else "❤️ В избранное", "🔗 Открыть источник")
        AlertDialog.Builder(ctx)
            .setTitle(item.title.take(60))
            .setMessage("${item.sourceLabel} · ${item.type.uppercase()} · файл ${item.fileName()}")
            .setItems(actions) { _, which ->
                when (which) {
                    0 -> SendHelper.shareItemAsync(ctx, item)
                    1 -> {
                        val frag = EditorFragment()
                        frag.arguments = Bundle().apply { putString("editorItemJson", itemToJson(item)) }
                        parentFragmentManager.beginTransaction()
                            .replace(R.id.fragmentContainer, frag).addToBackStack(null).commit()
                    }
                    2 -> toggleFav(item)
                    3 -> {
                        val url = item.pageUrl.ifBlank { item.full }
                        startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url)))
                    }
                }
            }
            .setNegativeButton("Закрыть", null)
            .show()
    }

    companion object {
        fun itemToJson(item: MemeItem): String = JSONObject().apply {
            put("id", item.id); put("title", item.title); put("preview", item.preview)
            put("full", item.full); put("type", item.type); put("source", item.source)
            put("sourceLabel", item.sourceLabel); put("pageUrl", item.pageUrl)
            put("w", item.w); put("h", item.h); put("localPath", item.localPath ?: "")
            put("custom", item.custom)
        }.toString()

        fun itemFromJson(json: String): MemeItem? = try {
            val o = JSONObject(json)
            MemeItem(
                id = o.getString("id"), title = o.optString("title", "Мем"),
                preview = o.optString("preview"), full = o.optString("full"),
                type = o.optString("type", "image"), source = o.optString("source", ""),
                sourceLabel = o.optString("sourceLabel", ""), pageUrl = o.optString("pageUrl", ""),
                w = o.optInt("w", 480), h = o.optInt("h", 480),
                localPath = o.optString("localPath", "").ifBlank { null },
                custom = o.optBoolean("custom", false),
            )
        } catch (_: Exception) { null }
    }
}
