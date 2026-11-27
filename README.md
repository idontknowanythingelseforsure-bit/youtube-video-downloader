# YouTube Downloader

[![Build](https://github.com/idontknowanythingelseforsure-bit/youtube-video-downloader/actions/workflows/build.yml/badge.svg)](https://github.com/idontknowanythingelseforsure-bit/youtube-video-downloader/actions/workflows/build.yml)

A fast, portable **Windows** desktop app for downloading YouTube videos, audio, and playlists.
Built with **Rust + egui**, powered by **yt-dlp** and **FFmpeg**.

![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D6)
![Rust](https://img.shields.io/badge/Rust-1.80%2B-orange)
![License](https://img.shields.io/badge/license-MIT-green)

## Features

- Single **video** and single **audio** downloads
- **Playlist** video and playlist audio downloads
- Quality discovery with **Fetch For Qualities**
- Quality picker: Best, 2160p, 1440p, 1080p, 720p, 480p, 360p, 240p, 144p
- Audio output as **MP3 (high quality)** or **M4A**
- Live **horizontal progress bar**
- Editable download folder with **Browse...** (native folder picker)
- **Open Downloads** button
- Remembers the chosen download folder
- No console/black window behind the app
- Resizable, compact dark UI with a red/orange theme
- Robust yt-dlp startup (works around PyInstaller "Could not create temporary directory" failures)
- Bundled `yt-dlp.exe` and `ffmpeg.exe` in the installer and portable release

## Download

Get the latest build from the [**Releases**](https://github.com/idontknowanythingelseforsure-bit/youtube-video-downloader/releases) page:

| Package | File | Notes |
| --- | --- | --- |
| Installer (recommended) | `YouTubeDownloader-Setup-1.0.0.exe` | Installs per-user, no admin required |
| Portable | `YouTubeDownloader-Portable-1.0.0.zip` | Extract and run |

### Installer

1. Download `YouTubeDownloader-Setup-1.0.0.exe`.
2. Run it and follow the wizard.
3. Launch **YouTube Downloader** from the Start Menu or Desktop.

Installs to `%LOCALAPPDATA%\Programs\YouTube Downloader` and includes an uninstaller
(Apps & Features).

### Portable

1. Download and extract `YouTubeDownloader-Portable-1.0.0.zip`.
2. Keep `yt_downloader.exe`, `yt-dlp.exe`, and `ffmpeg.exe` in the same folder.
3. Run `yt_downloader.exe`.

## Usage

1. Paste a YouTube URL.
2. Choose **Single** or **Playlist**, then **Video** or **Audio**.
3. Click **Fetch For Qualities** and pick a video quality.
4. Optionally change the **Save to** folder.
5. Click **Start Download** and follow the progress bar.

Downloads are saved to `%USERPROFILE%\Downloads\YouTube Downloader` by default.

## Requirements

- Windows 10 or Windows 11 (64-bit)
- Internet connection
- `yt-dlp.exe` and `ffmpeg.exe` (bundled in releases; for source builds, place them next to the app)

## Build from source

```powershell
cargo build --release
```

The app looks for `yt-dlp.exe` and `ffmpeg.exe` next to `yt_downloader.exe` (or in a `bin`
subfolder, or in `PATH`). For a complete portable folder:

```powershell
Copy-Item path\to\yt-dlp.exe target\release\
Copy-Item path\to\ffmpeg.exe target\release\
```

### Build the installer

Requires [NSIS 3](https://nsis.sourceforge.io/):

```powershell
makensis installer\YouTubeDownloader.nsi
```

The installer is written to `dist\installer\YouTubeDownloader-Setup-1.0.0.exe`.

## Project structure

```
src/main.rs                     Application and UI
installer/YouTubeDownloader.nsi NSIS installer script
.github/workflows/build.yml     Windows CI build
Cargo.toml / Cargo.lock         Rust project
```

## Notes

- Some videos are private, region-locked, or removed by YouTube and cannot be downloaded.
- Chrome cookie extraction is attempted first and automatically retried without cookies if
  the browser database is locked.
- Respect YouTube's Terms of Service and copyright law. Only download content you have the
  right to download.

## Android

The current app is **Windows-only**. It runs `yt-dlp.exe` and `ffmpeg.exe` and uses Windows
process APIs, so it cannot be compiled into an Android APK as-is.

A native Android version would be a separate app (for example Kotlin + Jetpack Compose +
`youtubedl-android` + `ffmpeg-kit`), with its own download engine and storage permissions.
See [docs/ANDROID.md](docs/ANDROID.md) for the proposed approach.

## License

[MIT](LICENSE)
