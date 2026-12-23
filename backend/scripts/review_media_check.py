"""See exactly what the reviewer will see.

    python -m scripts.review_media_check path/to/work.png path/to/deck.pdf

Writes the prepared JPEGs to ./var/review_preview/ and prints the warnings and
problems. Needs no database and no Ollama.
"""

import mimetypes
import sys
from pathlib import Path

from app.services.review.media import prepare_files
from scripts._common import collect_files, ensure_config


def main(paths: list[str]) -> int:
    ensure_config()
    files = []
    for path in collect_files(paths):
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        files.append((path.name, ctype, path.read_bytes()))

    media = prepare_files(files)
    out = Path("var/review_preview")
    out.mkdir(parents=True, exist_ok=True)

    for i, image in enumerate(media.images, 1):
        target = out / f"{i:02d}_{Path(image.source).stem}{'_p' + str(image.page) if image.page else ''}.jpg"
        target.write_bytes(image.jpeg)
        print(f"{image.label}: {image.width}x{image.height}, {len(image.jpeg) // 1024} KB, "
              f"{len(image.text)} chars of PDF text -> {target}")
    for w in media.warnings:
        print("warning:", w)
    for p in media.problems:
        print("problem:", p)
    print("assessable:", media.assessable, "" if media.assessable else f"({media.reason})")
    return 0 if media.assessable else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1:]))
