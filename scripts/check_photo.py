"""Try the photo checker on real photos, without starting the website.

Usage (from the project folder, with the virtual environment active):

    python scripts/check_photo.py photo1.jpg photo2.jpg
    python scripts/check_photo.py --save photo1.jpg      # also saves the compressed result to look at

With --save the compressed picture and its thumbnail are written to instance/photo_check/.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.services.image_processing import ImageRejected, process_upload  # noqa: E402


def main(arguments):
    save = "--save" in arguments
    paths = [Path(argument) for argument in arguments if argument != "--save"]
    if not paths:
        print(__doc__)
        return 1

    output = PROJECT_ROOT / "instance" / "photo_check"
    for path in paths:
        try:
            original = path.read_bytes()
        except OSError:
            print(f"CANNOT READ  {path}")
            continue
        try:
            result = process_upload(original)
        except ImageRejected as error:
            print(f"REFUSED   {path.name}: {error.message}")
            continue

        print(
            f"ACCEPTED  {path.name}: {len(original) // 1024} KB -> {len(result.data) // 1024} KB, "
            f"{result.width}x{result.height}, sharpness {result.sharpness}, "
            f"brightness {result.brightness}, fingerprint {result.perceptual_hash}"
        )
        if save:
            output.mkdir(parents=True, exist_ok=True)
            (output / f"{path.stem}-checked.jpg").write_bytes(result.data)
            (output / f"{path.stem}-thumbnail.jpg").write_bytes(result.thumbnail)
    if save:
        print(f"Saved results in {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))