package com.rvmxl.fileanvil

import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * FileAnvil на Android (0.4.0): WebView поверх локального HTTP-сервера.
 *
 * Python (Chaquopy) запускается в фоновом потоке: main_android.start_android
 * поднимает 127.0.0.1:8395 (интерфейс ./ui + REST-мост app.bridge.Api).
 * Активность ждёт готовности сервера и открывает интерфейс; выбор файлов
 * идёт через системный диалог (SAF), выбранные документы копируются в кэш —
 * дальше ядро работает с обычными путями.
 */
class MainActivity : ComponentActivity() {

    private lateinit var webView: WebView

    @Volatile private var picked: Array<String> = emptyArray()
    @Volatile private var latch: CountDownLatch? = null

    private val pickDocs =
        registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
            picked = uris.orEmpty().map { copyToCache(it) }.toTypedArray()
            latch?.countDown()
        }

    private val pickDoc =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            picked = uri?.let { arrayOf(copyToCache(it)) } ?: emptyArray()
            latch?.countDown()
        }

    private val pickTree =
        registerForActivityResult(ActivityResultContracts.OpenDocumentTree()) { _ ->
            // Папка результата на Android — приватный каталог приложения:
            // SAF-дерево нельзя использовать как обычный файловый путь,
            // поэтому отдаём готовое записываемое место.
            picked = arrayOf(outputDir().absolutePath)
            latch?.countDown()
        }

    fun outputDir(): File = getExternalFilesDir(null) ?: filesDir

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        instance = this
        webView = WebView(this)
        setContentView(webView)
        webView.settings.javaScriptEnabled = true
        webView.settings.allowFileAccess = true
        webView.settings.domStorageEnabled = true
        webView.webViewClient = WebViewClient()

        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        val appFiles = filesDir.absolutePath
        Thread {
            Python.getInstance().getModule("main_android")
                .callAttr("start_android", appFiles)
        }.start()
        Thread {
            waitServer(20)
            runOnUiThread { webView.loadUrl("http://127.0.0.1:8395/") }
        }.start()
    }

    private fun waitServer(timeoutSec: Int) {
        val deadline = System.currentTimeMillis() + timeoutSec * 1000L
        while (System.currentTimeMillis() < deadline) {
            try {
                val c = URL("http://127.0.0.1:8395/api/events")
                    .openConnection() as HttpURLConnection
                c.connectTimeout = 1000
                c.readTimeout = 1000
                val ok = c.responseCode == 200
                c.disconnect()
                if (ok) return
            } catch (_: Exception) {
            }
            Thread.sleep(300)
        }
    }

    /** Python вызывает через Chaquopy (main_android._pick_files). */
    fun pickFilesBlocking(mimes: Array<String>, multiple: Boolean): Array<String> {
        val l = CountDownLatch(1)
        runOnUiThread {
            latch = l
            picked = emptyArray()
            if (multiple) pickDocs.launch(arrayOf("*/*"))
            else pickDoc.launch(arrayOf("*/*"))
        }
        l.await(90, TimeUnit.SECONDS)
        return picked
    }

    /** Python вызывает через Chaquopy (main_android._pick_folder). */
    fun pickFolderBlocking(): String {
        val l = CountDownLatch(1)
        runOnUiThread {
            latch = l
            picked = emptyArray()
            pickTree.launch(null)
        }
        l.await(90, TimeUnit.SECONDS)
        return picked.firstOrNull() ?: outputDir().absolutePath
    }

    private fun copyToCache(uri: Uri): String {
        val name = queryName(uri) ?: uri.lastPathSegment ?: "file"
        val dst = File(cacheDir, "picked_$name")
        contentResolver.openInputStream(uri)?.use { input ->
            dst.outputStream().use { output -> input.copyTo(output) }
        }
        return dst.absolutePath
    }

    private fun queryName(uri: Uri): String? {
        contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME),
                              null, null, null)?.use { c ->
            if (c.moveToFirst()) return c.getString(0)
        }
        return null
    }

    override fun onDestroy() {
        instance = null
        super.onDestroy()
    }

    companion object {
        /** Доступ из Python (Chaquopy java-мост): MainActivity.instance(). */
        @JvmStatic
        @Volatile
        var instance: MainActivity? = null
    }
}
