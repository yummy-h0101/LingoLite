#ifndef BuildVersion
  #error BuildVersion is required
#endif
#ifndef StageDir
  #error StageDir is required
#endif

#define DisplayName "读见 · RibbonRead"

[Setup]
AppId=LingoLite-English-Reading
AppName={#DisplayName}
AppVersion={#BuildVersion}
AppPublisher=RibbonRead
AppPublisherURL=https://github.com/yummy-h0101/LingoLite
AppSupportURL=https://github.com/yummy-h0101/LingoLite/issues
DefaultDirName={localappdata}\Programs\LingoLite
DefaultGroupName={#DisplayName}
SetupIconFile={#StageDir}\_internal\lingolite\assets\app.ico
UninstallDisplayName={#DisplayName}
UninstallDisplayIcon={app}\LingoLite.exe,0
VersionInfoCompany=RibbonRead
VersionInfoDescription={#DisplayName}
VersionInfoProductName={#DisplayName}
VersionInfoVersion={#BuildVersion}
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
Name: "{group}\{#DisplayName}"; Filename: "{app}\LingoLite.exe"; WorkingDir: "{app}"; IconFilename: "{code:ShortcutIcon}"
Name: "{userdesktop}\{#DisplayName}"; Filename: "{app}\LingoLite.exe"; WorkingDir: "{app}"; IconFilename: "{code:ShortcutIcon}"; Tasks: desktopicon

[Run]
Filename: "{app}\LingoLite.exe"; Description: "{cm:LaunchProgram,{#DisplayName}}"; Flags: nowait postinstall skipifsilent

[Code]
function ShortcutIcon(Param: String): String;
var
  LightTheme: Cardinal;
begin
  Result := ExpandConstant('{app}\_internal\lingolite\assets\app.ico');
  if RegQueryDWordValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize', 'SystemUsesLightTheme', LightTheme) and
     (LightTheme = 0) then
    Result := ExpandConstant('{app}\_internal\lingolite\assets\app-dark.ico');
end;

procedure RemoveReplacedShortcut(const OldPath, NewPath: String);
var
  Shell, Link: Variant;
begin
  if not FileExists(NewPath) or not FileExists(OldPath) then
    exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Link := Shell.CreateShortcut(OldPath);
    if PathSame(Link.TargetPath, ExpandConstant('{app}\LingoLite.exe')) and
       (Link.Arguments = '') and (Link.Hotkey = '') then
      if not DeleteFile(OldPath) then
        Log('Could not remove the replaced shortcut.');
  except
    Log('Could not inspect the previous shortcut.');
  end;
end;

procedure InitializeWizard;
begin
  if CompareText(WizardForm.GroupEdit.Text, 'LingoLite') = 0 then
    WizardForm.GroupEdit.Text := '{#DisplayName}';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  NewMenuLink: String;
begin
  if CurStep <> ssPostInstall then
    exit;
  if not WizardNoIcons then
  begin
    NewMenuLink := ExpandConstant('{group}\{#DisplayName}.lnk');
    RemoveReplacedShortcut(ExpandConstant('{group}\LingoLite.lnk'), NewMenuLink);
    RemoveReplacedShortcut(ExpandConstant('{userprograms}\LingoLite\LingoLite.lnk'), NewMenuLink);
  end;
  if WizardIsTaskSelected('desktopicon') then
  begin
    RemoveReplacedShortcut(ExpandConstant('{userdesktop}\LingoLite.lnk'),
                           ExpandConstant('{userdesktop}\{#DisplayName}.lnk'));
    RemoveReplacedShortcut(ExpandConstant('{userdesktop}\LingoLite 划词翻译.lnk'),
                           ExpandConstant('{userdesktop}\{#DisplayName}.lnk'));
  end;
end;
