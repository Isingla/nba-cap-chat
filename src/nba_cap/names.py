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


def slug(name: str) -> str:
    """The name as the league and Hoops Rumors write it in a link."""
    return _plain(name).replace(" ", "-")


def without_ending(link: str) -> str:
    """A name as it is in a link, without its Jr., II or the like."""
    return re.sub(rf"-(?:{'|'.join(SUFFIXES)})$", "", link)


def other_endings(link: str) -> list[str]:
    """The same name with every ending but his own."""
    return [other for suffix in sorted(SUFFIXES) if (other := f"{without_ending(link)}-{suffix}") != link]


def _words(text: str) -> str:
    return f" {_plain(re.sub(r"[‘’']s\b|[\s/—]+", ' ', text))} "


def is_named(name: str, text: str) -> bool:
    """Whether the text has this whole name, with its Jr. if it has one. Without one, a Jr. can still follow it."""
    return f" {_plain(name)} " in _words(text)


def is_named_without_ending(name: str, text: str) -> bool:
    """Whether the text has this name somewhere with no Jr. or III after it."""
    return bool(re.search(rf" {_plain(name)} (?!(?:{'|'.join(SUFFIXES)}) )", _words(text)))


def _without_suffix(name: str) -> str:
    words = name.split()
    return " ".join(words[:-1] if len(words) > 1 and words[-1] in SUFFIXES else words)


def exact(printed: str, names: dict[str, str]) -> tuple[list[str], list[str]]:
    """The ids whose whole name is the printed one, and the ids where only one of the two has a suffix.

    For names on a page, where a person can't be asked. Nothing shorter or spelled another way fits.
    """
    wanted, plain = _plain(printed), {id_: _plain(name) for id_, name in names.items()}
    same = [id_ for id_, name in plain.items() if wanted and name == wanted]
    base = _without_suffix(wanted)
    close = [id_ for id_, name in plain.items() if base and name != wanted and _without_suffix(name) == base]
    return same, [id_ for id_ in close if base in (wanted, plain[id_])]  # Jr. and III are two people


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
