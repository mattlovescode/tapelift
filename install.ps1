# Installs Tapelift for the current user. No admin rights needed.
# Everything goes in %LOCALAPPDATA%\tapelift, plus a desktop shortcut.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $base = "$env:LOCALAPPDATA\tapelift"
    $tmp = "$env:TEMP\tapelift-install"
    $python = "$base\venv\Scripts\python.exe"
    $old = @{}
    foreach ($name in 'UV_UNMANAGED_INSTALL', 'UV_PYTHON_INSTALL_DIR', 'TEMP', 'TMP') { $old[$name] = [Environment]::GetEnvironmentVariable($name) }

    function Invoke-Step($what, $exe, $arguments) {
        & $exe @arguments
        if ($LASTEXITCODE -ne 0) { throw "$what didn't work." }
    }

    try {
        New-Item -ItemType Directory -Force $base | Out-Null
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
        New-Item -ItemType Directory $tmp | Out-Null

        $version = 'heads/master'
        if ([Environment]::OSVersion.Version.Build -lt 17763) { $version = 'tags/v1.0' }  # the newest one needs Windows 10 from October 2018
        Write-Host 'Getting Tapelift...'
        if ($env:TAPELIFT_SOURCE) {
            $source = $env:TAPELIFT_SOURCE
        } else {
            Invoke-WebRequest -UseBasicParsing "https://github.com/mattlovescode/tapelift/archive/refs/$version.zip" -OutFile "$tmp\app.zip"
            Expand-Archive "$tmp\app.zip" "$tmp\zip"
            $source = (Get-ChildItem "$tmp\zip")[0].FullName
        }

        Write-Host 'Getting the parts it needs (a few minutes on slow internet)...'
        $env:UV_UNMANAGED_INSTALL = "$base\uv"
        $env:UV_PYTHON_INSTALL_DIR = "$base\python"
        $env:TEMP = $env:TMP = $tmp  # so nothing is left behind there
        if (-not (Test-Path "$base\uv\uv.exe")) {
            Invoke-WebRequest -UseBasicParsing 'https://astral.sh/uv/install.ps1' -OutFile "$tmp\uv.ps1"
            Invoke-Step 'Getting the installer' 'powershell' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$tmp\uv.ps1")
        }
        # Always the x86_64 Python: some parts have no Windows ARM version, and ARM PCs run it fine.
        Invoke-Step 'Getting Python' "$base\uv\uv.exe" @('venv', '-q', '--no-config', '--no-cache', '--allow-existing', '--managed-python', '--python', 'cpython-3.13-windows-x86_64', "$base\venv")
        # All of it, so installing again also repairs
        Invoke-Step 'Getting the parts' "$base\uv\uv.exe" @('pip', 'install', '-q', '--no-config', '--no-cache', '-U', '--reinstall', '--python', $python, '-r', "$source\requirements.txt")
        # Last, so an older Tapelift still works when the internet drops before this
        New-Item -ItemType Directory -Force "$base\app" | Out-Null
        Copy-Item -Recurse -Force "$source\*.py", "$source\app.pyw", "$source\requirements.txt", "$source\assets" "$base\app"
        New-Item -ItemType File -Force "$base\venv\last-update" | Out-Null  # everything is new, so the first song doesn't have to wait for an update

        # Shell.Application, because WScript.Shell can't write a path with letters from another alphabet
        $desktop = [Environment]::GetFolderPath('Desktop')
        $file = "$desktop\Tapelift.lnk"
        [IO.File]::WriteAllBytes($file, [byte[]]@())
        $shortcut = (New-Object -ComObject Shell.Application).NameSpace($desktop).ParseName('Tapelift.lnk').GetLink
        $shortcut.Path = "$base\venv\Scripts\pythonw.exe"
        $shortcut.Arguments = "`"$base\app\app.pyw`""
        $shortcut.WorkingDirectory = "$base\app"
        $shortcut.SetIconLocation("$base\app\assets\icon.ico", 0)
        $shortcut.Save($file)

        Write-Host 'Done. Open "Tapelift" on your desktop.' -ForegroundColor Green
    } catch {
        Write-Host $_.Exception.Message
        Write-Host "That didn't work. Check your internet, close Tapelift if it's open, then paste the line again." -ForegroundColor Yellow
        $global:LASTEXITCODE = 1  # no error of its own: PowerShell would print a piece of this script with it
    } finally {
        foreach ($name in $old.Keys) { [Environment]::SetEnvironmentVariable($name, $old[$name]) }
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    }
}
