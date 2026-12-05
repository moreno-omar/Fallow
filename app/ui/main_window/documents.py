"""Document lifecycle: opening files, closing tabs, and list-switching tabs.

``add_document`` stays the only place that turns a path into a tab, so a restored
document, a file-picker choice, and a future drag-and-drop all get the same
rendering, navigation, and session behaviour.
"""

from functools import partial
from pathlib import Path

import pymupdf
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDialog, QFileDialog

from app.core.pdf_engine import SUPPORTED_DOCUMENT_SUFFIXES
from app.ui.command_palette import Command
from app.ui.document_tabs import TabEntry, TabSearchDialog
from app.ui.main_window.navigation import NavigationMixin
from app.ui.viewer_tab import DocumentViewerWidget


class DocumentsMixin(NavigationMixin):
    """Create, close, and switch document tabs, including Tab Search.

    Layer 6 of the window mixin chain (after ``NavigationMixin``).
    """

    def create_open_action(self) -> QAction:
        """Create the action that opens the document file picker."""
        open_action = QAction("Open", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_document_dialog)
        return open_action

    def open_document_dialog(self) -> None:
        """Open a selected PDF or EPUB in a new tab."""
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Open Book",
            str(Path.home()),
            "Books (*.pdf *.epub);;PDF files (*.pdf);;EPUB files (*.epub);;All files (*)",
        )
        if not file_name:
            return

        file_path = Path(file_name).resolve()
        if file_path.suffix.lower() not in SUPPORTED_DOCUMENT_SUFFIXES or not file_path.is_file():
            return
        if not self.add_document(file_path, self.tab_title(file_path)):
            return
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
        self.update_tab_bar_visibility()
        self.save_session()

    def add_document(self, file_path: Path, title: str, current_page: int = 0) -> bool:
        """Add a PDF or EPUB viewer as a new document tab.

        A book that cannot be opened is reported in the status bar and skipped.
        A stale session entry or an unreadable file must not abort the launch,
        and the window stays usable for the next document.
        """
        try:
            viewer = DocumentViewerWidget(file_path, self.dark_mode)
        except (pymupdf.FileDataError, pymupdf.FileNotFoundError, OSError) as error:
            self.statusBar().showMessage(
                f"Could not open {file_path.name}: {error}",
                self.STATUS_TIMEOUT_MS,
            )
            return False
        viewer.current_page = min(current_page, viewer.engine.page_count - 1)
        self.connect_viewer(viewer)
        self.tabs.addTab(viewer, title)
        # Titles are elided to fit the tab width, so the tooltip carries the full
        # document name (the absolute path also tells apart equal file names).
        self.refresh_tab_window(self.tabs.currentIndex())
        self.tabs.setTabToolTip(self.tabs.count() - 1, str(file_path))
        if self.tabs.currentWidget() is viewer:
            self.update_page_controls(self.tabs.currentIndex())
        return True

    @staticmethod
    def tab_title(file_path: Path) -> str:
        """Create a readable tab title from a document filename."""
        return file_path.stem.replace("-", " ").title()

    def add_sample_documents(self, repository_root: Path) -> None:
        """Open the sample books of a source checkout, skipping the missing ones.

        The samples sit next to the source and are excluded from version control
        (``.gitignore`` lists ``*.pdf`` and ``books/``), so a Flatpak, AppImage,
        or installed build has none. Missing samples therefore leave the window
        empty rather than failing to start, and the reader picks a document with
        ``Ctrl+O``.
        """
        samples = (
            (Path("alices-adventures-in-wonderland.pdf"), "Alice"),
            (Path("frankenstein.pdf"), "Frankenstein"),
            (
                Path("books") / "lewis-carroll_alices-adventures-in-wonderland_john-tenniel.epub",
                "Alice (EPUB)",
            ),
        )
        for relative_path, title in samples:
            sample_path = repository_root / relative_path
            if sample_path.is_file():
                self.add_document(sample_path, title)

    def close_current_tab(self) -> None:
        """Close the active document tab while keeping the window open."""
        tab_index = self.tabs.currentIndex()
        if tab_index >= 0:
            self.close_tab(tab_index)
            viewer = self.current_viewer()
            if viewer is not None:
                viewer.focus_canvas()

    def close_tab(self, tab_index: int) -> None:
        """Close one document tab while keeping the application open."""
        viewer = self.tabs.widget(tab_index)
        self.tabs.removeTab(tab_index)
        if viewer is not None:
            viewer.dispose()
            viewer.deleteLater()
        if self.tabs.count() == 0:
            self.find_bar.setVisible(False)
            self.find_input.clear()
            self.find_status.clear()
        self.update_tab_bar_visibility()
        self.refresh_tab_window(self.tabs.currentIndex())
        self.save_session()

    def update_tab_bar_visibility(self) -> None:
        """Show the tab strip only when more than one document is open."""
        has_tab_strip = self.tabs.count() > 1
        self.tabs.tabBar().setVisible(has_tab_strip)
        self.overflow_button.setVisible(has_tab_strip)

    def focus_tab(self, tab_index: int) -> None:
        """Activate one open document and hand keyboard focus back to the page."""
        if not 0 <= tab_index < self.tabs.count():
            return
        # Slide the visible window onto the target first, so ``setCurrentIndex``
        # never has to activate a tab the bar is currently hiding.
        self.tabs.tabBar().sync_visible_window(tab_index)
        self.tabs.setCurrentIndex(tab_index)
        viewer = self.current_viewer()
        if viewer is not None:
            viewer.focus_canvas()

    def refresh_tab_window(self, tab_index: int) -> None:
        """Keep the active tab inside the tab bar's five-tab visible window."""
        self.tabs.tabBar().sync_visible_window(tab_index)

    def tab_entries(self) -> list[TabEntry]:
        """Describe every open document for the overflow menu and Tab Search.

        Called on demand rather than cached, so the list is always in step with
        the tab widget even while tabs are being added or closed.
        """
        active_index = self.tabs.currentIndex()
        entries: list[TabEntry] = []
        for index in range(self.tabs.count()):
            viewer = self.tabs.widget(index)
            if not isinstance(viewer, DocumentViewerWidget):
                continue
            entries.append(
                TabEntry(
                    index=index,
                    title=self.tabs.tabText(index),
                    location=str(viewer.engine.file_path),
                    page=viewer.current_page,
                    page_count=viewer.engine.page_count,
                    active=index == active_index,
                )
            )
        return entries

    def tab_commands(self) -> list[Command]:
        """Build one palette entry per open document, each focusing its tab."""
        return [
            Command(entry.title, entry.hint, partial(self.focus_tab, entry.index))
            for entry in self.tab_entries()
        ]

    def show_tab_search(self) -> None:
        """List the open documents and focus the tab the user chooses.

        Like the command palette, the tab is activated only after ``exec()``
        returns, so no tab is closed or re-indexed while the modal list is open.
        """
        commands = self.tab_commands()
        if not commands:
            return
        dialog = TabSearchDialog(commands, self.dark_mode, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_command is not None:
            dialog.selected_command.handler()
