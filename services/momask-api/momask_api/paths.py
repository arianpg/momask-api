from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path
from typing import Iterator


def add_vendor_to_path(vendor_dir: Path) -> None:
    vendor = str(vendor_dir)
    if vendor not in sys.path:
        sys.path.insert(0, vendor)


@contextlib.contextmanager
def working_directory(path: Path) -> Iterator[None]:
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)

