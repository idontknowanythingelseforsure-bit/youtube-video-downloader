import os

p = r"I:\Projects\youtube video downloder rust\android\main.py"
s = open(p, encoding="utf-8").read()

# 1. default_download_dir
old = '''def default_download_dir():
    profile = os.environ.get("USERPROFILE")
    if profile:
        d = os.path.join(profile, "Downloads", "YouTube Downloader")
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            pass
    return os.getcwd()
'''
new = '''def _is_android():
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
'''
assert old in s, "default_download_dir not found"
s = s.replace(old, new)

# 2. paste clipboard
old = '''    def _paste_from_clipboard(self, *a):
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
'''
new = '''    def _paste_from_clipboard(self, *a):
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
'''
assert old in s, "paste not found"
s = s.replace(old, new)

# 3. browse_folder
old = '''    def browse_folder(self, *a):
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
'''
new = '''    def browse_folder(self, *a):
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
'''
assert old in s, "browse_folder not found"
s = s.replace(old, new)

# 4. open_downloads
old = '''    def open_downloads(self, *a):
        d = self.save_row.input.text.strip() or self.download_dir
        try:
            os.startfile(d)
        except Exception:
            self.log_box.append(f"[INFO] folder: {d}")
'''
new = '''    def open_downloads(self, *a):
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
'''
assert old in s, "open_downloads not found"
s = s.replace(old, new)

# 5. ffmpeg handling in _download_worker
old = '''            if not shutil.which("ffmpeg"):
                self.log("[WARN] ffmpeg was not found in PATH - merging video+audio will fail.")
'''
new = '''            ffmpeg_bin = self._ensure_ffmpeg()
            if ffmpeg_bin:
                ydl_opts["ffmpeg_location"] = os.path.dirname(ffmpeg_bin)
            elif not shutil.which("ffmpeg"):
                self.log("[WARN] ffmpeg was not found - merging video+audio may fail.")
'''
assert old in s, "ffmpeg warn not found"
s = s.replace(old, new)

helper = '''    def _ensure_ffmpeg(self):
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

'''
anchor = "    def _download_worker(self, url, mode, v_format, a_format, queue_val, save_path):\n"
assert anchor in s, "download worker anchor not found"
s = s.replace(anchor, helper + anchor, 1)

open(p, "w", encoding="utf-8").write(s)
print("patched android/main.py")