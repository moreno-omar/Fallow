# SPEC.md — [16-01] Core Functionality Test Suite

- **Status:** `VERIFIED`
- **Branch:** `test/phase16-core-tests` (create from `development` after approval)
- **Date:** `2026-12-05`

## 1. Intent & Scope

- **Why:** Phase 16 exists to make refactoring safe. Today the core flows (session persistence, command dispatch, tab registry, library storage) are only covered by manual clicking, and `testing_plans.md` is a hand-run checklist. A small, fast, hermetic test suite lets a refactor prove it preserved behaviour before a release is cut.
- **In Scope:**
  - `pytest` + `pytest-qt` harness: offscreen Qt, isolated XDG config/data roots, generated PDF fixtures (no dependency on `books/`, which is git-ignored).
  - Command palette: ranking/filtering, keyboard selection, deferred execution, and activation of representative actions.
  - Tab Search: entry building from open tabs, filtering, hidden-tab reachability, and tab activation.
  - Session persistence: `SessionManager` serialization/validation plus `MainWindow` save-on-close and restore-on-start.
  - Core storage regression tests that the UI flows depend on: content-hash book identity, bookmarks, notes, schema initialisation, temporary-library fallback.
  - Dev-only tooling and docs: `requirements-dev.txt`, `pytest.ini`, a PR/push CI test workflow, and a short README testing section.
- **Non-Goals (Out of Scope):**
  - Pixel/raster fidelity, dark-mode LUT maths, screenshot comparison, exact layout geometry.
  - Driving native file dialogs or real modal `exec()` loops end-to-end.
  - Packaging tests for AppImage, Flatpak, or the portable tarball.
  - Coverage thresholds, benchmarks, mutation testing.
  - EPUB support (Phase 17), schema v2 migrations, PostgreSQL.
  - Behavioural changes to the application; the suite must describe current behaviour, not redesign it.
- **Open Questions / Clarifications:**
  - Resolved 2026-12-05: storage/hashing regression tests (AC-6) are **in scope**.
  - Resolved 2026-12-05: add a separate push/PR `tests.yml` workflow; releases stay tag-only.
  - Resolved 2026-12-05: pin exact versions from the first green local run (`pytest==9.2.0`, `pytest-qt==4.5.0`).

## 2. Behavioral Requirements & Acceptance Criteria

Every criterion must be testable against the running app / suite:

- [x] **AC-1 (session save):** Given two generated PDFs opened in a `MainWindow` with distinct current pages, a chosen active tab, and dark mode toggled off, when the window is closed, then `$XDG_CONFIG_HOME/linux-pdf-reader/session.json` contains both resolved paths, their zero-based `current_page` values, the `active_tab_index`, and `dark_mode: false`, and no `session.json.tmp` file is left behind.
- [x] **AC-2 (session restore):** Given a saved `session.json`, when a new `MainWindow` starts with no command-line documents, then it reopens exactly those tabs at those pages with the saved active tab and theme; an entry whose file was deleted is dropped and the active index is clamped to the remaining tabs; a corrupt or schema-invalid session is ignored and the window starts empty instead of raising.
- [x] **AC-3 (palette filtering):** Given the command list collected from the window's menus and viewer keys, when the user types `dm`, `dark`, or `ctrl+b`, then `Dark Mode` / `Bookmark Page` is ranked first; a query that matches nothing yields zero rows; an empty query keeps menu order and is capped at 8 rows; the `Command Palette` action itself is absent from its own list.
- [x] **AC-4 (palette activation):** Given the palette is open and a command row is chosen, when the dialog is accepted (Enter or click), then the handler runs exactly once **after** `exec()` returns and produces the same observable effect as the menu action: dark mode flips, a bookmark row is written to the library, zoom changes, or the active page advances. When the dialog is rejected (Esc), no handler runs.
- [x] **AC-5 (tab search):** Given 7 open documents (so the tab bar hides some), when Tab Search is queried by a document name, then the matching commands are the open documents, including tabs outside the 5-tab visible window (cap 20), and choosing one activates exactly that tab index while leaving every tab open. With no documents open, Tab Search does not open a dialog.
- [x] **AC-6 (core storage):** Given real PDF files, when `ensure_book` is called for a copy and a renamed copy, then both resolve to the same book id, while different bytes yield a different id; bookmark toggle adds/removes a page and counts correctly; a note is created, retitled on body update, and deleted together with its Markdown file and empty book directory; calling `initialize()` twice on one root is a no-op; an unusable data root makes `open_library` return a temporary library plus the degraded-mode message.
- [x] **AC-7 (harness quality):** Given a clean checkout with `.venv`, when `.venv/bin/python -m pytest` runs with `QT_QPA_PLATFORM=offscreen`, then the suite exits 0, requires no network, writes only under `tmp_path`, leaves no windows or temp libraries behind, and finishes in under ~60 s; importing `app.main` and constructing `MainWindow` still work unchanged.

