import unicodedata

import pytest
from pydantic import ValidationError

from schemas.IN.folders import FolderCreate, FolderRename

HUNGARIAN_NAME = "Árvíztűrő tükörfúrógép ÁÉÍÓÖŐÚÜŰ (2026)"


def _create(name: str) -> str:
    return FolderCreate(Bearer="t", name=name).name


def _rename(name: str) -> str:
    return FolderRename(Bearer="t", folder_id="f", name=name).name


@pytest.mark.parametrize("build", [_create, _rename])
def test_hungarian_accented_name_is_accepted(build):
    assert build(HUNGARIAN_NAME) == HUNGARIAN_NAME


@pytest.mark.parametrize("build", [_create, _rename])
def test_decomposed_accents_are_normalized(build):
    assert build(unicodedata.normalize("NFD", HUNGARIAN_NAME)) == HUNGARIAN_NAME


@pytest.mark.parametrize("name", ["a/b", "a\\b", "..", "név<script>", "név?", "façade"])
def test_other_characters_are_still_rejected(name):
    with pytest.raises(ValidationError):
        _create(name)
