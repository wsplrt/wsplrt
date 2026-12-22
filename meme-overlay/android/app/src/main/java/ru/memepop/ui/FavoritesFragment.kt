package ru.memepop.ui

import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.fragment.app.Fragment
import androidx.recyclerview.widget.GridLayoutManager
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import ru.memepop.R
import ru.memepop.data.FavEntry
import ru.memepop.data.MemeFolder
import ru.memepop.data.MemeItem
import ru.memepop.data.Store
import ru.memepop.util.SendHelper
import java.util.UUID

class FavoritesFragment : Fragment() {
    private lateinit var store: Store
    private lateinit var folders: MutableList<MemeFolder>
    private lateinit var favs: MutableList<FavEntry>
    private lateinit var folderAdapter: FolderAdapter
    private lateinit var favAdapter: FavAdapter
    private var selectedFolderId: String? = null // null = "Все"

    private val pickImages = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris ->
        if (uris.isEmpty()) return@registerForActivityResult
        val ctx = requireContext()
        var mineId = folders.firstOrNull { it.id == "mine" }?.id
        if (mineId == null) {
            mineId = "mine"
            folders.add(MemeFolder("mine", "Мои картинки", "📸", 0xFF0EA5B7.toInt()))
            store.saveFolders(folders)
        }
        var added = 0
        uris.take(12).forEach { uri ->
            val file = store.importImage(ctx, uri, "my") ?: return@forEach
            val item = MemeItem(
                id = "my-${UUID.randomUUID()}", title = "Моё фото",
                preview = file.absolutePath, full = file.absolutePath,
                type = "image", source = "upload", sourceLabel = "Моё фото",
                localPath = file.absolutePath, custom = true,
            )
            favs.add(0, FavEntry("my-${UUID.randomUUID()}", item, mineId!!))
            added++
        }
        if (added > 0) {
            store.saveFavs(favs)
            refresh()
            Toast.makeText(ctx, "Добавлено в «📸 Мои картинки»: $added", Toast.LENGTH_SHORT).show()
        }
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        inflater.inflate(R.layout.fragment_favorites, container, false)

    override fun onViewCreated(view: View, savedInstanceState: Bundle?) {
        super.onViewCreated(view, savedInstanceState)
        store = Store(requireContext())
        folders = store.loadFolders()
        favs = store.loadFavs()

        val rvFolders = view.findViewById<RecyclerView>(R.id.rvFolders)
        val rvFavs = view.findViewById<RecyclerView>(R.id.rvFavs)
        val hint = view.findViewById<TextView>(R.id.tvHint)

        folderAdapter = FolderAdapter(
            onClick = { f -> selectedFolderId = if (selectedFolderId == f.id) null else f.id; refresh() },
            onLongClick = { f -> showFolderDialog(f) },
        )
        rvFolders.layoutManager = LinearLayoutManager(requireContext(), RecyclerView.HORIZONTAL, false)
        rvFolders.adapter = folderAdapter

        favAdapter = FavAdapter(
            folderName = { id -> folders.firstOrNull { it.id == id }?.let { "${it.emoji} ${it.name}" } ?: "Избранное" },
            onClick = { entry -> showEntryActions(entry) },
        )
        rvFavs.layoutManager = GridLayoutManager(requireContext(), 2)
        rvFavs.adapter = favAdapter

        view.findViewById<Button>(R.id.btnUpload).setOnClickListener {
            pickImages.launch("image/*")
        }
        view.findViewById<Button>(R.id.btnNewFolder).setOnClickListener { showCreateFolderDialog() }
        hint.text = "Тап по папке — фильтр · долгое нажатие — переименовать / удалить · «Все» — кнопка выше сбросить фильтр"

        // Кнопка сброса фильтра — повторный тап уже выбранной папки (см. onClick выше)
        refresh()
    }

    private fun refresh() {
        folderAdapter.folders = folders
        folderAdapter.counts = favs.groupingBy { it.folderId }.eachCount()
        folderAdapter.selectedId = selectedFolderId
        folderAdapter.notifyDataSetChanged()
        favAdapter.entries = if (selectedFolderId == null) favs else favs.filter { it.folderId == selectedFolderId }
        favAdapter.notifyDataSetChanged()
    }

