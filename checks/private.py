"""Where the private data is, for the checks that need it."""

import os
import shutil
import sys
from pathlib import Path

from files import ROOT

SETTING = "NBA_CAP_DATA"  # the command line reads the same one


def folder_or_stop(what: str, *needs: str, inside: str = "") -> Path:
    """Without the setting, say NOT RUN HERE and stop without failing. That line has to be all the check prints.

    inside is the folder in the private data, if the check reads a league of its own there, such as hand-checked.
    needs has the format changes this check can't do without (docs/DATA-FORMAT.md, "Changing the format").
    """
    if not (setting := os.environ.get(SETTING)):
        print(f"NOT RUN HERE: {what}, because {SETTING} doesn't say where the private data is")
        sys.exit(0)
    folder = Path(setting).resolve() / inside
    stop_without(folder, what, *needs)
    return folder


def stop_without(folder: Path, what: str, *needs: str) -> None:
    """If this data doesn't have one of these format changes yet, say WAITING FOR THE DATA and stop without failing."""
    if unknown := [name for name in needs if not (ROOT / "format-changes" / f"{name}.json").is_file()]:
        sys.exit(f"format-changes/ has no change {' or '.join(unknown)}")
    if missing := [name for name in needs if not (folder / f"format-{name}.txt").is_file()]:
        print(f"WAITING FOR THE DATA: {what}, because the data doesn't have the change {' or '.join(missing)} yet")
        sys.exit(0)


def verdict(move: dict) -> str:
    """What a move comes to from the data there is. On data without a newer format change no answer says it's sure."""
    return (move.get("data_behind") or move)["verdict"]


def copy_league(folder: Path, to: Path) -> None:
    """The files the engine reads, without the rest of the private repo."""
    for path in [*folder.glob("*.csv"), folder / "league.json", *folder.glob("format-*.txt")]:
        shutil.copy(path, to)
