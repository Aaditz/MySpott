"""Tests for checking and preparing uploaded photos (no database needed).

The test pictures are drawn in the tests themselves: a "room" made of rectangles on a wall.
"""

import io
import random
import re

import pytest
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from app.services import image_processing as processing
from app.services import image_rules as rules
from app.services.image_processing import ImageRejected, process_upload


def scene(width=1200, height=900, seed=1, contrast=1.0):
    """A made-up sharp photo of a room: a wall with furniture-like rectangles."""
    rng = random.Random(seed)
    picture = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(picture)
    for y in range(height):
        tone = int(150 + 40 * y / height)
        draw.line([(0, y), (width, y)], fill=(tone, tone - 10, tone - 25))
    for _ in range(40):
        x, y = rng.randrange(0, width - 150), rng.randrange(0, height - 150)
        w, h = rng.randrange(60, 300), rng.randrange(60, 300)
        shift = int((rng.randrange(30, 230) - 128) * contrast)
        colour = tuple(max(0, min(255, 150 + shift + rng.randrange(-15, 15))) for _ in range(3))
        draw.rectangle([x, y, x + w, y + h], fill=colour)
    return picture


def to_bytes(picture, image_format="JPEG", **options):
    buffer = io.BytesIO()
    picture.save(buffer, image_format, **options)
    return buffer.getvalue()


def decode(data):
    picture = Image.open(io.BytesIO(data))
    picture.load()
    return picture


def refused_with(data, words):
    with pytest.raises(ImageRejected) as error:
        process_upload(data)
    assert words in error.value.message, error.value.message


# ------------------------------------------------------------------ accepted photos

def test_a_sharp_photo_is_accepted_and_compressed():
    result = process_upload(to_bytes(scene(), quality=95))

    assert result.mime_type == "image/jpeg"
    assert decode(result.data).format == "JPEG"
    assert len(result.data) <= processing.TARGET_MAX_BYTES
    assert (result.width, result.height) == (1200, 900)
    assert re.fullmatch(r"[0-9a-f]{16}", result.perceptual_hash)
    assert result.sharpness >= processing.MIN_SHARPNESS


def test_a_big_photo_is_shrunk_to_1600_pixels_keeping_its_shape():
    result = process_upload(to_bytes(scene(3200, 2400), quality=90))

    assert (result.width, result.height) == (1600, 1200)
    assert decode(result.data).size == (1600, 1200)


def test_png_and_webp_photos_are_accepted_and_come_out_as_jpeg():
    for image_format in ("PNG", "WEBP"):
        result = process_upload(to_bytes(scene(), image_format))
        assert decode(result.data).format == "JPEG", image_format
        assert result.mime_type == "image/jpeg"


def test_a_picture_with_transparency_is_flattened_onto_white():
    picture = scene().convert("RGBA")
    transparency = Image.new("L", picture.size, 255)  # 255 means fully visible
    transparency.paste(0, (0, 0, 100, 100))  # a see-through corner
    picture.putalpha(transparency)

    result = process_upload(to_bytes(picture, "PNG"))

    stored = decode(result.data)
    assert stored.mode == "RGB"
    assert min(stored.getpixel((10, 10))) > 240  # the see-through corner is white


def test_a_dull_room_that_is_sharp_is_not_called_blurry():
    result = process_upload(to_bytes(scene(contrast=0.25), quality=95))

    assert result.sharpness >= processing.MIN_SHARPNESS


def test_a_slightly_soft_photo_is_still_accepted():
    process_upload(to_bytes(scene().filter(ImageFilter.GaussianBlur(1.5)), quality=95))


def test_the_same_input_always_gives_the_same_result():
    data = to_bytes(scene(), quality=95)

    assert process_upload(data) == process_upload(data)


def test_the_thumbnail_is_a_small_jpeg():
    result = process_upload(to_bytes(scene(1600, 1200), quality=95))

    thumbnail = decode(result.thumbnail)
    assert thumbnail.format == "JPEG"
    assert max(thumbnail.size) == processing.THUMBNAIL_LONG_SIDE
    assert len(result.thumbnail) < len(result.data)


# ------------------------------------------------------------ privacy and rotation

def test_location_and_camera_details_are_removed():
    exif = Image.Exif()
    exif[0x010F] = "TestCamera Inc."  # who made the camera
    exif[0x0132] = "2026:01:01 10:00:00"  # when the picture was taken
    original = to_bytes(scene(), quality=95, exif=exif)
    assert len(Image.open(io.BytesIO(original)).getexif()) > 0  # the test picture really has details

    result = process_upload(original)

    stored = decode(result.data)
    assert len(stored.getexif()) == 0
    assert "exif" not in stored.info
    assert b"TestCamera" not in result.data and b"TestCamera" not in result.thumbnail


