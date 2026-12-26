; Skrip Inno Setup untuk Batuka
; Letakkan file ini satu folder dengan folder dist\ dan batuka.ico.
; Sebelumnya jalankan PyInstaller untuk membuat dist\Batuka.exe.
; Folder juga harus berisi logo_unp_cae.png.
; Compile dengan Inno Setup (Build > Compile). Hasil: Output\Batuka-Setup.exe

#define MyAppName "Batuka"
#define MyAppVersion "1.0"
#define MyAppExe "Batuka.exe"

[Setup]
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=MFMP
DefaultDirName={autopf}\Batuka
DefaultGroupName={#MyAppName}
OutputBaseFilename=Batuka-Setup
SetupIconFile=batuka.ico
UninstallDisplayIcon={app}\batuka.ico
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Buat ikon di desktop"; GroupDescription: "Pintasan:"

[Files]
Source: "dist\{#MyAppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "batuka.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "logo_unp_cae.png"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\batuka.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\batuka.ico"; Tasks: desktopicon
