"""Read numbered text sources from local PDF and Open XML uploads."""
from io import BytesIO
from zipfile import ZipFile

from pptx import Presentation
from pypdf import PdfReader

from .parse import MaterialFile, classify_material, MAX_PAGES, MAX_SLIDES


def slide_text(shapes):
    for shape in shapes:
        if shape.has_text_frame:
            yield shape.text
        if shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    yield cell.text
        if hasattr(shape, "shapes"):
            yield from slide_text(shape.shapes)


def extract(name: str, data: bytes):
    kind = name.rsplit(".", 1)[-1].lower()
    pages = {}
    count = 0
    encrypted = corrupt = False
    try:
        stream = BytesIO(data)
        if kind == "pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError("Invalid PDF")
            doc = PdfReader(stream)
            encrypted = doc.is_encrypted
            if not encrypted:
                count = len(doc.pages)
                if count <= MAX_PAGES:
                    for i, page in enumerate(doc.pages, 1):
                        try:
                            pages[i] = page.extract_text()
                        except Exception:
                            # Preserve numbering even for an unreadable page.
                            pages[i] = ""
        elif kind == "pptx":
            if data.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):
                encrypted = True
            else:
                with ZipFile(stream) as archive:
                    if sum(item.file_size for item in archive.infolist()) > 128 * 1024 * 1024:
                        raise ValueError("Expanded document too large")
                slides = Presentation(stream).slides
                count = len(slides)
                if count <= MAX_SLIDES:
                    for i, slide in enumerate(slides, 1):
                        try:
                            pages[i] = "\n".join(slide_text(slide.shapes))
                        except Exception:
                            pages[i] = ""
    except Exception:
        corrupt = True
        pages = {}
    pages = {i: value.replace("\x00", "").strip() for i, value in pages.items()}
    pages = {i: text for i, text in pages.items() if text}
    file = MaterialFile(name, kind, len(data), count, tuple(pages), encrypted, corrupt)
    return {**classify_material(file).to_external(), "pageCount": count, "kind": kind}, pages
