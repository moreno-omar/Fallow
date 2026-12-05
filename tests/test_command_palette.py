"""Command palette filtering, keyboard handling, and deferred execution."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog

from app.ui.command_palette import Command, CommandPalette, fuzzy_score


def make_command(title: str, shortcut: str = "") -> Command:
    """Return a command whose handler is irrelevant to filtering tests."""
    return Command(title, shortcut, lambda: None)


def test_fuzzy_score_requires_an_ordered_subsequence() -> None:
    assert fuzzy_score("dm", "Dark Mode") > 0
    assert fuzzy_score("zz", "Dark Mode") == -1
    assert fuzzy_score("", "Dark Mode") == 0
    assert fuzzy_score("dark", "Dark Mode") > fuzzy_score("ark", "Dark Mode")


def test_shortcut_query_is_matched_without_the_plus() -> None:
    command = make_command("Bookmark Page", "Ctrl+B")
    assert CommandPalette.score_command("ctrl+b", command) is not None
    assert CommandPalette.score_command("ctrlb", command) is not None


def test_empty_query_keeps_order_and_caps_the_popup(qtbot) -> None:
    commands = [make_command(f"Command {number}") for number in range(12)]
    palette = CommandPalette(commands)
    qtbot.addWidget(palette)

    assert [command.title for command in palette.matching_commands("")] == [
        f"Command {number}" for number in range(CommandPalette.MAX_RESULTS)
    ]


def test_unmatched_query_returns_no_rows(qtbot) -> None:
    palette = CommandPalette([make_command("Dark Mode"), make_command("Find")])
    qtbot.addWidget(palette)

    assert palette.matching_commands("zzz") == []


def test_window_commands_exclude_the_palette_itself(window_factory) -> None:
    window = window_factory()
    titles = [command.title for command in window.collect_commands()]

    assert "Command Palette" not in titles
    assert {"Dark Mode", "Bookmark Page", "Tab Search", "Next Page", "Previous Page"} <= set(titles)


def test_query_prefers_the_expected_commands(qtbot, window_factory) -> None:
    window = window_factory()
    palette = CommandPalette(window.collect_commands())
    qtbot.addWidget(palette)

    assert palette.matching_commands("dm")[0].title == "Dark Mode"
    assert palette.matching_commands("ctrl+b")[0].title == "Bookmark Page"


def test_enter_accepts_the_highlighted_command(qtbot) -> None:
    palette = CommandPalette([make_command("Dark Mode"), make_command("Find")])
    qtbot.addWidget(palette)
    palette.query_input.setText("dm")

    qtbot.keyClick(palette.query_input, Qt.Key.Key_Return)

    assert palette.selected_command is not None
    assert palette.selected_command.title == "Dark Mode"
    assert palette.result() == QDialog.DialogCode.Accepted


def test_arrow_keys_move_the_highlight(qtbot) -> None:
    palette = CommandPalette([make_command("First"), make_command("Second")])
    qtbot.addWidget(palette)

    qtbot.keyClick(palette.query_input, Qt.Key.Key_Down)
    assert palette.result_list.currentRow() == 1
    qtbot.keyClick(palette.query_input, Qt.Key.Key_Up)
    assert palette.result_list.currentRow() == 0


def test_escape_rejects_the_palette(qtbot) -> None:
    palette = CommandPalette([make_command("Dark Mode")])
    qtbot.addWidget(palette)

    qtbot.keyClick(palette, Qt.Key.Key_Escape)

    assert palette.selected_command is None
    assert palette.result() == QDialog.DialogCode.Rejected


def test_palette_runs_the_handler_only_after_exec(window_factory, monkeypatch) -> None:
    window = window_factory()
    order: list[str] = []

    monkeypatch.setattr(
        window,
        "collect_commands",
        lambda: [Command("Test Command", "", lambda: order.append("handler"))],
    )

    def fake_exec(self) -> QDialog.DialogCode:
        order.append("exec")
        self.selected_command = self.matching_commands("test")[0]
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(CommandPalette, "exec", fake_exec)

    window.show_command_palette()

    assert order == ["exec", "handler"]


def test_palette_dark_mode_entry_toggles_the_theme(window_factory, accept_with) -> None:
    window = window_factory()
    assert window.dark_mode is True

    accept_with(CommandPalette, "dm")
    window.show_command_palette()

    assert window.dark_mode is False


def test_palette_bookmark_entry_writes_to_the_library(window_factory, make_pdf, accept_with) -> None:
    window = window_factory(make_pdf("bookmarkable"))
    viewer = window.current_viewer()
    assert viewer is not None
    book_id = window.book_id_for_viewer(viewer)

    accept_with(CommandPalette, "bookmark")
    window.show_command_palette()

    assert window.database.bookmark_count(book_id) == 1


def test_palette_zoom_entry_changes_the_viewer(window_factory, make_pdf, accept_with) -> None:
    window = window_factory(make_pdf("zoomable"))
    viewer = window.current_viewer()
    assert viewer is not None
    assert viewer.zoom == 1.0

    accept_with(CommandPalette, "zoom in")
    window.show_command_palette()

    assert viewer.zoom > 1.0


def test_palette_next_page_entry_advances_the_viewer(window_factory, make_pdf, accept_with) -> None:
    window = window_factory(make_pdf("pages", pages=3))
    viewer = window.current_viewer()
    assert viewer is not None

    accept_with(CommandPalette, "next page")
    window.show_command_palette()

    assert viewer.current_page == 1


def test_rejected_palette_runs_no_handler(window_factory, monkeypatch) -> None:
    window = window_factory()
    before = window.dark_mode
    monkeypatch.setattr(CommandPalette, "exec", lambda self: QDialog.DialogCode.Rejected)

    window.show_command_palette()

    assert window.dark_mode is before
