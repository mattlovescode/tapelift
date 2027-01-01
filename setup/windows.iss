; Makes Tapelift-Setup.exe with Inno Setup. .github/workflows/release.yml puts everything it needs in "out" first.
; It gets Python, yt-dlp, FFmpeg and Deno from where they are published, like install.ps1 does, and ends up with the same folder.
[Setup]
AppId=tapelift
AppName=Tapelift
AppVersion={#Version}
AppVerName=Tapelift
AppPublisher=mattlovescode
AppPublisherURL=https://github.com/mattlovescode/tapelift
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\tapelift
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
AppMutex=tapelift
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
WizardStyle=modern
WizardImageFile=..\out\side-*.bmp
WizardSmallImageFile=..\out\small-*.bmp
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\app\assets\icon.ico
OutputDir=..
OutputBaseFilename=Tapelift-Setup
Compression=lzma2/max

[Messages]
WizardReady=Ready when you are
ReadyLabel1=Tapelift goes in your own user folder. It doesn't need admin rights.
ReadyLabel2b=Press Install to start.
FinishedHeadingLabel=Tapelift is ready
FinishedLabel=You'll find it on your desktop and in the Start menu.
ClickFinish=
WinVersionTooLowError=Tapelift needs Windows 10 from October 2018 or newer. Run Windows Update, then open this file again.
SetupAppRunningError=Tapelift is open.%n%nClose it, then press OK.
UninstallAppRunningError=Tapelift is open.%n%nClose it, then press OK.
ConfirmUninstall=Remove %1?%n%nYour songs stay where they are.

[Files]
Source: "..\out\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion
Source: "..\out\uv\*"; DestDir: "{app}\uv"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\Tapelift"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\icon.ico"; AppUserModelID: "tapelift"
Name: "{autoprograms}\Tapelift"; Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\icon.ico"; AppUserModelID: "tapelift"

[Run]
Filename: "{app}\venv\Scripts\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; Description: "Open Tapelift"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  Busy: TOutputMarqueeProgressWizardPage;

function SetEnv(Name, Value: String): Boolean; external 'SetEnvironmentVariableW@kernel32.dll stdcall';
function FindWindow(Kind, Title: String): HWND; external 'FindWindowW@user32.dll stdcall';

{ Version 1.0 has no mutex. }
function InitializeSetup: Boolean;
begin
  Result := True;
  while Result and (FindWindow('TkTopLevel', 'Tapelift') <> 0) do
    Result := SuppressibleMsgBox('Tapelift is open.' + #13#10#13#10 + 'Close it, then press OK.', mbInformation, MB_OKCANCEL, IDCANCEL) = IDOK;
end;

procedure InitializeWizard;
begin
  Busy := CreateOutputMarqueeProgressPage('Getting Tapelift ready', 'This can take a few minutes on slow internet.');
end;

function Get(What, Arguments: String): Boolean;
var
  Code: Integer;
begin
  Busy.SetText(What, '');
  Code := -1;
  Result := Exec(ExpandConstant('{tmp}\uv.exe'), ExpandConstant(Arguments), '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
  Log(Format('%s ended with %d', [What, Code]));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ExtractTemporaryFile('uv.exe');
  ExtractTemporaryFile('requirements.txt');
  SetEnv('UV_PYTHON_INSTALL_DIR', ExpandConstant('{app}\python'));
  Busy.Show;
  try
    { Always the x86_64 Python: some parts have no Windows ARM version, and ARM PCs run it fine.
      All parts again each time, so installing it again also repairs. }
    if Get('Getting Python...', 'venv -q --no-config --no-cache --allow-existing --managed-python --python cpython-3.13-windows-x86_64 "{app}\venv"')
      and Get('Getting the downloader and the MP3 maker...', 'pip install -q --no-config --no-cache -U --reinstall --python "{app}\venv\Scripts\python.exe" -r "{tmp}\requirements.txt"') then
      Result := ''
    else
      Result := 'Something couldn''t be downloaded. Check your internet, close Tapelift if it''s open, and open this file again.';
  finally
    Busy.Hide;
  end;
end;

procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssPostInstall then  { everything is new, so the first song doesn't have to wait for an update }
    SaveStringToFile(ExpandConstant('{app}\venv\last-update'), '', False);
end;
