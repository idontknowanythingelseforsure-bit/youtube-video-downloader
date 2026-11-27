param(
    [string]$Version = "1.0.0"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Building release executable..."
cargo build --release

$stage = Join-Path $root "dist\YouTube Downloader"
New-Item -ItemType Directory -Force $stage | Out-Null

Copy-Item "target\release\yt_downloader.exe" $stage -Force
Copy-Item "packaging\README.txt" $stage -Force

foreach ($tool in @("yt-dlp.exe", "ffmpeg.exe")) {
    if (-not (Test-Path (Join-Path $stage $tool))) {
        throw "Missing $tool in '$stage'. Put yt-dlp.exe and ffmpeg.exe there first."
    }
}

$makensis = "${env:ProgramFiles(x86)}\NSIS\makensis.exe"
if (Test-Path $makensis) {
    Write-Host "Building installer..."
    & $makensis "installer\YouTubeDownloader.nsi"
    if ($LASTEXITCODE -ne 0) { throw "NSIS build failed." }
} else {
    Write-Warning "NSIS not found; skipping installer build."
}

$zip = Join-Path $root "dist\YouTubeDownloader-Portable-$Version.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Write-Host "Creating portable ZIP..."
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip

Write-Host "Done. Output is in dist\."
