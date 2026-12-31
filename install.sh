#!/bin/sh
# Installs Tapelift for the current user on Mac or Linux. No sudo needed.
set -eu

main() {
    system=$(uname -s)
    case "$system" in
        Darwin) base="$HOME/Library/Application Support/tapelift" ;;
        Linux) base="${XDG_DATA_HOME:-$HOME/.local/share}/tapelift" ;;
        *) echo "This installer is for Mac and Linux. On Windows use install.ps1." >&2; exit 1 ;;
    esac
    case "$(command -v curl || true)" in  # Ubuntu comes without curl, and the one from its store can't save in here
        "" | */snap/*) get() { wget -qO "$2" "$1"; } ;;
        *) get() { curl -fsSL "$1" -o "$2"; } ;;
    esac
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    mkdir -p "$base/app"

    echo "Getting Tapelift..."
    if [ -n "${TAPELIFT_SOURCE:-}" ]; then
        source=$TAPELIFT_SOURCE
    else
        get https://github.com/mattlovescode/tapelift/archive/refs/heads/master.tar.gz "$tmp/app.tar.gz"
        tar -xzf "$tmp/app.tar.gz" -C "$tmp"
        source="$tmp/tapelift-master"
    fi
    for item in app.pyw downloader.py requirements.txt assets; do
        cp -R "$source/$item" "$base/app/"
    done

    echo "Getting the parts it needs (a few minutes on slow internet)..."
    if [ ! -x "$base/uv/uv" ]; then
        get https://astral.sh/uv/install.sh "$tmp/uv.sh"
        UV_UNMANAGED_INSTALL="$base/uv" sh "$tmp/uv.sh" -q
    fi
    export UV_PYTHON_INSTALL_DIR="$base/python"
    python="$base/venv/bin/python"
    "$base/uv/uv" venv -q --no-config --allow-existing --managed-python --python 3.13 "$base/venv"
    "$base/uv/uv" pip install -q --no-config --no-cache -U --python "$python" -r "$base/app/requirements.txt"

    if [ "$system" = Darwin ]; then
        bundle="$HOME/Applications/Tapelift.app"
        rm -rf "$bundle"
        mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
        cp "$base/app/assets/icon.icns" "$bundle/Contents/Resources/icon.icns"
        cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Tapelift</string>
<key>CFBundleIdentifier</key><string>com.github.mattlovescode.tapelift.app</string>
<key>CFBundleExecutable</key><string>start</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>NSHighResolutionCapable</key><true/>
<key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array>
</dict></plist>
PLIST
        printf '#!/bin/sh\nexec "%s" "%s"\n' "$python" "$base/app/app.pyw" > "$bundle/Contents/MacOS/start"
        chmod +x "$bundle/Contents/MacOS/start"
        echo 'Done. Open "Tapelift" from Spotlight or the Applications folder in your home folder.'
    else
        launchers="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
        mkdir -p "$launchers"
        cat > "$launchers/tapelift.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Tapelift
Comment=Paste a YouTube link, get an MP3
Exec="$python" "$base/app/app.pyw"
Icon=$base/app/assets/icon.png
Categories=AudioVideo;Audio;
DESKTOP
        echo 'Done. Open "Tapelift" from your apps menu.'
    fi
}

# Wrapped in a function so a download cut off halfway runs nothing.
main
