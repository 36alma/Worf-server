from pathlib import Path
class TelegramLoadTemplate():
    def __init__(self,root:str,filename:str) -> None:
        self.root = root
        self.filname = filename
    def __call__(self) -> Any:
        pass

    def __pathcheck(self):...
        file_path = Path.cwd() / self.root / self.filename