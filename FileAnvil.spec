# -*- mode: python ; coding: utf-8 -*-
"""
FileAnvil.spec — сборка портативного приложения PyInstaller (one-dir).

Особенности:
  * console=False — оконное приложение; диагностика из исходников
    (python main.py …), в собранном виде — `FileAnvil.exe smoke`
    (безоконная проверка GUI-стека, гейт release.yml); запуск без
    аргументов открывает GUI;
  * ресурсы сборки (ui/, модели rapidocr, шаблоны python-docx, загрузчик
    WebView2) PyInstaller кладёт в _internal (sys._MEIPASS) — их пути
    config.py берёт из _MEIPASS, а bin/ и models/ НЕ пакуются: движки
    докачиваются самой программой (Zero Setup) рядом с exe;
  * рядом с exe release.yml кладёт FileAnvil.exe.config
    (loadFromRemoteSources): без него .NET Framework на части машин
    (Windows 11 24H2) отказывается грузить Python.Runtime.dll как
    «удалённый источник», и clr_loader отдаёт
    «Failed to resolve Python.Runtime.Loader.Initialize»;
  * pythonnet/clr_loader пинятся в requirements.txt на проверенную пару
    3.0.5 / 0.2.x; data-файлы собираются ниже с защитой от отсутствия
    пакета (динамические библиотеки подбирают hook-clr и
    hook-clr_loader из pyinstaller-hooks-contrib);
  * cairosvg виден статическому анализу (импорт в try/except), но на
    Windows ему нужны cairo-библиотеки из MSYS2: release.yml ставит
    mingw-w64-x86_64-cairo и задаёт CAIRO_BIN;
  * pywebview импортируется лениво (main.cmd_gui), а свой платформенный
    бэкенд подключает динамически по имени — winforms/edgechromium
    перечислены явно;
  * локальная проверка сборки с консолью: FA_CONSOLE=1 pyinstaller FileAnvil.spec
    (stdout не глушится: dist/FileAnvil/FileAnvil version|status|demo|smoke).
"""
import glob
import os
import sys

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
)

datas = [
    ("ui", "ui"),                        # интерфейс HTML/CSS/JS
    ("LICENSE", "."), ("NOTICE", "."),   # лицензии сторонних компонентов
]
# ленивые импорты ядра: данные rapidocr (модели/конфиги), шаблон python-docx,
# библиотеки pywebview (WebView2Loader.dll на Windows)
datas += collect_data_files("rapidocr_onnxruntime")
datas += collect_data_files("docx")
datas += collect_data_files("webview")

# pythonnet/clr_loader: Python.Runtime.deps.json и прочие data-файлы
for _pkg in ("pythonnet", "clr_loader"):
    try:
        datas += collect_data_files(_pkg)
    except Exception:
        pass

binaries = collect_dynamic_libs("onnxruntime")   # onnxruntime*.dll / *.so / *.pyd
try:
    binaries += collect_dynamic_libs("pythonnet")    # Python.Runtime.dll (дубль hook-clr не мешает)
except Exception:
    pass

cairo_bin = os.environ.get("CAIRO_BIN", "")
if cairo_bin and os.path.isdir(cairo_bin):
    for pattern in ("libcairo-2.dll", "libcairo-gobject-2.dll",
                    "libpixman-1-0.dll", "libpng16-16.dll", "zlib1.dll",
                    "libfreetype-6.dll", "libharfbuzz-0.dll",
                    "libbrotlidec.dll", "libbrotlicommon.dll", "libbz2.dll",
                    "libglib-2.0-0.dll", "libgobject-2.0-0.dll",
                    "libffi-8.dll", "libexpat-1.dll", "libfontconfig-1.dll",
                    "libiconv-2.dll", "libintl-8.dll", "libpcre2-8-0.dll",
                    "libgcc_s_seh-1.dll", "libwinpthread-1.dll",
                    "liblzma-5.dll", "libsharpyuv-0.dll", "libwebp-7.dll"):
        binaries.extend((p, ".") for p in glob.glob(os.path.join(cairo_bin, pattern)))

hiddenimports = ["webview"]                      # сам пакет (ленивый импорт в main.cmd_gui)
if sys.platform == "win32":
    # платформенные бэкенды pywebview на Windows + pythonnet
    hiddenimports += ["webview.platforms.winforms",
                      "webview.platforms.edgechromium",
                      "webview.platforms.winforms_subprocess",
                      "clr"]
elif sys.platform == "darwin":
    # macOS: pywebview поверх PyObjC/Cocoa (0.4.0)
    hiddenimports += ["webview.platforms.cocoa"]
else:
    # Linux: pywebview поверх Qt (pip PyQt6, без системных GTK-пакетов) (0.4.0)
    hiddenimports += ["webview.platforms.qt", "qtpy"]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # приложение не использует эти тяжёлые пакеты; excludes страхуют от
    # случайного попадания в сборку (в CI-venv их и так нет)
    excludes=["tkinter", "numba", "llvmlite", "scipy", "matplotlib",
              "pandas", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FileAnvil",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=os.environ.get("FA_CONSOLE", "") == "1",  # 1 — диагностическая сборка с консолью
    disable_windowed_traceback=False,
    icon="assets/icon.ico" if os.path.exists("assets/icon.ico") else None,
    version=os.environ.get("FA_VERSION_FILE") or None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="FileAnvil",
)
