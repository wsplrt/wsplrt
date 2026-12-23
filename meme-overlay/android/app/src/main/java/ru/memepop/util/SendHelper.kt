package ru.memepop.util

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import androidx.core.content.FileProvider
import okhttp3.OkHttpClient
import okhttp3.Request
import ru.memepop.data.MemeItem
import ru.memepop.overlay.MemeAccessibilityService
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Отправка именно ФАЙЛОМ: скачиваем байты в cache/shared, отдаём их через
 * FileProvider в системный share-sheet (ACTION_SEND). Мессенджер получит
 * настоящий файл картинки/GIF, а не ссылку.
 */
object SendHelper {
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build()

    /** Блокирующая загрузка (или копирование локального файла) в cache/shared. */
    fun materialize(context: Context, item: MemeItem): File {
        val dir = File(context.cacheDir, "shared").apply { mkdirs() }
        val out = File(dir, item.fileName())
        item.localPath?.let { path ->
            val src = File(path)
            if (src.exists()) {
                src.copyTo(out, overwrite = true)
                return out
            }
        }
        val req = Request.Builder().url(item.full).header("User-Agent", "MemePop/1.0 Android").build()
        client.newCall(req).execute().use { resp ->
            if (!resp.isSuccessful) throw IllegalStateException("HTTP ${resp.code}")
            val body = resp.body ?: throw IllegalStateException("Пустой файл")
            out.outputStream().use { body.byteStream().copyTo(it) }
        }
        return out
    }

    fun uriFor(context: Context, file: File): Uri =
        FileProvider.getUriForFile(context, "ru.memepop.fileprovider", file)

    /** Вызывать с главного потока: файл уже должен лежать на диске (materialize). */
    fun shareFile(context: Context, file: File, item: MemeItem) {
        val uri = uriFor(context, file)
        val mime = if (item.type == "gif" || file.name.endsWith(".gif")) "image/gif" else "image/*"
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = mime
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_TEXT, item.title)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        val chooser = Intent.createChooser(intent, "Отправить файлом через…").apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(chooser)
    }

    /** Запасной путь: кладём URI файла в буфер — вставляется в чаты, где работает вставка из буфера. */
    fun copyToClipboard(context: Context, file: File, item: MemeItem, targetPackage: String? = null) {
        val uri = uriFor(context, file)
        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        val mime = if (item.type == "gif") "image/gif" else "image/*"
        val clip = ClipData(
            ClipDescription("MemePop", arrayOf(mime)),
            ClipData.Item(uri),
        )
        cm.setPrimaryClip(clip)
        // Даём именно активному чату право прочитать файл из буфера (иначе мессенджер его не откроет)
        if (!targetPackage.isNullOrBlank() && targetPackage != context.packageName) {
            try {
                context.grantUriPermission(targetPackage, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
            } catch (_: Exception) { }
        }
        Toast.makeText(context, "Файл ${file.name} в буфере обмена", Toast.LENGTH_SHORT).show()
    }

    /**
     * Главный сценарий: скачиваем файл -> кладём в буфер с грантом активному чату ->
     * служба доступности сама вставляет его в поле ввода (ACTION_PASTE).
     * Если мессенджер отклонит автопaste — файл уже в буфере, останется «Вставить» вручную.
     */
    fun insertIntoChatAsync(context: Context, item: MemeItem) {
        val appCtx = context.applicationContext
        Toast.makeText(context, "Вставляю мем в чат…", Toast.LENGTH_SHORT).show()
        Thread {
            try {
                val file = materialize(appCtx, item)
                val target = MemeAccessibilityService.lastForegroundPackage
                copyToClipboard(appCtx, file, item, target)
                MemeAccessibilityService.pasteIntoActiveChatSoon()
            } catch (e: Exception) {
                Handler(Looper.getMainLooper()).post {
                    Toast.makeText(
                        appCtx,
                        "Не удалось вставить автоматически (${e.message}). Долгое нажатие на мем — поделиться файлом.",
                        Toast.LENGTH_LONG,
                    ).show()
                }
            }
        }.start()
    }

    fun shareItemAsync(context: Context, item: MemeItem) {
        Toast.makeText(context, "Скачиваю файл…", Toast.LENGTH_SHORT).show()
        Thread {
            try {
                val file = materialize(context, item)
                android.os.Handler(android.os.Looper.getMainLooper()).post { shareFile(context, file, item) }
            } catch (e: Exception) {
                android.os.Handler(android.os.Looper.getMainLooper()).post {
                    Toast.makeText(context, "Не удалось скачать файл: ${e.message}", Toast.LENGTH_LONG).show()
                }
            }
        }.start()
    }
}
