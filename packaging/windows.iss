; Windows installer. Installs for the current user, so no administrator is needed.
; Projects are kept in %LOCALAPPDATA%\META and stay there when META is updated or removed.
[Setup]
AppId={{8C0B6E0D-5C1F-4C55-9B7B-2F6A6D4E7A10}
AppName=META
AppVersion={#Version}
AppPublisher=META
DefaultDirName={localappdata}\Programs\META
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=META-{#Version}-Windows-Setup
SetupIconFile=..\build\icon.ico
UninstallDisplayIcon={app}\META.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\META\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\META"; Filename: "{app}\META.exe"
Name: "{autodesktop}\META"; Filename: "{app}\META.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\META.exe"; Description: "Open META"; Flags: postinstall nowait skipifsilent

[Code]
{ META's window uses Microsoft Edge WebView2. Windows 11 has it; some Windows 10 computers do not. }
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
      { Without it META opens in the browser }
      Log('WebView2 could not be installed: ' + GetExceptionMessage);
    end;
  end;
end;
