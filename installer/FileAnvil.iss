; FileAnvil — установщик Windows (Inno Setup 6).
; Сборка: iscc installer\FileAnvil.iss /DAPP_VERSION=0.3.3
; (версия подставляется из release.yml; без параметра — значение по умолчанию).
; Источник файлов: dist\FileAnvil\* — результат PyInstaller (release.yml перед
; упаковкой кладёт рядом с exe FileAnvil.exe.config, LICENSE, NOTICE, README).

#define MyAppName "FileAnvil"
#ifndef APP_VERSION
#define APP_VERSION "0.3.3"
#endif
#define MyAppPublisher "RVMXL"
#define MyAppURL "https://github.com/RVMXL/FileAnvil"
#define MyAppExeName "FileAnvil.exe"

[Setup]
AppId={{8F3A1B7C-2D4E-4A6B-9C0D-1E5F7A9B3C2D}
AppName={#MyAppName}
AppVersion={#APP_VERSION}
AppVerName={#MyAppName} {#APP_VERSION}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=..\assets\icon.ico
OutputDir=..\dist-installer
OutputBaseFilename=FileAnvil-{#APP_VERSION}-win64-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
PrivilegesRequired=admin
SetupLogging=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
en.WebView2Missing=The interface needs the WebView2 Runtime (a standard Windows component). Download and install it now?
ru.WebView2Missing=Для работы интерфейса нужен компонент WebView2 Runtime (стандартная часть Windows). Установить его сейчас?
en.WebView2Failed=WebView2 Runtime was not installed. The app may not start. Continue installation anyway?
ru.WebView2Failed=Компонент WebView2 Runtime не был установлен. Программа может не запуститься. Продолжить установку?

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; \
    GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\FileAnvil\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; WebView2 Evergreen Bootstrapper (качается в CI): ставится по требованию,
; в {tmp}, в файлы программы не попадает
Source: "MicrosoftEdgeWebView2RuntimeInstaller.exe"; Flags: dontcopy

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2KeyHKLM = 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2KeyHKCU = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function IsWebView2Installed(): Boolean;
begin
  Result :=
    RegKeyExists(HKEY_LOCAL_MACHINE, WebView2KeyHKLM) or
    RegKeyExists(HKEY_CURRENT_USER, WebView2KeyHKCU);
end;

function InitializeSetup(): Boolean;
var
  ResultCode: Integer;
begin
  Result := True;
  if not IsWebView2Installed() then
  begin
    if MsgBox(ExpandConstant('{cm:WebView2Missing}'), mbConfirmation, MB_YESNO) = IDYES then
    begin
      ExtractTemporaryFile('MicrosoftEdgeWebView2RuntimeInstaller.exe');
      Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebView2RuntimeInstaller.exe'),
           '/silent /install', '', SW_SHOW, ewWaitUntilTerminated, ResultCode);
      if not IsWebView2Installed() then
        if MsgBox(ExpandConstant('{cm:WebView2Failed}'), mbError, MB_YESNO) = IDNO then
          Result := False;
    end;
  end;
end;
