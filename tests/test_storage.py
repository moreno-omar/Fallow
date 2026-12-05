"""Library storage and content-hash identity regressions."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from app.core.database import (
    SCHEMA_VERSION,
    TEMPORARY_MODE_MESSAGE,
    Database,
    open_library,
)
from app.core.hashing import content_hash


@pytest.fixture
def database(tmp_path: Path) -> Database:
    """Return an initialised library under this test's temporary directory."""
    library = Database(tmp_path / "library")
    library.initialize()
    return library


def test_content_hash_is_sha256_and_validates_the_algorithm(make_pdf) -> None:
    document = make_pdf("hashed")

    assert content_hash(document) == hashlib.sha256(document.read_bytes()).hexdigest()

    with pytest.raises(ValueError):
        content_hash(document, "md5")


def test_ensure_book_identifies_documents_by_content(database: Database, make_pdf, tmp_path) -> None:
    original = make_pdf("original")
    first_id = database.ensure_book(original)

    renamed = original.rename(tmp_path / "renamed.pdf")
    assert database.ensure_book(renamed) == first_id

    copy = tmp_path / "copy.pdf"
    shutil.copy2(renamed, copy)
    assert database.ensure_book(copy) == first_id

    other_id = database.ensure_book(make_pdf("different"))
    assert other_id != first_id

    assert set(database.locations(first_id)) >= {str(original), str(renamed), str(copy)}
    assert database.primary_location(first_id) == str(original)


def test_initialize_creates_the_schema_only_once(tmp_path: Path) -> None:
    library = Database(tmp_path / "library")
    library.initialize()

    with library.read() as connection:
        assert Database.schema_version(connection) == SCHEMA_VERSION
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert {"books", "book_locations", "notes", "bookmarks"} <= tables

    library.initialize()

    with library.read() as connection:
        assert Database.schema_version(connection) == SCHEMA_VERSION


def test_bookmark_toggle_round_trip(database: Database, make_pdf) -> None:
    book_id = database.ensure_book(make_pdf("bookmarks"))

    assert database.bookmark_count(book_id) == 0
    assert database.toggle_bookmark(book_id, 4) is True
    assert database.is_bookmarked(book_id, 4) is True
    assert database.bookmarked_pages(book_id) == [4]

    assert database.toggle_bookmark(book_id, 4) is False
    assert database.bookmark_count(book_id) == 0

    with pytest.raises(ValueError):
        database.add_bookmark(book_id, -1)


def test_note_lifecycle_keeps_the_body_outside_the_database(database: Database, make_pdf) -> None:
    book_id = database.ensure_book(make_pdf("notes"))
    book = database.book(book_id)
    assert book is not None

    note = database.create_note(book_id, body="# First chapter\nBody", page=2)
    note_path = database.note_file_path(note.file_path)

    assert note.file_path.startswith(f"{book.content_hash}/note-")
    assert note_path.is_file()
    assert database.read_note_body(note.id) == "# First chapter\nBody"

    updated = database.update_note_body(note.id, "# Renamed\nNew body")

    assert updated is not None
    assert updated.title == "Renamed"
    assert note_path.read_text(encoding="utf-8") == "# Renamed\nNew body"

    assert database.delete_note(note.id) is True
    assert not note_path.exists()
    assert not database.book_directory(book.content_hash).exists()


def test_reassign_note_moves_the_file_and_the_row(database: Database, make_pdf) -> None:
    first_id = database.ensure_book(make_pdf("first"))
    second_id = database.ensure_book(make_pdf("second"))
    note = database.create_note(first_id, body="# Transfer me")

    moved = database.reassign_note_book(note.id, second_id)

    assert moved is not None
    assert moved.book_id == second_id
    assert database.note_file_path(moved.file_path).is_file()
    assert not database.note_file_path(note.file_path).exists()
    assert database.notes_for_book(first_id) == []
    assert [stored.id for stored in database.notes_for_book(second_id)] == [note.id]


def test_note_paths_cannot_escape_the_notes_root(database: Database) -> None:
    with pytest.raises(ValueError):
        database.note_file_path("/tmp/escape.md")
    with pytest.raises(ValueError):
        database.book_directory("../escape")


def test_open_library_falls_back_when_the_root_is_unusable(tmp_path: Path) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory", encoding="utf-8")

    library, notice = open_library(blocked)

    try:
        assert notice == TEMPORARY_MODE_MESSAGE
        assert library.temporary is True
        assert library.temporary_reason
        assert library.books() == []
    finally:
        shutil.rmtree(library.data_root, ignore_errors=True)


def test_open_library_uses_the_preferred_root(tmp_path: Path) -> None:
    root = tmp_path / "library"

    library, notice = open_library(root)

    assert notice is None
    assert library.temporary is False
    assert (root / "library.db").is_file()
