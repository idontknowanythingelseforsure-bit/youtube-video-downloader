// Release builds are GUI-only: no console/black window behind the app.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::fs;
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt; // Needed to hide the black command window
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::OnceLock;
use std::thread;
use std::time::Duration;

use eframe::egui;
use serde::Deserialize;

// Windows flag to prevent the command prompt from flashing
const CREATE_NO_WINDOW: u32 = 0x08000000;

// ---------- yt-dlp JSON shape (only fields we need) ----------
#[derive(Debug, Deserialize)]
struct Format {
    height: Option<u32>,
    vcodec: Option<String>,
}

#[derive(Debug, Deserialize)]
struct Info {
    #[serde(default)]
    formats: Vec<Format>,
    #[serde(default)]
    entries: Option<Vec<Info>>,
    #[serde(default)]
    webpage_url: Option<String>,
}

// ---------- Messages from worker threads to UI ----------
enum Msg {
    Log(String),
    Progress(f32),
    Qualities(Vec<u32>),
    FetchDone,
    DownloadDone,
}

// ---------- Format selector ----------
fn video_selector(v_format: &str, a_format: &str) -> String {
    let audio = if a_format == "m4a" { "(ba[ext=m4a]/ba)" } else { "ba" };
    let height: String = v_format.chars().filter(|c| c.is_ascii_digit()).collect();
    if height.is_empty() {
        format!("bv*+{audio}/b")
    } else {
        format!("bv*[height<={height}]+{audio}/b[height<={height}]")
    }
}

fn exe_dir() -> Option<PathBuf> {
    std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
}

fn find_tool(name: &str) -> Option<PathBuf> {
    let file = format!("{name}.exe");

    // 1. Next to the app (portable layout).
    if let Some(dir) = exe_dir() {
        let p = dir.join(&file);
        if p.is_file() { return Some(p); }
        let p = dir.join("bin").join(&file);
        if p.is_file() { return Some(p); }
    }

    // 2. PATH. Just look for the file instead of executing it, because the
    //    bundled yt-dlp.exe cannot always start (see yt_dlp_setup below).
    if let Some(path) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path) {
            let p = dir.join(&file);
            if p.is_file() { return Some(p); }
        }
    }
    None
}

/// yt-dlp.exe is a PyInstaller one-file executable: on every start it has to
/// create and run its own extraction folder. With a broken/denied %TEMP% it
/// dies with "[PYI-xxxx:ERROR] Could not create temporary directory!".
/// Find a temp folder where yt-dlp really runs and remember it.
fn yt_dlp_setup() -> Result<(PathBuf, PathBuf), String> {
    static CACHE: OnceLock<Result<(PathBuf, PathBuf), String>> = OnceLock::new();

    CACHE
        .get_or_init(|| {
            let exe = find_tool("yt-dlp").ok_or_else(|| {
                "yt-dlp.exe was not found next to the app or in PATH.".to_string()
            })?;

            let mut candidates: Vec<PathBuf> = Vec::new();
            if let Some(dir) = exe_dir() {
                candidates.push(dir.join("yt-dlp-tmp"));
            }
            if let Some(local) = std::env::var_os("LOCALAPPDATA") {
                candidates.push(PathBuf::from(local).join("yt_downloader").join("tmp"));
            }
            candidates.push(std::env::temp_dir());

            let mut tried: Vec<String> = Vec::new();
            for dir in candidates {
                if fs::create_dir_all(&dir).is_err() {
                    continue;
                }

                // Only accept a folder that the PyInstaller bootloader can use.
                let ok = Command::new(&exe)
                    .arg("--version")
                    .env("TEMP", &dir)
                    .env("TMP", &dir)
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .creation_flags(CREATE_NO_WINDOW)
                    .status()
                    .map(|s| s.success())
                    .unwrap_or(false);

                if ok {
                    return Ok((exe, dir));
                }
                tried.push(dir.display().to_string());
            }

            Err(format!(
                "yt-dlp could not start. Its PyInstaller temp folder is unusable in: {}. \
                 Move the app (with yt-dlp.exe and ffmpeg.exe) to a normal folder such as \
                 your Desktop or Downloads and try again.",
                tried.join(", ")
            ))
        })
        .clone()
}

