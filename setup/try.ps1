# Installs Tapelift-Setup.exe on a spare PC, checks it, opens it from the desktop and removes it again.
$ErrorActionPreference = 'Stop'
$base = "$env:LOCALAPPDATA\tapelift"
$shortcut = "$([Environment]::GetFolderPath('Desktop'))\Tapelift.lnk"
$quiet = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'

$setup = Start-Process .\Tapelift-Setup.exe "$quiet /LOG=setup.log" -Wait -PassThru
if ($setup.ExitCode) { Get-Content setup.log -Tail 30; throw "setup ended with $($setup.ExitCode)" }
if (-not (Test-Path $shortcut)) { throw 'no shortcut' }
'installed: {0:N0} MB' -f ((Get-ChildItem -Recurse $base | Measure-Object Length -Sum).Sum / 1MB)

& "$base\python\python.exe" tests\check.py "$base\app"
if ($LASTEXITCODE) { exit 1 }

# the daily update has to work in this copy too: go back to an old version and let the app refresh it
& "$base\uv\uv.exe" pip install -q --python "$base\python\python.exe" 'yt-dlp==2025.12.8'
& "$base\python\python.exe" tests\update.py "$base\app"
if ($LASTEXITCODE) { exit 1 }

Invoke-Item $shortcut
foreach ($i in 1..60) {
    Start-Sleep -Milliseconds 500
    $window = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object MainWindowTitle -eq 'Tapelift'
    if ($window) { break }
}
if (-not $window) { throw 'no window' }
"opened in $($i / 2) seconds"
$window | Stop-Process
Start-Sleep 1

Start-Process "$base\unins000.exe" $quiet -Wait
foreach ($i in 1..20) { if (-not (Test-Path $base)) { break }; Start-Sleep -Milliseconds 500 }
if ((Test-Path $base) -or (Test-Path $shortcut)) { Get-ChildItem -Recurse $base -ErrorAction SilentlyContinue | Select-Object -First 10; throw 'something stayed behind' }
'removed'
