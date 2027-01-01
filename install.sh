#!/bin/sh
# Installs Tapelift for the current user on Mac or Linux. No sudo needed.
set -eu

# The window needs a few small libraries that some Linux desktops come without. Debian and Ubuntu can hand them over without sudo.
libraries() {
    qt=$(echo "$base"/venv/lib/python3.*/site-packages/PySide6/Qt)
    missing() {
        for name in $(ldd "$qt/plugins/platforms/libqxcb.so" 2>/dev/null | sed -n 's/^[[:space:]]*\(.*\) => not found.*/\1/p' | sort -u); do
            [ -e "$qt/lib/$name" ] || echo "$name"
        done
    }
    package() { echo "$1" | sed 's/\([0-9]\)\.so\./\1-/; s/\.so\.//' | tr '[:upper:]' '[:lower:]'; }
    tried=" "
    while command -v apt-get >/dev/null; do
        library=
        for name in $(missing); do
            case "$tried" in *" $name "*) ;; *) library=$name; break ;; esac
        done
        [ -n "$library" ] || break
        tried="$tried$library "
        mkdir -p "$tmp/$library"
        (cd "$tmp/$library" && apt-get download -qq "$(package "$library")" && dpkg-deb -x ./*.deb . && cp -L "$(find . -name "$library" | head -n 1)" "$qt/lib/") >/dev/null 2>&1 || true
    done
    names=$(missing)
    if [ -n "$names" ] && [ "${XDG_SESSION_TYPE:-}" != wayland ]; then
        echo "The window may not open yet: this system is missing" $names
        if command -v apt-get >/dev/null; then
            echo "This gets them: sudo apt install $(for name in $names; do package "$name"; done | tr '\n' ' ')"
        else
            echo "Install those with your system's package manager, then open Tapelift."
        fi
    fi
    return 0
}

ended() {
    code=$?
    rm -rf "$tmp"
    [ "$code" = 0 ] || echo "That didn't work. Check your internet, then paste the line again." >&2
}

main() {
    system=$(uname -s)
    version=heads/master
    case "$system" in
        Darwin)
            base="$HOME/Library/Application Support/tapelift"
            [ "$(sw_vers -productVersion | cut -d . -f 1)" -ge 12 ] || version=tags/v1.0 ;;
        Linux)
            base="${XDG_DATA_HOME:-$HOME/.local/share}/tapelift"
            glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null | sed 's/.* 2\.//')
            case "$(uname -m)" in x86_64) oldest=28 ;; *) oldest=31 ;; esac
            [ "${glibc:-0}" -ge "$oldest" ] || version=tags/v1.0 ;;
        *) echo "This installer is for Mac and Linux. On Windows use install.ps1." >&2; exit 1 ;;
    esac
    case "$(command -v curl || true)" in  # Ubuntu comes without curl, and the one from its store can't save in here
        "" | */snap/*) get() { wget -qO "$2" "$1"; } ;;
        *) get() { curl -fsSL "$1" -o "$2"; } ;;
    esac
    tmp=$(mktemp -d)
    trap ended EXIT
    mkdir -p "$base/app"

    if [ "$version" = tags/v1.0 ]; then
        echo "Getting Tapelift 1.0, because the newest one needs a newer system..."
    else
        echo "Getting Tapelift..."
    fi
    if [ -n "${TAPELIFT_SOURCE:-}" ]; then
        source=$TAPELIFT_SOURCE
    else
        get "https://github.com/mattlovescode/tapelift/archive/refs/$version.tar.gz" "$tmp/app.tar.gz"
        tar -xzf "$tmp/app.tar.gz" -C "$tmp"
        source=$(echo "$tmp"/tapelift-*)
    fi

    echo "Getting the parts it needs (a few minutes on slow internet)..."
    if [ ! -x "$base/uv/uv" ]; then
        get https://astral.sh/uv/install.sh "$tmp/uv.sh"
        UV_UNMANAGED_INSTALL="$base/uv" sh "$tmp/uv.sh" -q
    fi
    export UV_PYTHON_INSTALL_DIR="$base/python"
    python="$base/venv/bin/python"
    "$base/uv/uv" venv -q --no-config --no-cache --allow-existing --managed-python --python 3.13 "$base/venv"
    "$base/uv/uv" pip install -q --no-config --no-cache -U --reinstall --python "$python" -r "$source/requirements.txt"  # all of it, so installing again also repairs
    cp -R "$source"/*.py "$source/app.pyw" "$source/requirements.txt" "$source/assets" "$base/app/"  # last, so an older Tapelift still works when the internet drops before this
    touch "$base/venv/last-update"  # everything is new, so the first song doesn't have to wait for an update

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
        [ "$version" = tags/v1.0 ] || libraries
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
Keywords=YouTube;MP3;music;download;
StartupWMClass=Tapelift
DESKTOP
        echo 'Done. Open "Tapelift" from your apps menu.'
    fi
    if pgrep -f "$base/app/app.pyw" >/dev/null 2>&1; then
        echo 'Tapelift is still open, and that is the old one. Close it first.'
    fi
}

# Wrapped in a function so a download cut off halfway runs nothing.
main
