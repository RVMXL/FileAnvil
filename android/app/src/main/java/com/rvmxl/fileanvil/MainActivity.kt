package com.rvmxl.fileanvil

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.googlecode.tesseract.android.TessBaseAPI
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

    /* ---------------- OCR: Tesseract4Android (0.5.0) ---------------------- */

    private val tessLock = Any()
    private var tess: TessBaseAPI? = null
    private var tessLang: String = ""

    /**
     * Python вызывает через Chaquopy (coreConverter._tesseract_ocr).
     * tessdata (rus+eng, tessdata_fast) копируется из ассетов APK при первом
     * использовании; результат — JSON {words:[{box, text, score}], text}.
     * box — 4 точки [[x0,y0],[x1,y0],[x1,y1],[x0,y1]] в пикселях картинки.
     */
    @Synchronized
    fun tessRecognizeBlocking(imagePath: String, lang: String): String {
        val dataParent = ensureTessdata(lang)
        val api = synchronized(tessLock) {
            var t = tess
            if (t == null) {
                t = TessBaseAPI()
                tess = t
            }
            if (tessLang != lang) {
                if (tessLang.isNotEmpty() && t!!.isInitialized) {
                    t!!.end()                       // смена языков — пересборка
                    tessLang = ""
                }
                if (!t!!.init(dataParent, lang)) {
                    throw IllegalStateException(
                        "Tesseract не инициализирован (языки: $lang)")
                }
                tessLang = lang
            }
            t!!
        }

        val bitmap = decodeBitmap(imagePath)
        val words = org.json.JSONArray()
        try {
            api.setImage(bitmap)
            val iterator = api.resultIterator ?: return textOnly(api, bitmap)
            iterator.begin()
            do {
                val rect = iterator.boundingBox(TessBaseAPI.PageIteratorLevel.RIL_WORD)
                val word = iterator.getUTF8Text(TessBaseAPI.PageIteratorLevel.RIL_WORD)
                val conf = iterator.confidence(TessBaseAPI.PageIteratorLevel.RIL_WORD)
                if (rect != null && !word.isNullOrBlank()) {
                    val item = org.json.JSONObject()
                    item.put("box", listOf(
                        listOf(rect.left, rect.top),
                        listOf(rect.right, rect.top),
                        listOf(rect.right, rect.bottom),
                        listOf(rect.left, rect.bottom)))
                    item.put("text", word.trim())
                    item.put("score", conf)
                    words.put(item)
                }
            } while (iterator.next(TessBaseAPI.PageIteratorLevel.RIL_WORD))
            iterator.delete()
        } finally {
            bitmap.recycle()
        }
        return org.json.JSONObject()
            .put("words", words)
            .put("text", api.getUTF8Text() ?: "")
            .toString()
    }

    private fun textOnly(api: TessBaseAPI, bitmap: Bitmap): String {
        // bitmap освободит finally вызывающего
        return org.json.JSONObject()
            .put("words", org.json.JSONArray())
            .put("text", api.getUTF8Text() ?: "")
            .toString()
    }

    /** tessdata/*.traineddata из ассетов APK -> filesDir/tesseract/tessdata. */
    private fun ensureTessdata(lang: String): String {
        val dir = File(filesDir, "tesseract/tessdata")
        if (!dir.isDirectory) dir.mkdirs()
        for (code in lang.split("+").filter { it.isNotBlank() }) {
            val out = File(dir, "$code.traineddata")
            if (out.isFile && out.length() > 0) continue
            assets.open("tessdata/$code.traineddata").use { input ->
                out.outputStream().use { input.copyTo(it) }
            }
        }
        return File(filesDir, "tesseract").absolutePath
    }

    /** Декодирование с понижением разрешения до ~2000px по длинной стороне. */
    private fun decodeBitmap(path: String): Bitmap {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(path, bounds)
        var sample = 1
        while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 2000) {
            sample *= 2
        }
        val opts = BitmapFactory.Options().apply { inSampleSize = sample }
        return BitmapFactory.decodeFile(path, opts)
            ?: throw IllegalArgumentException("Не удалось открыть изображение: $path")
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
