#ifndef AppVersion
  #define AppVersion "0.2.0-beta.1"
#endif
#ifndef PayloadDir
  #error "Pass /DPayloadDir=path to the curated GameVoice payload"
#endif

[Setup]
AppId={{48545EF1-1731-4298-A571-CB05AFBF477D}
AppName=GameVoice
AppVersion={#AppVersion}
AppPublisher=Kiosok
AppPublisherURL=https://github.com/Kiosok/GameVoiceGTA6
DefaultDirName={localappdata}\Programs\GameVoice
DefaultGroupName=GameVoice
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputBaseFilename=GameVoice-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#PayloadDir}\assets\icon.ico
UninstallDisplayIcon={app}\GameVoice.exe
CloseApplications=yes
CloseApplicationsFilter=GameVoice.exe
DisableProgramGroupPage=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Ярлык на рабочем столе"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\GameVoice"; Filename: "{app}\GameVoice.exe"
Name: "{group}\Настроить GameVoice"; Filename: "{app}\GameVoice.exe"; Parameters: "--setup"
Name: "{autodesktop}\GameVoice"; Filename: "{app}\GameVoice.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GameVoice.exe"; Description: "Открыть GameVoice"; Flags: nowait postinstall skipifsilent
