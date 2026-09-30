"""Jegyzőkönyv-import szövegkinyerés (docx/PDF/OCR) unit tesztjei."""
import importlib
import io
from unittest.mock import MagicMock, patch

import pytest

from conftest import _prepare_env

_prepare_env()

extract_module = importlib.import_module("services.minutes.importer.extract")

IP = "127.0.0.1"


def _build_docx_bytes(paragraphs: list[str]) -> bytes:
    import docx

    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_extract_text_from_docx_reads_paragraphs():
    file_bytes = _build_docx_bytes(["Első bekezdés.", "Második bekezdés."])
    result = extract_module.extract_text_from_docx(file_bytes)
    assert result.source_kind == "docx"
    assert "Első bekezdés." in result.raw_text
    assert "Második bekezdés." in result.raw_text


def test_extract_document_dispatches_by_mime_type():
    file_bytes = _build_docx_bytes(["Tartalom."])
    result = extract_module.extract_document(
        ip=IP, file_bytes=file_bytes,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert result.source_kind == "docx"


def test_extract_document_rejects_unsupported_mime_type():
    with pytest.raises(Exception) as exc_info:
        extract_module.extract_document(ip=IP, file_bytes=b"whatever", mime_type="text/plain")
    assert getattr(exc_info.value, "status_code", None) == 422


def test_extract_text_from_pdf_uses_text_layer_when_sufficient():
    fake_page = MagicMock()
    fake_page.extract_text.return_value = "Ez egy hosszabb, valódi szöveges PDF-oldal tartalma, bőven elég karakterrel."
    fake_reader = MagicMock()
    fake_reader.pages = [fake_page]

    with patch("pypdf.PdfReader", return_value=fake_reader):
        result = extract_module.extract_text_from_pdf(b"%PDF-fake")

    assert result.source_kind == "pdf_text"
    assert "hosszabb" in result.raw_text


def test_extract_text_from_pdf_falls_back_to_ocr_for_scanned_pages():
    fake_page = MagicMock()
    fake_page.extract_text.return_value = ""  # szkennelt oldal, nincs szöveges réteg
    fake_reader = MagicMock()
    fake_reader.pages = [fake_page]

    with (
        patch("pypdf.PdfReader", return_value=fake_reader),
        patch.object(extract_module, "_ocr_pdf_pages", return_value=["OCR-rel kinyert szöveg."]) as mock_ocr,
    ):
        result = extract_module.extract_text_from_pdf(b"%PDF-fake-scanned")

    mock_ocr.assert_called_once()
    assert result.source_kind == "pdf_ocr"
    assert result.warnings
    assert "OCR-rel kinyert szöveg." in result.raw_text
