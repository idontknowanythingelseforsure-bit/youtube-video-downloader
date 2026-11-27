# Android port — proposed approach

## Status

Not implemented. The current repository is a **Windows desktop app** and cannot be compiled
into an Android APK as-is.

## Why a direct APK build is not possible

`yt_downloader` is built with Rust + `eframe`/`egui` and depends on:

- `std::os::windows::process::CommandExt` and `CREATE_NO_WINDOW`
- Spawning `yt-dlp.exe` and `ffmpeg.exe` as child processes
- Windows paths and `explorer` integration
- Windows-specific cookie extraction (`--cookies-from-browser chrome`)

Android cannot execute Windows `.exe` files and has no `%USERPROFILE%`/`explorer`. Even
though `egui` can target Android, the download engine and file handling would still need a
complete rewrite.

## Proposed architecture

| Desktop piece | Android replacement |
| --- | --- |
| `eframe`/`egui` UI | Kotlin + Jetpack Compose (or Flutter) |
| `yt-dlp.exe` | [`youtubedl-android`](https://github.com/yausername/youtubedl-android) |
| `ffmpeg.exe` | `ffmpeg-kit` (or a maintained fork) |
| Chrome cookies | Android WebView / user-provided cookies |
| `%USERPROFILE%\Downloads` | Storage Access Framework / MediaStore |
| `explorer` | `Intent` to open the download folder |

## Feature mapping

- **Single/playlist and video/audio modes** → same UI controls, backed by the Android
  download service.
- **Quality discovery** → `youtubedl-android` `YoutubeDL.getInfo()` and format filtering.
- **Progress bar** → foreground service with a `LiveData`/`StateFlow` progress stream and a
  notification.
- **Download folder** → `ACTION_OPEN_DOCUMENT_TREE` persisted with
  `takePersistableUriPermission`.
- **Open Downloads** → `Intent.ACTION_VIEW` on the chosen tree URI.

## Build requirements

- Android Studio or command-line SDK (API 26+)
- JDK 17
- Gradle
- A signing key for release APKs (a debug APK is enough for testing)

## Scope

This is a separate application, not a port that can be produced by changing a build target.
It should live in its own module/repository (for example `android/` or
`youtube-downloader-android`) and share only the product design and feature list with this
desktop app.
