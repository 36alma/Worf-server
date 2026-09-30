from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ProposedAgendaItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    content: Optional[str] = Field(
        default=None,
        description=(
            "A napirendi pont teljes szabad szövege (megvitatás, döntés, esetleges "
            "feladatok mind egy szövegben, ahogy a forrásdokumentumban szerepelnek) - "
            "nem HTML, a review/confirm lépés alakítja HTML-lé."
        ),
    )


class ProposedParticipant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str
    role: str = Field(
        description="ATTENDEE, CHAIR, LEADER, MINUTE_TAKER vagy WITNESS - a szövegből kikövetkeztetve.",
    )


class MeetingMinutesProposal(BaseModel):
    """AI-alapú (Anthropic API) mezőkinyerés kimenete egy jegyzőkönyv-szövegből.

    Ez sosem kerül közvetlenül adatbázisba - kizárólag egy review/edit
    felületen jelenik meg, amit a felhasználó jóváhagy/javít, mielőtt a
    `/minutes/import/confirm` végponton keresztül a meglévő (1. fázisbeli)
    create-utility-k ténylegesen perzisztálják.
    """
    model_config = ConfigDict(extra="forbid")
    subject: str
    meeting_date: Optional[datetime] = None
    location: Optional[str] = None
    participants: list[ProposedParticipant] = []
    agenda_items: list[ProposedAgendaItem] = []
    confidence_notes: Optional[str] = Field(
        default=None,
        description="Az AI saját megjegyzései bizonytalan/hiányos mezőkről.",
    )