    private fun showCreateFolderDialog() {
        val ctx = requireContext()
        val nameEt = EditText(ctx).apply { hint = "Название папки, напр. «Реакции котов»" }
        val emojiEt = EditText(ctx).apply { hint = "Эмодзи (необязательно)"; setText("⭐") }
        val layout = android.widget.LinearLayout(ctx).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            setPadding(48, 32, 48, 0)
            addView(nameEt); addView(emojiEt)
        }
        AlertDialog.Builder(ctx)
            .setTitle("Новая папка")
            .setView(layout)
            .setPositiveButton("Создать") { _, _ ->
                val name = nameEt.text.toString().trim().ifBlank { "Новая папка" }
                val folder = MemeFolder(
                    "folder-${UUID.randomUUID()}", name,
                    emojiEt.text.toString().trim().ifBlank { "⭐" },
                    listOf(0xFFFF5A7A, 0xFFFFB020, 0xFF4F7CFF, 0xFF7C3DFF, 0xFF16A34A, 0xFFFF6A3D).random().toInt(),
                )
                folders.add(folder)
                store.saveFolders(folders)
                selectedFolderId = folder.id
                refresh()
            }
            .setNegativeButton("Отмена", null)
            .show()
    }

    private fun showFolderDialog(folder: MemeFolder) {
        val ctx = requireContext()
        val actions = arrayOf("✏️ Переименовать", "🗑 Удалить папку (картинки уйдут в «Избранное»)")
        AlertDialog.Builder(ctx)
            .setTitle("${folder.emoji} ${folder.name}")
            .setItems(actions) { _, which ->
                if (which == 0) {
                    val et = EditText(ctx).apply { setText(folder.name) }
                    AlertDialog.Builder(ctx)
                        .setTitle("Переименовать папку")
                        .setView(et)
                        .setPositiveButton("Готово") { _, _ ->
                            folder.name = et.text.toString().trim().ifBlank { folder.name }
                            store.saveFolders(folders)
                            refresh()
                        }
                        .setNegativeButton("Отмена", null)
                        .show()
                } else {
                    val fallback = folders.firstOrNull { it.id != folder.id }?.id ?: "fav"
                    favs.forEach { if (it.folderId == folder.id) it.folderId = fallback }
                    folders.remove(folder)
                    if (selectedFolderId == folder.id) selectedFolderId = null
                    store.saveFolders(folders); store.saveFavs(favs)
                    refresh()
                    Toast.makeText(ctx, "Папка удалена, картинки перенесены", Toast.LENGTH_SHORT).show()
                }
            }
            .setNegativeButton("Закрыть", null)
            .show()
    }

    private fun showEntryActions(entry: FavEntry) {
        val ctx = requireContext()
        val opts = mutableListOf("📤 Отправить как файл", "✏️ В редактор", "📁 Переместить в папку…", "🗑 Убрать из коллекции")
        AlertDialog.Builder(ctx)
            .setTitle(entry.item.title.take(60))
            .setItems(opts.toTypedArray()) { _, which ->
                when (which) {
                    0 -> SendHelper.shareItemAsync(ctx, entry.item)
                    1 -> {
                        val frag = EditorFragment()
                        frag.arguments = Bundle().apply { putString("editorItemJson", SearchFragment.itemToJson(entry.item)) }
                        parentFragmentManager.beginTransaction()
                            .replace(R.id.fragmentContainer, frag).addToBackStack(null).commit()
                    }
                    2 -> {
                        val targets = folders.filter { it.id != entry.folderId }
                        if (targets.isEmpty()) {
                            Toast.makeText(ctx, "Сначала создай ещё одну папку", Toast.LENGTH_SHORT).show()
                        } else {
                            AlertDialog.Builder(ctx)
                                .setTitle("Переместить в папку")
                                .setItems(targets.map { "${it.emoji} ${it.name}" }.toTypedArray()) { _, w ->
                                    entry.folderId = targets[w].id
                                    store.saveFavs(favs)
                                    refresh()
                                    Toast.makeText(ctx, "Перемещено в «${targets[w].name}»", Toast.LENGTH_SHORT).show()
                                }
                                .setNegativeButton("Отмена", null)
                                .show()
                        }
                    }
                    3 -> {
                        favs.remove(entry)
                        store.saveFavs(favs)
                        refresh()
                        Toast.makeText(ctx, "Удалено", Toast.LENGTH_SHORT).show()
                    }
                }
            }
            .setNegativeButton("Закрыть", null)
            .show()
    }
}
