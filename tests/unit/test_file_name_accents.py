import unicodedata
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from pydantic import ValidationError

from schemas.IN.files import FileRename, UploadComplete, UploadStart
from services.files.main import ObjectStorageClient

HUNGARIAN_NAME = "Árvíztűrő tükörfúrógép ÁÉÍÓÖŐÚÜŰ (2026).pdf"


def _upload_start(name: str) -> str:
    return UploadStart(Bearer="t", filename=name, mime_type="application/pdf", scope="private").filename


def _upload_complete(name: str) -> str:
    return UploadComplete(Bearer="t", upload_id="u", file_id="f", original_name=name).original_name


def _rename(name: str) -> str:
    return FileRename(Bearer="t", file_id="f", name=name).name


@pytest.mark.parametrize("build", [_upload_start, _upload_complete, _rename])
def test_hungarian_accented_file_name_is_accepted(build):
    assert build(HUNGARIAN_NAME) == HUNGARIAN_NAME
    assert build(unicodedata.normalize("NFD", HUNGARIAN_NAME)) == HUNGARIAN_NAME


@pytest.mark.parametrize("build", [_upload_start, _upload_complete, _rename])
def test_other_characters_are_still_rejected(build):
    for name in ("a/b.pdf", "a\\b.pdf", "..", 'a".pdf', "façade.pdf"):
        with pytest.raises(ValidationError):
            build(name)


def _disposition(filename: str, force_attachment: bool) -> str:
    url = ObjectStorageClient().presigned_get_url(
        "users/a/b", filename=filename, mime_type="application/pdf",
        force_attachment=force_attachment)
    return parse_qs(urlsplit(url).query)["response-content-disposition"][0]


@pytest.mark.parametrize("force_attachment, kind", [(True, "attachment"), (False, "inline")])
def test_download_header_is_ascii_and_keeps_accented_name(force_attachment, kind):
    header = _disposition(HUNGARIAN_NAME, force_attachment)

    assert header.isascii()
    assert header.startswith(f'{kind}; filename="Arvizturo tukorfurogep AEIOOOUUU (2026).pdf"; ')
    assert unquote(header.split("filename*=UTF-8''")[1]) == HUNGARIAN_NAME


def test_download_header_fallback_cannot_be_broken_out_of():
    header = _disposition('a"\r\nb;c.pdf', True)

    assert header.startswith('attachment; filename="a___b_c.pdf"; ')
    assert "\r" not in header and "\n" not in header
