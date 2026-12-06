# -*- coding: utf-8 -*-
"""
main_android.py — точка входа FileAnvil на Android (0.4.0).

APK собирается через Chaquopy (android/): MainActivity запускает этот модуль
в фоновом потоке, здесь поднимается локальный HTTP-сервер (127.0.0.1),
который обслуживает ./ui и транслирует методы app.bridge.Api в REST:

    GET  /ui/<файл>      — интерфейс (index.html, app.js, styles.css)
    POST /api/<метод>    — вызов метода Api, тело — JSON-массив аргументов
    GET  /api/events     — очередь событий (tool:*, module:*) для JS

Выбор файлов идёт через системный диалог Android (SAF): сервер вызывает
MainActivity (Chaquopy java-мост), выбранные документы копируются в кэш
приложения, дальше ядро работает с обычными путями.

OCR (0.5.0) — через Tesseract4Android: tessdata rus+eng лежат в ассетах
APK и копируются при первом использовании; вызов TessBaseAPI из Python
идёт через Chaquopy java-мост (MainActivity.tessRecognizeBlocking).
PDF-операции — через pdfLite (pypdf + pypdfium2). Недоступны на Android:
Pandoc/FFmpeg/typst (системные бинарники), searchable_pdf, книги в PDF и
SVG (нужны PyMuPDF/cairosvg) — приложение сообщает об этом заранее.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 8395
UI_TYPES = {".html": "text/html", ".js": "text/javascript",
            ".css": "text/css", ".svg": "image/svg+xml",
            ".png": "image/png", ".ico": "image/x-icon"}

log = logging.getLogger("main_android")

_api = None           # единый Api для всего приложения
_jni_bridge = None    # MainActivity через Chaquopy (лениво, только на Android)
_ui_files = {}        # «имя в ./ui» -> путь (индекс строится один раз)


def _load_ui_index() -> None:
    """Индекс файлов интерфейса: имя -> путь (0.5.2).

    HTTP-путь не участвует в файловых операциях — он только ключ словаря,
    поэтому traversal и path-injection невозможны по построению
    (CodeQL py/path-injection закрыт: tainted-данные не доходят до путей).
    """
    from app import config
    for path in config.UI_DIR.rglob("*"):
        if path.is_file():
            _ui_files[path.relative_to(config.UI_DIR).as_posix()] = path


def _bridge():
    """Java-сторона MainActivity; None вне Android (тесты сервера)."""
    global _jni_bridge
    if _jni_bridge is None:
        try:
            from java import jclass                    # Chaquopy java-мост
            _jni_bridge = jclass(
                "com.rvmxl.fileanvil.MainActivity").instance()
        except Exception as exc:                       # вне Android — тесты
            log.info("java-мост недоступен: %s", exc)
            _jni_bridge = False
    return _jni_bridge or None


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):                 # шум сервера не нужен
        pass

    # ------------------------------------------------------------- утилиты --

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    # --------------------------------------------------------------- маршруты

    def do_GET(self):                                  # noqa: N802 (BaseHTTPRequestHandler)
        path = self.path.split("?", 1)[0]
        if path == "/api/events":
            self._json(200, _api.drain_events())
            return
        if path in {"/", "/index.html", "/ui/index.html"}:
            self._serve_ui("index.html")
            return
        if path.startswith("/ui/"):
            self._serve_ui(path[len("/ui/"):])
            return
        # 0.5.1: index.html ссылается на styles.css/app.js относительно
        # корня (на десктопе pywebview разруливает это сам), поэтому WebView
        # грузит http://127.0.0.1:8395/styles.css — отдаём файлы ./ui и без
        # префикса /ui/; несуществующие пути уйдут в 404 из _serve_ui.
        if path.startswith("/") and len(path) > 1:
            self._serve_ui(path.lstrip("/"))
            return
        self._json(404, {"error": f"нет маршрута: {path}"})

    def _serve_ui(self, name: str) -> None:
        if not _ui_files:
            _load_ui_index()
        target = _ui_files.get(name)
        if target is None or not target.is_file():
            self._json(404, {"error": "файл не найден"})
            return
        self._send(200, target.read_bytes(),
                   UI_TYPES.get(target.suffix, "application/octet-stream"))

    def do_POST(self):                                 # noqa: N802
        method = self.path.split("?", 1)[0].removeprefix("/api/").strip("/")
        try:
            length = int(self.headers.get("Content-Length") or 0)
            args = json.loads(self.rfile.read(length).decode("utf-8") or "[]")
            if not isinstance(args, list):
                args = [args]
            result = self._dispatch(method, args)
            self._json(200, result)
        except Exception as exc:
            log.exception("метод %s упал", method)
            self._json(500, {"error": f"{type(exc).__name__}: {exc}",
                             "trace": traceback.format_exc(limit=3)})

    # --------------------------------------------------- методы моста -------

    def _dispatch(self, method: str, args: list):
        if method == "pick_files":
            return self._pick_files(*args)
        if method == "pick_folder":
            return self._pick_folder(*args)
        if method == "open_path":
            return False          # открывалок на Android нет — интерфейс молчит
        if method == "pick_save":
            return None
        if not hasattr(_api, method):
            raise AttributeError(f"нет метода моста: {method}")
        return getattr(_api, method)(*args)

    def _pick_files(self, group: str = "any", multiple: bool = True):
        """Системный диалог SAF; документы копируются в кэш приложения."""
        app_bridge = _bridge()
        if app_bridge is None:
            return []
        res = app_bridge.pickFilesBlocking(["*/*"], bool(multiple))
        return list(res or [])

    def _pick_folder(self):
        app_bridge = _bridge()
        if app_bridge is None:
            return None
        return app_bridge.pickFolderBlocking()


def start_android(app_files_dir: str) -> None:
    """Точка входа для MainActivity: сервер в фоновом потоке, навсегда."""
    global _api
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # config.BASE_DIR на Android — извлечённый Chaquopy каталог python-
    # источников: он приватен для приложения и записываем, поэтому bin/,
    # models/ и settings.json создаются в нём же (как у портативной сборки).
    log.info("файлы приложения: %s", app_files_dir)
    from app.bridge import Api
    _api = Api()
    server = ThreadingHTTPServer(("127.0.0.1", PORT), _Handler)
    server.daemon_threads = True
    log.info("FileAnvil Android: сервер на 127.0.0.1:%d", PORT)
    threading.Thread(target=server.serve_forever, name="fa-http", daemon=True).start()


def main_for_tests(port: int = 0) -> ThreadingHTTPServer:
    """Локальная проверка моста без Android (sandbox CI/разработка)."""
    global _api
    from app import config
    from app.bridge import Api
    _api = Api()
    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="fa-http",
                     daemon=True).start()
    return server


if __name__ == "__main__":
    srv = main_for_tests()
    print("тестовый сервер:", srv.server_address)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
