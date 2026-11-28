"""Detect a preinstalled native provider without triggering a runtime download."""

from ctypes.util import find_library
from importlib.util import find_spec
import os
from pathlib import Path


def native_liboqs_present() -> bool:
    if find_spec("oqs") is None:
        return False
    library = Path(os.environ.get("OQS_INSTALL_PATH") or os.path.expanduser("~/_oqs"))
    return (
        bool(find_library("oqs")) or any(
            (library / directory / "liboqs.so").is_file() for directory in ("lib", "lib64")
        )
    )
