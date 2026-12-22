package ru.memepop

import android.content.ComponentName
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.TextView
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.fragment.app.Fragment
import com.google.android.material.bottomnavigation.BottomNavigationView
import ru.memepop.data.Store
import ru.memepop.ui.EditorFragment
import ru.memepop.ui.FavoritesFragment
import ru.memepop.ui.SearchFragment
import ru.memepop.ui.SettingsFragment

class MainActivity : AppCompatActivity() {
    private lateinit var store: Store
    private var permBanner: TextView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        store = Store(this)
        permBanner = findViewById(R.id.permissionStatus)

        val nav = findViewById<BottomNavigationView>(R.id.bottomNav)
        nav.setOnItemSelectedListener { item ->
            val target: Fragment = when (item.itemId) {
                R.id.nav_favs -> FavoritesFragment()
                R.id.nav_editor -> EditorFragment()
                R.id.nav_settings -> SettingsFragment()
                else -> SearchFragment()
            }
            show(target)
            true
        }

        when (intent?.getStringExtra("initialTab")) {
            "favs" -> { nav.selectedItemId = R.id.nav_favs }
            "editor" -> { nav.selectedItemId = R.id.nav_editor }
            "settings" -> { nav.selectedItemId = R.id.nav_settings }
            else -> {
                nav.selectedItemId = R.id.nav_search
                if (nav.selectedItemId == R.id.nav_search) show(SearchFragment())
            }
        }
        // Item из шторки для редактора
        intent?.getStringExtra("editorItemJson")?.let { json ->
            nav.selectedItemId = R.id.nav_editor
            val frag = EditorFragment()
            frag.arguments = Bundle().apply { putString("editorItemJson", json) }
            show(frag)
        }
    }

    override fun onResume() {
        super.onResume()
        updatePermissionBanner()
    }

    private fun show(fragment: Fragment) {
        supportFragmentManager.beginTransaction()
            .replace(R.id.fragmentContainer, fragment)
            .commit()
    }

    fun accessibilityEnabled(): Boolean {
        val enabled = Settings.Secure.getString(
            contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false
        val expected = ComponentName(this, "ru.memepop.overlay.MemeAccessibilityService").flattenToString()
        return enabled.split(":").any { it.equals(expected, true) || it.contains("MemeAccessibilityService", true) }
    }

    private fun updatePermissionBanner() {
        val banner = permBanner ?: return
        val overlayOk = Settings.canDrawOverlays(this)
        val accOk = accessibilityEnabled()
        if (overlayOk && accOk) {
            banner.visibility = View.GONE
            return
        }
        banner.visibility = View.VISIBLE
        banner.text = buildString {
            append("⚠️ Для кнопки поверх чатов нужно: ")
            if (!overlayOk) append("1) разрешить показ поверх приложений  ")
            if (!accOk) append("2) включить MemePop в «Спец. возможностях» ")
            append("— нажми сюда.")
        }
        banner.setOnClickListener {
            AlertDialog.Builder(this)
                .setTitle("Разрешения MemePop")
                .setMessage(
                    "1) «Поверх других приложений» — чтобы кнопка плавала над мессенджерами.\n\n" +
                    "2) «Специальные возможности» — кнопка появляется, когда ты печатаешь. " +
                    "Содержимое сообщений при этом НЕ читается."
                )
                .setPositiveButton("Поверх приложений") { _, _ ->
                    startActivity(Intent(
                        Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                        Uri.parse("package:$packageName")
                    ))
                }
                .setNegativeButton("Спец. возможности") { _, _ ->
                    startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                }
                .setNeutralButton("Позже", null)
                .show()
        }
    }
}
