# Installs yt mp3 heaven for the current user. No admin rights needed.
# Everything goes in %LOCALAPPDATA%\yt-mp3-heaven, plus a desktop shortcut.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $base = "$env:LOCALAPPDATA\yt-mp3-heaven"
    $tmp = "$env:TEMP\yt-mp3-heaven-install"
    $python = "$base\venv\Scripts\python.exe"
    $old = @{}
    foreach ($name in 'UV_UNMANAGED_INSTALL', 'UV_PYTHON_INSTALL_DIR') { $old[$name] = [Environment]::GetEnvironmentVariable($name) }

    function Invoke-Step($what, $exe, $arguments) {
        & $exe @arguments
        if ($LASTEXITCODE -ne 0) { throw "$what failed. If yt mp3 heaven is open, close it and try again." }
    }

    try {
        New-Item -ItemType Directory -Force $base | Out-Null
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
        New-Item -ItemType Directory $tmp | Out-Null

        Write-Host 'Getting yt mp3 heaven...'
        if ($env:YTMP3_SOURCE) {
            $source = $env:YTMP3_SOURCE
        } else {
            Invoke-WebRequest -UseBasicParsing 'https://github.com/mattlovescode/yt-mp3-heaven/archive/refs/heads/master.zip' -OutFile "$tmp\app.zip"
            Expand-Archive "$tmp\app.zip" "$tmp\zip"
            $source = "$tmp\zip\yt-mp3-heaven-master"
        }
        New-Item -ItemType Directory -Force "$base\app" | Out-Null
        foreach ($item in 'app.pyw', 'downloader.py', 'requirements.txt', 'assets') {
            Copy-Item -Recurse -Force "$source\$item" "$base\app"
        }

        Write-Host 'Getting the parts it needs (a few minutes on slow internet)...'
        $env:UV_UNMANAGED_INSTALL = "$base\uv"
        $env:UV_PYTHON_INSTALL_DIR = "$base\python"
        if (-not (Test-Path "$base\uv\uv.exe")) {
            Invoke-WebRequest -UseBasicParsing 'https://astral.sh/uv/install.ps1' -OutFile "$tmp\uv.ps1"
            Invoke-Step 'Getting uv' 'powershell' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$tmp\uv.ps1")
        }
        # Always the x86_64 Python: some parts have no Windows ARM version, and ARM PCs run it fine.
        Invoke-Step 'Getting Python' "$base\uv\uv.exe" @('venv', '-q', '--no-config', '--allow-existing', '--managed-python', '--python', 'cpython-3.13-windows-x86_64', "$base\venv")
        Invoke-Step 'Getting the parts' "$base\uv\uv.exe" @('pip', 'install', '-q', '--no-config', '--no-cache', '-U', '--python', $python, '-r', "$base\app\requirements.txt")

        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\yt mp3 heaven.lnk")
        $shortcut.TargetPath = "$base\venv\Scripts\pythonw.exe"
        $shortcut.Arguments = "`"$base\app\app.pyw`""
        $shortcut.WorkingDirectory = "$base\app"
        $shortcut.IconLocation = "$base\app\assets\icon.ico"
        $shortcut.Save()

        Write-Host 'Done. Open "yt mp3 heaven" on your desktop.' -ForegroundColor Green
    } finally {
        foreach ($name in $old.Keys) { [Environment]::SetEnvironmentVariable($name, $old[$name]) }
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    }
}
