"""The command line: build an index file from JSON lines and ask it questions."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from .api import DocumentError, FormatError, QuernError, Schema, Text
from .index import Index
from .parser import parse_query
from .storage import schema_from_data


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return the exit status: 0, or 1 for a missing document, or 2 for an error."""
    arguments = _arguments().parse_args(argv)
    try:
        if arguments.command == "build":
            return _build(arguments.index, arguments.schema, arguments.documents)
        index = Index.load(arguments.index)
        if arguments.command == "show":
            return _show(index, arguments.key)
        field = arguments.field or _default_field(index.schema)
        query = parse_query(arguments.query, field)
        searcher = index.searcher()
        if arguments.command == "count":
            print(searcher.count(query))
        else:
            for hit in searcher.search(query, arguments.limit):
                print(f"{hit.score:.6f}\t{hit.key}")
        return 0
    except (QuernError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def _arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quern", description="A small full-text search engine.")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="index a file of JSON lines")
    build.add_argument("index", help="the index file to write")
    build.add_argument("schema", help="a JSON file that describes the fields")
    build.add_argument("documents", help='one object {"key": ..., "fields": {...}} on each line')

    for name, summary in (("search", "list the best matches"), ("count", "count the matches")):
        command = commands.add_parser(name, help=summary)
        command.add_argument("index")
        command.add_argument("query", help="see README.md for the syntax")
        command.add_argument("--field", help="the field of words without 'field:' (first Text field)")
        if name == "search":
            command.add_argument("--limit", type=int, default=10)

    show = commands.add_parser("show", help="print one document")
    show.add_argument("index")
    show.add_argument("key")
    return parser


def _build(path: str, schema_path: str, documents_path: str) -> int:
    index = Index(_read_schema(schema_path))
    count = 0
    with open(documents_path, "rb") as stream:
        for number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            where = f"{documents_path}:{number}"
            try:
                record = json.loads(line.decode("utf-8"))
            except ValueError as error:
                raise FormatError(f"{where}: {error}") from error
            if not (
                isinstance(record, dict)
                and isinstance(record.get("key"), str)
                and isinstance(record.get("fields"), dict)
            ):
                raise FormatError(f"{where}: expected a string 'key' and an object 'fields'")
            try:
                index.add(record["key"], record["fields"])
            except DocumentError as error:
                raise DocumentError(f"{where}: {error}") from error
            count += 1
    index.save(path)
    print(f"indexed {count} documents")
    return 0


def _read_schema(path: str) -> Schema:
    with open(path, "rb") as stream:
        content = stream.read()
    try:
        data = json.loads(content.decode("utf-8"))
    except ValueError as error:
        raise FormatError(f"{path}: {error}") from error
    return schema_from_data(data)


def _show(index: Index, key: str) -> int:
    document = index.searcher().get(key)
    if document is None:
        print(f"no document {key!r}", file=sys.stderr)
        return 1
    print(json.dumps(document, indent=2, ensure_ascii=False))
    return 0


def _default_field(schema: Schema) -> str:
    """The first Text field of the schema."""
    for name, kind in schema.fields.items():
        if isinstance(kind, Text):
            return name
    raise FormatError("the index has no Text field; name one with --field")
