"""Turn stored submissions into images a vision model can actually read.

Nothing here talks to a model. It decides what the reviewer will *see*:
flattened, rotated, resized JPEGs, PDF pages rendered to images, and the text
embedded in PDFs. It also catches files that can't be judged (blank, tiny,
corrupt, locked) so the pipeline can say "not assessable" instead of scoring noise.
"""

from __future__ import annotations

import base64
import io
import logging
from dataclasses import dataclass, field
from typing import Iterable, Protocol

from PIL import Image, ImageOps, ImageStat

from app.core.config import settings
from app.services.storage import read_bytes_for_url

log = logging.getLogger("cbr.review.media")

PDF_TEXT_LIMIT_PER_PAGE = 2000


@dataclass
class PreparedImage:
    source: str               # original filename
    page: int | None          # 1-based PDF page, None for plain images
    width: int
    height: int
    jpeg: bytes
    text: str = ""            # text embedded in the PDF page, if any

    @property
    def b64(self) -> str:
        return base64.b64encode(self.jpeg).decode("ascii")

    @property
    def label(self) -> str:
        return f"{self.source} (page {self.page})" if self.page else self.source


@dataclass
class PreparedMedia:
    images: list[PreparedImage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)   # shown to the user, non-fatal
    problems: list[str] = field(default_factory=list)   # per-file reasons a file was unusable

    @property
    def assessable(self) -> bool:
        return bool(self.images)

    @property
    def reason(self) -> str | None:
        """Why nothing could be assessed, in words the user can act on."""
        if self.images:
            return None
        return " ".join(self.problems) or "There was nothing to review in the submitted files."


class SubmissionLike(Protocol):
    filename: str
    content_type: str
    url: str


# --- helpers ---------------------------------------------------------------


def _looks_blank(img: Image.Image) -> bool:
    """A near-uniform image has almost no variation across any channel."""
    thumb = img.convert("L").resize((64, 64))
    lo, hi = thumb.getextrema()
    return (hi - lo) < 6 and ImageStat.Stat(thumb).stddev[0] < 2.0


def _to_rgb(img: Image.Image) -> Image.Image:
    """Flatten transparency onto white, normalise colour modes (CMYK, palette, grey)."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return img.convert("RGB")


def _encode(img: Image.Image) -> tuple[bytes, int, int]:
    edge = settings.review_image_max_edge
    if max(img.size) > edge:
        img = img.copy()
        img.thumbnail((edge, edge), Image.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=settings.review_jpeg_quality, optimize=True)
    return buffer.getvalue(), img.width, img.height


def _pick_pages(total: int, cap: int) -> list[int]:
    """Evenly spaced page indices, always including the first and last page."""
    if total <= cap:
        return list(range(total))
    if cap <= 1:
        return [0]
    step = (total - 1) / (cap - 1)
    return sorted({round(i * step) for i in range(cap)})


# --- single files ----------------------------------------------------------


def _prepare_image(name: str, data: bytes, media: PreparedMedia) -> None:
    previous = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = settings.review_max_pixels
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.load()
            img = ImageOps.exif_transpose(raw)
            had_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
            img = _to_rgb(img)
    except Image.DecompressionBombError:
        media.problems.append(f"{name} is too large to process safely.")
        return
    except Exception as exc:  # corrupt or unsupported
        log.warning("Could not open image %s: %s", name, exc)
        media.problems.append(f"{name} couldn't be opened as an image.")
        return
    finally:
        Image.MAX_IMAGE_PIXELS = previous

    if min(img.size) < settings.review_min_edge:
        media.problems.append(f"{name} is too small to review ({img.width}×{img.height}px).")
        return
    if _looks_blank(img):
        media.problems.append(f"{name} looks blank.")
        return
    if had_alpha:
        media.warnings.append(f"{name} has transparency; it was flattened onto white for review.")

    jpeg, w, h = _encode(img)
    media.images.append(PreparedImage(source=name, page=None, width=w, height=h, jpeg=jpeg))


def _prepare_pdf(name: str, data: bytes, media: PreparedMedia, budget: int) -> None:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        media.problems.append("PDF review isn't available on this server (PyMuPDF isn't installed).")
        return

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        log.warning("Could not open PDF %s: %s", name, exc)
        media.problems.append(f"{name} couldn't be opened as a PDF.")
        return

    try:
        if doc.needs_pass:
            media.problems.append(f"{name} is password-protected.")
            return
        total = doc.page_count
        if total == 0:
            media.problems.append(f"{name} has no pages.")
            return

        cap = max(1, min(settings.review_pdf_max_pages, budget))
        indices = _pick_pages(total, cap)
        if len(indices) < total:
            media.warnings.append(
                f"{name} has {total} pages; {len(indices)} evenly spaced pages (including first and last) were reviewed."
            )

        added = 0
        for index in indices:
            page = doc[index]
            longest = max(page.rect.width, page.rect.height) or 1.0
            zoom = min(settings.review_pdf_dpi / 72.0, settings.review_image_max_edge / longest)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if min(img.size) < settings.review_min_edge or _looks_blank(img):
                continue
            jpeg, w, h = _encode(img)
            text = (page.get_text("text") or "").strip()[:PDF_TEXT_LIMIT_PER_PAGE]
            media.images.append(PreparedImage(source=name, page=index + 1, width=w, height=h, jpeg=jpeg, text=text))
            added += 1
        if added == 0:
            media.problems.append(f"Every page of {name} looked blank or too small to review.")
    finally:
        doc.close()


# --- entry points ----------------------------------------------------------


def prepare_files(files: Iterable[tuple[str, str, bytes]]) -> PreparedMedia:
    """files: (filename, content_type, raw bytes) in submission order."""
    media = PreparedMedia()
    cap = settings.review_max_images
    omitted = 0

    for name, content_type, data in files:
        remaining = cap - len(media.images)
        if remaining <= 0:
            omitted += 1
            continue
        if content_type == "application/pdf":
            _prepare_pdf(name, data, media, remaining)
        elif content_type.startswith("image/"):
            _prepare_image(name, data, media)
        else:
            media.problems.append(f"{name} isn't an image or PDF.")

    if omitted:
        media.warnings.append(
            f"Only the first {cap} images/pages were reviewed; {omitted} later file(s) were not included."
        )
    return media


def prepare_project_media(submissions: Iterable[SubmissionLike]) -> PreparedMedia:
    """Load a project's stored files and prepare them. Missing files become problems, not crashes."""
    loaded: list[tuple[str, str, bytes]] = []
    missing: list[str] = []
    for sub in submissions:
        try:
            loaded.append((sub.filename, sub.content_type, read_bytes_for_url(sub.url)))
        except (FileNotFoundError, NotImplementedError) as exc:
            log.warning("Submission unreadable (%s): %s", sub.filename, exc)
            missing.append(f"{sub.filename} could not be read from storage.")
    media = prepare_files(loaded)
    media.problems.extend(missing)
    return media
