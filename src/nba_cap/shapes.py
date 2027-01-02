"""The answer shapes: what the page can count on in every answer. They are in answer-shapes/, and its README says how to
read and change them. The page reads the same files.

The files are JSON Schema, and this reads the part of it that they use. mistakes() names anything else in them, so a
word that this doesn't know can't be skipped without anyone noticing.
"""

import json
import re
from collections.abc import Callable, Iterator
from functools import cached_property
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[2] / "answer-shapes"
AROUND, PARTS, QUESTION, FORM = "answer.json", "shared.json", "question.json", "form.json"
NOT_MOVES = {AROUND, PARTS, QUESTION, FORM}  # every other file is one kind of move
ABOUT = {"$schema", "$defs", "description"}  # they say nothing about a value
KNOWN = ABOUT | {"$ref", "type", "required", "properties", "additionalProperties", "items", "enum", "const", "pattern"}
KNOWN |= {"oneOf", "allOf"}
ONLY_FOR = {"pattern": "string", "items": "array", "properties": "object", "required": "object"}  # and nothing else
ONLY_FOR |= {"additionalProperties": "object"}
SAYS_WHICH = ("kind", "about", "why", "what", "note", "two_way")  # fields that say which of a few things a value is
OPTIONAL = "Only there if"  # how the description of a field that isn't always there has to start
TYPES: dict[str, Callable[[object], bool]] = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list | tuple),
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, int | float) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}

type Seen = Callable[[str, object], None]  # told where in the files it is, and what was there


