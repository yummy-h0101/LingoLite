#ifndef BuildVersion
  #error BuildVersion is required
#endif
#ifndef StageDir
  #error StageDir is required
#endif

[Setup]
AppId=LingoLite-English-Reading
AppName=LingoLite 英文阅读试用版
AppVersion={#BuildVersion}
AppPublisher=LingoLite
AppPublisherURL=https://github.com/yummy-h0101/LingoLite
AppSupportURL=https://github.com/yummy-h0101/LingoLite/issues
DefaultDirName={localappdata}\Programs\LingoLite
DefaultGroupName=LingoLite
UninstallDisplayIcon={app}\LingoLite.exe
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
AllowNoIcons=yes
OutputBaseFilename=LingoLite-Windows-x64-Setup

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LingoLite"; Filename: "{app}\LingoLite.exe"
Name: "{userdesktop}\LingoLite"; Filename: "{app}\LingoLite.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LingoLite.exe"; Description: "{cm:LaunchProgram,LingoLite}"; Flags: nowait postinstall skipifsilent
