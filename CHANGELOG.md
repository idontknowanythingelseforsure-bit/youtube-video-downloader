# Changelog

All notable changes to this project are documented here.

## [1.0.0] - 2026-11-27

### Added

- Single video and single audio downloads
- Playlist video and playlist audio downloads
- Quality discovery with **Fetch For Qualities**
- Video quality picker (Best / 2160p down to 144p)
- MP3 (high quality) and M4A audio output
- Horizontal download progress bar
- Editable download folder with native **Browse...** picker
- **Open Downloads** button
- Persisted download folder setting
- Compact resizable dark UI with a red/orange theme
- Bundled `yt-dlp.exe` and `ffmpeg.exe` in installer and portable builds

### Fixed

- yt-dlp PyInstaller failure: `[PYI-...:ERROR] Could not create temporary directory!`
  by probing for a usable temp folder instead of relying on `%TEMP%`
- Missing `--ffmpeg-location` that broke merging and audio conversion
- Console window appearing behind the GUI in release builds
- Unpredictable download location when launched from Explorer

### Packaging

- NSIS per-user installer with Start Menu/Desktop shortcuts and uninstaller
- Portable ZIP release
