from core import BusinessRuleError, ValidationError
from services.poll.utils.common import MAX_OPTION_LENGTH, MAX_QUESTION_LENGTH


def clean_question(ip: str, question: str) -> str:
    question = question.strip()
    if not question:
        raise ValidationError(ip=ip, message="A szavazás kérdése üres.", extra={},
                              client_message="A kérdés nem lehet üres.")
    if len(question) > MAX_QUESTION_LENGTH:
        raise ValidationError(ip=ip, message=f"A szavazás kérdése túl hosszú ({len(question)}).", extra={},
                              client_message=f"A kérdés legfeljebb {MAX_QUESTION_LENGTH} karakter lehet.")
    return question


def clean_option_text(ip: str, text: str) -> str:
    text = text.strip()
    if not text:
        raise ValidationError(ip=ip, message="A szavazási opció szövege üres.", extra={},
                              client_message="Az opció szövege nem lehet üres.")
    if len(text) > MAX_OPTION_LENGTH:
        raise ValidationError(ip=ip, message=f"A szavazási opció túl hosszú ({len(text)}).", extra={},
                              client_message=f"Az opció legfeljebb {MAX_OPTION_LENGTH} karakter lehet.")
    return text


def check_choice_rules(ip: str, allow_multiple: bool, max_choices: int | None) -> None:
    """`max_choices` csak többválasztós szavazásnál adható meg (None = nincs felső korlát)."""
    if max_choices is None:
        return
    if not allow_multiple:
        raise BusinessRuleError(
            ip=ip, message="max_choices megadva, de allow_multiple hamis.", extra={},
            client_message="A maximális választások száma csak többválasztós szavazásnál adható meg.")
    if max_choices < 2:
        raise BusinessRuleError(
            ip=ip, message=f"max_choices túl kicsi ({max_choices}).", extra={},
            client_message="A maximális választások számának legalább 2-nek kell lennie.")
