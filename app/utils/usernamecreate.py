class UserNameCreate():
    def __init__(self, fullname:str) -> None:
        self.username = fullname.lower().replace(" ","").strip()
    def __str__(self) -> str:
        return self.username
    def __repr__(self) -> str:
        return f'UserNameCreate("{self.username}")'
    
