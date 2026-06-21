class GroupSchemas:
    """
    Egységes JSON-kompatibilis DTO egy csoport alap adatainak átadásához.

    Meghívás példa:
        >>> payload = GroupSchemas(
        ...     id="enc-group-id",
        ...     name="Core Team",
        ...     description="Belső fejlesztői csoport",
        ...     member_number=12,
        ... )

    Paraméterek:
        id (str): Kliens felé küldhető csoportazonosító.
        name (str): Csoport neve.
        description (str): Csoport rövid leírása.
        member_number (int): Taglétszám.

    Visszatérési érték:
        GroupSchemas: A példányon elérhetőek az `id`, `name`, `description`, `member_number` mezők.

    Dobható kivételek:
        Nincs explicit saját kivételdobás ebben az osztályban.
    """

    def __init__(self, id: str, name: str, description: str | None, member_number: int) -> None:
        self.id = id
        self.name = name
        self.description = description
        self.member_number = member_number

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "member_number": self.member_number
        }