def test_the_way_the_camera_was_held_is_respected():
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn this picture a quarter turn when showing it"
    original = to_bytes(scene(1200, 900), quality=95, exif=exif)

    result = process_upload(original)

    assert (result.width, result.height) == (900, 1200)
    assert decode(result.data).size == (900, 1200)


# ------------------------------------------------------------------- refused photos

def test_a_blurry_photo_is_refused():
    refused_with(to_bytes(scene().filter(ImageFilter.GaussianBlur(4)), quality=95), "blurry")


def test_a_dull_blurry_photo_is_refused_too():
    refused_with(to_bytes(scene(contrast=0.25).filter(ImageFilter.GaussianBlur(3)), quality=95), "blurry")


def test_a_dark_photo_is_refused():
    refused_with(to_bytes(ImageEnhance.Brightness(scene()).enhance(0.15), quality=95), "too dark")


def test_a_blank_picture_is_refused():
    refused_with(to_bytes(Image.new("RGB", (1200, 900), (200, 200, 200)), quality=95), "blank")


def test_a_photo_that_is_too_small_is_refused_and_the_message_says_how_big_it_must_be():
    refused_with(to_bytes(scene(400, 300), quality=95), "too small")
    refused_with(to_bytes(scene(400, 300), quality=95), "800 x 600")
    refused_with(to_bytes(scene(2000, 300), quality=95), "too small")  # a thin strip


def test_files_that_are_not_pictures_are_refused():
    for data in [
        b"hello, this is just text",
        b"%PDF-1.4 fake document",
        b"<script>alert(1)</script>",
        bytes(range(256)) * 40,
        b"\xff\xd8\xff\xe0" + b"not really a jpeg" * 50,
    ]:
        refused_with(data, "not a valid picture")


def test_a_cut_off_picture_is_refused():
    complete = to_bytes(scene(), quality=95)

    with pytest.raises(ImageRejected):
        process_upload(complete[: len(complete) // 2])


def test_other_picture_types_are_refused():
    refused_with(to_bytes(scene(), "GIF"), "JPEG, PNG or WebP")
    refused_with(to_bytes(scene(), "BMP"), "JPEG, PNG or WebP")


def test_a_huge_file_is_refused_before_it_is_even_opened():
    refused_with(b"x" * (rules.MAX_UPLOAD_BYTES + 1), "too large")


def test_an_empty_upload_is_refused():
    for data in [b"", None]:
        refused_with(data, "empty")


def test_a_picture_with_far_too_many_pixels_is_refused():
    huge = Image.new("1", (8000, 8000))  # 64 million pixels, but it compresses to almost nothing
    data = to_bytes(huge, "PNG")
    assert len(data) < rules.MAX_UPLOAD_BYTES

    refused_with(data, "too many pixels")


# -------------------------------------------------------------------- fingerprints

def test_the_same_photo_keeps_its_fingerprint_after_resizing_and_recompressing():
    original = scene(seed=7)
    first = process_upload(to_bytes(original, quality=95))
    smaller = process_upload(to_bytes(original.resize((1000, 750)), quality=70))
    brighter = process_upload(to_bytes(ImageEnhance.Brightness(original).enhance(1.2), quality=90))

    assert processing.looks_like_the_same_photo(first.perceptual_hash, smaller.perceptual_hash)
    assert processing.looks_like_the_same_photo(first.perceptual_hash, brighter.perceptual_hash)


def test_different_photos_get_different_fingerprints():
    hashes = [process_upload(to_bytes(scene(seed=seed), quality=95)).perceptual_hash for seed in range(1, 7)]

    for index, first in enumerate(hashes):
        for second in hashes[index + 1 :]:
            assert not processing.looks_like_the_same_photo(first, second)


def test_the_distance_between_fingerprints_counts_the_different_bits():
    assert processing.hamming_distance("0000000000000000", "0000000000000000") == 0
    assert processing.hamming_distance("0000000000000000", "000000000000000f") == 4
    assert processing.hamming_distance("0000000000000000", "ffffffffffffffff") == 64
    assert processing.looks_like_the_same_photo("0000000000000000", "000000000000000f") is True
    assert processing.looks_like_the_same_photo("0000000000000000", "00000000000000ff") is False