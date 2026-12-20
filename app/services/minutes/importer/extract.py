import io
from dataclasses import dataclass, field
from typing import Any, Literal

from core import MinutesExtractionError

# Heurisztika: ha egy PDF oldalankénti átlagos szöveges-réteg hossza ez alatt
# van, feltételezzük, hogy szkennelt (kép-alapú) dokumentumról van szó, és
# OCR-re váltunk.
_MIN_CHARS_PER_PAGE_FOR_TEXT_LAYER = 40

_DOCX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_PDF_MIME_TYPE = "application/pdf"


@dataclass
class ExtractedDocument:
    raw_text: str
    source_kind: Literal["docx", "pdf_text", "pdf_ocr"]
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list[str])


def extract_text_from_docx(file_bytes: bytes) -> ExtractedDocument:
    import docx

    document = docx.Document(io.BytesIO(file_bytes))
    parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text.strip())
    return ExtractedDocument(raw_text="\n".join(parts), source_kind="docx")


def _ocr_pdf_pages(file_bytes: bytes) -> list[str]:
    import fitz
    import pytesseract
    from PIL import Image

    texts: list[str] = []
    document = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        for page in document:
            pixmap: Any = page.get_pixmap(dpi=200)  # pyright: ignore[reportUnknownMemberType]
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            ocr_result = pytesseract.image_to_string(image, lang="hun")  # pyright: ignore[reportUnknownMemberType]
            texts.append(str(ocr_result))
    finally:
        document.close()
    return texts


def extract_text_from_pdf(file_bytes: bytes) -> ExtractedDocument:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(file_bytes))
    page_texts = [page.extract_text() or "" for page in reader.pages]
    page_count = len(page_texts)

    if page_count == 0:
        return ExtractedDocument(raw_text="", source_kind="pdf_text", page_count=0)

    avg_chars_per_page = sum(len(text.strip()) for text in page_texts) / page_count
    if avg_chars_per_page < _MIN_CHARS_PER_PAGE_FOR_TEXT_LAYER:
        ocr_texts = _ocr_pdf_pages(file_bytes)
        return ExtractedDocument(
            raw_text="\n".join(ocr_texts),
            source_kind="pdf_ocr",
            page_count=page_count,
            warnings=["A PDF szöveges rétege túl rövid volt, OCR-alapú kinyerésre váltottunk."],
        )
    return ExtractedDocument(raw_text="\n".join(page_texts), source_kind="pdf_text", page_count=page_count)


def extract_document(ip: str, file_bytes: bytes, mime_type: str) -> ExtractedDocument:
    if mime_type == _DOCX_MIME_TYPE:
        return extract_text_from_docx(file_bytes)
    if mime_type == _PDF_MIME_TYPE:
        return extract_text_from_pdf(file_bytes)
    raise MinutesExtractionError(
        ip=ip, message="Nem támogatott fájltípus a szövegkinyeréshez.", extra={"mime_type": mime_type})