/// Folder that ffmpeg.exe lives in (it is shipped next to the app).
fn ffmpeg_location() -> Option<PathBuf> {
    let dir = exe_dir()?;
    if dir.join("ffmpeg.exe").is_file() { Some(dir) } else { None }
}

/// Somewhere predictable and writable to save the downloads.
fn dir_is_writable(dir: &std::path::Path) -> bool {
    if fs::create_dir_all(dir).is_err() {
        return false;
    }
    let probe = dir.join(format!(".yt_downloader_write_test_{}", std::process::id()));
    let ok = fs::write(&probe, b"ok").is_ok();
    let _ = fs::remove_file(&probe);
    ok
}

fn default_download_dir() -> PathBuf {
    let mut candidates: Vec<PathBuf> = Vec::new();
    if let Some(profile) = std::env::var_os("USERPROFILE") {
        candidates.push(PathBuf::from(profile).join("Downloads").join("YouTube Downloader"));
    }
    if let Some(dir) = exe_dir() {
        candidates.push(dir.join("downloads"));
    }
    candidates.push(std::env::temp_dir().join("YouTube Downloader"));

    for dir in &candidates {
        if dir_is_writable(dir) {
            return dir.clone();
        }
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

/// Small settings file so the chosen download folder survives restarts.
fn settings_file() -> PathBuf {
    std::env::var_os("APPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir)
        .join("YouTube Downloader")
        .join("settings.txt")
}

fn load_saved_download_dir() -> Option<String> {
    fs::read_to_string(settings_file())
        .ok()
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
}

fn save_download_dir(dir: &str) {
    let file = settings_file();
    if let Some(parent) = file.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let _ = fs::write(file, dir.trim());
}

/// Opens the folder in Windows Explorer (creating it first if needed).
fn open_folder(dir: &str) {
    let path = PathBuf::from(dir.trim());
    if path.as_os_str().is_empty() { return; }
    let _ = fs::create_dir_all(&path);
    let _ = Command::new("explorer").arg(&path).spawn();
}

// ---------- App state ----------
struct App {
    url: String,
    mode: Mode,
    queue: String,
    video_format: String,
    audio_format: String,
    quality_options: Vec<String>,
    log: String,
    busy: bool,
    download_dir: String,
    progress: f32,
    tx: Sender<Msg>,
    rx: Receiver<Msg>,
}

#[derive(PartialEq, Clone, Copy)]
enum Mode { SingleVideo, SingleAudio, PlaylistVideo, PlaylistAudio }

impl Default for App {
    fn default() -> Self {
        let (tx, rx) = channel();
        Self {
            url: String::new(),
            mode: Mode::SingleVideo,
            queue: "1".into(),
            video_format: "best".into(),
            audio_format: "best".into(),
            quality_options: vec!["best".into()],
            log: String::new(),
            busy: false,
            download_dir: load_saved_download_dir()
                .unwrap_or_else(|| default_download_dir().display().to_string()),
            progress: 0.0,
            tx,
            rx,
        }
    }
}

impl App {
    fn log_line(&mut self, s: impl Into<String>) {
        if !self.log.is_empty() {
            self.log.push('\n');
        }
        self.log.push_str(&s.into());
    }

    fn queue_limit(&self) -> u32 {
        self.queue.parse::<u32>().unwrap_or(1).max(1)
    }

    fn reset(&mut self) {
        if self.busy { self.log_line("[INFO] Job running — wait, then clear again."); return; }
        self.url.clear();
        self.mode = Mode::SingleVideo;
        self.queue = "1".into();
        self.video_format = "best".into();
        self.audio_format = "best".into();
        self.quality_options = vec!["best".into()];
        self.log.clear();
        self.progress = 0.0;
    }

    fn start_fetch(&mut self) {
        if self.url.trim().is_empty() { self.log_line("[ERROR] Please paste a URL first."); return; }
        if self.busy { return; }
        self.busy = true;
        self.log_line(&format!("\nFetching info for: {}", self.url));

        let url = self.url.clone();
        let playlist = matches!(self.mode, Mode::PlaylistVideo | Mode::PlaylistAudio);
        let tx = self.tx.clone();

        thread::spawn(move || {
            let (ytdlp, tmp_dir) = match yt_dlp_setup() {
                Ok(v) => v,
                Err(e) => { let _ = tx.send(Msg::Log(format!("[ERROR] {e}"))); let _ = tx.send(Msg::FetchDone); return; }
            };

            let mut args = vec![
                "--dump-single-json".to_string(),
                "--no-warnings".to_string(),
                "--quiet".to_string(),
                "--playlist-items".to_string(), "1".to_string(),
            ];
            if !playlist { args.push("--no-playlist".into()); }
            args.push(url.clone());

            let mut info: Option<Info> = None;
            let mut last_err = String::new();

            for use_cookies in [true, false] {
                let mut cmd = Command::new(&ytdlp);
                cmd.args(&args)
                    .stdout(Stdio::piped())
                    .stderr(Stdio::piped())
                    .stdin(Stdio::null())
                    .creation_flags(CREATE_NO_WINDOW) // Hide black window
                    .env("TEMP", &tmp_dir)
                    .env("TMP", &tmp_dir);

                if use_cookies { cmd.args(["--cookies-from-browser", "chrome"]); }

                match cmd.output() {
                    Ok(out) if out.status.success() => {
                        match serde_json::from_slice::<Info>(&out.stdout) {
                            Ok(i) => { info = Some(i); break; }
                            Err(e) => { last_err = format!("JSON parse error: {e}"); }
                        }
                    }
                    Ok(out) => {
                        let stderr = String::from_utf8_lossy(&out.stderr).to_lowercase();
                        let cookie_err = stderr.contains("cookie") || stderr.contains("could not copy")
                            || stderr.contains("decrypt") || stderr.contains("dpapi")
                            || (stderr.contains("access is denied") && stderr.contains("yt_dlp"));
                        last_err = String::from_utf8_lossy(&out.stderr).trim().to_string();
                        if use_cookies && cookie_err {
                            let _ = tx.send(Msg::Log("[WARN] Chrome cookies unreadable — retrying without.".into()));
                            continue;
                        }
                        break;
                    }
                    Err(e) => { last_err = format!("spawn error: {e}"); break; }
                }
            }

            let Some(mut item) = info else {
                let _ = tx.send(Msg::Log(format!("[ERROR] Failed to fetch: {last_err}")));
                let _ = tx.send(Msg::FetchDone);
                return;
            };

            if let Some(entries) = &item.entries {
                if entries.is_empty() {
                    let _ = tx.send(Msg::Log("[ERROR] Playlist is empty or private.".into()));
                    let _ = tx.send(Msg::FetchDone);
                    return;
                }
                if let Some(first_url) = &entries[0].webpage_url {
                    let mut cmd = Command::new(&ytdlp);
                    cmd.args(["--dump-single-json", "--no-warnings", "--quiet", "--no-playlist", first_url])
                        .stdout(Stdio::piped())
                        .stderr(Stdio::null())
                        .stdin(Stdio::null())
                        .creation_flags(CREATE_NO_WINDOW)
                        .env("TEMP", &tmp_dir)
                        .env("TMP", &tmp_dir);
                    
                    if let Ok(out) = cmd.output() {
                        if out.status.success() {
                            if let Ok(resolved) = serde_json::from_slice::<Info>(&out.stdout) {
                                item = resolved;
                            }
                        }
                    }
                }
            }

            let mut heights: Vec<u32> = item.formats.iter()
                .filter(|f| f.height.is_some() && f.vcodec.as_deref() != Some("none"))
                .filter_map(|f| f.height)
                .collect();
            heights.sort_unstable_by(|a, b| b.cmp(a));
            heights.dedup();

            let _ = tx.send(Msg::Qualities(heights));
            let _ = tx.send(Msg::Log("[SUCCESS] Qualities fetched.".into()));
            let _ = tx.send(Msg::FetchDone);
        });
    }

    fn start_download(&mut self) {
        if self.url.trim().is_empty() { self.log_line("[ERROR] Please paste a URL first."); return; }
        if self.busy { return; }
        self.busy = true;
        self.progress = 0.0;
        self.log_line("\n--- Starting Download ---");

        let url = self.url.clone();
        let mode = self.mode;
        let v_format = self.video_format.clone();
        let a_format = self.audio_format.clone();
        let limit = self.queue_limit();
        let tx = self.tx.clone();
        let out_dir_text = self.download_dir.clone();

        thread::spawn(move || {
            let (ytdlp, tmp_dir) = match yt_dlp_setup() {
                Ok(v) => v,
                Err(e) => { let _ = tx.send(Msg::Log(format!("[ERROR] {e}"))); let _ = tx.send(Msg::DownloadDone); return; }
            };

            let playlist = matches!(mode, Mode::PlaylistVideo | Mode::PlaylistAudio);
            let audio_mode = matches!(mode, Mode::SingleAudio | Mode::PlaylistAudio);

            let chosen = out_dir_text.trim().to_string();
            let mut out_dir = PathBuf::from(&chosen);
            if chosen.is_empty() || !dir_is_writable(&out_dir) {
                out_dir = default_download_dir();
                if !dir_is_writable(&out_dir) {
                    let _ = tx.send(Msg::Log("[ERROR] No writable download folder was found. Pick another folder with Browse...".into()));
                    let _ = tx.send(Msg::DownloadDone);
                    return;
                }
                let _ = tx.send(Msg::Log(format!(
                    "[WARN] Cannot write to '{}' — using '{}' instead.",
                    chosen,
                    out_dir.display()
                )));
            }
            let _ = tx.send(Msg::Log(format!("[INFO] Saving to: {}", out_dir.display())));
            save_download_dir(&out_dir.display().to_string());

            let out_tmpl = if playlist {
                "%(playlist_title)s/%(playlist_index)s - %(title)s.%(ext)s"
            } else {
                "%(title)s.%(ext)s"
            };

            let mut args: Vec<String> = vec![
                "--newline".into(),
                "--no-warnings".into(),
                "-o".into(), out_tmpl.into(),
                "--embed-thumbnail".into(),
                "--add-metadata".into(),
                "--retries".into(), "10".into(),
                "--fragment-retries".into(), "10".into(),
            ];

            // Without this, merging video+audio (or extracting mp3) fails even
            // though ffmpeg.exe sits next to the app.
            if let Some(ffmpeg) = ffmpeg_location() {
                args.push("--ffmpeg-location".into());
                args.push(ffmpeg.display().to_string());
            } else {
                let _ = tx.send(Msg::Log("[WARN] ffmpeg.exe not found next to the app — merging/audio conversion may fail.".into()));
            }

            if playlist {
                args.push("--playlist-items".into());
                args.push(format!("1-{limit}"));
            } else {
                args.push("--no-playlist".into());
            }

            if audio_mode {
                let codec = if a_format == "m4a" { "m4a" } else { "mp3" };
                args.push("-f".into());
                args.push(if codec == "m4a" { "ba[ext=m4a]/ba".into() } else { "ba/bestaudio".into() });
                args.push("-x".into());
                args.push("--audio-format".into()); args.push(codec.into());
                args.push("--audio-quality".into()); args.push("0".into());
            } else {
                let selector = video_selector(&v_format, &a_format);
                args.push("-f".into()); args.push(selector);
                args.push("--merge-output-format".into()); args.push("mp4".into());
                args.push("-S".into());
                args.push("res,fps,vcodec:h264,acodec:m4a".into());
            }
            args.push(url.clone());

            let mut final_status: Option<(bool, String)> = None;
            for use_cookies in [true, false] {
                let mut cmd = Command::new(&ytdlp);
                cmd.args(&args)
                    .current_dir(&out_dir)
                    .stdout(Stdio::piped())
                    .stderr(Stdio::piped())
                    .stdin(Stdio::null())
                    .creation_flags(CREATE_NO_WINDOW) // Hide black window
                    .env("TEMP", &tmp_dir)
                    .env("TMP", &tmp_dir);
                
                if use_cookies { cmd.args(["--cookies-from-browser", "chrome"]); }

                let mut child = match cmd.spawn() {
                    Ok(c) => c,
                    Err(e) => { let _ = tx.send(Msg::Log(format!("[ERROR] spawn: {e}"))); break; }
                };

                let stdout = child.stdout.take().unwrap();
                let stderr = child.stderr.take().unwrap();

                let err_thread = thread::spawn(move || {
                    let mut buf = String::new();
                    for line in BufReader::new(stderr).lines().flatten() { buf.push_str(&line); buf.push('\n'); }
                    buf
                });

                let mut last_pct: Option<u32> = None;

                for line in BufReader::new(stdout).lines().flatten() {
                    if let Some(p) = line.find("[download]") {
                        let rest = line[p + 10..].trim_start();
                        if let Some(pct) = rest.split_whitespace().next() {
                            if let Some(num) = pct.strip_suffix('%') {
                                if let Ok(v) = num.trim().parse::<f32>() {
                                    let whole = v.round() as u32;
                                    if last_pct != Some(whole) {
                                        last_pct = Some(whole);
                                        let _ = tx.send(Msg::Progress((v / 100.0).clamp(0.0, 1.0)));
                                    }
                                }
                            }
                        }
                    } else if line.contains("[Merger]") || line.contains("[ExtractAudio]") {
                        let _ = tx.send(Msg::Progress(1.0));
                        let _ = tx.send(Msg::Log("Processing/Merging (please wait)...".into()));
                    }
                }

                let status = child.wait();
                let stderr_text = err_thread.join().unwrap_or_default();
                let stderr_lower = stderr_text.to_lowercase();
                let cookie_err = stderr_lower.contains("cookie") || stderr_lower.contains("could not copy")
                    || stderr_lower.contains("decrypt") || stderr_lower.contains("dpapi")
                    || (stderr_lower.contains("access is denied") && stderr_lower.contains("yt_dlp"));

                let ok = status.map(|s| s.success()).unwrap_or(false);
                final_status = Some((ok, stderr_text));
                if ok { break; }
                if use_cookies && cookie_err {
                    let _ = tx.send(Msg::Log("[WARN] Chrome cookies unreadable — retrying without.".into()));
                    let _ = tx.send(Msg::Progress(0.0));
                    continue;
                }
                break;
            }

            match final_status {
                Some((true, _)) => {
                    let _ = tx.send(Msg::Progress(1.0));
                    let _ = tx.send(Msg::Log("\n[SUCCESS] Download process completed!".into()));
                }
                Some((false, err)) => { let _ = tx.send(Msg::Log(format!("\n[ERROR] Download failed: {}", err.trim()))); }
                None => { let _ = tx.send(Msg::Log("\n[ERROR] Download did not start.".into())); }
            }
            let _ = tx.send(Msg::DownloadDone);
        });
    }
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // --- BLACK & RED/ORANGE THEME ---
        let accent = egui::Color32::from_rgb(255, 90, 50); // red-orange
        let text = egui::Color32::from_rgb(255, 156, 102); // warm orange text
        let mut visuals = egui::Visuals::dark();
        visuals.widgets.noninteractive.bg_fill = egui::Color32::from_rgb(15, 15, 15);
        visuals.widgets.inactive.bg_fill = egui::Color32::from_rgb(28, 24, 22);
        visuals.widgets.hovered.bg_fill = accent;
        visuals.widgets.active.bg_fill = egui::Color32::from_rgb(220, 60, 25);
        visuals.selection.bg_fill = accent;
        visuals.hyperlink_color = accent;
        visuals.override_text_color = Some(text);
        visuals.widgets.noninteractive.fg_stroke.color = text;
        visuals.widgets.inactive.fg_stroke.color = accent;
        visuals.widgets.hovered.fg_stroke.color = egui::Color32::BLACK;
        visuals.widgets.active.fg_stroke.color = egui::Color32::BLACK;
        ctx.set_visuals(visuals);

        while let Ok(msg) = self.rx.try_recv() {
            match msg {
                Msg::Log(s) => { self.log_line(s); }
                Msg::Progress(p) => { self.progress = p; }
                Msg::Qualities(h) => {
                    self.quality_options = std::iter::once("best".to_string())
                        .chain(h.iter().map(|v| format!("{v}p")))
                        .collect();
                    self.video_format = "best".into();
                    if !h.is_empty() {
                        self.log_line(format!("Available video qualities: {}", h.iter().map(|v| format!("{v}p")).collect::<Vec<_>>().join(", ")));
                    }
                }
                Msg::FetchDone => { self.busy = false; }
                Msg::DownloadDone => { self.busy = false; }
            }
        }

        egui::CentralPanel::default().show(ctx, |ui| {
            ui.heading(egui::RichText::new("YouTube Downloader").size(24.0).strong().color(accent));
            ui.separator();

            ui.horizontal(|ui| {
                ui.label("Paste Url");
                let field_width = (ui.available_width() - 55.0).max(160.0);
                ui.add_enabled(
                    !self.busy,
                    egui::TextEdit::singleline(&mut self.url)
                        .hint_text("https://www.youtube.com/watch?v=...")
                        .desired_width(field_width),
                );
                if ui.add_enabled(!self.busy, egui::Button::new("clear")).clicked() { self.reset(); }
            });

            ui.horizontal(|ui| {
                ui.group(|ui| {
                    ui.label("Single");
                    ui.horizontal(|ui| {
                        ui.radio_value(&mut self.mode, Mode::SingleVideo, "Video");
                        ui.radio_value(&mut self.mode, Mode::SingleAudio, "Audio");
                    });
                });
                ui.group(|ui| {
                    ui.label("Playlist");
                    ui.horizontal(|ui| {
                        ui.radio_value(&mut self.mode, Mode::PlaylistVideo, "Video");
                        ui.radio_value(&mut self.mode, Mode::PlaylistAudio, "Audio");
                    });
                });
            });

            ui.horizontal(|ui| {
                ui.label("Queue No:");
                ui.add(egui::TextEdit::singleline(&mut self.queue).desired_width(50.0));
                if ui.add_enabled(!self.busy, egui::Button::new("Fetch For Qualities")).clicked() {
                    self.start_fetch();
                }
            });

            ui.horizontal(|ui| {
                ui.label("Video quality");
                egui::ComboBox::from_id_salt("vq")
                    .selected_text(&self.video_format)
                    .show_ui(ui, |ui| {
                        for opt in &self.quality_options {
                            ui.selectable_value(&mut self.video_format, opt.clone(), opt);
                        }
                    });
            });

            ui.horizontal(|ui| {
                ui.label("Audio format");
                egui::ComboBox::from_id_salt("aq")
                    .selected_text(&self.audio_format)
                    .show_ui(ui, |ui| {
                        for opt in ["best", "mp3 (high quality)", "m4a"] {
                            ui.selectable_value(&mut self.audio_format, opt.to_string(), opt);
                        }
                    });
            });

            // Download folder: editable + native folder picker.
            ui.horizontal(|ui| {
                ui.label("Save to");
                let field_width = (ui.available_width() - 145.0).max(120.0);
                ui.add_enabled(
                    !self.busy,
                    egui::TextEdit::singleline(&mut self.download_dir).desired_width(field_width),
                );
                if ui.add_enabled(!self.busy, egui::Button::new("Browse...")).clicked() {
                    let start = if self.download_dir.trim().is_empty() {
                        default_download_dir()
                    } else {
                        PathBuf::from(self.download_dir.trim())
                    };
                    if let Some(dir) = rfd::FileDialog::new().set_directory(start).pick_folder() {
                        self.download_dir = dir.display().to_string();
                        save_download_dir(&self.download_dir);
                    }
                }
            });

            ui.horizontal(|ui| {
                if ui.add_enabled(!self.busy, egui::Button::new("Start Download")).clicked() {
                    self.start_download();
                }
                if ui.button("Open Downloads").clicked() {
                    open_folder(&self.download_dir);
                }
            });

            ui.separator();
            ui.horizontal(|ui| {
                ui.label(egui::RichText::new("Download details").strong());
                if self.busy {
                    ui.spinner();
                    ui.label("working...");
                }
            });

            // Horizontal progress bar instead of percentage lines in the log.
            ui.add_sized(
                [ui.available_width(), 18.0],
                egui::ProgressBar::new(self.progress).show_percentage().fill(accent),
            );

            let log_height = ui.available_height().max(80.0);
            egui::ScrollArea::vertical()
                .stick_to_bottom(true)
                .max_height(log_height)
                .auto_shrink([false, false])
                .show(ui, |ui| {
                    ui.add(
                        egui::Label::new(egui::RichText::new(self.log.as_str()).monospace()).wrap(),
                    );
                });
        });

        if self.busy { ctx.request_repaint_after(Duration::from_millis(100)); }
    }
}

fn main() -> eframe::Result<()> {
    let opts = eframe::NativeOptions {
        // Smaller window that the user can still resize manually.
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([500.0, 560.0])
            .with_min_inner_size([440.0, 480.0]),
        ..Default::default()
    };
    eframe::run_native("YouTube Downloader", opts, Box::new(|_cc| Ok(Box::<App>::default())))
}