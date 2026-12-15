; Inno Setup script for vm-mod-server-updater
; Built by GitHub Actions (windows-latest has Inno Setup 6 preinstalled)

#define MyAppName "VM Mod Server Updater"
#define MyAppId "vm-mod-server-updater"
#define MyAppExeName "vm-mod-server-updater.exe"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif

[Setup]
AppId={{D7D2A7A5-7D7C-4D2B-9F5B-9B0E4A8C2A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Anthero Vieira Neto
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\..\dist
OutputBaseFilename=vm-mod-server-updater-{#MyAppVersion}-setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "gui"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "gui"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "configure-steam"; StatusMsg: "Configurando Steam (Valheim)..."; Flags: runhidden shellexec postinstall skipifdoesntexist; Description: "Configurar Steam para abrir o pre-launcher ao clicar em Jogar"
Filename: "{app}\{#MyAppExeName}"; Parameters: "gui"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
