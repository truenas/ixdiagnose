from typing import List, Optional


RUN_DIR = "/run/middleware"
TIMEOUT_DEFAULT = 30


class Configuration:
    TYPES = {
        "compress": (bool,),
        "compressed_path": (str, type(None)),
        "clean_debug_path": (bool,),
        "debug_path": (str, type(None)),
        "exclude_artifacts": (list,),
        "exclude_plugins": (list,),
        "include_plugins": (list,),
        "structured_data": (bool,),
        "timeout": (int,),
        "caller_has_full_admin": (bool,),
    }

    def __init__(self):
        self.compress: bool = False
        self.compressed_path: Optional[str] = None
        self.clean_debug_path: bool = False
        self.debug_path: Optional[str] = None
        self.exclude_artifacts: List[str] = []
        self.exclude_plugins: List[str] = []
        self.include_plugins: List[str] = []
        self.structured_data: bool = False
        self.timeout: int = TIMEOUT_DEFAULT
        self.caller_has_full_admin: bool = True

    def apply(self, new_config: dict) -> None:
        for key, value in new_config.items():
            if key not in self.TYPES:
                continue
            if type(value) not in self.TYPES[key]:
                raise TypeError(f"{key!r} must not be of type {type(value).__name__}")
            if type(value) is list and not all(type(item) is str for item in value):
                raise TypeError(f"{key!r} must contain only strings")
        self.__dict__.update(new_config)


conf = Configuration()
