# FileAnvil 0.2.0 — программа наконец запускается: установщик для Windows

[English](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.2.0.md) | Русский

FileAnvil 0.2.0 исправляет сбой запуска 0.1.0 и переводит релизы на
полноценный установщик для Windows вместо портабл-zip.

## Что изменилось

- **Исправлено: «Unhandled exception … Failed to resolve
  Python.Runtime.Loader.Initialize»** — ошибка, которую видели пользователи
  zip-сборки 0.1.0 при запуске. На ряде машин (Windows 11 24H2, .NET
  Framework 4.8) .NET отказывается загружать managed-сборки из папки
  приложения, считая их «удалённым источником»; файлы, распакованные из
  скачанного zip, помечены так же (Mark-of-the-Web). Рядом с exe теперь
  лежит `FileAnvil.exe.config` с `loadFromRemoteSources`, а
  `pythonnet`/`clr_loader` закреплены на проверенной паре 3.0.5/0.2.x. Все
  сборки распространяются вместе с приложением; ничего не грузится извне.
- **Установщик Windows.** В релизах теперь `FileAnvil-0.2.0-win64-setup.exe`
  (Inno Setup): установка в Program Files, папка в меню «Пуск», опциональная
  иконка на рабочий стол, полноценное удаление и двуязычный мастер (EN/RU по
  языку системы). Установщик обнаруживает WebView2 Runtime и предлагает
  установить его на ходу.
- **Гейты в CI, чтобы это не повторилось.** `release.yml` прогоняет
  `FileAnvil.exe smoke` — безоконную проверку GUI-стека (pywebview +
  pythonnet/WinForms, без создания окна) на замороженном exe перед
  упаковкой — плюс гейты версии (config == тег, секция в CHANGELOG). Сборка
  с падающим GUI-стеком больше не может попасть в релиз.
- **Структура репозитория.** Все Python-модули переехали в пакет `app/`;
  в корне остались точка входа `main.py` и документация. Команды
  (`python main.py gui/status/demo/ocr/…`) не изменились.
- Заметки релизов стали файлами по версиям в `docs/` (английское тело +
  русская версия) — схема как в WARPScoutGUI. Релизы публикуются с флагом
  GitHub prerelease до 1.0.

## Файлы релиза

| Файл | Что это |
| --- | --- |
| `FileAnvil-0.2.0-win64-setup.exe` | Установщик Windows (x64): запустить → далее → готово |
| `SHA256SUMS.txt` | Контрольная сумма SHA-256 установщика |
| Исходный код (zip / tar.gz) | GitHub прикрепляет автоматически |

Требования: Windows 10/11 (WebView2 — часть системы; установщик это
проверяет). После установки FFmpeg/Pandoc/OCR-пакет программа докачивает
сама при первом использовании (≈90 МБ, ≈35 МБ, ≈9 МБ — «Zero Setup») в папку
установки. Linux/macOS: запуск из исходников — `pip install -r
requirements.txt`, `python main.py gui`.

Полный чейнжлог: [CHANGELOG.ru.md](https://github.com/RVMXL/FileAnvil/blob/main/CHANGELOG.ru.md).
