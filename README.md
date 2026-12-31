<p align="center"><img src="assets/banner.png" width="100%" alt="Tapelift. Paste a YouTube link. Keep the song as an MP3."></p>

<p align="center">
  <b>Free. No ads, no account, no sketchy converter sites.</b><br>
  Windows, Mac and Linux.
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/window-dark.png">
    <img src="assets/window-light.png" width="620" alt="The Tapelift window with a list of songs">
  </picture>
</p>

## Get it

**Windows 10 or 11.** Open the Start menu, type `PowerShell`, open it, paste this and press Enter:

```powershell
irm https://raw.githubusercontent.com/mattlovescode/tapelift/master/install.ps1 | iex
```

**Mac or Linux.** Open Terminal, paste this and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/mattlovescode/tapelift/master/install.sh | sh
```

Then open **Tapelift** from your desktop (Windows), Spotlight (Mac) or apps menu (Linux). You don't need anything else first, and it doesn't ask for admin rights.

## What it does

| | |
|---|---|
| **Songs and playlists** | Paste either one. A playlist link adds up to 200 songs. |
| **Keeps going** | Add more links while others download. Cancel or retry any of them. |
| **Tidy files** | Every MP3 has its title, artist and cover art. |
| **No doubles** | A song that's already in your folder isn't downloaded again. |
| **Fills itself in** | Copy a YouTube link, switch to Tapelift, and it's already in the box. |
| **Stays working** | YouTube changes often, so the downloader updates itself once a day. |

## Good to know

- A link to one song inside a playlist gets just that song. For all of them, open the playlist's own page and copy that link.
- Private, age-restricted and live videos don't work.
- For a new version of the app, run the install line again.
- Only download music you have the right to.

<details>
<summary><b>Remove it</b></summary>

<br>Delete the shortcut and this folder:

- **Windows:** `%LOCALAPPDATA%\tapelift`
- **Mac:** `~/Library/Application Support/tapelift` (the app itself is in `~/Applications`)
- **Linux:** `~/.local/share/tapelift` (the shortcut is `~/.local/share/applications/tapelift.desktop`)

</details>

<details>
<summary><b>How it works</b></summary>

<br>[`app.pyw`](app.pyw) is the window and [`downloader.py`](downloader.py) does the downloading, with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [FFmpeg](https://ffmpeg.org). The installers put everything in one folder and don't touch the rest of your computer.

</details>

Made by [mattlovescode](https://github.com/mattlovescode).
