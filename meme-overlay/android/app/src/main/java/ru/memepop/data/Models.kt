package ru.memepop.data

/** Одна карточка из любого источника. full — URL оригинала (или локальный путь для своих файлов). */
data class MemeItem(
    val id: String,
    val title: String,
    val preview: String,
    val full: String,
    val type: String, // "gif" | "image" | "meme"
    val source: String,
    val sourceLabel: String,
    val pageUrl: String = "",
    val w: Int = 480,
    val h: Int = 480,
    val localPath: String? = null, // если файл уже на устройстве (свои картинки / созданные мемы)
    val custom: Boolean = false,
) {
    fun fileName(): String {
        val ext = when {
            type == "gif" -> "gif"
            full.endsWith(".jpg", true) || full.endsWith(".jpeg", true) -> "jpg"
            full.endsWith(".webp", true) -> "webp"
            else -> "png"
        }
        val slug = title.lowercase().replace(Regex("[^a-z0-9а-яё]+"), "-").trim('-').take(40)
        return "memepop-${if (slug.isBlank()) "meme" else slug}.$ext"
    }
}

data class MemeFolder(
    val id: String,
    var name: String,
    var emoji: String = "⭐",
    var color: Int = 0xFFFF5A7A.toInt(),
)

data class FavEntry(
    val key: String,
    val item: MemeItem,
    var folderId: String,
    val addedAt: Long = System.currentTimeMillis(),
)
