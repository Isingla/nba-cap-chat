"""Work out which team or player a typed name means. More than one fit is a question, never a guess."""

import difflib
import re
import unicodedata

# Letters that don't split into a plain letter and an accent.
LETTERS = str.maketrans({"đ": "d", "ð": "d", "ø": "o", "ł": "l", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th"})
SHORT = {"la": "los angeles"}  # the league's own names use both, for its two teams there
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def _plain(text: str) -> str:
    """Lower case, without accents or punctuation, so "Dončić" and "doncic" are the same."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    letters = re.sub(r"[-‐‑–]", " ", letters.lower().translate(LETTERS))
    return " ".join(SHORT.get(word, word) for word in re.sub(r"[^a-z0-9 ]", "", letters).split())


def _without_suffix(name: str) -> str:
    words = name.split()
    return " ".join(words[:-1] if len(words) > 1 and words[-1] in SUFFIXES else words)


def find(typed: str, names: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    """Return the ids that fit, and close spellings if none do. names maps each id to its names, the full one first.

    An id or a whole name comes first. After that, every typed word has to start a word of the full name.
    """
    wanted = _plain(typed)
    if not wanted:
        return [], []
    for id_ in names:
        if _plain(id_) == wanted:
            return [id_], []
    plain = {id_: [_plain(name) for name in known] for id_, known in names.items()}
    fits = [i for i, known in plain.items() if any(wanted in (name, _without_suffix(name)) for name in known)]
    if not fits:
        fits = [
            i
            for i, known in plain.items()
            if all(any(word.startswith(part) for word in known[0].split()) for part in wanted.split())
        ]
    if fits:
        return fits, []
    spellings: dict[str, list[str]] = {}
    for id_, known in plain.items():
        for name in {*known, *known[0].split()}:
            spellings.setdefault(name, []).append(id_)
    close = difflib.get_close_matches(wanted, spellings, n=5, cutoff=0.75)
    return [], list(dict.fromkeys(id_ for name in close for id_ in spellings[name]))[:5]
