import io
import threading
from dataclasses import dataclass, field
from typing import Any, Literal

from core import MinutesExtractionError

# Heurisztika: ha egy PDF oldalankénti átlagos szöveges-réteg hossza ez alatt
# van, feltételezzük, hogy szkennelt (kép-alapú) dokumentumról van szó, és
# OCR-re váltunk.
_MIN_CHARS_PER_PAGE_FOR_TEXT_LAYER = 40

_OCR_DPI = 200
_PDF_POINTS_PER_INCH = 72

# A PDFium nem szálbiztos, a végpontok viszont szálkészletben futnak, ezért
# minden PDFium-hívást sorosítunk (maga az OCR a záron kívül fut).
_PDFIUM_LOCK = threading.Lock()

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
    import pypdfium2 as pdfium
    import pytesseract

    texts: list[str] = []
    with _PDFIUM_LOCK:
        document: Any = pdfium.PdfDocument(file_bytes)
    try:
        with _PDFIUM_LOCK:
            document.init_forms()  # a kitöltött űrlapmezők is látszódjanak a képen
            page_count = len(document)
        for index in range(page_count):
            with _PDFIUM_LOCK:
                page: Any = document[index]
                bitmap: Any = page.render(scale=_OCR_DPI / _PDF_POINTS_PER_INCH)
                image: Any = bitmap.to_pil().copy()  # a másolat túléli a bitmap lezárását
                bitmap.close()
                page.close()
            ocr_result = pytesseract.image_to_string(image, lang="hun")  # pyright: ignore[reportUnknownMemberType]
            texts.append(str(ocr_result))
    finally:
        with _PDFIUM_LOCK:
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
