package ru.memepop.data

import android.content.Context
import android.content.SharedPreferences
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/**
 * Всё хранится локально: настройки — SharedPreferences,
 * папки и избранное — JSON в тех же префах, свои файлы — во внутреннем хранилище.
 * Серверов нет, сообщения пользователя никуда не уходят.
 */
class Store(context: Context) {
    private val prefs: SharedPreferences =
        context.applicationContext.getSharedPreferences("memepop", Context.MODE_PRIVATE)

    // ── Настройки ──────────────────────────────────────────────────────────
    var bubbleSizeDp: Int
        get() = prefs.getInt("bubbleSize", 62)
        set(v) = prefs.edit().putInt("bubbleSize", v).apply()
    var bubblePosRight: Boolean
        get() = prefs.getBoolean("bubblePosRight", true)
        set(v) = prefs.edit().putBoolean("bubblePosRight", v).apply()
    var bubbleOpacity: Int
        get() = prefs.getInt("bubbleOpacity", 100)
        set(v) = prefs.edit().putInt("bubbleOpacity", v).apply()
    var bubbleAuto: Boolean
        get() = prefs.getBoolean("bubbleAuto", true)
        set(v) = prefs.edit().putBoolean("bubbleAuto", v).apply()
    var bubbleVibrate: Boolean
        get() = prefs.getBoolean("bubbleVibrate", true)
        set(v) = prefs.edit().putBoolean("bubbleVibrate", v).apply()
    var bubbleColor: Int
        get() = prefs.getInt("bubbleColor", 0) // 0 = фирменный градиент
        set(v) = prefs.edit().putInt("bubbleColor", v).apply()
    var gridCols: Int
        get() = prefs.getInt("gridCols", 3)
        set(v) = prefs.edit().putInt("gridCols", v).apply()
    var rating: String
        get() = prefs.getString("rating", "pg-13") ?: "pg-13"
        set(v) = prefs.edit().putString("rating", v).apply()
    var limit: Int
        get() = prefs.getInt("limit", 24)
        set(v) = prefs.edit().putInt("limit", v).apply()

    fun sourceEnabled(id: String) = prefs.getBoolean("src_$id", id != "tenor")
    fun setSource(id: String, enabled: Boolean) =
        prefs.edit().putBoolean("src_$id", enabled).apply()
    fun apiKey(id: String): String =
        prefs.getString("key_$id", if (id == "giphy") "dc6zaTOxFJmzC" else "") ?: ""
    fun setApiKey(id: String, value: String) =
        prefs.edit().putString("key_$id", value.trim()).apply()

    // ── Папки ──────────────────────────────────────────────────────────────
    fun loadFolders(): MutableList<MemeFolder> {
        val raw = prefs.getString("folders", null)
        if (raw == null) {
            val defaults = mutableListOf(
                MemeFolder("fav", "Избранное", "❤️", 0xFFFF5A7A.toInt()),
                MemeFolder("funny", "Смешные", "😂", 0xFFFFB020.toInt()),
                MemeFolder("chats", "Для чатов", "💬", 0xFF4F7CFF.toInt()),
            )
            saveFolders(defaults)
            return defaults
        }
        val out = mutableListOf<MemeFolder>()
        val arr = JSONArray(raw)
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            out.add(MemeFolder(o.getString("id"), o.getString("name"), o.optString("emoji", "⭐"), o.optInt("color", 0xFF7C3DFF.toInt())))
        }
        if (out.isEmpty()) out.add(MemeFolder("fav", "Избранное", "❤️", 0xFFFF5A7A.toInt()))
        return out
    }

    fun saveFolders(folders: List<MemeFolder>) {
        val arr = JSONArray()
        folders.forEach { f ->
            arr.put(JSONObject().apply {
                put("id", f.id); put("name", f.name); put("emoji", f.emoji); put("color", f.color)
            })
        }
        prefs.edit().putString("folders", arr.toString()).apply()
    }

    // ── Избранное ──────────────────────────────────────────────────────────
    fun loadFavs(): MutableList<FavEntry> {
        val raw = prefs.getString("favs", null) ?: return mutableListOf()
        val out = mutableListOf<FavEntry>()
        val arr = JSONArray(raw)
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            val item = MemeItem(
                id = o.getString("id"), title = o.optString("title", "Мем"),
                preview = o.optString("preview"), full = o.optString("full"),
                type = o.optString("type", "image"), source = o.optString("source", ""),
                sourceLabel = o.optString("sourceLabel", ""), pageUrl = o.optString("pageUrl", ""),
                w = o.optInt("w", 480), h = o.optInt("h", 480),
                localPath = o.optString("localPath", "").ifBlank { null },
                custom = o.optBoolean("custom", false),
            )
            out.add(FavEntry(o.optString("key", "${item.id}__${UUID.randomUUID()}"), item, o.optString("folderId", "fav"), o.optLong("addedAt", 0)))
        }
        return out
    }

    fun saveFavs(favs: List<FavEntry>) {
        val arr = JSONArray()
        favs.forEach { e ->
            val it = e.item
            arr.put(JSONObject().apply {
                put("key", e.key); put("folderId", e.folderId); put("addedAt", e.addedAt)
                put("id", it.id); put("title", it.title); put("preview", it.preview); put("full", it.full)
                put("type", it.type); put("source", it.source); put("sourceLabel", it.sourceLabel)
                put("pageUrl", it.pageUrl); put("w", it.w); put("h", it.h)
                put("localPath", it.localPath ?: ""); put("custom", it.custom)
            })
        }
        prefs.edit().putString("favs", arr.toString()).apply()
    }

    fun isFav(itemId: String, favs: List<FavEntry>) = favs.any { it.item.id == itemId }

    /** Копирует картинку из Uri (галерея/файлы) во внутреннее хранилище, возвращает путь. */
    fun importImage(context: Context, uri: Uri, prefix: String = "img"): File? {
        val dir = File(context.filesDir, "custom").apply { mkdirs() }
        val file = File(dir, "$prefix-${UUID.randomUUID()}.jpg")
        return try {
            context.contentResolver.openInputStream(uri)?.use { input ->
                file.outputStream().use { input.copyTo(it) }
            }
            if (file.exists() && file.length() > 0) file else null
        } catch (_: Exception) { null }
    }

    fun customFile(context: Context, name: String): File {
        val dir = File(context.filesDir, "custom").apply { mkdirs() }
        return File(dir, name)
    }
}
