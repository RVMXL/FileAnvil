# Security Policy

Русский: [SECURITY.ru.md](SECURITY.ru.md)

## Reporting a vulnerability

Please **do not open a public issue** for vulnerability reports.
Use the private GitHub channel: the **Security → Report a vulnerability**
tab in this repository — only the owner will see the message.
Expect a reply within a few days; confirmed issues are fixed in the
nearest release.

## Scope

The most sensitive areas of the app:

- **Module downloads (Zero Setup).** FFmpeg/Pandoc builds and the OCR
  language pack are downloaded over HTTPS from primary sources with mirrors
  (`engineManager.py`), unpacked into `./bin` and `./models` with archive
  path checks (path traversal excluded); binaries get `chmod 755` on POSIX;
  a module is marked installed only after integrity checks. A repeated
  `ensure` never starts a second parallel download.
- **PDF passwords.** Passwords passed to protect/unprotect are used in
  memory for the operation only and are never written to disk, logs or
  `settings.json`.
- **Local processing.** All conversions run locally: no telemetry, no
  server side, no accounts. The only network activity is the explicit
  module download confirmed by the user.
- **`settings.json`** (theme, language) is stored next to the program; it
  never contains passwords or paths of processed documents.

## Not a vulnerability

- **SmartScreen / antivirus warnings.** The PyInstaller build is not
  code-signed — for a portable utility this is expected Windows behavior,
  not a vulnerability.
- **Network access during module download** — the documented Zero Setup
  feature; downloads happen only after the user confirms the install,
  and go exclusively to `./bin` and `./models`.
- **OCR quality / wrong recognition results** — a model limitation,
  not a security issue.
- **Demo mode** (`ui/index.html` opened in a regular browser) only
  simulates operations and never touches real files.

## Supported versions

Security fixes are released for the latest version — see
[Releases](https://github.com/RVMXL/FileAnvil/releases).