class Shapes:
    """The shape files of one folder."""

    def __init__(self, folder: Path = FOLDER) -> None:
        self._found: dict[str, dict] = {}
        self.files = {path.name: json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))}

    @cached_property
    def kinds(self) -> dict[str, str]:
        """The file for each kind of move that has one."""
        found = {}
        for name in self.files.keys() - NOT_MOVES:
            kind = self.files[name]["properties"]["kind"]
            for one in kind.get("enum", [kind.get("const")]):
                if one in found:
                    raise ValueError(f"{name} and {found[one]} are both for the kind {one!r}")
                found[one] = name
        return found

    def problems(self, answer: dict, seen: Seen = lambda where, value: None) -> list[str]:
        """What is wrong with an answer, or nothing if the page can read it. A field no shape has is fine."""
        if "answers" in answer:  # to a form
            found = [*self._check(f"{FORM}#", answer, "", seen)]
            for i, one in enumerate([] if found else answer["answers"]):
                if one["answer"] is not None:
                    found += [f"answers[{i}].answer: {wrong}" for wrong in self.problems(one["answer"], seen)]
            return found
        found = [*self._check(f"{AROUND}#", answer, "", seen)]
        if found:
            return found
        for i, move in enumerate(answer["moves"]):
            if file := self.kinds.get(move["kind"]):
                found += self._check(f"{file}#", move, f"moves[{i}]", seen)
            else:
                found.append(f"moves[{i}]: no shape is for the kind {move['kind']!r}")
        for i, question in enumerate(answer["questions"]):
            found += self._check(f"{QUESTION}#", question, f"questions[{i}]", seen)
        return found

    def at(self, where: str) -> dict:
        """The part of a file at a place such as shared.json#/$defs/team."""
        if where not in self._found:
            file, _, path = where.partition("#")
            part = self.files[file]
            for step in path.split("/")[1:]:
                part = part[int(step)] if isinstance(part, list) else part[step]
            self._found[where] = part
        return self._found[where]

    def target(self, where: str, ref: str) -> str:
        """The place that a $ref at this place is about."""
        if ref.startswith("#"):
            return where.partition("#")[0] + ref
        return ref if "#" in ref else f"{ref}#"

    def places(self) -> set[str]:
        """Everything the files say an answer can have: each field and each kind of thing, each word on a list, and
        "is empty" where a value can be. marks() gives the same names for a real answer."""
        todo, found = [f"{name}#" for name in self.files.keys() - {PARTS}], set()
        while todo:
            where = todo.pop()
            if where in found:
                continue
            shape = self.at(where)
            found |= {where, *(f"{where} = {one}" for one in shape.get("enum", ()))}
            if _can_be_either(shape):
                found |= {f"{where} is {'empty' if one == 'null' else 'filled'}" for one in shape["type"]}
            todo += [self.target(where, shape["$ref"])] if "$ref" in shape else []
            todo += [f"{where}/{word}/{i}" for word in ("allOf", "oneOf") for i in range(len(shape.get(word, ())))]
            todo += [f"{where}/properties/{name}" for name in shape.get("properties", ())]
            todo += [f"{where}/{word}" for word in ("items", "additionalProperties") if word in shape]
        return found

    def marks(self, where: str, value: object) -> set[str]:
        """What a value at this place shows of what places() lists."""
        shape = self.at(where)
        found = {where, *([f"{where} = {value}"] if "enum" in shape else [])}
        return found | ({f"{where} is {'empty' if value is None else 'filled'}"} if _can_be_either(shape) else set())

    def mistakes(self) -> list[str]:
        """What is wrong with the files themselves."""
        found, todo = [], [(f"{name}#", self.files[name]) for name in self.files]
        while todo:
            where, shape = todo.pop()
            fields, needed = shape.get("properties", {}), set(shape.get("required", ()))
            found += [f"{where} uses {word!r}, which the check can't read" for word in shape.keys() - KNOWN]
            types = shape.get("type", [])
            found += [
                f"{where} has no type {one!r}"
                for one in ([types] if isinstance(types, str) else types)
                if one not in TYPES
            ]
            found += [
                f"{where} needs the type {one!r}" for word, one in ONLY_FOR.items() if word in shape and types != one
            ]
            found += [f"{where} needs {name!r} and doesn't say what it is" for name in needed - fields.keys()]
            for name in fields.keys() - needed:
                if not fields[name].get("description", "").startswith(OPTIONAL):
                    found.append(f"{where}/properties/{name} isn't always there, so say when: {OPTIONAL} ...")
            if "$ref" in shape:
                try:
                    self.at(self.target(where, shape["$ref"]))
                except (KeyError, IndexError):
                    found.append(f"{where} is about {shape['$ref']}, which isn't there")
            for word in ("properties", "$defs"):
                todo += [(f"{where}/{word}/{name}", part) for name, part in shape.get(word, {}).items()]
            for word in ("allOf", "oneOf"):
                todo += [(f"{where}/{word}/{i}", part) for i, part in enumerate(shape.get(word, ()))]
            todo += [(f"{where}/{word}", shape[word]) for word in ("items", "additionalProperties") if word in shape]
        if found:
            return sorted(found)
        used = self.places()
        parts = {f"{file}#/$defs/{name}" for file, content in self.files.items() for name in content.get("$defs", ())}
        return sorted(f"{part} isn't used" for part in parts - used)

    def _check(self, where: str, value: object, path: str, seen: Seen) -> Iterator[str]:
        """What is wrong with this value. path is where it is in the answer."""
        shape = self.at(where)
        seen(where, value)
        if "$ref" in shape:
            yield from self._check(self.target(where, shape["$ref"]), value, path, seen)
        for i in range(len(shape.get("allOf", ()))):
            yield from self._check(f"{where}/allOf/{i}", value, path, seen)
        if "oneOf" in shape:
            yield from self._one_of(where, value, path, seen)
        if wrong := _wrong(shape, value):
            yield f"{path or 'the answer'} {wrong}"
            return
        for name in shape.get("required", ()):
            if name not in value:
                yield f"{_field(path, name)} is missing"
        known = shape.get("properties", {})
        for name in known.keys() & value.keys() if known else ():
            yield from self._check(f"{where}/properties/{name}", value[name], _field(path, name), seen)
        if "additionalProperties" in shape:
            for name in value.keys() - known.keys():
                yield from self._check(f"{where}/additionalProperties", value[name], f"{path}[{name!r}]", seen)
        if "items" in shape:
            for i, one in enumerate(value):
                yield from self._check(f"{where}/items", one, f"{path}[{i}]", seen)

    def _one_of(self, where: str, value: object, path: str, seen: Seen) -> Iterator[str]:
        """Exactly one of them has to fit. If none does, it says what is wrong with the one that is meant."""
        places = [f"{where}/oneOf/{i}" for i in range(len(self.at(where)["oneOf"]))]
        meant = [place for place in places if self._is_meant(place, value)]
        if not meant:
            says = value
            if isinstance(value, dict):
                says = {name: value[name] for name in SAYS_WHICH if name in value}
            yield f"{path} is {says!r}, and no shape is for that"
            return
        wrong = {place: [*self._check(place, value, path, lambda where, value: None)] for place in meant}
        fits = [place for place in meant if not wrong[place]]
        if len(fits) == 1:
            yield from self._check(fits[0], value, path, seen)
        elif fits:
            yield f"{path} fits {len(fits)} shapes, so the page can't know which it is"
        else:
            yield from min(wrong.values(), key=len)

    def _is_meant(self, where: str, value: object) -> bool:
        """Whether the value says that it's this one, by its type and by the fields that can only be one thing."""
        shape = self.at(where)
        if "$ref" in shape and not self._is_meant(self.target(where, shape["$ref"]), value):
            return False
        if not all(self._is_meant(f"{where}/allOf/{i}", value) for i in range(len(shape.get("allOf", ())))):
            return False
        several = range(len(shape.get("oneOf", ())))
        if several and not any(self._is_meant(f"{where}/oneOf/{i}", value) for i in several):
            return False
        if _wrong({key: shape[key] for key in ("type", "const") if key in shape}, value):
            return False
        fixed = {name: part["const"] for name, part in shape.get("properties", {}).items() if "const" in part}
        return all(name not in value or _same(value[name], only) for name, only in fixed.items())


def _wrong(shape: dict, value: object) -> str | None:
    """What is wrong with the value itself, without what is in it."""
    if "type" in shape:
        types = [shape["type"]] if isinstance(shape["type"], str) else shape["type"]
        if not any(TYPES[one](value) for one in types):
            return f"is {_short(value)}, which isn't {' or '.join(types)}"
    if "const" in shape and not _same(value, shape["const"]):
        return f"is {_short(value)}, which isn't {shape['const']!r}"
    if "enum" in shape and value not in shape["enum"]:
        return f"is {_short(value)}, which isn't on the list"
    if "pattern" in shape and ("\n" in value or not re.search(shape["pattern"], value)):  # $ lets one through
        return f"is {_short(value)}, which isn't written the right way"
    return None


def _can_be_either(shape: dict) -> bool:
    return isinstance(shape.get("type"), list)


def _same(value: object, only: object) -> bool:
    return value == only and isinstance(value, bool) == isinstance(only, bool)  # 1 isn't True


def _short(value: object) -> str:
    text = repr(value)
    return text if len(text) < 80 else f"{text[:80]}..."


def _field(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name
