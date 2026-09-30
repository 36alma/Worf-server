from schemas.IN.bearer import Bearer


class PaletteListCommands(Bearer):
    # A szöveg (pl. jegyzőkönyv) csoportja - a menü az ebben a csoportban
    # birtokolt jogosultságokra szűrődik. Opaque (titkosított) vagy sima UUID.
    group_id: str
