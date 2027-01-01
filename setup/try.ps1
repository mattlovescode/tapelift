# Installs Tapelift-Setup.exe on a spare PC, checks it, opens it from the desktop and removes it again.
param([switch]$FromOld)  # start with version 1.0 on it
$ErrorActionPreference = 'Stop'
$base = "$env:LOCALAPPDATA\tapelift"
$python = "$base\venv\Scripts\python.exe"
$shortcut = "$([Environment]::GetFolderPath('Desktop'))\Tapelift.lnk"
$quiet = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'

# without internet it must say so, and not leave a shortcut that doesn't work
$env:HTTPS_PROXY = 'http://127.0.0.1:9'
$setup = Start-Process .\Tapelift-Setup.exe $quiet -Wait -PassThru
$env:HTTPS_PROXY = $null
if (-not $setup.ExitCode -or (Test-Path $shortcut)) { throw "no internet: ended with $($setup.ExitCode)" }
"no internet: stops with $($setup.ExitCode)"

if ($FromOld) {
    Invoke-WebRequest -UseBasicParsing 'https://github.com/mattlovescode/tapelift/releases/download/v1.0/Tapelift-Setup.exe' -OutFile old.exe
    Start-Process .\old.exe $quiet -Wait
    '{"folder": "C:\\Users\\Public\\Music"}' | Set-Content "$base\venv\tapelift.json" -Encoding ascii
    'version 1.0 is on it, with another folder chosen'
}

# the way a person does it, with pictures of every page
pip install -q pillow
$setup = Start-Process .\Tapelift-Setup.exe '/LOG=setup.log' -PassThru
python setup\watch.py Tapelift
if ($LASTEXITCODE) { Get-Content setup.log -Tail 30; exit 1 }
$setup.WaitForExit(20000) | Out-Null
if (-not (Test-Path $shortcut)) { throw 'no shortcut' }
'installed: {0:N0} MB' -f ((Get-ChildItem -Recurse $base | Measure-Object Length -Sum).Sum / 1MB)
if ($FromOld -and (Get-Content "$base\venv\tapelift.json") -notmatch 'Public') { throw 'the chosen folder got lost' }

# it's still open, so the setup must ask to close it first
$setup = Start-Process .\Tapelift-Setup.exe $quiet -Wait -PassThru
if (-not $setup.ExitCode) { throw 'the setup went over an open window' }

& $python tests\check.py "$base\app"
if ($LASTEXITCODE) { exit 1 }

# the daily update: go back to an old version and let the app refresh it
& "$base\uv\uv.exe" pip install -q --python $python 'yt-dlp==2025.12.8'
& $python tests\update.py "$base\app"
if ($LASTEXITCODE) { exit 1 }

Get-Process pythonw -ErrorAction SilentlyContinue | Stop-Process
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
