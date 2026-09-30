"""AI-alapú (Anthropic API) jegyzőkönyv-mezőkinyerés unit tesztjei.

Az Anthropic klienst teljesen mockoljuk - a valódi API-t soha nem hívjuk CI-ban.
"""
import importlib
from unittest.mock import MagicMock, patch

import pytest

from conftest import _prepare_env

_prepare_env()

ai_structure_module = importlib.import_module("services.minutes.importer.ai_structure")
from schemas.JSON.minutes.import_proposal import MeetingMinutesProposal  # noqa: E402

IP = "127.0.0.1"


def test_structure_minutes_returns_parsed_proposal():
    fake_proposal = MeetingMinutesProposal(subject="Teszt gyűlés", participants=[], agenda_items=[])
    fake_response = MagicMock()
    fake_response.parsed_output = fake_proposal
    fake_client = MagicMock()
    fake_client.messages.parse.return_value = fake_response

    with patch("anthropic.Anthropic", return_value=fake_client):
        result = ai_structure_module.StructureMinutesFromText(ip=IP, raw_text="Nyers gyűlési szöveg...")

    assert result is fake_proposal
    fake_client.messages.parse.assert_called_once()
    _, kwargs = fake_client.messages.parse.call_args
    assert kwargs["output_format"] is MeetingMinutesProposal


def test_structure_minutes_raises_on_api_error():
    fake_client = MagicMock()
    fake_client.messages.parse.side_effect = RuntimeError("API elérhetetlen")

    with patch("anthropic.Anthropic", return_value=fake_client):
        with pytest.raises(Exception) as exc_info:
            ai_structure_module.StructureMinutesFromText(ip=IP, raw_text="szöveg")
    assert getattr(exc_info.value, "status_code", None) == 502


def test_structure_minutes_raises_when_parsed_output_missing():
    fake_response = MagicMock()
    fake_response.parsed_output = None
    fake_client = MagicMock()
    fake_client.messages.parse.return_value = fake_response

    with patch("anthropic.Anthropic", return_value=fake_client):
        with pytest.raises(Exception) as exc_info:
            ai_structure_module.StructureMinutesFromText(ip=IP, raw_text="szöveg")
    assert getattr(exc_info.value, "status_code", None) == 502
