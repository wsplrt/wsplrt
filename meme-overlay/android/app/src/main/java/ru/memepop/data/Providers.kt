package ru.memepop.data

import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

/**
 * Источники поиска. Каждый возвращает список MemeItem.
 * Вызывающие коды обязаны звать searchAll() НЕ с главного потока.
 */
object Providers {
    private val client = OkHttpClient.Builder()
        .connectTimeout(9, TimeUnit.SECONDS)
        .readTimeout(9, TimeUnit.SECONDS)
        .build()

    private fun get(url: String): JSONObject {
        val req = Request.Builder()
            .url(url)
            .header("User-Agent", "MemePop/1.0 Android")
            .build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IllegalStateException("HTTP ${resp.code}")
            val body = resp.body?.string() ?: throw IllegalStateException("Пустой ответ")
            return JSONObject(body)
        }
    }

    /** Русский запрос -> английский для Giphy/Tenor (каталоги в основном EN). */
    fun translateQuery(q: String): String {
        val clean = q.trim().lowercase()
        if (clean.isBlank()) return ""
        val map = mapOf(
            "кот" to "funny cat", "собака" to "funny dog", "смех" to "funny laughing",
            "смешн" to "funny", "любовь" to "love hearts", "огонь" to "fire flames",
            "удивление" to "wow surprised", "грусть" to "sad crying", "танц" to "dancing",
            "пятница" to "friday party", "привет" to "hello hi", "пока" to "bye goodbye",
            "спасибо" to "thank you", "поздравл" to "congratulations party",
            "круто" to "cool awesome", "доброе утро" to "good morning coffee", "да" to "yes ok",
        )
        map.forEach { (ru, en) -> if (clean.contains(ru)) return en }
        return q.trim()
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    // ── Giphy: нужен ключ (в приложении уже стоит публичный демо-ключ) ─────
    private fun fromGiphy(query: String, store: Store): List<MemeItem> {
        val key = store.apiKey("giphy")
        require(key.isNotBlank()) { "Нет ключа Giphy" }
        val en = translateQuery(query)
        val url = if (en.isNotBlank())
            "https://api.giphy.com/v1/gifs/search?api_key=${enc(key)}&q=${enc(en)}&limit=${store.limit}&rating=${store.rating}&lang=en"
        else
            "https://api.giphy.com/v1/gifs/trending?api_key=${enc(key)}&limit=${store.limit}&rating=${store.rating}"
        val data = get(url).optJSONArray("data") ?: return emptyList()
        val out = mutableListOf<MemeItem>()
        for (i in 0 until data.length()) {
            val g = data.getJSONObject(i)
            val images = g.optJSONObject("images") ?: continue
            val original = images.optJSONObject("original")
            val full = original?.optString("url").orEmpty()
            if (full.isBlank()) continue
            out.add(MemeItem(
                id = "giphy-${g.optString("id")}",
                title = g.optString("title", "GIF").ifBlank { "GIF" },
                preview = images.optJSONObject("downsized")?.optString("url") ?: full,
                full = full, type = "gif", source = "giphy", sourceLabel = "Giphy",
                pageUrl = g.optString("url"),
                w = original?.optString("width")?.toIntOrNull() ?: 480,
                h = original?.optString("height")?.toIntOrNull() ?: 480,
            ))
        }
        return out
    }

    // ── Tenor: нужен ключ Google ────────────────────────────────────────────
    private fun fromTenor(query: String, store: Store): List<MemeItem> {
        val key = store.apiKey("tenor")
        require(key.isNotBlank()) { "Вставьте ключ Tenor в настройках" }
        val en = translateQuery(query).ifBlank { "funny" }
        val filter = if (store.rating == "r") "high" else "medium"
        val url = "https://tenor.googleapis.com/v2/search?q=${enc(en)}&key=${enc(key)}" +
            "&client_key=memepop&limit=${store.limit}&media_filter=gif,tinygif&contentfilter=$filter"
        val results = get(url).optJSONArray("results") ?: return emptyList()
        val out = mutableListOf<MemeItem>()
        for (i in 0 until results.length()) {
            val g = results.getJSONObject(i)
            val media = g.optJSONObject("media_formats") ?: continue
            val gif = media.optJSONObject("gif") ?: continue
            val full = gif.optString("url")
            if (full.isBlank()) continue
            out.add(MemeItem(
                id = "tenor-${g.optString("id")}",
                title = g.optString("content_description", "GIF из Tenor"),
                preview = media.optJSONObject("tinygif")?.optString("url") ?: full,
                full = full, type = "gif", source = "tenor", sourceLabel = "Tenor",
                pageUrl = g.optString("itemurl"),
            ))
        }
        return out
    }

    // ── Reddit: без ключа, живые мемы ───────────────────────────────────────
    private fun fromReddit(query: String, store: Store): List<MemeItem> {
        val en = translateQuery(query).ifBlank { "funny" }
        val subs = listOf("memes", "dankmemes", "funny", "aww")
        val sub = subs[Math.abs(query.sumOf { it.code }) % subs.size]
        val url = "https://www.reddit.com/r/$sub/search.json?q=${enc(en)}&restrict_sr=1&sort=relevance&limit=25"
        val children = get(url).optJSONObject("data")?.optJSONArray("children") ?: return emptyList()
        val out = mutableListOf<MemeItem>()
        for (i in 0 until children.length()) {
            val d = children.getJSONObject(i).optJSONObject("data") ?: continue
            val rawUrl = (d.optString("url_overridden_by_dest").ifBlank { d.optString("url") })
                .replace("&amp;", "&")
            if (rawUrl.contains("v.redd.it") || rawUrl.endsWith(".gifv")) continue
            val isGif = Regex("\\.gif($|\\?)", RegexOption.IGNORE_CASE).containsMatchIn(rawUrl)
            if (!isGif && !Regex("\\.(png|jpe?g|webp)($|\\?)", RegexOption.IGNORE_CASE).containsMatchIn(rawUrl)) continue
            val previewObj = d.optJSONObject("preview")?.optJSONArray("images")?.optJSONObject(0)?.optJSONObject("source")
            val preview = previewObj?.optString("url")?.replace("&amp;", "&")?.ifBlank { rawUrl } ?: rawUrl
            out.add(MemeItem(
                id = "reddit-${d.optString("id")}",
                title = d.optString("title", "Мем с Reddit").take(90),
                preview = preview, full = rawUrl,
                type = if (isGif) "gif" else "meme",
                source = "reddit", sourceLabel = "Reddit r/${d.optString("subreddit")}",
                pageUrl = "https://www.reddit.com${d.optString("permalink")}",
                w = previewObj?.optInt("width", 600) ?: 600,
                h = previewObj?.optInt("height", 600) ?: 600,
            ))
        }
        return out
    }

    // ── Imgflip: шаблоны мемов, без ключа ───────────────────────────────────
    private var imgflipCache: org.json.JSONArray? = null
    private fun fromImgflip(query: String, store: Store): List<MemeItem> {
        if (imgflipCache == null) {
            imgflipCache = get("https://api.imgflip.com/get_memes").optJSONObject("data")?.optJSONArray("memes")
        }
        val all = imgflipCache ?: return emptyList()
        val needle = translateQuery(query).lowercase()
        val picked = mutableListOf<JSONObject>()
        if (needle.isNotBlank()) {
            val first = needle.split(" ").first()
            for (i in 0 until all.length()) {
                val m = all.getJSONObject(i)
                if (m.optString("name").lowercase().contains(first)) picked.add(m)
                if (picked.size >= store.limit) break
            }
        }
        if (picked.isEmpty()) {
            for (i in 0 until minOf(store.limit, all.length())) picked.add(all.getJSONObject(i))
        }
        return picked.map { m ->
            MemeItem(
                id = "imgflip-${m.optString("id")}", title = m.optString("name"),
                preview = m.optString("url"), full = m.optString("url"),
                type = "meme", source = "imgflip", sourceLabel = "Imgflip",
                w = m.optInt("width", 600), h = m.optInt("height", 600),
            )
        }
    }

    // ── Openverse: открытые картинки из интернета, без ключа ───────────────
    private fun fromOpenverse(query: String, store: Store): List<MemeItem> {
        val en = translateQuery(query).ifBlank { "funny" }
        val url = "https://api.openverse.org/v1/images/?q=${enc(en)}&page_size=${minOf(store.limit, 20)}&license_type=all"
        val results = get(url).optJSONArray("results") ?: return emptyList()
        val out = mutableListOf<MemeItem>()
        for (i in 0 until results.length()) {
            val im = results.getJSONObject(i)
            val full = im.optString("url")
            if (full.isBlank()) continue
            out.add(MemeItem(
                id = "openverse-${im.optString("id")}",
                title = im.optString("title", "Картинка").ifBlank { "Картинка" },
                preview = im.optString("thumbnail").ifBlank { full },
                full = full, type = "image", source = "openverse", sourceLabel = "Openverse",
                pageUrl = im.optString("foreign_landing_url").ifBlank { full },
                w = im.optInt("width", 600), h = im.optInt("height", 600),
            ))
        }
        return out
    }

    val SOURCE_IDS = listOf("giphy", "tenor", "reddit", "imgflip", "openverse")

    /**
     * Ищет сразу по всем включённым источникам и перемешивает выдачу.
     * Возвращает (карточки, карта статуса источник->ошибка|null).
     */
    fun searchAll(query: String, store: Store): Pair<List<MemeItem>, Map<String, String?>> {
        val fns: Map<String, (String, Store) -> List<MemeItem>> = mapOf(
            "giphy" to ::fromGiphy, "tenor" to ::fromTenor, "reddit" to ::fromReddit,
            "imgflip" to ::fromImgflip, "openverse" to ::fromOpenverse,
        )
        val status = mutableMapOf<String, String?>()
        val buckets = mutableListOf<List<MemeItem>>()
        for (id in SOURCE_IDS) {
            if (!store.sourceEnabled(id)) continue
            try {
                val list = fns[id]!!.invoke(query, store)
                status[id] = null
                buckets.add(list)
            } catch (e: Exception) {
                status[id] = e.message ?: "ошибка"
                buckets.add(emptyList())
            }
        }
        val mixed = mutableListOf<MemeItem>()
        val seen = mutableSetOf<String>()
        val max = buckets.maxOfOrNull { it.size } ?: 0
        for (i in 0 until max) {
            for (b in buckets) {
                val item = b.getOrNull(i) ?: continue
                if (seen.add(item.id)) mixed.add(item)
            }
        }
        return mixed to status
    }
}
