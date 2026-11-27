# YouTube Downloader 1.0.1 - 2026-11-27

## Highlights

- **New App Icon**: All UI elements (Start Menu, Desktop shortcut, installer) now display a clean, professional icon featuring a play button with a download badge.
- **Android Assets**: Added Android launcher icon resources (`mipmap-*` and `adaptive` variants) for future native Android builds.
- **Version Bump**: This is the first official 1.0.1 release with icon improvements.

## What's New

### Icons
- **Windows**: Embedded in `yt_downloader.exe` (32x32), installer (`YouTubeDownloader-Setup-1.0.1.exe`), and all shortcuts.
- **Android**: Added `ic_launcher.png` (various densities) and `ic_launcher_foreground.png` (adaptive icon) in `android/app/src/main/res/`.

### Build System
- Updated `Cargo.toml` to version 1.0.1
- Added `winres` build dependency for Windows icon embedding
- Updated installer script to use the new icon

## Fixed
- No functional changes beyond the icon update (all features remain identical to 1.0.0).

## Download
- **Installer**: `YouTubeDownloader-Setup-1.0.1.exe` (45.3 MB)
- **Portable**: `YouTubeDownloader-Portable-1.0.1.zip` (53.4 MB)

## Requirements
- Same as 1.0.0 - Windows 10/11 (64-bit), internet connection, bundled `yt-dlp.exe` and `ffmpeg.exe`.

## Notes
- The icon is designed to be recognizable at small sizes (Start Menu, taskbar) while maintaining detail when viewed larger.
- Android assets are included in the repository for future porting work, but no Android build system exists yet.

## License
MIT (unchanged)