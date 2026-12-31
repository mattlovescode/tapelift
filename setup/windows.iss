; Makes Tapelift-Setup.exe with Inno Setup. .github/workflows/release.yml puts everything it needs in "out" first.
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
MinVersion=10.0
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
WizardStyle=modern
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\app\assets\icon.ico
OutputDir=..
OutputBaseFilename=Tapelift-Setup
Compression=lzma2/max
SolidCompression=yes
TimeStampsInUTC=yes

[Messages]
FinishedLabel=Tapelift is ready. It's on your desktop and in the Start menu.

[InstallDelete]
; parts of an older version
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\venv"

[Files]
Source: "..\out\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Tapelift"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\icon.ico"; AppUserModelID: "tapelift"
Name: "{autoprograms}\Tapelift"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\assets\icon.ico"; AppUserModelID: "tapelift"

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app\app.pyw"""; WorkingDir: "{app}\app"; Description: "Open Tapelift"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
