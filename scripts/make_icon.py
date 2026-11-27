"""Generate the YouTube Downloader app icon and platform asset sets.

Run from the repository root:
    python scripts/make_icon.py

Outputs:
    assets/icon.png                     1024x1024 master
    assets/icon.ico                     multi-size Windows icon
    android/app/src/main/res/mipmap-*/  Android launcher icons
    android/app/src/main/res/values/    adaptive icon colors
    android/app/src/main/res/mipmap-anydpi-v26/ adaptive icon XML
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ANDROID_RES = ROOT / "android" / "app" / "src" / "main" / "res"

BASE = 1024          # logical design size
SUPERSAMPLE = 4      # render large, then downscale for smooth edges
S = BASE * SUPERSAMPLE

# Palette (matches the app's dark + red/orange theme)
BG_TOP = (36, 36, 36)
BG_BOTTOM = (10, 10, 10)
ORANGE_TOP = (255, 150, 96)
ORANGE_BOTTOM = (226, 52, 16)
DARK = (16, 16, 16)


def k(v: float) -> int:
    """Scale a logical coordinate to the supersampled canvas."""
    return int(round(v * SUPERSAMPLE))


def vertical_gradient(size, top, bottom):
    img = Image.new("RGB", size)
    draw = ImageDraw.Draw(img)
    h = size[1]
    for y in range(h):
        t = y / max(1, h - 1)
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (size[0], y)], fill=color)
    return img


def render_master() -> Image.Image:
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # --- Rounded dark tile -------------------------------------------------
    tile_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(tile_mask).rounded_rectangle(
        [0, 0, S - 1, S - 1], radius=k(230), fill=255
    )
    tile = vertical_gradient((S, S), BG_TOP, BG_BOTTOM).convert("RGBA")
    canvas.paste(tile, (0, 0), tile_mask)

    # --- Orange circle -----------------------------------------------------
    circle_mask = Image.new("L", (S, S), 0)
    cd = ImageDraw.Draw(circle_mask)
    cx, cy, cr = 470, 470, 300
    cd.ellipse([k(cx - cr), k(cy - cr), k(cx + cr), k(cy + cr)], fill=255)

    orange = vertical_gradient((S, S), ORANGE_TOP, ORANGE_BOTTOM).convert("RGBA")
    canvas.paste(orange, (0, 0), circle_mask)

    # --- Play triangle (dark, centered in the circle) ----------------------
    draw = ImageDraw.Draw(canvas)
    draw.polygon(
        [(k(383), k(338)), (k(383), k(602)), (k(617), k(470))],
        fill=DARK,
    )

    # --- Download badge (bottom-right) ------------------------------------
    bx, by, br = 772, 772, 168
    # background-colored ring so the badge separates from the circle
    draw.ellipse(
        [k(bx - br - 26), k(by - br - 26), k(bx + br + 26), k(by + br + 26)],
        fill=BG_BOTTOM,
    )
    draw.ellipse(
        [k(bx - br), k(by - br), k(bx + br), k(by + br)],
        fill=DARK,
        outline=ORANGE_TOP,
        width=k(16),
    )
    # down arrow inside the badge
    draw.rounded_rectangle(
        [k(bx - 18), k(by - 88), k(bx + 18), k(by + 24)],
        radius=k(18),
        fill=ORANGE_TOP,
    )
    draw.polygon(
        [
            (k(bx - 62), k(by + 6)),
            (k(bx + 62), k(by + 6)),
            (k(bx), k(by + 84)),
        ],
        fill=ORANGE_TOP,
    )

    return canvas.resize((BASE, BASE), Image.LANCZOS)


def write_android(master: Image.Image) -> None:
    densities = {
        "mdpi": 48,
        "hdpi": 72,
        "xhdpi": 96,
        "xxhdpi": 144,
        "xxxhdpi": 192,
    }

    # Legacy launcher icons
    for name, size in densities.items():
        out_dir = ANDROID_RES / f"mipmap-{name}"
        out_dir.mkdir(parents=True, exist_ok=True)
        icon = master.resize((size, size), Image.LANCZOS)
        icon.save(out_dir / "ic_launcher.png")
        # Round variant: same artwork, circular crop
        round_icon = icon.copy()
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
        round_icon.putalpha(mask)
        round_icon.save(out_dir / "ic_launcher_round.png")

    # Adaptive icon foreground (108dp canvas, artwork inside 72dp safe zone)
    for name, size in densities.items():
        out_dir = ANDROID_RES / f"mipmap-{name}"
        canvas_size = int(size * 108 / 48)
        fg = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
        inner = int(canvas_size * 0.62)
        art = master.resize((inner, inner), Image.LANCZOS)
        offset = (canvas_size - inner) // 2
        fg.paste(art, (offset, offset), art)
        fg.save(out_dir / "ic_launcher_foreground.png")

    # Adaptive icon XML
    anydpi = ANDROID_RES / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    adaptive = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background" />
    <foreground android:drawable="@mipmap/ic_launcher_foreground" />
</adaptive-icon>
"""
    (anydpi / "ic_launcher.xml").write_text(adaptive, encoding="utf-8")
    (anydpi / "ic_launcher_round.xml").write_text(adaptive, encoding="utf-8")

    # Background color resource
    values = ANDROID_RES / "values"
    values.mkdir(parents=True, exist_ok=True)
    (values / "ic_launcher_background.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="ic_launcher_background">#0A0A0A</color>
</resources>
""",
        encoding="utf-8",
    )


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = render_master()

    master.save(ASSETS / "icon.png")
    master.resize((256, 256), Image.LANCZOS).save(ASSETS / "icon-256.png")

    master.save(
        ASSETS / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    write_android(master)

    print("Wrote:", ASSETS / "icon.png")
    print("Wrote:", ASSETS / "icon.ico")
    print("Wrote Android icons under:", ANDROID_RES)


if __name__ == "__main__":
    main()
