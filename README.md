<p align="center"><img src=".github/banner.png" width="100%" alt="Tapelift. Paste a YouTube link. Keep the song as an MP3."></p>

<p align="center">
  <a href="https://github.com/mattlovescode/tapelift/releases/latest/download/Tapelift-Setup.exe"><img src=".github/download.png" height="56" alt="Download for Windows"></a><br>
  <sub>Windows 10 or 11, 13 MB. On a Mac or Linux <a href="#mac-or-linux">it's one line</a>.</sub>
</p>

<p align="center"><b>Free. No ads, no account, no sketchy converter sites.</b></p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme:dark)" srcset=".github/still-dark.png">
    <source media="(prefers-reduced-motion: reduce)" srcset=".github/still-light.png">
    <source media="(prefers-color-scheme: dark)" srcset=".github/window-dark.webp">
    <img src=".github/window-light.webp" width="656" alt="Tapelift's window is a cassette. A link is pasted, the songs come in under it, and the tape winds from one reel to the other.">
  </picture>
</p>

## What it does

<table>
<tr><td width="190"><b>Songs and playlists</b></td><td>Paste either one. A playlist brings all its songs, up to 5,000.</td></tr>
<tr><td><b>Knows what you copied</b></td><td>Copy a link on YouTube and switch to Tapelift. It shows the song, and one click gets it.</td></tr>
<tr><td><b>Ready to use</b></td><td>Play a finished song with one click, or drag it into a folder, a chat or a video editor.</td></tr>
<tr><td><b>Tidy files</b></td><td>Every MP3 has its title, artist and cover art. A song that's already in the folder isn't downloaded again.</td></tr>
<tr><td><b>Keeps going</b></td><td>No internet for a while? It waits and goes on. Closed it halfway? Next time it offers to finish.</td></tr>
<tr><td><b>Fits your computer</b></td><td>Light or dark, more contrast, less motion: it does what your computer does. On Windows and Linux bigger text too. And everything works with the keyboard.</td></tr>
<tr><td><b>Stays working</b></td><td>YouTube changes often, so the downloader updates itself once a day.</td></tr>
</table>

## Get it

### Windows

1. [Download Tapelift-Setup.exe](https://github.com/mattlovescode/tapelift/releases/latest/download/Tapelift-Setup.exe) and open it. If your browser holds it back:
   - **Chrome:** press the arrow beside the file, then **Download suspicious file**.
   - **Edge:** press the three dots beside the file, then **Keep**. If it asks again, **Keep anyway** is behind **Show more** or the arrow beside **Delete**.
2. If Windows says it protected your PC, press **More info**, then **Run anyway**. Browsers and Windows say that about new apps that didn't pay for a certificate. If it's **Smart App Control** that blocks it, there's no such button, and Tapelift can't be installed while that's on.
3. Press **Install**. It gets everything it needs by itself, about 180 MB, then Tapelift is on your desktop.

<details>
<summary>Rather paste a line?</summary>

<br>Open the Start menu, type `PowerShell`, open it, paste this and press Enter:

```powershell
irm https://raw.githubusercontent.com/mattlovescode/tapelift/master/install.ps1 | iex
```

</details>

### Mac or Linux

Open Terminal (on a Mac press Command and the space bar, type `Terminal` and press Return), paste this and press Enter:

```sh
curl -fsSL https://raw.githubusercontent.com/mattlovescode/tapelift/master/install.sh | sh
```

If your Mac says **Possible malware, Paste blocked**, press **Paste Anyway**. It can say that when you don't use Terminal much and the line comes from a website. What this one does is in [install.sh](install.sh).

If it says `curl` isn't found, as on a new Ubuntu, paste this one instead:

```sh
wget -qO- https://raw.githubusercontent.com/mattlovescode/tapelift/master/install.sh | sh
```

Then open **Tapelift** from Spotlight (Mac) or your apps menu (Linux).

If it stops with an error, check your internet and paste the line again.

It needs macOS 12 or newer, or a Linux from 2020 or newer. On something older you get version 1.0. It gets songs and playlists too, in a plainer window.

It doesn't ask for admin rights, and you don't need anything else first. Only on a few Linux desktops it names some small libraries to install.

## Good to know

- A link to one song inside a playlist gets just that song. Tapelift then offers the whole playlist too. A Mix that YouTube puts together for you gets just the song you opened.
- Private, age-restricted and live videos don't work.
- When there's a new Tapelift, it says so. Get it the same way as the first time, your settings stay.
- Only download music you have the right to.

<details>
<summary><b>Remove it</b></summary>

<br>If you used the Windows download, remove it like any other app, in Settings under Apps. Otherwise delete the shortcut and this folder:

- **Windows:** paste `%LOCALAPPDATA%` into the address bar of a folder window. The folder is `tapelift` in there.
- **Mac:** in Finder choose **Go**, then **Go to Folder**, and paste `~/Library/Application Support`. The folder is `tapelift` in there. The app itself is in `~/Applications`, you get there the same way.
- **Linux:** `~/.local/share/tapelift`. The shortcut is `~/.local/share/applications/tapelift.desktop`.

Your songs stay where they are.

</details>

<details>
<summary><b>How it works</b></summary>

<br>[`window.py`](window.py) is the window, made with [Qt](https://doc.qt.io/qtforpython-6/). [`songs.py`](songs.py) keeps the list, and [`downloader.py`](downloader.py) does the downloading with [yt-dlp](https://github.com/yt-dlp/yt-dlp), [FFmpeg](https://ffmpeg.org) and [Deno](https://deno.com). The installers get those from where they're published, put everything in one folder and don't touch the rest of your computer. [`setup`](setup) makes the Windows download.

</details>

Made by [mattlovescode](https://github.com/mattlovescode).
