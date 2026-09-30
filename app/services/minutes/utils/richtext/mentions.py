from html.parser import HTMLParser
from uuid import UUID

from services.user.utils.get.user_id_corver import UserID

_user_id_codec = UserID()


class _MentionCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.mentioned_user_ids: set[UUID] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "span":
            return
        attr_map = dict(attrs)
        if attr_map.get("data-mention-type") != "user":
            return
        raw_id = attr_map.get("data-mention-id")
        if not raw_id:
            return
        try:
            self.mentioned_user_ids.add(_user_id_codec.decode(raw_id))
        except Exception:
            # Hibás/hamisított data-mention-id csendben kihagyva - a mention
            # kinyerés best-effort, nem szabad a mentést elhasalnia miatta.
            pass


def ExtractMentionsFromHtml(html: str | None) -> set[UUID]:
    """Kinyeri a szanitizált napirendi pont HTML-ből a `@mention` felhasználói
    azonosítókat (`data-mention-type="user"` + `data-mention-id` attribútum-pár).
    """
    if not html:
        return set()
    collector = _MentionCollector()
    collector.feed(html)
    return collector.mentioned_user_ids
