package ru.memepop.ui

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import com.bumptech.glide.Glide
import ru.memepop.R
import ru.memepop.data.FavEntry
import ru.memepop.data.MemeFolder
import ru.memepop.data.MemeItem
import java.io.File

fun glideLoad(item: MemeItem): Any =
    item.localPath?.let { File(it) } ?: if (item.full.startsWith("file") || item.full.startsWith("/")) File(item.full) else item.full

fun thumbUrl(item: MemeItem): Any = item.localPath?.let { File(it) } ?: item.preview

/** Плитка мема/GIF: превью (Glide анимирует GIF), бейдж типа, сердечко избранного, источник. */
class MemeAdapter(
    var items: List<MemeItem> = emptyList(),
    val isFav: (MemeItem) -> Boolean,
    val onClick: (MemeItem) -> Unit,
    val onFav: (MemeItem) -> Unit,
    val onLongClick: ((MemeItem) -> Unit)? = null,
) : RecyclerView.Adapter<MemeAdapter.VH>() {

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val iv: ImageView = v.findViewById(R.id.ivThumb)
        val tvType: TextView = v.findViewById(R.id.tvType)
        val tvHeart: TextView = v.findViewById(R.id.tvFav)
        val tvSource: TextView = v.findViewById(R.id.tvSource)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context).inflate(R.layout.item_card, parent, false)
        return VH(v)
    }

    override fun getItemCount() = items.size

    override fun onBindViewHolder(holder: VH, position: Int) {
        val item = items[position]
        Glide.with(holder.iv.context)
            .load(thumbUrl(item))
            .centerCrop()
            .into(holder.iv)
        holder.tvType.text = when (item.type) {
            "gif" -> "✦ GIF"
            "meme" -> "МЕМ"
            else -> "IMG"
        }
        holder.tvSource.text = item.sourceLabel.ifBlank { item.source }
        val fav = isFav(item)
        holder.tvHeart.text = if (fav) "♥" else "♡"
        holder.tvHeart.setTextColor(if (fav) 0xFFE11D48.toInt() else 0xFF111111.toInt())
        holder.tvHeart.setOnClickListener { onFav(item) }
        holder.itemView.setOnClickListener { onClick(item) }
        holder.itemView.setOnLongClickListener {
            if (onLongClick != null) { onLongClick.invoke(item); true } else false
        }
    }
}

/** Карточка избранного (превью + название + папка). Действия — по тапу, меню покажет фрагмент. */
class FavAdapter(
    var entries: List<FavEntry> = emptyList(),
    val folderName: (String) -> String,
    val onClick: (FavEntry) -> Unit,
) : RecyclerView.Adapter<FavAdapter.VH>() {

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val iv: ImageView = v.findViewById(R.id.ivThumb)
        val tvType: TextView = v.findViewById(R.id.tvType)
        val tvHeart: TextView = v.findViewById(R.id.tvFav)
        val tvSource: TextView = v.findViewById(R.id.tvSource)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context).inflate(R.layout.item_card, parent, false)
        return VH(v)
    }

    override fun getItemCount() = entries.size

    override fun onBindViewHolder(holder: VH, position: Int) {
        val e = entries[position]
        Glide.with(holder.iv.context).load(thumbUrl(e.item)).centerCrop().into(holder.iv)
        holder.tvType.text = when (e.item.type) {
            "gif" -> "✦ GIF"
            "meme" -> "МЕМ"
            else -> if (e.item.custom) "МОЁ ✨" else "IMG"
        }
        holder.tvSource.text = folderName(e.folderId)
        holder.tvHeart.text = "♥"
        holder.tvHeart.setTextColor(0xFFE11D48.toInt())
        holder.itemView.setOnClickListener { onClick(e) }
    }
}

/** Горизонтальная лента папок. */
class FolderAdapter(
    var folders: List<MemeFolder> = emptyList(),
    var counts: Map<String, Int> = emptyMap(),
    var selectedId: String? = null,
    val onClick: (MemeFolder) -> Unit,
    val onLongClick: (MemeFolder) -> Unit,
) : RecyclerView.Adapter<FolderAdapter.VH>() {

    class VH(v: View) : RecyclerView.ViewHolder(v) {
        val emoji: TextView = v.findViewById(R.id.tvEmoji)
        val name: TextView = v.findViewById(R.id.tvName)
        val count: TextView = v.findViewById(R.id.tvCount)
        val colorBar: View = v.findViewById(R.id.vColor)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): VH {
        val v = LayoutInflater.from(parent.context).inflate(R.layout.folder_card, parent, false)
        return VH(v)
    }

    override fun getItemCount() = folders.size

    override fun onBindViewHolder(holder: VH, position: Int) {
        val f = folders[position]
        holder.emoji.text = f.emoji
        holder.name.text = f.name
        holder.count.text = "${counts[f.id] ?: 0} шт."
        holder.colorBar.setBackgroundColor(f.color)
        val selected = f.id == selectedId
        holder.itemView.alpha = if (selected) 1f else 0.72f
        holder.itemView.setOnClickListener { onClick(f) }
        holder.itemView.setOnLongClickListener { onLongClick(f); true }
    }
}
