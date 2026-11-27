"""
YouTube Downloader - Android Preview (Kivy)

This is a *preview* of what the Android app will look like.
It runs on Windows so you can see the phone layout before building the APK.

Run with:
    python preview_app/main.py
"""

import os
import re
import shutil
import subprocess
import threading
import time
import traceback
import sys

from kivy.app import App
from kivy.clock import mainthread
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

import yt_dlp

# ---------------------------------------------------------------------------
# Theme (matches the app icon: deep black + red/orange)
# ---------------------------------------------------------------------------
BG_DARK = (0.06, 0.06, 0.06, 1)
BG_PANEL = (0.12, 0.12, 0.12, 1)
ACCENT = (1, 0.35, 0.16, 1)        # red-orange
ACCENT_SOFT = (1, 0.61, 0.40, 1)   # warm orange text
TEXT_LIGHT = (0.93, 0.93, 0.93, 1)
TEXT_MUTED = (0.65, 0.65, 0.65, 1)

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

VIDEO_SORT = ["res", "fps", "vcodec:h264", "acodec:m4a"]
BROWSER_COOKIES = ("chrome",)

# ---------------------------------------------------------------------------
# Custom Logger to prevent yt-dlp from crashing on Kivy's sys.stderr
# ---------------------------------------------------------------------------
class YtDlpLogger:
    def __init__(self, app_instance):
        self.app = app_instance

    def debug(self, msg):
        # Ignore debug messages to avoid spamming the UI
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        if self.app:
            self.app.log(f"[yt-dlp WARN] {msg}")

    def error(self, msg):
        if self.app:
            self.app.log(f"[yt-dlp ERROR] {msg}")


def _is_cookie_error(exc):
    message = str(exc).lower()
    if any(k in message for k in ("cookie", "could not copy", "decrypt", "dpapi")):
        return True
    return "access is denied" in message and "yt_dlp" in message


def _is_android():
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def default_download_dir():
    if _is_android():
        candidates = [
            "/storage/emulated/0/Download/YouTube Downloader",
            "/sdcard/Download/YouTube Downloader",
        ]
        for d in candidates:
            try:
                os.makedirs(d, exist_ok=True)
                test = os.path.join(d, ".write_test")
                with open(test, "w") as f:
                    f.write("ok")
                os.remove(test)
                return d
            except OSError:
                continue
        try:
            from kivy.app import App
            app = App.get_running_app()
            if app is not None:
                d = os.path.join(app.user_data_dir, "Downloads")
                os.makedirs(d, exist_ok=True)
                return d
        except Exception:
            pass
    profile = os.environ.get("USERPROFILE")
    if profile:
        d = os.path.join(profile, "Downloads", "YouTube Downloader")
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            pass
    return os.getcwd()


