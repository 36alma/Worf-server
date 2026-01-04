import re
class isValidUUIDv7():
    def __new__(cls,uuid:str) -> bool:
        uuid_regex = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
        if not re.match(uuid_regex,uuid.lower()):
            return False
        if uuid[14] != '7':
            return False

        if uuid[19].lower() not in ['8','9','a','b']:
            return False
        
        return True