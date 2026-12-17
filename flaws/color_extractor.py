import os
import colorsys

from PIL import Image, UnidentifiedImageError

from net import MAX_IMAGE_BYTES

# Images here come from third-party sites. Only the common web formats are
# decoded, and anything bigger than about 5000 x 5000 is refused before
# decoding, so a crafted file can't reach the rarer decoders or fill memory.
ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP", "GIF"]
MAX_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS

DEFAULT_COLORS = ("#6366F1", "#A855F7")


def extract_dominant_color(image_path: str) -> tuple[str, str]:
    """
    Extract the dominant non-white/non-black color from an image.
    Returns (primary_hex, secondary_hex).
    """
    try:
        if os.path.getsize(image_path) > MAX_IMAGE_BYTES:
            print(f"   ⚠️  Image skipped, file too large: {image_path}")
            return DEFAULT_COLORS
        with Image.open(image_path, formats=ALLOWED_FORMATS) as src:
            if src.width * src.height > MAX_PIXELS:
                print(f"   ⚠️  Image skipped, {src.width}x{src.height} is too large: {image_path}")
                return DEFAULT_COLORS
            img = src.convert("RGB").resize((80, 80))
        pixels = list(img.get_flattened_data())

        # Filter out near-white, near-black, and near-grey pixels
        filtered = []
        for r, g, b in pixels:
            brightness = (r * 299 + g * 587 + b * 114) / 1000
            saturation = _saturation(r, g, b)
            if 30 < brightness < 220 and saturation > 0.15:
                filtered.append((r, g, b))

        if not filtered:
            return DEFAULT_COLORS

        # Cluster into 2 dominant colors by averaging
        filtered.sort(key=lambda p: colorsys.rgb_to_hsv(p[0]/255, p[1]/255, p[2]/255)[0])
        mid = len(filtered) // 2
        c1 = _avg_color(filtered[:mid] or filtered)
        c2 = _avg_color(filtered[mid:] or filtered)

        # Pick the more saturated one as primary
        if _saturation(*c1) >= _saturation(*c2):
            return _to_hex(c1), _to_hex(c2)
        return _to_hex(c2), _to_hex(c1)

    except (UnidentifiedImageError, Image.DecompressionBombError) as e:
        print(f"   ⚠️  Image skipped: {e}")
        return DEFAULT_COLORS
    except Exception as e:
        print(f"   ⚠️  Color extraction failed: {e}")
        return DEFAULT_COLORS


def _saturation(r: int, g: int, b: int) -> float:
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return s


def _avg_color(pixels: list) -> tuple[int, int, int]:
    n = len(pixels)
    return (
        sum(p[0] for p in pixels) // n,
        sum(p[1] for p in pixels) // n,
        sum(p[2] for p in pixels) // n,
    )


def _to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)
