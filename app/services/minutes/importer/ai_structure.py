from core import MinutesAIStructuringError, config
from schemas.JSON.minutes.import_proposal import MeetingMinutesProposal

_SYSTEM_PROMPT = (
    "Egy magyar nyelvű gyűlési jegyzőkönyv nyers szövegéből kell strukturált "
    "adatot kinyerned. A bemenet lehet szkennelt dokumentumból OCR-rel kinyert "
    "szöveg is, ami tartalmazhat hibákat - ezekben az esetekben a legjobb "
    "belátásod szerint értelmezd a szöveget, és ha valami bizonytalan, jelezd "
    "a confidence_notes mezőben. Ne találj ki adatot, amit a szöveg nem "
    "támaszt alá - hagyd üresen az adott mezőt inkább. A résztvevők role "
    "mezőjéhez az alábbi értékek közül válassz (a szöveg kontextusa alapján): "
    "ATTENDEE, CHAIR, LEADER, MINUTE_TAKER, WITNESS."
)


class StructureMinutesFromText:
    """Nyers szövegből (extract.py kimenete) állít elő egy `MeetingMinutesProposal`
    javaslatot az Anthropic API-n keresztül. Sosem ír adatbázisba - tiszta
    szöveg -> javaslat DTO függvény."""

    def __new__(cls, ip: str, raw_text: str) -> MeetingMinutesProposal:  # type: ignore[misc]
        import anthropic

        client = anthropic.Anthropic(
            api_key=config.ANTHROPIC_API_KEY, timeout=float(config.ANTHROPIC_TIMEOUT_SECONDS))
        try:
            response = client.messages.parse(
                model=config.ANTHROPIC_MODEL,
                max_tokens=config.ANTHROPIC_MAX_TOKENS,
                system=_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": raw_text}],
                output_format=MeetingMinutesProposal,
            )
        except Exception as exc:
            raise MinutesAIStructuringError(
                ip=ip, message="Az AI-alapú mezőkinyerés sikertelen.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})

        if response.parsed_output is None:
            raise MinutesAIStructuringError(
                ip=ip, message="Az AI válasz nem tartalmazott érvényesíthető strukturált adatot.", extra={})
        return response.parsed_output
