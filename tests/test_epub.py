"""EPUB support: reflow, rendering, navigation, persistence, and failures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFileDialog

from app.core.pdf_engine import SUPPORTED_DOCUMENT_SUFFIXES, RenderEngine
from app.main import document_arguments
from app.ui.viewer_tab import DocumentViewerWidget


def page_with_marker(engine: RenderEngine, marker: str) -> int:
    """Return the first post-layout page containing ``marker``."""
    for page_number in range(engine.page_count):
        if engine.search_page(page_number, marker):
            return page_number
    raise AssertionError(f"{marker!r} not found in {engine.file_path.name}")


def test_engine_reflows_epub_into_stable_pages(make_epub) -> None:
    path = make_epub(title="Fixture Title", author="Fixture Author")
    engine = RenderEngine(path)
    second = RenderEngine(path)
    try:
        assert engine.is_epub is True
        assert engine.page_count == second.page_count > 0
        assert engine.title == "Fixture Title"
        assert engine.author == "Fixture Author"
        outline = engine.outline()
        assert [title for _, title, _ in outline] == ["Chapter 1", "Chapter 2", "Chapter 3"]
        assert all(1 <= page <= engine.page_count for _, _, page in outline)
    finally:
        engine.close()
        second.close()


def test_pdf_keeps_native_pages(make_pdf) -> None:
    engine = RenderEngine(make_pdf("plain", pages=4))
    try:
        assert engine.is_epub is False
        assert engine.page_count == 4
    finally:
        engine.close()


def test_epub_renders_searches_and_darkens(make_epub) -> None:
    engine = RenderEngine(make_epub())
    try:
        page_number = page_with_marker(engine, "uniqueword2")
        light = engine.render_page(page_number, QSize(1000, 800))
        dark = engine.render_page(page_number, QSize(1000, 800), dark_mode=True)

        assert not light.isNull()
        assert abs(light.width() / light.height() - 816 / 1056) < 0.02
        assert bytes(light.constBits()) != bytes(dark.constBits())
        assert engine.search_page(page_number, "uniqueword2")
    finally:
        engine.close()


def test_command_line_accepts_epub_only(make_epub, tmp_path: Path) -> None:
    epub = make_epub()
    notes = tmp_path / "notes.txt"
    notes.write_text("not a book", encoding="utf-8")

    assert document_arguments([str(epub)]) == [epub.resolve()]
    assert document_arguments([str(notes), str(tmp_path / "missing.epub")]) == []
    assert ".epub" in SUPPORTED_DOCUMENT_SUFFIXES


def test_open_dialog_opens_epub_and_ignores_other_files(
    monkeypatch, window_factory, make_epub, tmp_path: Path
) -> None:
    epub = make_epub()
    notes = tmp_path / "notes.txt"
    notes.write_text("not a book", encoding="utf-8")
    window = window_factory()

    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(notes), "")
    )
    window.open_document_dialog()
    assert window.tabs.count() == 0

    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *args, **kwargs: (str(epub), "")
    )
    window.open_document_dialog()
    assert window.tabs.count() == 1
    viewer = window.tabs.widget(0)
    assert isinstance(viewer, DocumentViewerWidget)
    assert viewer.engine.is_epub is True


def test_window_navigates_finds_and_bookmarks_epub(window_factory, make_epub) -> None:
    window = window_factory(make_epub())
    viewer = window.tabs.widget(0)
    assert isinstance(viewer, DocumentViewerWidget)
    assert viewer.engine.is_epub is True
    assert viewer.engine.page_count >= 3

    viewer.set_page(1)
    assert viewer.current_page == 1
    assert window.page_status.text() == f"of {viewer.engine.page_count}"

    window.next_page()
    assert viewer.current_page == 2
    window.previous_page()
    assert viewer.current_page == 1

    marker_page = page_with_marker(viewer.engine, "uniqueword2")
    window.find_input.setText("uniqueword2")
    window.find_next()
    assert viewer.current_page == marker_page
    assert "match" in window.find_status.text()

    window.set_dark_mode(True)
    assert viewer.dark_mode is True
    viewer.zoom_in()
    assert viewer.zoom > 1.0

    window.toggle_bookmark()
    book_id = window.book_id_for_viewer(viewer)
    assert window.database.bookmarked_pages(book_id) == [viewer.current_page]
    assert window.database.bookmark_count(book_id) == 1


def test_epub_copy_shares_book_identity(window_factory, make_epub, tmp_path: Path) -> None:
    epub = make_epub()
    window = window_factory(epub)
    viewer = window.tabs.widget(0)
    book_id = window.book_id_for_viewer(viewer)

    copy = tmp_path / "copy.epub"
    shutil.copyfile(epub, copy)

    assert window.database.ensure_book(copy, viewer.engine.title, viewer.engine.author) == book_id


def test_window_restores_epub_page(window_factory, make_epub) -> None:
    epub = make_epub()
    window = window_factory(epub)
    viewer = window.tabs.widget(0)
    assert viewer.engine.page_count >= 2
    viewer.set_page(1)
    window.close()

    restored = window_factory()
    assert restored.tabs.count() == 1
    restored_viewer = restored.tabs.widget(0)
    assert restored_viewer.engine.is_epub is True
    assert restored_viewer.current_page == 1


def test_corrupt_epub_is_reported_without_a_tab(window_factory, make_epub, tmp_path: Path) -> None:
    window = window_factory()
    broken = tmp_path / "broken.epub"
    broken.write_text("this is not an epub", encoding="utf-8")

    assert window.add_document(broken, "Broken") is False
    assert window.tabs.count() == 0
    assert "broken.epub" in window.statusBar().currentMessage()

    assert window.add_document(make_epub(), "Valid") is True
    assert window.tabs.count() == 1


def test_window_starts_empty_for_a_corrupt_epub_session(
    isolated_xdg, window_factory, tmp_path: Path
) -> None:
    broken = tmp_path / "broken.epub"
    broken.write_text("this is not an epub", encoding="utf-8")
    session = isolated_xdg.config / "linux-pdf-reader" / "session.json"
    session.parent.mkdir(parents=True, exist_ok=True)
    session.write_text(
        json.dumps(
            {
                "active_tab_index": 0,
                "dark_mode": True,
                "tabs": [{"file_path": str(broken), "current_page": 0}],
            }
        ),
        encoding="utf-8",
    )

    window = window_factory()

    assert window.tabs.count() == 0


def test_pdf_renamed_epub_stays_pdf(make_pdf, tmp_path: Path) -> None:
    source = make_pdf("mislabeled", pages=2)
    mislabeled = tmp_path / "mislabeled.epub"
    shutil.copyfile(source, mislabeled)

    engine = RenderEngine(mislabeled)
    try:
        assert engine.is_epub is False
        assert engine.page_count == 2
    finally:
        engine.close()
