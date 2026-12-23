"""Create EMPS app icons from static/logo.png"""
import os
from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
LOGO_PATH = os.path.join(STATIC_DIR, "logo.png")


def make_square_icon(img, size, bg_color=(255, 255, 255, 255), padding_ratio=0.12):
    """Fit logo onto a square canvas with padding so it looks like a clean app icon."""
    img = img.convert("RGBA")
    canvas = Image.new("RGBA", (size, size), bg_color)

    pad = int(size * padding_ratio)
    target = size - 2 * pad

    # Preserve aspect ratio
    ratio = min(target / img.width, target / img.height)
    new_w = max(1, int(img.width * ratio))
    new_h = max(1, int(img.height * ratio))
    resized = img.resize((new_w, new_h), Image.LANCZOS)

    x = (size - new_w) // 2
    y = (size - new_h) // 2
    canvas.paste(resized, (x, y), resized)
    return canvas


if __name__ == "__main__":
    if not os.path.exists(LOGO_PATH):
        raise SystemExit(f"Logo not found: {LOGO_PATH}")

    logo = Image.open(LOGO_PATH)

    # 512x512 (Play Store / splash / large icon)
    icon512 = make_square_icon(logo, 512, bg_color=(255, 255, 255, 255))
    icon512.save(os.path.join(STATIC_DIR, "icon-512.png"))

    # 192x192 (Home screen icon)
    icon192 = make_square_icon(logo, 192, bg_color=(255, 255, 255, 255))
    icon192.save(os.path.join(STATIC_DIR, "icon-192.png"))

    # 180x180 (iPhone apple-touch-icon)
    icon180 = make_square_icon(logo, 180, bg_color=(255, 255, 255, 255))
    icon180.save(os.path.join(STATIC_DIR, "apple-touch-icon.png"))

    # Favicon
    icon64 = make_square_icon(logo, 64, bg_color=(255, 255, 255, 255))
    icon64.save(os.path.join(STATIC_DIR, "favicon.png"))

    print("School logo icons created successfully:")
    print(" - static/icon-192.png")
    print(" - static/icon-512.png")
    print(" - static/apple-touch-icon.png")
    print(" - static/favicon.png")