"""Where the private data is, for the checks that need it."""

import os
import sys
from pathlib import Path

SETTING = "NBA_CAP_DATA"  # the command line reads the same one


def folder_or_stop(what: str) -> Path:
    """Without the setting, say NOT RUN HERE and stop without failing. That line has to be all the check prints."""
    if not (setting := os.environ.get(SETTING)):
        print(f"NOT RUN HERE: {what}, because {SETTING} doesn't say where the private data is")
        sys.exit(0)
    return Path(setting).resolve()
