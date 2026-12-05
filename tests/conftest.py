"""Shared fixtures for the Phase 16 test suite.

Every test runs headless, against throwaway XDG directories, and with PDFs and
EPUBs it generates itself. That keeps the suite independent of the developer's
real library and of ``books/`` (which is git-ignored and absent from CI).
"""

from __future__ import annotations

import html
import os

# Must be set before Qt creates its platform integration.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import pymupdf
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog

from app.core.pdf_engine import RenderEngine
from app.ui.main_window.window import MainWindow


@dataclass(frozen=True)
class XdgPaths:
    """The isolated XDG directories one test may write to."""

    config: Path
    data: Path
    home: Path


@pytest.fixture(autouse=True)
def isolated_xdg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> XdgPaths:
    """Point every XDG and QSettings lookup at this test's temporary directory.

    ``QSettings.setPath`` is set as well as the environment variables because Qt
    may cache ``QStandardPaths`` defaults for the process; the explicit path keeps
    one test's sidebar layout and session from leaking into the next.
    """
    config = tmp_path / "xdg-config"
    data = tmp_path / "xdg-data"
    home = tmp_path / "home"
    for directory in (config, data, home):
        directory.mkdir()

    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("HOME", str(home))
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(config))
    return XdgPaths(config=config, data=data, home=home)


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory that writes a real, unique multi-page PDF."""
    counter = {"value": 0}

    def build(
        name: str | None = None,
        pages: int = 3,
        text: str | None = None,
        title: str | None = None,
    ) -> Path:
        counter["value"] += 1
        number = counter["value"]
        file_name = name or f"document-{number}"
        path = tmp_path / f"{file_name}.pdf"
        document = pymupdf.open()
        body = text or f"Document {number}"
        for page_number in range(pages):
            page = document.new_page()
            page.insert_text((72, 72), f"{body} page {page_number + 1}")
        if title:
            document.set_metadata({"title": title})
        document.save(path)
        document.close()
        return path

    return build


@pytest.fixture
def make_epub(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory that writes a minimal but valid EPUB 3 book.

    The archive is built here rather than committed, so the suite never depends
    on ``books/`` (which is git-ignored). Each chapter carries a unique marker
    word, which lets a test find the post-reflow page it lands on.
    """
    counter = {"value": 0}

    def build(
        name: str | None = None,
        chapters: int = 3,
        title: str | None = None,
        author: str = "Fixture Author",
    ) -> Path:
        counter["value"] += 1
        number = counter["value"]
        file_name = name or f"book-{number}"
        path = tmp_path / f"{file_name}.epub"
        book_title = title or f"Fixture Book {number}"

        nav_items = "\n".join(
            f'<li><a href="ch{index}.xhtml">Chapter {index}</a></li>'
            for index in range(1, chapters + 1)
        )
        manifest_items = "\n".join(
            f'<item id="ch{index}" href="ch{index}.xhtml" media-type="application/xhtml+xml"/>'
            for index in range(1, chapters + 1)
        )
        spine_items = "\n".join(
            f'<itemref idref="ch{index}"/>' for index in range(1, chapters + 1)
        )
        package = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">urn:uuid:00000000-0000-0000-0000-{number:012d}</dc:identifier>
    <dc:title>{html.escape(book_title)}</dc:title>
    <dc:language>en</dc:language>
    <dc:creator>{html.escape(author)}</dc:creator>
    <meta property="dcterms:modified">2026-01-01T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    {manifest_items}
  </manifest>
  <spine>{spine_items}</spine>
</package>"""
        navigation = f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
  <head><title>Contents</title></head>
  <body><nav epub:type="toc"><ol>{nav_items}</ol></nav></body>
</html>"""
        container = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""

        with ZipFile(path, "w") as archive:
            archive.writestr("mimetype", "application/epub+zip", compress_type=ZIP_STORED)
            archive.writestr("META-INF/container.xml", container)
            archive.writestr("OEBPS/content.opf", package)
            archive.writestr("OEBPS/nav.xhtml", navigation)
            for index in range(1, chapters + 1):
                body = " ".join(
                    f"Sentence {index}-{sentence} of the fixture chapter with uniqueword{index}."
                    for sentence in range(1, 61)
                )
                chapter = f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
  <head><title>Chapter {index}</title></head>
  <body><h1>Chapter {index}</h1><p>{body}</p></body>
</html>"""
                archive.writestr(f"OEBPS/ch{index}.xhtml", chapter)
        return path

    return build


@pytest.fixture
def render_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace real rasterisation with a tiny image.

    The window tests cover control flow and state, not pixels; rendering every
    page at the offscreen viewport size would only add time and geometry noise.
    """

    def fake_render(
        self: RenderEngine,
        page_number: int,
        viewport_size,
        dark_mode: bool = False,
        zoom: float = 1.0,
        highlights=(),
        active_highlight: int = -1,
    ) -> QImage:
        image = QImage(4, 4, QImage.Format.Format_RGB888)
        image.fill(0)
        return image

    monkeypatch.setattr(RenderEngine, "render_page", fake_render)


@pytest.fixture
def window_factory(
    qtbot,
    isolated_xdg: XdgPaths,
    render_stub: None,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[..., MainWindow]]:
    """Return a factory that builds and tears down ``MainWindow`` instances.

    The fixture depends on ``isolated_xdg`` explicitly so its teardown closes the
    windows while the temporary config is still in place; otherwise Qt's
    ``closeEvent`` would write a session into the developer's real config.
    """
    created: list[MainWindow] = []
    monkeypatch.setattr(MainWindow, "showMaximized", lambda self: None)
    monkeypatch.setattr(MainWindow, "add_sample_documents", lambda self, root: None)

    def build(*documents: Path) -> MainWindow:
        window = MainWindow([Path(document) for document in documents])
        qtbot.addWidget(window)
        created.append(window)
        return window

    yield build

    for window in created:
        window.close()
        window.deleteLater()


@pytest.fixture
def accept_with(monkeypatch: pytest.MonkeyPatch) -> Callable[[type[QDialog], str], None]:
    """Return a helper that makes a dialog accept the best match for a query.

    The real ``exec()`` would start a nested modal loop and block the test, so
    the fake selects a row exactly as ``run_current`` would and returns
    ``Accepted``. Dialog filtering itself is covered by direct tests.
    """

    def install(dialog_class: type[QDialog], query: str) -> None:
        def fake_exec(self) -> QDialog.DialogCode:
            matches = self.matching_commands(query)
            self.selected_command = matches[0] if matches else None
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(dialog_class, "exec", fake_exec)

    return install
