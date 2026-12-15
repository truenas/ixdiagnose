from dataclasses import dataclass, field
from types import MappingProxyType
from typing import List, Optional


RUN_DIR = "/run/middleware"
TIMEOUT_DEFAULT = 30
CONFIG_TYPES = MappingProxyType(
    {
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
)


@dataclass(slots=True)
class Configuration:
    compress: bool = False
    compressed_path: Optional[str] = None
    clean_debug_path: bool = False
    debug_path: Optional[str] = None
    exclude_artifacts: List[str] = field(default_factory=list)
    exclude_plugins: List[str] = field(default_factory=list)
    include_plugins: List[str] = field(default_factory=list)
    structured_data: bool = False
    timeout: int = TIMEOUT_DEFAULT
    caller_has_full_admin: bool = True

    def apply(self, new_config: dict) -> None:
        # Check every key before setting any, so a bad config changes nothing
        for key, value in new_config.items():
            if key not in CONFIG_TYPES:
                raise ValueError(f"{key!r} is not a configuration option")
            if type(value) not in CONFIG_TYPES[key]:
                raise TypeError(f"{key!r} must not be of type {type(value).__name__}")
            if type(value) is list and not all(type(item) is str for item in value):
                raise TypeError(f"{key!r} must contain only strings")
        for key, value in new_config.items():
            setattr(self, key, value)


conf = Configuration()
