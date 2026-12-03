; Inno Setup script for Content-Analytics-Setup.exe. Built by packaging\build.ps1.
; Per-user install (no admin prompt) into %LOCALAPPDATA%\Programs\Content Analytics.

#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef BundleDir
  #error Pass /DBundleDir=<PyInstaller output folder> (build.ps1 does this)
#endif

[Setup]
AppId={{F01300FA-BC2E-46E4-8A44-0B9551231B7A}
AppName=Content Analytics
AppVersion={#AppVersion}
AppPublisher=Content Analytics
DefaultDirName={localappdata}\Programs\Content Analytics
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=Content-Analytics-Setup
SetupIconFile=..\scheduler\hq.ico
UninstallDisplayIcon={app}\ContentAnalytics.exe
UninstallDisplayName=Content Analytics
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=force

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; AppUserModelID must match backend/winbrand.py AUMID: the app's Edge window carries the same ID,
; so the taskbar groups it under these shortcuts and shows the app icon instead of Edge's.
Name: "{userprograms}\Content Analytics"; Filename: "{app}\ContentAnalytics.exe"; AppUserModelID: "ContentAnalytics.App"
Name: "{userdesktop}\Content Analytics"; Filename: "{app}\ContentAnalytics.exe"; Tasks: desktopicon; AppUserModelID: "ContentAnalytics.App"

[Run]
; Background server at sign-in + data sync 3x a day (per-user scheduled tasks).
Filename: "{app}\ContentAnalytics.exe"; Parameters: "--install"; StatusMsg: "Setting up background refresh..."; Flags: waituntilterminated
Filename: "{app}\ContentAnalytics.exe"; Description: "Open Content Analytics now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{app}\ContentAnalytics.exe"; Parameters: "--uninstall"; RunOnceId: "RemoveTasks"; Flags: waituntilterminated

[Code]
// Stop the running server before files are replaced during an upgrade.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\ContentAnalytics.exe')) then
    Exec(ExpandConstant('{app}\ContentAnalytics.exe'), '--uninstall', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;

// Optionally remove analytics data and saved connections (normally kept, so a reinstall picks up where it left off).
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and not UninstallSilent then
    if MsgBox('Also delete your analytics history and saved account connections from this computer?' + #13#10#13#10 +
              'Choose No to keep them, so they come back if you install the app again.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      Exec(ExpandConstant('{app}\ContentAnalytics.exe'), '--uninstall --purge', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;
