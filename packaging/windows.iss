; Windows installer. Installs for the current user, so no administrator is needed.
; Projects are kept in %LOCALAPPDATA%\DALIL (or META, from before the new name) and stay there when DALIL is updated or removed.
[Setup]
AppId={{8C0B6E0D-5C1F-4C55-9B7B-2F6A6D4E7A10}
AppName=DALIL
AppVersion={#Version}
AppPublisher=DALIL
DefaultDirName={localappdata}\Programs\DALIL
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=DALIL-{#Version}-Windows-Setup
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\DALIL.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; Left from when the app was called META
Type: files; Name: "{app}\META.exe"
Type: files; Name: "{autoprograms}\META.lnk"
Type: files; Name: "{autodesktop}\META.lnk"

[Files]
Source: "..\dist\DALIL\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\DALIL"; Filename: "{app}\DALIL.exe"
Name: "{autodesktop}\DALIL"; Filename: "{app}\DALIL.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DALIL.exe"; Description: "Open DALIL"; Flags: postinstall nowait skipifsilent

[Code]
{ DALIL's window uses Microsoft Edge WebView2. Windows 11 has it; some Windows 10 computers do not. }
function HasWebView2: Boolean;
var
  Version: String;
  Key: String;
begin
  Key := 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\' + Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\' + Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if (CurStep = ssPostInstall) and not HasWebView2 then
  begin
    try
      DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'webview2.exe', '', nil);
      Exec(ExpandConstant('{tmp}\webview2.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code);
    except
      { Without it DALIL opens in the browser }
      Log('WebView2 could not be installed: ' + GetExceptionMessage);
    end;
  end;
end;
