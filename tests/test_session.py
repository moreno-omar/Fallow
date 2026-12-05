"""Session persistence: serializer validation and window save/restore."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.session import SessionManager


class ViewerStub:
    """The minimum surface ``SessionManager.save`` reads from a viewer."""

    def __init__(self, file_path: Path, current_page: int = 0, disposed: bool = False) -> None:
        self.engine = SimpleNamespace(file_path=Path(file_path))
        self.current_page = current_page
        self._disposed = disposed


def session_path(xdg) -> Path:
    """Return the session file the manager writes under an isolated config root."""
    return xdg.config / "linux-pdf-reader" / "session.json"


def write_session(xdg, payload: object) -> None:
    """Write a session file as raw JSON, bypassing the serializer."""
    path = session_path(xdg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_save_and_load_round_trip(isolated_xdg, make_pdf) -> None:
    first = make_pdf("first")
    second = make_pdf("second")
    manager = SessionManager()

    manager.save(1, [ViewerStub(first, 2), ViewerStub(second, 0)], dark_mode=False)

    assert manager.session_path == session_path(isolated_xdg)
    assert not manager.session_path.with_suffix(".tmp").exists()
    assert manager.load() == {
        "active_tab_index": 1,
        "dark_mode": False,
        "tabs": [
            {"file_path": str(first.resolve()), "current_page": 2},
            {"file_path": str(second.resolve()), "current_page": 0},
        ],
    }


def test_save_clamps_the_active_index(make_pdf) -> None:
    manager = SessionManager()
    manager.save(99, [ViewerStub(make_pdf("first")), ViewerStub(make_pdf("second"))])
    assert manager.load()["active_tab_index"] == 1

    manager.save(-5, [ViewerStub(make_pdf("third"))])
    assert manager.load()["active_tab_index"] == 0


def test_save_skips_disposed_viewers(make_pdf) -> None:
    manager = SessionManager()
    manager.save(
        0,
        [ViewerStub(make_pdf("kept")), ViewerStub(make_pdf("closed"), disposed=True)],
    )

    assert [tab["current_page"] for tab in manager.load()["tabs"]] == [0]
    assert len(manager.load()["tabs"]) == 1


def test_load_drops_invalid_and_missing_tabs(isolated_xdg, make_pdf, tmp_path) -> None:
    existing = make_pdf("existing")
    write_session(
        isolated_xdg,
        {
            "active_tab_index": 99,
            "dark_mode": "yes",
            "tabs": [
                "not a table",
                {"file_path": str(existing), "current_page": 2},
                {"file_path": str(existing), "current_page": True},
                {"file_path": str(existing), "current_page": -1},
                {"file_path": str(tmp_path / "missing.pdf"), "current_page": 0},
                {"file_path": 123, "current_page": 0},
            ],
        },
    )

    assert SessionManager().load() == {
        "active_tab_index": 0,
        "dark_mode": False,
        "tabs": [{"file_path": str(existing.resolve()), "current_page": 2}],
    }


@pytest.mark.parametrize("payload", ["{", "[]", '{"tabs": "nope"}'])
def test_load_rejects_an_unusable_session(isolated_xdg, payload: str) -> None:
    path = session_path(isolated_xdg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")

    assert SessionManager().load() is None


def test_load_without_a_session_returns_none(isolated_xdg) -> None:
    assert SessionManager().load() is None


def test_window_saves_the_session_on_close(isolated_xdg, window_factory, make_pdf) -> None:
    first = make_pdf("first", pages=4)
    second = make_pdf("second", pages=3)
    window = window_factory(first, second)

    window.tabs.widget(0).set_page(2)
    window.tabs.setCurrentIndex(1)
    window.set_dark_mode(False)
    window.close()

    saved = json.loads(session_path(isolated_xdg).read_text(encoding="utf-8"))
    assert saved == {
        "active_tab_index": 1,
        "dark_mode": False,
        "tabs": [
            {"file_path": str(first.resolve()), "current_page": 2},
            {"file_path": str(second.resolve()), "current_page": 0},
        ],
    }


def test_window_restores_the_saved_session(window_factory, make_pdf) -> None:
    first = make_pdf("first", pages=4)
    second = make_pdf("second", pages=3)
    window = window_factory(first, second)
    window.tabs.widget(1).set_page(2)
    window.tabs.setCurrentIndex(1)
    window.set_dark_mode(False)
    window.close()

    restored = window_factory()

    assert [restored.tabs.tabText(index) for index in range(restored.tabs.count())] == [
        "First",
        "Second",
    ]
    assert restored.tabs.currentIndex() == 1
    assert restored.dark_mode is False
    assert restored.tabs.widget(0).current_page == 0
    assert restored.tabs.widget(1).current_page == 2


def test_restore_prunes_documents_that_have_gone(
    isolated_xdg, window_factory, make_pdf, tmp_path
) -> None:
    kept = make_pdf("kept", pages=2)
    write_session(
        isolated_xdg,
        {
            "active_tab_index": 5,
            "dark_mode": True,
            "tabs": [
                {"file_path": str(kept), "current_page": 1},
                {"file_path": str(tmp_path / "deleted.pdf"), "current_page": 0},
            ],
        },
    )

    window = window_factory()

    assert window.tabs.count() == 1
    assert window.tabs.currentIndex() == 0
    assert window.current_viewer() is not None
    assert window.current_viewer().current_page == 1


def test_window_starts_empty_for_a_corrupt_session(
    isolated_xdg, window_factory
) -> None:
    path = session_path(isolated_xdg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{", encoding="utf-8")

    window = window_factory()

    assert window.tabs.count() == 0
    assert window.dark_mode is True
