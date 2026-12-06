# FileAnvil 0.5.2 — CodeQL path-injection закрыт

[English](https://github.com/RVMXL/FileAnvil/blob/main/docs/RELEASE-0.5.2.md) | Русский

Секьюрити-патч поверх 0.5.1. Три алерта CodeQL `py/path-injection` в
локальном сервере Android закрыты по построению: при старте сервер
строит индекс файлов `./ui` (имя → путь), и HTTP-путь служит только
ключом словаря — данные запроса не участвуют в файловых операциях,
поэтому path traversal и инъекция невозможны.

Без изменений поведения: сервер отвечает ровно как в 0.5.1, включая
отдачу `styles.css` / `app.js` без префикса `/ui/` (фикс интерфейса
Android). Поведение десктопных сборок не изменилось.

| Платформа | Артефакт | Примечания |
| --- | --- | --- |
| Windows x64 | `FileAnvil-0.5.2-win64-setup.exe` | установщик, как раньше |
| Linux x64 | `FileAnvil-0.5.2-linux64.tar.gz` | распаковать, запустить `FileAnvil`; для SVG-входа нужна libcairo2 |
| macOS (Apple Silicon) | `FileAnvil-0.5.2-macos-arm64.zip` | распаковать, запустить `FileAnvil` (без подписи: при первом запуске правая кнопка → Открыть) |
| Android | `FileAnvil-0.5.2-arm64-v8a.apk` / `…-armeabi-v7a.apk` / `…-x86.apk` | OCR и PDF как в 0.5.0/0.5.1 |

## Обновление

Установите 0.5.2 поверх любой 0.5.x.
