<img src="assets/icon.svg" width="64" height="64" alt="">

# yt mp3 heaven

Paste a YouTube link, get an MP3 with cover art in your Music folder. Works on Windows, Mac and Linux.

## Install

**Windows 10 or 11:** open the Start menu, type `PowerShell`, open it, paste this and press Enter.

```powershell
irm https://raw.githubusercontent.com/mattlovescode/yt-mp3-heaven/master/install.ps1 | iex
```

**Mac or Linux:** open Terminal, paste this and press Enter.

```sh
curl -fsSL https://raw.githubusercontent.com/mattlovescode/yt-mp3-heaven/master/install.sh | sh
```

That's it. You don't need to install anything else, and it doesn't ask for admin rights.

## Open it

- **Windows:** the "yt mp3 heaven" shortcut on your desktop.
- **Mac:** search "yt mp3 heaven" in Spotlight.
- **Linux:** "yt mp3 heaven" in your apps menu.

It updates its downloader once a day by itself. To get a new version of the app, run the install line again.

## Remove it

Delete the shortcut and this folder:

- **Windows:** `%LOCALAPPDATA%\yt-mp3-heaven`
- **Mac:** `~/Library/Application Support/yt-mp3-heaven` (the app is in `~/Applications`)
- **Linux:** `~/.local/share/yt-mp3-heaven` (the shortcut is `~/.local/share/applications/yt-mp3-heaven.desktop`)

Only download music you have the right to.

Made by [mattlovescode](https://github.com/mattlovescode).
