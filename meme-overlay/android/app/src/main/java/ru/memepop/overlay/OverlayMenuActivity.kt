package ru.memepop.overlay

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.RecyclerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.memepop.MainActivity
import ru.memepop.R
import ru.memepop.data.MemeItem
import ru.memepop.data.Providers
import ru.memepop.data.Store
import ru.memepop.ui.MemeAdapter
import ru.memepop.util.SendHelper
import java.util.UUID

/**
 * Шторка поверх текущего приложения: поиск по всем источникам,
 * сетка результатов, тап = файл уходит в системный share-sheet.
 * Анимация появления задана в теме (sheet_in, overshoot).
 */
class OverlayMenuActivity : AppCompatActivity() {
    private lateinit var store: Store
    private lateinit var adapter: MemeAdapter
    private var favsCache = mutableListOf<ru.memepop.data.FavEntry>()
    private var lastItems: List<MemeItem> = emptyList()
    private val searchHandler = Handler(Looper.getMainLooper())
    private var pendingSearch: Runnable? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.overlay_menu)
        store = Store(this)
        favsCache = store.loadFavs()

        val etSearch = findViewById<EditText>(R.id.etOverlaySearch)
        val rv = findViewById<RecyclerView>(R.id.rvOverlayGrid)
        val status = findViewById<TextView>(R.id.tvOverlayStatus)
        findViewById<View>(R.id.scrim).setOnClickListener { finish() }

        adapter = MemeAdapter(
            isFav = { item -> favsCache.any { it.item.id == item.id } },
            onClick = { item ->
                // Тап = мем сам скачивается и вставляется в активный чат, шторка закрывается
                SendHelper.insertIntoChatAsync(this, item)
                finish()
            },
            onLongClick = { item ->
                // Долгое нажатие = классический share-sheet файлом (запасной путь)
                SendHelper.shareItemAsync(this, item)
            },
            onFav = { item -> toggleFav(item); adapter.notifyDataSetChanged() },
        )
        rv.layoutManager = GridLayoutManager(this, store.gridCols)
        rv.adapter = adapter

        fun runSearch(q: String) {
            status.text = "Ищу «${q.ifBlank { "тренды" }}» в Giphy, Reddit, Imgflip, Openverse…"
            lifecycleScope.launch {
                val (items, errs) = withContext(Dispatchers.IO) { Providers.searchAll(q, store) }
                lastItems = items.filter { it.type == "gif" || it.type == "meme" || q.isBlank() }
                adapter.items = if (lastItems.isNotEmpty()) lastItems else items
                adapter.notifyDataSetChanged()
                val failed = errs.entries.filter { it.value != null }
                status.text = when {
                    adapter.items.isEmpty() ->
                        "Ничего не нашлось. Источники: " + failed.joinToString { "${it.key}: ${it.value}" }.ifBlank { "нет ошибок" }
                    failed.isNotEmpty() -> "Часть источников недоступна (${failed.joinToString { it.key }}), остальные сработали"
                    else -> "Нашлось: ${adapter.items.size} · тап — вставить в чат"
                }
            }
        }
        runSearch("")

        etSearch.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                pendingSearch?.let { searchHandler.removeCallbacks(it) }
                val r = Runnable { runSearch(s?.toString().orEmpty()) }
                pendingSearch = r
                searchHandler.postDelayed(r, 420)
            }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })

        findViewById<View>(R.id.btnFavQuick).setOnClickListener {
            val intent = Intent(this, MainActivity::class.java).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
                putExtra("initialTab", "favs")
            }
            startActivity(intent)
            finish()
        }
        // Небольшая задержка фокуса, чтобы клавиатура шторки открылась поверх — анимация красивее
        etSearch.postDelayed({ etSearch.requestFocus() }, 120)
        @Suppress("UNUSED_EXPRESSION") delayUnused()
    }

    private fun delayUnused() { /* оставлено для читаемости жизненного цикла */ }

    private fun toggleFav(item: MemeItem) {
        val idx = favsCache.indexOfFirst { it.item.id == item.id }
        if (idx >= 0) {
            favsCache.removeAt(idx)
            Toast.makeText(this, "Убрано из избранного", Toast.LENGTH_SHORT).show()
        } else {
            favsCache.add(0, ru.memepop.data.FavEntry("${item.id}__${UUID.randomUUID()}", item, "fav"))
            Toast.makeText(this, "В папке «Избранное»", Toast.LENGTH_SHORT).show()
        }
        store.saveFavs(favsCache)
    }

    override fun finish() {
        super.finish()
        overridePendingTransition(0, R.anim.sheet_out)
    }
}
