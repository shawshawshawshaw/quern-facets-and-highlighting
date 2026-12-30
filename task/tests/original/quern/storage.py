"""Saved indexes: a JSON file with a format mark, a version, the schema and the documents.

Only what defines the state is written: the schema and the live documents, in the order of the state.
Segments and postings are built again when the file is loaded. The layout of version 1 is::

    {
      "format": "quern-index",
      "version": 1,
      "schema": {
        "fields": {"body": {"type": "text", "gap": 100}, "brand": {"type": "keyword"}},
        "stopwords": ["a", "the"],
        "synonyms": {"tv": ["television"]}
      },
      "documents": [{"key": "p1", "fields": {"body": ["..."], "brand": ["..."]}}]
    }

Lone surrogates, which a ``str`` may hold, are written as they are so that they come back unchanged.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .api import Field, FormatError, Keyword, Number, Schema, Text, Value

FORMAT = "quern-index"
VERSION = 1

_ENCODING = "utf-8"
_ERRORS = "surrogatepass"
_PLAIN_KINDS: dict[str, type[Keyword] | type[Number]] = {"keyword": Keyword, "number": Number}


def schema_to_data(schema: Schema) -> dict[str, Any]:
    """The schema as plain JSON data."""
    fields: dict[str, dict[str, Any]] = {}
    for name, kind in schema.fields.items():
        fields[name] = {"type": type(kind).__name__.lower()}
        if isinstance(kind, Text):
            fields[name]["gap"] = kind.gap
    return {
        "fields": fields,
        "stopwords": sorted(schema.stopwords),
        "synonyms": {word: list(entries) for word, entries in schema.synonyms.items()},
    }


def schema_from_data(data: object) -> Schema:
    """The reverse of ``schema_to_data``; ``stopwords``, ``synonyms`` and ``gap`` may be left out.

    Raises ``FormatError`` if the data does not describe a schema.
    """
    if not isinstance(data, dict) or not isinstance(data.get("fields"), dict):
        raise FormatError("a schema is an object with an object 'fields'")
    fields = {name: _field_from_data(name, description) for name, description in data["fields"].items()}
    synonyms = data.get("synonyms", {})
    if not isinstance(synonyms, dict):
        raise FormatError("'synonyms' must be an object")
    return Schema(
        fields=fields,
        stopwords=frozenset(_strings(data.get("stopwords", []), "'stopwords'")),
        synonyms={word: tuple(_strings(entries, "a synonym list")) for word, entries in synonyms.items()},
    )


def _field_from_data(name: str, description: object) -> Field:
    if not isinstance(description, dict):
        raise FormatError(f"field {name!r} must be an object")
    kind = description.get("type")
    if kind == "text":
        gap = description.get("gap", Text.gap)
        if type(gap) is not int:
            raise FormatError(f"field {name!r}: 'gap' must be an integer")
        return Text(gap)
    if isinstance(kind, str) and kind in _PLAIN_KINDS:
        return _PLAIN_KINDS[kind]()
    raise FormatError(f"field {name!r} has an unknown type: {kind!r}")


def _strings(data: object, what: str) -> list[str]:
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise FormatError(f"{what} must be a list of strings")
    return data


def write(path: str, schema: Schema, documents: Iterable[tuple[str, Mapping[str, Sequence[Value]]]]) -> None:
    """Write a saved index to ``path`` through a temporary file in the same directory."""
    data = {
        "format": FORMAT,
        "version": VERSION,
        "schema": schema_to_data(schema),
        "documents": [
            {"key": key, "fields": {name: list(values) for name, values in fields.items()}}
            for key, fields in documents
        ],
    }
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    try:
        with open(handle, "w", encoding=_ENCODING, errors=_ERRORS) as stream:
            json.dump(data, stream, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def read(path: str) -> tuple[Schema, list[tuple[str, dict[str, Any]]]]:
    """The schema and the documents of a saved index.

    Raises ``FormatError`` if the file is something else; ``OSError`` passes through. Whether the documents
    fit the schema is left to ``Index.add``.
    """
    with open(path, "rb") as stream:
        content = stream.read()
    try:
        data = json.loads(content.decode(_ENCODING, _ERRORS))
    except (ValueError, RecursionError) as error:
        raise FormatError(f"{path}: not a saved index: {error}") from error
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise FormatError(f"{path}: not a saved index")
    version = data.get("version")
    if type(version) is not int or version != VERSION:
        raise FormatError(f"{path}: unsupported version: {version!r}")
    records = data.get("documents")
    if not isinstance(records, list):
        raise FormatError(f"{path}: 'documents' must be a list")
    documents: dict[str, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise FormatError(f"{path}: a document must be an object")
        key, fields = record.get("key"), record.get("fields")
        if not isinstance(key, str) or not isinstance(fields, dict) or key in documents:
            raise FormatError(f"{path}: a document needs a key of its own and an object 'fields'")
        documents[key] = fields
    return schema_from_data(data.get("schema")), list(documents.items())