## 3. Technical Plan

- **Data / Schema Changes:** None. Tests create their own SQLite libraries and note directories under `tmp_path`; `schema.sql` and `PRAGMA user_version` stay at 1.
- **Interfaces / Contracts:**
  - **No production API changes.** Test seams are built exclusively with monkeypatching:
    - `CommandPalette.exec` / `TabSearchDialog.exec` → fake that selects a row by query and returns `QDialog.DialogCode.Accepted`, so deferred-execution logic is exercised without a nested modal loop.
    - `RenderEngine.render_page` → tiny `QImage` stub in window tests (control-flow tests, not pixels).
    - `MainWindow.showMaximized` → no-op where window-manager work would only add flakiness.
  - **New dev-only contract:** `python -m pytest` from the repository root must work with `QT_QPA_PLATFORM=offscreen`; `pytest.ini` sets `testpaths = tests` and quiet output.
  - **Fixtures (in `tests/conftest.py`):**
    - `isolated_xdg` (autouse): `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, and `HOME` point into `tmp_path`; every window fixture depends on it explicitly so Qt teardown runs before the env is restored.
    - `sample_pdf` factory: writes a real multi-page PDF with PyMuPDF, unique text and metadata per document; returns its path.
    - `window` factory: builds `MainWindow([...pdfs])`, registers it with `qtbot`, stubs rasterisation, and closes it during teardown.
    - `accept_dialog(dialog_class, query)` helper: monkeypatches `exec` to select the best matching command and accept.
  - **Test execution strategy:** local-first, CI as the gate.
    - **Local (development loop):** `.venv/bin/python -m pytest` is the primary feedback loop — run the focused file while editing (`pytest tests/test_command_palette.py -q -x`) and the full suite before pushing. A desktop session can also run without `QT_QPA_PLATFORM=offscreen` for interactive debugging.
    - **CI (enforcement):** `tests.yml` runs the same command on a clean runner for every push/PR, so a broken refactor cannot merge just because one developer's machine happens to have different libraries. CI is not the debugging loop: its install cost and queue time make it too slow for iteration, and offscreen failures are harder to inspect.
    - Neither replaces the other; the suite is written to be hermetic so both paths execute the same tests.
  - **Test inventory (new files):**
    - `tests/test_command_palette.py` — AC-3/AC-4: `fuzzy_score` ordering and `-1` non-match, shortcut normalisation (`ctrl+b`), empty/no-match queries, palette excludes itself, Enter accepts, Esc rejects, one-shot execution, dark-mode/bookmark/zoom/page effects.
    - `tests/test_tab_search.py` — AC-5: `tab_entries` titles/pages/active flag, filtering by name, hidden 6th/7th tab reachable, activation focuses the exact index, empty list is a no-op, deferred activation.
    - `tests/test_session.py` — AC-1/AC-2: serializer round-trip with lightweight viewer stubs, atomic write, index clamping, invalid JSON/shape/dark-mode handling, missing files pruned, full `MainWindow` save → restore cycle and deleted-file restore.
    - `tests/test_storage.py` — AC-6: content-hash identity across copy/rename, bookmark toggle, note lifecycle, schema idempotence, temporary fallback (with cleanup of the throwaway directory).
- **Files to Create / Modify:**
  - `SPEC.md` — this plan.
  - `requirements-dev.txt` — `pytest`, `pytest-qt` (dev only; runtime `requirements.txt` unchanged).
  - `pytest.ini` — `testpaths`, quiet defaults, no coverage gate.
  - `tests/conftest.py` — offscreen env, XDG isolation, PDF and window factories, dialog helper.
  - `tests/test_command_palette.py` — palette tests.
  - `tests/test_tab_search.py` — tab search tests.
  - `tests/test_session.py` — session tests.
  - `tests/test_storage.py` — database/hashing tests.
  - `.github/workflows/tests.yml` — push/PR job: Python 3.13, `pip install -r requirements.txt -r requirements-dev.txt`, Qt offscreen libs, `python -m pytest -q`.
  - `README.md` — short "Running the tests" subsection under Build/Quickstart.
  - `AGENTS.md` — replace the blanket "skip testing" default with "run the Phase 16 suite before refactors/releases; new tests are expected for core changes".
  - `TASKS.md` — Phase 16 test tasks, marked complete during execution.
- **Risks & Edge Cases:**
  - **Qt without a display:** the offscreen platform still needs `libgl1`, `libegl1`, `libxkbcommon0`, `libdbus-1-3`, `libfontconfig1` in CI; install them before pytest.
  - **Pinned PySide6 vs Python 3.14:** `requirements.txt` pins 6.11.2; if no wheel exists for the local 3.14 interpreter, create `.venv` with an available 3.12/3.13 (or approve a pin bump in both `requirements.txt` and `packaging/requirements-runtime.txt`). Do not silently change runtime pins inside this phase.
  - **QSettings/session bleed between tests:** one test can leak sidebar layout or session state into another through the real config dir. The autouse XDG fixture plus window-fixture teardown ordering prevents it; a dedicated test asserts two fixtures resolve to different roots.
  - **Modal loops:** never call real `exec()` in tests; the fake `exec` covers accept/reject and keeps the suite non-blocking.
  - **Raster cost and geometry flakiness:** window tests stub `render_page`; the real engine is exercised only for `page_count`, `outline`, and `search_page`, never for pixel output.
  - **Sample PDFs are git-ignored:** fixtures must generate documents, never read `books/` or repository-root PDFs.
  - **Temp-library leak:** `open_library` fallback creates a directory under the system temp root; the fallback test removes it in `finally` (or a fixture), so the suite leaves nothing behind.

## 4. Implementation Tasks

Execute in order after `Status` is set to `APPROVED`:

- [x] **T1:** Create `.venv`, install `requirements.txt` plus `requirements-dev.txt`, add `pytest.ini`, and confirm `pytest --collect-only` works offscreen.
- [x] **T2:** Build `tests/conftest.py`: offscreen env before Qt import, autouse XDG isolation, generated-PDF factory, `MainWindow` factory with render stub, and the fake-`exec` helper.
- [x] **T3:** Write command palette tests (fuzzy ranking, shortcut matching, Enter/Esc, deferred one-shot execution, dark-mode/bookmark/zoom/page effects).
- [x] **T4:** Write Tab Search tests (entry metadata, filtering, hidden-tab reachability, exact tab activation, empty state).
- [x] **T5:** Write session tests (serializer unit cases and full save-on-close/restore-on-start integration, including pruning and clamping).
- [x] **T6:** Write storage/hashing regression tests (identity, bookmarks, notes, schema idempotence, temporary fallback).
- [x] **T7:** Add `.github/workflows/tests.yml` and verify the exact CI command locally.
- [x] **T8:** Update `README.md`, `AGENTS.md`, and `TASKS.md`; run the full suite, record verification output in this spec, and append the daily log entry under `logs/`.

## 5. Verification Evidence

- **Command Run:** `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest`
- **Result:** `41 passed in 1.06s` — all AC-1 through AC-7 are covered by `tests/test_session.py`, `tests/test_command_palette.py`, `tests/test_tab_search.py`, and `tests/test_storage.py`. The import smoke check `QT_QPA_PLATFORM=offscreen .venv/bin/python -c "import app.main; from app.ui.main_window import MainWindow"` also passed (`app imports ok`). T1–T7 were not yet run through GitHub Actions; `tests.yml` mirrors the locally verified command.
