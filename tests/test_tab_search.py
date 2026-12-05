"""Tab Search: entry metadata, filtering, hidden tabs, and activation."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog

from app.ui.document_tabs import DocumentTabBar, TabSearchDialog


def test_tab_entries_describe_the_open_documents(window_factory, make_pdf) -> None:
    alpha = make_pdf("alpha", pages=2)
    beta = make_pdf("beta-report", pages=3)
    window = window_factory(alpha, beta)

    entries = window.tab_entries()

    assert [entry.title for entry in entries] == ["Alpha", "Beta Report"]
    assert entries[0].active is True
    assert entries[1].active is False
    assert entries[0].location == str(alpha.resolve())
    assert entries[0].page == 0
    assert entries[0].page_count == 2
    assert entries[0].hint == "page 1 of 2"


def test_tab_search_filters_and_focuses_the_chosen_tab(qtbot, window_factory, make_pdf) -> None:
    window = window_factory(make_pdf("alpha"), make_pdf("beta"), make_pdf("gamma"))
    dialog = TabSearchDialog(window.tab_commands(), window.dark_mode, window)
    qtbot.addWidget(dialog)

    dialog.query_input.setText("beta")
    assert [command.title for command in dialog.matching_commands("beta")] == ["Beta"]

    dialog.run_current()
    assert dialog.selected_command is not None
    assert dialog.selected_command.title == "Beta"
    dialog.selected_command.handler()

    assert window.tabs.currentIndex() == 1
    assert window.tabs.count() == 3


def test_tab_search_reaches_tabs_hidden_by_the_bar(qtbot, window_factory, make_pdf) -> None:
    documents = [make_pdf(f"doc-{number}") for number in range(1, 8)]
    window = window_factory(*documents)
    tab_bar = window.tabs.tabBar()
    assert isinstance(tab_bar, DocumentTabBar)
    assert tab_bar.count() == 7
    assert tab_bar.isTabVisible(6) is False

    dialog = TabSearchDialog(window.tab_commands(), window.dark_mode, window)
    qtbot.addWidget(dialog)

    matches = dialog.matching_commands("doc 7")
    assert [command.title for command in matches] == ["Doc 7"]

    matches[0].handler()

    assert window.tabs.currentIndex() == 6
    assert tab_bar.isTabVisible(6) is True
    assert window.tabs.count() == 7


def test_tab_search_with_no_documents_is_a_noop(window_factory, monkeypatch) -> None:
    window = window_factory()
    opened: list[object] = []
    monkeypatch.setattr(
        TabSearchDialog,
        "exec",
        lambda self: opened.append(self) or QDialog.DialogCode.Accepted,
    )

    window.show_tab_search()

    assert opened == []


def test_tab_search_activates_the_tab_after_exec(window_factory, make_pdf, monkeypatch) -> None:
    window = window_factory(make_pdf("alpha"), make_pdf("beta"), make_pdf("gamma"))
    order: list[str] = []

    def fake_exec(self) -> QDialog.DialogCode:
        order.append("exec")
        self.selected_command = self.matching_commands("gamma")[0]
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(TabSearchDialog, "exec", fake_exec)

    window.show_tab_search()

    assert order == ["exec"]
    assert window.tabs.currentIndex() == 2
