"""Checks an uploaded photo and prepares it for storage.

Given the bytes of an uploaded file, process_upload() either returns the compressed picture, a
small thumbnail and a fingerprint, or raises ImageRejected with a message that is safe to show to
the owner. It never trusts the file name or the type the browser claimed: it looks at the bytes.

Pure Python with Pillow: nothing here needs the database or the web framework.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

from app.services import image_rules as rules

# What we accept
MIN_SHORT_SIDE = 600  # pixels
MIN_LONG_SIDE = 800
MAX_PIXELS = 50_000_000  # protects the server from huge "decompression bomb" pictures

# What we store
STORED_LONG_SIDE = 1600
TARGET_MAX_BYTES = 500_000
JPEG_QUALITIES = (85, 80, 75, 70, 65, 60)
THUMBNAIL_LONG_SIDE = 400
THUMBNAIL_QUALITY = 75

# Quality checks, measured on a 640-pixel version of the picture
ANALYSIS_LONG_SIDE = 640
MIN_BRIGHTNESS = 45  # average brightness, 0 (black) to 255 (white)
MIN_CONTRAST = 8  # spread of brightness: a plain picture has almost none

# Sharpness: how much weaker do the edges get when the picture is blurred a little more?
# A sharp photo loses a lot (about half); a photo that is already blurry loses almost nothing.
ANALYSIS_BLUR = 1.5
MIN_SHARPNESS = 1.45  # the ratio must be at least this
MIN_EDGE_STRENGTH = 6  # and the strongest edges must reach this (0 to 255)

# Two pictures whose fingerprints differ in this many bits or fewer look like the same photo
DUPLICATE_DISTANCE = 4

_FORMATS = {"JPEG", "PNG", "WEBP"}


class ImageRejected(Exception):
    """The photo cannot be used. The message is safe to show to the owner."""

    def __init__(self, message):
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes  # the compressed picture (always a JPEG)
    thumbnail: bytes  # the small version (also a JPEG)
    mime_type: str
    width: int
    height: int
    perceptual_hash: str  # 16 hex characters: how the picture looks
    sharpness: float  # about 2 for a sharp photo, close to 1 for a blurry one
    brightness: float


# ------------------------------------------------------------------ small measurements

def _gradient_strength(gray):
    """How strong the strongest edges are (the level reached by the sharpest 0.5% of pixels)."""
    width, height = gray.size
    base = gray.crop((0, 0, width - 1, height - 1))
    right = gray.crop((1, 0, width, height - 1))
    down = gray.crop((0, 1, width - 1, height))
    strongest = ImageChops.lighter(ImageChops.difference(base, right), ImageChops.difference(base, down))
    histogram = strongest.histogram()
    wanted = sum(histogram) * 0.995
    running = 0
    for level, count in enumerate(histogram):
        running += count
        if running >= wanted:
            return float(level)
    return 255.0


def _sharpness(gray):
    """Returns (edge strength, sharpness ratio) for a grey picture."""
    strength = _gradient_strength(gray)
    softened = _gradient_strength(gray.filter(ImageFilter.GaussianBlur(ANALYSIS_BLUR)))
    return strength, strength / max(softened, 1.0)


def perceptual_hash(image):
    """A 64-bit fingerprint (16 hex characters) of how a picture looks.

    It compares each pixel with its right-hand neighbour on a tiny 9x8 grey version, so the
    same photo gets the same fingerprint after resizing, recompressing or small brightness changes.
    """
    tiny = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(tiny.getdata())
    bits = 0
    for row in range(8):
        for column in range(8):
            bits = (bits << 1) | (1 if pixels[row * 9 + column] > pixels[row * 9 + column + 1] else 0)
    return f"{bits:016x}"


def hamming_distance(hash_a, hash_b):
    """How many of the 64 bits differ between two fingerprints."""
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count("1")


def looks_like_the_same_photo(hash_a, hash_b):
    return hamming_distance(hash_a, hash_b) <= DUPLICATE_DISTANCE


# ----------------------------------------------------------------------- the pipeline

def _open_and_check(data):
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ImageRejected("The file is empty. Please choose a photo.")
    if len(data) > rules.MAX_UPLOAD_BYTES:
        raise ImageRejected(
            f"The photo is too large. Please use one under {rules.MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
        )

    try:
        image = Image.open(io.BytesIO(data))  # only reads the header here, not the whole picture
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ImageRejected("That file is not a valid picture. Please upload a JPEG, PNG or WebP photo.") from None

    if image.format not in _FORMATS:
        raise ImageRejected("Please upload a JPEG, PNG or WebP photo.")
    if getattr(image, "is_animated", False):
        raise ImageRejected("Animated pictures are not accepted. Please upload a normal photo.")

    width, height = image.size
    if width * height > MAX_PIXELS:
        raise ImageRejected("That picture has too many pixels. Please upload a smaller version of the photo.")
    if min(width, height) < MIN_SHORT_SIDE or max(width, height) < MIN_LONG_SIDE:
        raise ImageRejected(
            f"The photo is too small ({width} x {height}). It must be at least {MIN_LONG_SIDE} x {MIN_SHORT_SIDE} pixels."
        )

    try:
        image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ImageRejected("That picture is damaged and cannot be read. Please upload it again.") from None
    return image


def _to_rgb(image):
    """Respect the way the camera was held, and flatten transparency onto white."""
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        return flat
    return image.convert("RGB")


def _encode_jpeg(image, quality):
    buffer = io.BytesIO()
    # No metadata is passed on: location, camera and date details are all dropped.
    image.save(buffer, "JPEG", quality=quality, optimize=True, progressive=True)
    return buffer.getvalue()


def _smaller_copy(image, long_side):
    copy = image.copy()
    copy.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
    return copy


def process_upload(data):
    """Check an uploaded photo and return it ready for storage, or raise ImageRejected."""
    picture = _to_rgb(_open_and_check(data))

    analysis = _smaller_copy(picture, ANALYSIS_LONG_SIDE).convert("L")
    stats = ImageStat.Stat(analysis)
    brightness, contrast = stats.mean[0], stats.stddev[0]
    if brightness < MIN_BRIGHTNESS:
        raise ImageRejected("The photo is too dark. Please turn on the lights or use daylight and try again.")
    if contrast < MIN_CONTRAST:
        raise ImageRejected("The photo looks blank or covered. Please take a clear photo of the room.")
    edge_strength, sharpness = _sharpness(analysis)
    if edge_strength < MIN_EDGE_STRENGTH or sharpness < MIN_SHARPNESS:
        raise ImageRejected("The photo is blurry. Please hold the phone steady and take it again.")

    stored = _smaller_copy(picture, STORED_LONG_SIDE)
    encoded = b""
    for quality in JPEG_QUALITIES:
        encoded = _encode_jpeg(stored, quality)
        if len(encoded) <= TARGET_MAX_BYTES:
            break

    thumbnail = _encode_jpeg(_smaller_copy(picture, THUMBNAIL_LONG_SIDE), THUMBNAIL_QUALITY)

    return ProcessedImage(
        data=encoded,
        thumbnail=thumbnail,
        mime_type="image/jpeg",
        width=stored.width,
        height=stored.height,
        perceptual_hash=perceptual_hash(picture),
        sharpness=round(sharpness, 2),
        brightness=round(brightness, 1),
    )