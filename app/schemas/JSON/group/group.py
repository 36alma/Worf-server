class GroupSchemas:
    """
    Egységes JSON-kompatibilis DTO egy csoport alap adatainak átadásához.

    Meghívás példa:
        >>> payload = GroupSchemas(
        ...     id="enc-group-id",
        ...     name="Core Team",
        ...     description="Belső fejlesztői csoport",
        ...     members_len=12,
        ... )

    Paraméterek:
        id (str): Kliens felé küldhető csoportazonosító.
        name (str): Csoport neve.
        description (str): Csoport rövid leírása.
        members_len (int): Taglétszám.

    Visszatérési érték:
        GroupSchemas: A példányon elérhetőek az `id`, `name`, `description`, `members_len` mezők.

    Dobható kivételek:
        Nincs explicit saját kivételdobás ebben az osztályban.
    """
    def __init__(self,id:str,name:str,description:str,members_len:int) -> None:
        self.id = id 
        self.name = name
        self.description = description
        self.members_len = members_len
