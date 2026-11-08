#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{B7C1E0A4-5D3F-4B6E-9A52-7E1F2C3D4A55}
AppName=StreamXR
AppVersion={#AppVersion}
AppPublisher=StreamXR
DefaultDirName={autopf}\StreamXR
DefaultGroupName=StreamXR
OutputDir=out
OutputBaseFilename=StreamXR-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
UninstallDisplayName=StreamXR

[Tasks]
Name: "desktopicon"; Description: "Ярлык на рабочем столе"

[Files]
Source: "..\dist\StreamXR\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\StreamXR"; Filename: "{app}\StreamXR.exe"
Name: "{autodesktop}\StreamXR"; Filename: "{app}\StreamXR.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\StreamXR.exe"; Description: "Запустить StreamXR"; Flags: nowait postinstall skipifsilent