def log_to_file(msg):
    """Saves errors to a text file so the user can share them."""
    try:
        # Save the file next to this script
        file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloader_error_log.txt")
        with open(file_path, "a", encoding="utf-8") as f:
            f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            f.write(msg + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# UI pieces
# ---------------------------------------------------------------------------
class TitleBar(BoxLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(56)
        self.padding = [dp(12), 0, dp(12), 0]
        self.spacing = dp(10)
        self.add_widget(Label(
            text="[b]YouTube Downloader[/b]",
            markup=True,
            color=ACCENT_SOFT,
            font_size="20sp",
            halign="left",
            valign="middle",
            size_hint_x=0.7,
        ))
        self.add_widget(Label(
            text="[color=ff9c66]v1.0.1[/color]",
            markup=True,
            font_size="12sp",
            halign="right",
            valign="middle",
        ))


class SectionLabel(Label):
    def __init__(self, text, **kw):
        super().__init__(**kw)
        self.text = text
        self.color = ACCENT_SOFT
        self.font_size = "13sp"
        self.bold = True
        self.size_hint_y = None
        self.height = dp(22)
        self.halign = "left"


class UrlRow(BoxLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(44)
        self.spacing = dp(6)
        self.add_widget(Label(text="Paste Url", color=TEXT_LIGHT, size_hint_x=0.22))
        self.input = TextInput(
            hint_text="https://www.youtube.com/watch?v=...",
            multiline=False,
            background_color=(0.18, 0.18, 0.18, 1),
            foreground_color=TEXT_LIGHT,
            cursor_color=ACCENT_SOFT,
            font_size="13sp",
        )
        self.add_widget(self.input)
        self.clear_btn = Button(
            text="clear",
            background_color=(0.1, 0.1, 0.1, 1),
            color=(1, 0.27, 0.19, 1),
            size_hint_x=0.14,
            font_size="12sp",
            bold=True,
        )
        self.add_widget(self.clear_btn)
        self.paste_btn = Button(
            text="paste",
            background_color=(0.18, 0.18, 0.18, 1),
            color=TEXT_LIGHT,
            size_hint_x=0.12,
            font_size="12sp",
        )
        self.paste_btn.bind(on_release=self._paste_from_clipboard)
        self.add_widget(self.paste_btn)

    def get_text(self):
        return self.input.text.strip()

    def clear(self):
        self.input.text = ""

    def _paste_from_clipboard(self, *a):
        try:
            from kivy.core.clipboard import Clipboard
            text = Clipboard.paste()
            if text:
                self.input.text = text.strip()
                return
        except Exception:
            pass
        if _is_android():
            try:
                from jnius import autoclass
                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                activity = PythonActivity.mActivity
                cm = activity.getSystemService("clipboard")
                if cm is not None and cm.hasPrimaryClip():
                    clip = cm.getPrimaryClip()
                    if clip is not None and clip.getItemCount() > 0:
                        item = clip.getItemAt(0)
                        text = item.getText()
                        if text:
                            self.input.text = str(text).strip()
                            return
            except Exception:
                pass
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                capture_output=True, text=True, timeout=5,
            )
            text = (result.stdout or "").strip()
            if text:
                self.input.text = text
        except Exception:
            pass


class ModeCard(BoxLayout):
    mode = StringProperty("single_video")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(64)
        self.spacing = dp(8)

        self.single_box = BoxLayout(orientation="vertical", spacing=dp(2))
        self.play_box = BoxLayout(orientation="vertical", spacing=dp(2))

        self._build_group(self.single_box, "Single", [("Video", "single_video"), ("Audio", "single_audio")])
        self._build_group(self.play_box, "Playlist", [("Video", "playlist_video"), ("Audio", "playlist_audio")])

        self.add_widget(self.single_box)
        self.add_widget(self.play_box)
        self._refresh()

    def _build_group(self, parent, title, options):
        parent.add_widget(Label(text=title, color=TEXT_LIGHT, font_size="12sp", size_hint_y=None, height=dp(16)))
        row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(28))
        for label, value in options:
            btn = Button(text=label, font_size="12sp")
            btn.bind(on_release=lambda b, v=value: self._set_mode(v))
            setattr(self, f"btn_{value}", btn)
            row.add_widget(btn)
        parent.add_widget(row)

    def _set_mode(self, value):
        self.mode = value
        self._refresh()

    def _refresh(self):
        for name in ("single_video", "single_audio", "playlist_video", "playlist_audio"):
            btn = getattr(self, f"btn_{name}", None)
            if btn is None:
                continue
            if self.mode == name:
                btn.background_color = ACCENT
                btn.color = (0, 0, 0, 1)
            else:
                btn.background_color = (0.18, 0.18, 0.18, 1)
                btn.color = TEXT_LIGHT


class QueueRow(BoxLayout):
    queue = StringProperty("1")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(40)
        self.spacing = dp(6)
        self.add_widget(Label(text="Queue No:", color=TEXT_LIGHT, size_hint_x=0.3))
        self.input = TextInput(text=self.queue, multiline=False, input_filter="int",
                               background_color=(0.18, 0.18, 0.18, 1),
                               foreground_color=TEXT_LIGHT, font_size="13sp",
                               size_hint_x=0.25, halign="center")
        self.add_widget(self.input)
        self.fetch_btn = Button(text="Fetch For Qualities", background_color=ACCENT, color=(0, 0, 0, 1),
                                font_size="12sp", bold=True)
        self.add_widget(self.fetch_btn)


class QualityRow(BoxLayout):
    value = StringProperty("best")
    values = ListProperty(["best"])

    def __init__(self, label, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(40)
        self.spacing = dp(6)
        self.add_widget(Label(text=label, color=TEXT_LIGHT, size_hint_x=0.3))
        self.spinner = Spinner(text="best", values=self.values, background_color=(0.18, 0.18, 0.18, 1),
                               color=TEXT_LIGHT, size_hint_x=0.7)
        self.spinner.bind(text=self._on_spinner_text)
        self.add_widget(self.spinner)

    def _on_spinner_text(self, instance, text):
        self.value = text

    def on_values(self, *a):
        self.spinner.values = self.values
        if self.value not in self.values:
            self.value = self.values[0]
        self.spinner.text = self.value

    def on_value(self, *a):
        self.spinner.text = self.value


class SaveRow(BoxLayout):
    path = StringProperty("")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(40)
        self.spacing = dp(6)
        self.add_widget(Label(text="Save to", color=TEXT_LIGHT, size_hint_x=0.22))
        self.input = TextInput(multiline=False, text=self.path,
                               background_color=(0.18, 0.18, 0.18, 1),
                               foreground_color=TEXT_LIGHT, font_size="12sp", size_hint_x=0.56)
        self.add_widget(self.input)
        self.browse_btn = Button(text="Browse...", background_color=ACCENT, color=(0, 0, 0, 1),
                                 font_size="12sp", bold=True, size_hint_x=0.22)
        self.add_widget(self.browse_btn)


class ActionRow(BoxLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(48)
        self.spacing = dp(8)
        self.dl_btn = Button(text="Start Download", background_color=(0.17, 0.54, 0.24, 1),
                             color=(1, 1, 1, 1), font_size="14sp", bold=True)
        self.open_btn = Button(text="Open Downloads", background_color=(0.18, 0.18, 0.18, 1),
                               color=ACCENT_SOFT, font_size="13sp")
        self.add_widget(self.dl_btn)
        self.add_widget(self.open_btn)


class ProgressCard(BoxLayout):
    progress = NumericProperty(0.0)
    busy = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.orientation = "vertical"
        self.size_hint_y = None
        self.height = dp(56)
        self.spacing = dp(4)
        top = BoxLayout(size_hint_y=None, height=dp(18))
        top.add_widget(Label(text="Download details", color=ACCENT_SOFT, font_size="13sp", bold=True,
                             size_hint_x=0.6, halign="left"))
        self.status = Label(text="idle", color=TEXT_MUTED, font_size="12sp", halign="right")
        top.add_widget(self.status)
        self.add_widget(top)
        self.bar = ProgressBar(max=1, value=0, size_hint_y=None, height=dp(10))
        self.add_widget(self.bar)

    def on_progress(self, *a):
        self.bar.value = max(0.0, min(1.0, self.progress))
        self.status.text = f"{int(self.progress * 100)}%"
        self.status.color = ACCENT_SOFT if self.progress >= 1.0 else TEXT_MUTED


class LogBox(ScrollView):
    text = StringProperty("")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.box = BoxLayout(orientation="vertical", size_hint_y=None)
        self.box.bind(minimum_height=self.box.setter("height"))
        self.log = Label(text="", color=TEXT_MUTED, font_size="11sp", text_size=(None, None),
                         halign="left", valign="top", size_hint_y=None)
        self.log.bind(texture_size=self.log.setter("size"))
        self.box.add_widget(self.log)
        self.add_widget(self.box)

    def append(self, line):
        self.log.text = (self.log.text + "\n" + line) if self.log.text else line
        self.scroll_y = 0.0


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
class YouTubeDownloaderApp(App):
    title = "YouTube Downloader"

    def build(self):
        if not _is_android():
            Window.size = (420, 820)
        Window.clearcolor = BG_DARK

        self.download_dir = default_download_dir()
        self.busy = False
        self._last_pct = None
        self._last_t = 0.0
        self._cookies_ready = None
        self._cookies_notice = False

        scroll = ScrollView(do_scroll_x=False, do_scroll_y=True)
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6), size_hint_y=None)
        root.bind(minimum_height=root.setter("height"))

        root.add_widget(TitleBar())
        self.url_row = UrlRow()
        root.add_widget(self.url_row)
        root.add_widget(SectionLabel("Mode"))
        self.mode_card = ModeCard()
        root.add_widget(self.mode_card)
        self.queue_row = QueueRow()
        root.add_widget(self.queue_row)
        root.add_widget(SectionLabel("Quality"))
        self.vq = QualityRow("Video")
        self.aq = QualityRow("Audio")
        self.aq.values = ["best", "mp3 (high quality)", "m4a"]
        root.add_widget(self.vq)
        root.add_widget(self.aq)
        root.add_widget(SectionLabel("Save location"))
        self.save_row = SaveRow(path=self.download_dir)
        root.add_widget(self.save_row)
        self.actions = ActionRow()
        root.add_widget(self.actions)
        root.add_widget(SectionLabel("Progress"))
        self.progress = ProgressCard()
        root.add_widget(self.progress)
        self.log_box = LogBox()
        self.log_box.size_hint_y = None
        self.log_box.height = dp(180)
        root.add_widget(self.log_box)

        scroll.add_widget(root)

        self.actions.dl_btn.bind(on_release=self.start_download)
        self.actions.open_btn.bind(on_release=self.open_downloads)
        self.queue_row.fetch_btn.bind(on_release=self.start_fetch)
        self.mode_card.bind(mode=self._on_mode)
        self.save_row.browse_btn.bind(on_release=self.browse_folder)
        self.url_row.clear_btn.bind(on_release=lambda *a: self.url_row.clear())

        self.log_box.append("ready. paste a URL and tap Fetch For Qualities.")
        return scroll

    def _on_mode(self, *a):
        if "playlist" in self.mode_card.mode:
            self.queue_row.input.text = "20"
        else:
            self.queue_row.input.text = "1"

    def browse_folder(self, *a):
        if not _is_android():
            try:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()
                path = filedialog.askdirectory(initialdir=self.download_dir)
                root.destroy()
                if path:
                    self.download_dir = path
                    self.save_row.input.text = path
            except Exception as e:
                self.log_box.append(f"[WARN] folder picker failed: {e}")
            return
        try:
            from android import activity as android_activity
            from android.content import Intent
            from jnius import autoclass
            self._folder_request_code = 4242
            android_activity.bind(on_activity_result=self._on_folder_result)
            intent = Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            activity.startActivityForResult(intent, self._folder_request_code)
        except Exception as e:
            self.log_box.append(f"[WARN] folder picker failed: {e}")

    def _on_folder_result(self, requestCode, resultCode, intent):
        if requestCode != getattr(self, "_folder_request_code", -1):
            return
        try:
            from android import activity as android_activity
            android_activity.unbind(on_activity_result=self._on_folder_result)
        except Exception:
            pass
        if resultCode != -1 or intent is None:
            return
        try:
            from jnius import autoclass
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            uri = intent.getData()
            flags = intent.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
            try:
                activity.getContentResolver().takePersistableUriPermission(uri, flags)
            except Exception:
                pass
            path = self._tree_uri_to_path(str(uri))
            if path:
                self.download_dir = path
                self.save_row.input.text = path
                self.log(f"Save folder set to {path}")
            else:
                self.log(f"Selected folder: {uri}")
        except Exception as e:
            self.log_box.append(f"[WARN] folder picker result failed: {e}")

    @staticmethod
    def _tree_uri_to_path(uri_str):
        try:
            from jnius import autoclass
            Uri = autoclass("android.net.Uri")
            DocumentsContract = autoclass("android.provider.DocumentsContract")
            uri = Uri.parse(uri_str)
            doc_id = DocumentsContract.getTreeDocumentId(uri)
            if ":" not in doc_id:
                return None
            volume, path = doc_id.split(":", 1)
            if volume.lower() == "primary":
                base = "/storage/emulated/0"
            else:
                base = "/storage/" + volume
            if path:
                return base + "/" + path
            return base
        except Exception:
            return None

    def open_downloads(self, *a):
        d = self.save_row.input.text.strip() or self.download_dir
        if _is_android():
            try:
                from jnius import autoclass
                Intent = autoclass("android.content.Intent")
                Uri = autoclass("android.net.Uri")
                File = autoclass("java.io.File")
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                folder = File(d)
                uri = Uri.fromFile(folder)
                intent = Intent(Intent.ACTION_VIEW)
                intent.setDataAndType(uri, "resource/folder")
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                activity.startActivity(intent)
                return
            except Exception as e:
                self.log_box.append(f"[INFO] folder: {d} ({e})")
                return
        try:
            os.startfile(d)
        except Exception:
            self.log_box.append(f"[INFO] folder: {d}")

    @mainthread
    def log(self, msg):
        self.log_box.append(msg)

    def start_fetch(self, *a):
        url = self.url_row.get_text()
        if not url:
            self.log("[ERROR] Please paste a URL first.")
            return
        self._set_busy(True)
        # Re-probe cookies on every action, so closing Chrome mid-session works.
        self._cookies_ready = None
        self.log(f"\nFetching info for: {url}")
        threading.Thread(target=self._fetch_worker, args=(url,), daemon=True).start()

    def _fetch_worker(self, url):
        playlist_mode = "playlist" in self.mode_card.mode
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": not playlist_mode,
            "playlist_items": "1",
            "logger": YtDlpLogger(self),  # Use custom logger to prevent sys.stderr crashes
        }
        try:
            info = self._extract_info(url, opts)
            if info.get("entries") is not None:
                entries = info.get("entries") or []
                if not entries:
                    self.log("[ERROR] Playlist is empty or private.")
                    return
                info = entries[0]
                self.log("Playlist detected - read qualities from its first video.")
            formats = info.get("formats") or []
            heights = sorted({int(f["height"]) for f in formats
                              if f.get("height") and f.get("vcodec") not in (None, "none")}, reverse=True)
            values = ["best"] + [f"{h}p" for h in heights]
            self._apply_qualities(values, heights)
            self.log("[SUCCESS] Qualities fetched.")
        except Exception as e:
            err_msg = traceback.format_exc()
            log_to_file(f"FETCH ERROR:\n{err_msg}")
            self.log(f"[ERROR] Failed to fetch: {e}")
            self.log("Error details saved to downloader_error_log.txt")
        finally:
            self._set_busy(False)

    @mainthread
    def _apply_qualities(self, values, heights):
        self.vq.values = values
        self.vq.value = "best"
        self.aq.values = ["best", "mp3 (high quality)", "m4a"]
        self.aq.value = "best"
        if heights:
            self.log("Available video qualities: " + ", ".join(f"{h}p" for h in heights))

    def start_download(self, *a):
        url = self.url_row.get_text()
        if not url:
            self.log("[ERROR] Please paste a URL first.")
            return
        # Capture values on main thread before starting worker
        mode = self.mode_card.mode
        v_format = self.vq.value
        a_format = self.aq.value
        queue_val = self.queue_row.input.text
        save_path = self.save_row.input.text.strip() or self.download_dir
        self._set_busy(True)
        self.progress.progress = 0.0
        # Reset progress-hook throttle state so the first percent line isn't swallowed.
        self._last_pct = None
        self._last_t = 0.0
        # Re-probe cookies on every action, so closing Chrome mid-session works.
        self._cookies_ready = None
        self.log("\n--- Starting Download ---")
        threading.Thread(target=self._download_worker, args=(url, mode, v_format, a_format, queue_val, save_path), daemon=True).start()

    def _ensure_ffmpeg(self):
        try:
            found = shutil.which("ffmpeg")
            if found:
                return found
        except Exception:
            pass
        if not _is_android():
            return None
        try:
            import glob
            candidates = []
            for pattern in ("/data/*/lib/libffmpeg*.so", "/data/app/*/lib/*/libffmpeg*.so", "/data/user/*/lib/*/libffmpeg*.so"):
                candidates.extend(glob.glob(pattern))
            for src in candidates:
                try:
                    out_dir = os.path.join(self.download_dir, ".bin")
                    os.makedirs(out_dir, exist_ok=True)
                    target = os.path.join(out_dir, "ffmpeg")
                    if not os.path.exists(target):
                        shutil.copyfile(src, target)
                        os.chmod(target, 0o755)
                    return target
                except Exception:
                    continue
        except Exception:
            pass
        return None

    def _download_worker(self, url, mode, v_format, a_format, queue_val, save_path):
        try:

            try:
                limit = max(1, int(queue_val))
            except ValueError:
                limit = 1

            playlist_mode = "playlist" in mode
            audio_mode = "audio" in mode

            out_template = "%(title)s.%(ext)s"
            if playlist_mode:
                out_template = "%(playlist_title)s/%(playlist_index)s - %(title)s.%(ext)s"

            out_dir = save_path
            try:
                os.makedirs(out_dir, exist_ok=True)
            except OSError:
                out_dir = default_download_dir()
                self.log(f"[WARN] Cannot write to chosen folder - using {out_dir}")

            ydl_opts = {
                "outtmpl": os.path.join(out_dir, out_template),
                "progress_hooks": [self._hook],
                "noplaylist": not playlist_mode,
                "ignoreerrors": playlist_mode,
                "retries": 10,
                "fragment_retries": 10,
                "embedthumbnail": True,
                "addmetadata": True,
                "logger": YtDlpLogger(self),  # Use custom logger to prevent sys.stderr crashes
            }
            if playlist_mode:
                ydl_opts["playlist_items"] = f"1-{limit}"

            ffmpeg_bin = self._ensure_ffmpeg()
            if ffmpeg_bin:
                ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_bin)
            elif not shutil.which("ffmpeg"):
                self.log("[WARN] ffmpeg was not found - merging video+audio may fail.")

            if audio_mode:
                if a_format == "m4a":
                    ydl_opts["format"] = "ba[ext=m4a]/ba"
                    codec = "m4a"
                else:
                    ydl_opts["format"] = "ba/bestaudio"
                    codec = "mp3"
                ydl_opts["postprocessors"] = [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": codec,
                    "preferredquality": "0",
                }]
                self.log(f"Audio selector: {ydl_opts['format']} -> {codec}")
            else:
                ydl_opts["format"] = self._video_selector(v_format, a_format)
                ydl_opts["format_sort"] = VIDEO_SORT
                ydl_opts["merge_output_format"] = "mp4"
                self.log(f"Video selector: {ydl_opts['format']}")

                height = "".join(c for c in v_format if c.isdigit())
                if height and int(height) > 1080:
                    self.log("[INFO] YouTube has no H.264 above 1080p - this file uses VP9/AV1, "
                             "which plays in VLC or a browser but not in old Windows players.")

            self._download(url, ydl_opts)
            self.log("\n[SUCCESS] Download process completed!")
            self._set_progress(1.0)
        except Exception as e:
            err_msg = traceback.format_exc()
            log_to_file(f"DOWNLOAD ERROR:\n{err_msg}")
            self.log(f"\n[ERROR] Download failed: {e}")
            self.log("Error details saved to downloader_error_log.txt")
        finally:
            self._set_busy(False)

    def _hook(self, d):
        if d["status"] == "downloading":
            pct = _ANSI_RE.sub("", d.get("_percent_str", "0%")).strip()
            now = time.monotonic()
            if pct == self._last_pct and now - self._last_t < 0.5:
                return
            self._last_pct = pct
            self._last_t = now
            speed = _ANSI_RE.sub("", d.get("_speed_str", "N/A")).strip()
            eta = _ANSI_RE.sub("", d.get("_eta_str", "N/A")).strip()
            self.log(f"Downloading: {pct} | Speed: {speed} | ETA: {eta}")
            try:
                self._set_progress(float(pct.strip("%")) / 100.0)
            except Exception:
                pass
        elif d["status"] == "finished":
            self._last_pct = None
            self.log("\nFinished downloading segment...")
            self.log("Processing/Merging (Please wait)...")

    @mainthread
    def _set_progress(self, value):
        self.progress.progress = value

    @mainthread
    def _set_busy(self, value):
        self.busy = value
        self.actions.dl_btn.text = "Downloading..." if value else "Start Download"
        self.actions.dl_btn.disabled = value
        self.queue_row.fetch_btn.disabled = value
        self.progress.busy = value
        self.progress.status.text = "working..." if value else "idle"

    def _cookies_available(self):
        if self._cookies_ready is None:
            try:
                from yt_dlp.cookies import extract_cookies_from_browser
                extract_cookies_from_browser(BROWSER_COOKIES[0])
                self._cookies_ready = True
            except Exception:
                self._cookies_ready = False
                if not self._cookies_notice:
                    self._cookies_notice = True
                    self.log("[INFO] Browser cookies are unavailable; continuing without them.")
        return self._cookies_ready

    def _cookie_attempts(self):
        return (True, False) if self._cookies_available() else (False,)

    @staticmethod
    def _video_selector(v_format, a_format):
        """Build the yt-dlp selector that mirrors the CLI intent, safely.

        - 'bv*[height<=1080]+ba/b[height<=1080]' never uses an exact match, so a
          missing 1440p/2160p stream no longer falls through to 360p or errors.
        - The 'b[height<=...]' tail is the fallback for videos that only ship
          muxed (video+audio together) formats.
        - The audio alternatives are parenthesised: without the parentheses
          yt-dlp splits 'bv*+ba[ext=m4a]/ba/b' at the top level and can pick the
          audio-only 'ba' stream as if it were the video.
        """
        audio = "(ba[ext=m4a]/ba)" if a_format == "m4a" else "ba"
        height = "".join(ch for ch in v_format if ch.isdigit())
        if not height:
            return f"bv*+{audio}/b"
        return f"bv*[height<={height}]+{audio}/b[height<={height}]"

    def _extract_info(self, url, base_opts):
        last = None
        for use_cookies in self._cookie_attempts():
            opts = dict(base_opts)
            if use_cookies:
                opts["cookiesfrombrowser"] = BROWSER_COOKIES
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    if isinstance(info, dict) and info.get("entries") is not None:
                        entries = [e for e in info["entries"] if e]
                        info["entries"] = entries
                        if entries and not entries[0].get("formats"):
                            target = entries[0].get("webpage_url") or entries[0].get("url")
                            if target:
                                entries[0] = ydl.extract_info(target, download=False)
                    return info
            except Exception as exc:
                last = exc
                if use_cookies and _is_cookie_error(exc):
                    self._cookies_ready = False
                    self.log("[WARN] Chrome cookies could not be read - retrying without cookies.")
                    continue
                raise
        raise last

    def _download(self, url, base_opts):
        last = None
        for use_cookies in self._cookie_attempts():
            opts = dict(base_opts)
            if use_cookies:
                opts["cookiesfrombrowser"] = BROWSER_COOKIES
            
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
                return
            except Exception as exc:
                last = exc
                if use_cookies and _is_cookie_error(exc):
                    self._cookies_ready = False
                    self.log("[WARN] Chrome cookies could not be read - retrying without cookies.")
                    continue
                raise
        raise last


if __name__ == "__main__":
    # Catch any unhandled crashes and write them to the log file
    try:
        YouTubeDownloaderApp().run()
    except Exception as e:
        log_to_file(f"FATAL APP ERROR:\n{traceback.format_exc()}")
        raise