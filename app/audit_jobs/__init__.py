"""Az audit napló különálló folyamatai (pecsételő, ellenőrző, törlő, audit-admin).

Szándékosan NEM importálja a `core` csomagot: ezek a konténerek nem kapják meg az app titkait,
mindegyik csak a saját kulcsát és a saját DB-szerepét ismeri.
"""
