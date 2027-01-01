"""Work out which team or player a typed name means. More than one fit is a question, never a guess."""

import difflib
import re
import unicodedata
from collections.abc import Sequence

# Letters that don't split into a plain letter and an accent.
LETTERS = str.maketrans({"đ": "d", "ð": "d", "ø": "o", "ł": "l", "ı": "i", "ß": "ss", "æ": "ae", "œ": "oe", "þ": "th"})
SHORT = {"la": "los angeles"}  # the league's own names use both, for its two teams there
CLEARLY_CLOSER = 0.1  # how much closer a spelling has to be, of 1, which is the same name. Our own pick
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


# No name goes on after one of these. The dots in "A.J. Green" aren't one.
_BREAK = re.compile(r"\n|(?<=\w\w)[.,;:!?]+[’”'\")]*\s")
# They have a capital in a headline or at the start of a sentence, and a real first name can start the same way: Andre.
_NOT_FIRST_NAMES = set(
    "a also although an and another any as assuming at because before both but by did for from given he her his if in"
    " is it just more like no nor not of on once one only or since so that the then they this to too was when while"
    " with".split()
)


def names_someone_else_with(surname: str, name: str, others: Sequence[str], text: str) -> bool:
    """Whether the text names one of the others with this surname. name is the whole name of who the text is about.

    A first name can be shorter in the text or in ours, such as Ron and Ronald, and "Ron and Bo Applewhite" names both.
    "Jerami Grant and Robert Williams" then names a Grant Williams too, which only makes Robert wait.
    The shorter or longer one of a coach doesn't count: Mike Brown isn't Mikel.
    """
    own, said = _first_name(name, surname), _before(surname, text)
    for other in others:
        first = _first_name(other, surname)
        if first and first == own:
            named = is_named if _has_ending(other) else is_named_without_ending
            if named(other, text):
                return True
        elif first and any(_is_first_name(first, words, own) for words in said):
            return True
    return False


def _before(surname: str, text: str) -> list[list[str]]:
    """The words before each place the text has this surname, back to the last break."""
    found, last = [], _plain(surname)
    sizes = {len(surname.split()), len(last.split())}  # Jackson-Davis is one word, or two without the hyphen
    for part in _BREAK.split(text):
        words = part.replace("/", " & ").replace("—", " ").split()
        for n in range(1, len(words)):
            if any(_plain(re.sub(r"[‘’']s\b", "", " ".join(words[n : n + size]))) == last for size in sizes):
                found.append(words[:n])
                if n > 2 and words[n - 2].lower() in ("and", "&"):  # "Ron and Bo Applewhite"
                    found.append(words[: n - 2])
    return found


def _is_first_name(first: str, words: list[str], own: str) -> bool:
    """Whether these words end with this first name, or with a shorter or longer one that isn't his own."""
    last = _plain(words[-1])
    if re.search(r"[‘’']s$", words[-1]):  # "Boston's Applewhite" isn't Bo
        return False
    if f" {_plain(' '.join(words))}".endswith(f" {first}"):
        return " " in first or _is_capital(words[-1])
    if last == own or last in _NOT_FIRST_NAMES or not _is_capital(words[-1]) or words[-2:-1] in (["coach"], ["Coach"]):
        return False
    return min(len(first), len(last)) > 1 and (first.startswith(last) or last.startswith(first))


def _is_capital(word: str) -> bool:
    return word.lstrip("“‘\"'([")[:1].isupper()


def _has_ending(name: str) -> bool:
    return without_ending(slug(name)) != slug(name)


def _first_name(name: str, surname: str) -> str:
    """What comes before this surname in a name, or nothing if it's another surname. Finney-Smith isn't Smith."""
    if " " in name and re.search(rf"-{re.escape(surname)}\b", name, re.I):  # in a link every space is a hyphen
        return ""
    whole, last = _without_suffix(_plain(name)), f" {_plain(surname)}"
    return whole.removesuffix(last) if whole.endswith(last) else ""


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


def closeness(typed: str, name: str) -> float:
    """How alike two spellings are, from 0 to 1. Only a last name or a first name is enough."""
    wanted, plain = _plain(typed), _plain(name)
    return max(difflib.SequenceMatcher(None, wanted, one).ratio() for one in (plain, *plain.split()) or ("",))


def exactly(typed: str, names: dict[str, list[str]]) -> bool:
    """Whether this is someone's id, whole name or nickname, and not only a part of a name."""
    wanted = _plain(typed)
    return bool(wanted) and any(
        wanted in (_plain(id_), *map(_plain, known), *(_without_suffix(_plain(name)) for name in known))
        for id_, known in names.items()
    )


def about_as_close(typed: str, some: dict[str, list[str]], everyone: dict[str, list[str]]) -> bool:
    """Whether some of the names have a close spelling, and nobody else's is clearly closer."""

    def best(names: dict[str, list[str]]) -> float:
        return max((closeness(typed, name) for id_ in find(typed, names)[1] for name in names[id_]), default=0)

    return (ours := best(some)) > 0 and ours >= best(everyone) - CLEARLY_CLOSER


def find(typed: str, names: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    """Return the ids that fit, and close spellings if none do. names maps each id to its names, the full one first.

    An id or a whole name comes first. After that, every typed word has to start a word of the full name. "the" in
    front counts only if it's part of a name.
    """
    fits, close = _find(_plain(typed), names)
    if not fits and (without := _plain(typed).removeprefix("the ")) != _plain(typed):
        return _find(without, names)
    return fits, close


def _find(wanted: str, names: dict[str, list[str]]) -> tuple[list[str], list[str]]:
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
