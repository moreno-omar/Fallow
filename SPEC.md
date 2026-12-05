# SPEC.md — [17-01] EPUB Reading Support

- **Status:** `VERIFIED`
- **Branch:** `feat/phase17-epub-reader` (create from `development` after approval)
- **Date:** `2026-12-05`

## 1. Intent & Scope

- **Why:** Phase 17 lets Fallow open EPUB books with the same reader it already uses for PDFs. PyMuPDF 1.28.2 opens EPUB natively and can reflow it into fixed page dimensions, so the existing page bar, tabs, find, dark mode, bookmarks, notes, outline, and session restore can work unchanged. The observable value is one reading workflow for both formats instead of sending EPUB users to another application.
- **In Scope:**
  - EPUB detection and one-time reflow in `RenderEngine`, so an EPUB exposes a stable `page_count`, renders as page images, and supports text search and an outline exactly like a PDF.
  - A fixed virtual page size for reflowed EPUBs (`816 × 1056` points, US Letter at 96 dpi) so page numbers stay stable across window resizes, sessions, bookmarks, and the outline.
  - Accepting `.epub` in the command line, the Open dialog, and session restore; `.pdf` continues to behave exactly as before.
  - Document-neutral names for the viewer and the window's open/add entry points, so the code no longer claims every document is a PDF.
  - Graceful handling of corrupt, unsupported, or mislabelled EPUB files: no tab, a status-bar message, and no exception escaping into the window constructor.
  - EPUB registration in the desktop entry and AppStream metadata (`application/epub+zip`), plus README and portable-build documentation updates.
  - Hermetic EPUB fixtures and tests covering the engine, window controls, persistence, CLI filtering, and failure handling.
- **Non-Goals (Out of Scope):**
  - Editing, annotating, or converting EPUB files; DRM-protected books.
  - Formats other than `.pdf` and `.epub` (MOBI, AZW3, FB2, CBZ, Markdown, HTML).
  - Dynamic reflow on every window resize. Reflowing at viewport size would change `page_count` and silently move bookmarks, notes, and saved session pages.
  - EPUB-specific CSS fidelity, embedded-font matching, cover browsing, or internal hyperlink navigation; PyMuPDF's pagination is accepted as-is.
  - Continuous scrolling, multi-column layout, and text selection/highlighting (Phase 18).
  - New runtime dependencies, schema changes, or migrations. `pymupdf==1.28.2` already ships in every package.
  - Renaming the application (`Fallow PDF Reader`) or the `pdf_engine.py` module.
- **Open Questions / Clarifications:**
  - None blocking. The following decisions are proposed for approval; if any is rejected, the plan is adjusted before implementation.
    - **Fixed virtual page over viewport reflow:** `816 × 1056` is used for every EPUB. The page is then scaled fit-to-window, and zoom still works. This keeps page-indexed data stable; a resize never renumbers the book.
    - **Document-neutral renames:** `PDFViewerWidget → DocumentViewerWidget`, `add_pdf → add_document`, `open_pdf_dialog → open_document_dialog`. The module and application name stay.
    - **Desktop association:** Fallow registers `application/epub+zip`, so a file manager can open an EPUB in Fallow directly.
    - **Bundled sample:** when running from a source checkout, `books/lewis-carroll_alices-adventures-in-wonderland_john-tenniel.epub` is opened as a sample if it exists; packaged builds skip it because `books/` is git-ignored.

## 2. Behavioral Requirements & Acceptance Criteria

Every criterion must be testable against the running app or the automated suite:

- [x] **AC-1 (engine opens and reflows EPUB):** Given the generated EPUB fixture and the bundled Alice EPUB, when `RenderEngine` is constructed, then `engine.is_epub` is `True`, `page_count` is greater than zero and identical across two constructions of the same file, `title`/`author` come from the EPUB metadata, and `outline()` returns entries whose pages are within `1..page_count`. A PDF reports `is_epub == False` and keeps its native page geometry.
- [x] **AC-2 (render and search):** Given a reflowed EPUB, when `render_page` is called for a text page with a viewport, then it returns a non-null `QImage` with the fixed page's aspect ratio, and dark mode produces different pixels. When `search_page` is asked for a marker word, then it returns rectangles on the matching post-layout page.
- [x] **AC-3 (same reader controls):** Given `books/lewis-carroll_alices-adventures-in-wonderland_john-tenniel.epub` open in `MainWindow`, when the user turns pages with keys or the wheel, enters a page number, presses `Ctrl+F` and searches for `Alice`, toggles dark mode, and zooms, then the page bar reports the post-reflow total (58 pages with PyMuPDF 1.28.2 at the chosen page size), the view follows every action, matches are highlighted, and no PDF-specific code path is required.
- [x] **AC-4 (all open paths):** Given an EPUB path, when it is supplied on the command line (`fallow book.epub`), chosen in the Open dialog, or restored from `session.json`, then it opens as a normal tab; the dialog filter offers PDF and EPUB; a `.txt` or other unsupported suffix is ignored by the CLI and the dialog.
- [x] **AC-5 (persistence and identity):** Given an EPUB at page N, when the window is closed and reopened, then the same tab returns to page N. When a bookmark is toggled, then a `books` row carries the EPUB's title/author, a `bookmarks` row is written, and a byte-identical copy or rename resolves to the same book id (content-hash identity).
- [x] **AC-6 (failure handling):** Given a corrupt `.epub`, when it is opened from the dialog, CLI, or session, then `add_document` returns `False`, no tab is added, a status-bar message names the file, nothing raises out of `MainWindow.__init__`, and the window can still open a valid document afterwards. A PDF whose file name ends in `.epub` is detected by metadata, opens as a PDF, and is not reflowed.
- [x] **AC-7 (packaging and docs):** The desktop entry lists `MimeType=application/pdf;application/epub+zip;`, AppStream advertises both media types and mentions EPUB, `README.md` and `tarball/README.txt` describe EPUB support, and the AppImage/Flatpak/tarball builds need no dependency changes.
- [x] **AC-8 (regression):** Given the full local suite, when `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest` runs, then it exits 0 with all pre-existing PDF tests unchanged and the new EPUB tests passing; importing and constructing `MainWindow` still work.

## 3. Technical Plan

- **Data / Schema Changes:** None. EPUBs use the existing content-hash book identity and per-book notes/bookmarks. `schema.sql` and `PRAGMA user_version` stay at 1.
- **Feasibility Check (already run with the project venv):**
  - `pymupdf 1.28.2` opens the bundled EPUB and reports `metadata["format"] == "EPUB"`.
  - Before layout the document reports 123 pages at `400 × 600`; after `doc.layout(rect=Rect(0, 0, 816, 1056))` it reports 58 pages at `816 × 1056`, with 20 outline entries, working text extraction/search, dark-mode rasterisation, and a layout cost well under a millisecond.
  - `pymupdf.FileDataError` is raised for a non-EPUB file with an `.epub` suffix; a PDF renamed to `.epub` reports `metadata["format"]` as a PDF version and keeps its native pages.
- **Interfaces / Contracts:**
  - `app/core/pdf_engine.py`
    - `SUPPORTED_DOCUMENT_SUFFIXES = frozenset({".pdf", ".epub"})` — the single source of truth for CLI/dialog filtering.
    - `RenderEngine.EPUB_PAGE_WIDTH = 816`, `RenderEngine.EPUB_PAGE_HEIGHT = 1056`.
    - `RenderEngine.is_epub: bool` — set from `document.metadata.get("format", "").upper() == "EPUB"`; the suffix is not trusted because a renamed PDF must still open as a PDF.
    - `RenderEngine.__init__` calls `document.layout(rect=pymupdf.Rect(0, 0, EPUB_PAGE_WIDTH, EPUB_PAGE_HEIGHT))` exactly once for EPUBs, before any page count, outline, search, or render call.
  - `app/ui/viewer_tab.py`: `DocumentViewerWidget` (renamed from `PDFViewerWidget`); its public surface is unchanged.
  - `app/ui/main_window/documents.py`:
    - `add_document(file_path, title, current_page=0) -> bool` — the only path from a path to a tab. Returns `False` and reports a non-fatal message on `pymupdf.FileDataError`, `pymupdf.FileNotFoundError`, or `OSError`.
    - `open_document_dialog()` — title `Open Book`, filter `Books (*.pdf *.epub);;PDF files (*.pdf);;EPUB files (*.epub);;All files (*)`.
    - `add_sample_documents()` — keeps the existing root-relative PDF samples and additionally opens the bundled EPUB from `books/` when present.
  - `app/main.py`: `document_arguments()` accepts both suffixes from `SUPPORTED_DOCUMENT_SUFFIXES`.
  - Internal references in `window.py`, `bookmarks.py`, `find.py`, `navigation.py`, `sidebar.py`, `theme.py`, and the `commands.py` docstring follow the renames. No behaviour changes there.
- **Files to Create / Modify:**
  - `SPEC.md` — this plan.
  - `app/core/pdf_engine.py` — EPUB detection, one-time fixed layout, suffix constant, docstrings.
  - `app/ui/viewer_tab.py` — `DocumentViewerWidget` rename and document-neutral docstrings.
  - `app/ui/main_window/documents.py` — renamed entry points, EPUB filter, sample discovery, failure handling.
  - `app/ui/main_window/window.py` — call `add_document`, update the module/class docstrings.
  - `app/ui/main_window/bookmarks.py`, `find.py`, `navigation.py`, `sidebar.py`, `theme.py`, `commands.py` — import/type rename and wording.
  - `app/main.py` — accept `.epub` on the command line.
  - `tests/conftest.py` — `make_epub` fixture: a valid EPUB 3 archive built with `zipfile` (stored `mimetype`, `META-INF/container.xml`, package OPF, navigation document, XHTML chapters with unique marker words and metadata), independent of `books/`.
  - `tests/test_epub.py` — engine, rendering/search, window navigation/find/dark mode, bookmarks, session restore, CLI filtering, corrupt-file and mislabelled-file cases.
  - `packaging/org.fallow.PdfReader.desktop` — `GenericName`, `Comment`, `MimeType`, `Keywords`.
  - `packaging/org.fallow.PdfReader.metainfo.xml` — summary/description, `<mediatype>application/epub+zip</mediatype>`, release-note entry at release time.
  - `README.md` — tagline, feature bullet, `Ctrl+O` wording, format note.
  - `tarball/README.txt` — portable-build description and example command.
  - `TASKS.md` — a `Phase 17 (EPUB)` section, marked complete during implementation.
  - `logs/2026-12-05_phase17-epub.md` — required daily log entry when the phase is completed.
- **Risks & Edge Cases:**
  - **Pagination is part of the data model.** Bookmarks, notes, and sessions store page indices, so the reflow rectangle must not change casually. Changing `816 × 1056` or upgrading PyMuPDF can renumber a book; the rectangle is a named constant and the pinned version is the compatibility boundary.
  - **No width-adaptive reflow.** A very wide or narrow window shows larger side margins, not re-wrapped text; zoom remains the escape hatch. This is deliberate and documented.
  - **Misleading detection.** If EPUB metadata is unreadable, the file falls back to ordinary MuPDF behaviour; a corrupt file is rejected by `pymupdf.open` instead of producing a phantom tab.
  - **Blank EPUB pages.** A title page can contain only images or no extractable text (the bundled Alice title page is blank textually); rendering still works and search simply reports no matches there.
  - **Page 0 vs. page 1.** All engine and session indices stay zero-based; the outline remains one-based and the existing clamping in the sidebar/viewer handles it.
  - **Large or image-heavy books.** Rasterisation at high zoom can be memory-heavy, exactly as with PDFs today; no new cache or limit is introduced in this phase.
  - **Tests cannot depend on `books/`.** CI has no `books/` directory, so EPUB tests must generate their own archive; the bundled Alice EPUB is verified manually.
  - **Modal dialogs.** The Open dialog is exercised through the suffix/filter helpers and `add_document`, never through a real native `exec()` loop.

## 4. Implementation Tasks

Execute in order after `Status` is set to `APPROVED`:

- [x] **T1:** Add `SUPPORTED_DOCUMENT_SUFFIXES`, EPUB detection, the fixed virtual page constants, and the one-time `layout()` call to `RenderEngine`; verify page count, metadata, outline, search, and raster output directly on the bundled Alice EPUB.
- [x] **T2:** Rename `PDFViewerWidget` to `DocumentViewerWidget`, `add_pdf` to `add_document`, and `open_pdf_dialog` to `open_document_dialog`; update every import, annotation, and docstring.
- [x] **T3:** Accept `.epub` in `app/main.py` and the Open dialog; add the bundled EPUB to sample discovery; make `add_document` return a success flag and turn corrupt/missing files into a status-bar message instead of an exception.
- [x] **T4:** Add the hermetic `make_epub` fixture and `tests/test_epub.py` coverage for AC-1 and AC-2 (metadata, fixed pagination, outline range, raster, search, dark mode).
- [x] **T5:** Add window-level EPUB tests for AC-3 through AC-6: navigation, find, zoom, dark mode, bookmarks/content-hash identity, session save/restore, CLI suffix filtering, corrupt file, and PDF-mislabelled-as-EPUB.
- [x] **T6:** Update the desktop entry, AppStream metadata, `README.md`, `tarball/README.txt`, and `TASKS.md`.
- [x] **T7:** Run `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest`, open the bundled Alice EPUB manually (or under offscreen smoke), and record both results in §5.
- [x] **T8:** Append the daily entry to `logs/2026-12-05_phase17-epub.md` using the sections required by `AGENTS.md`, then prepare the phase release.

## 5. Verification Evidence

*Filled out during Phase 3 before marking complete:*

- **Command Run:** `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest`
- **Result:** `52 passed` — 41 pre-existing PDF/session/storage tests plus 11 new EPUB tests in `tests/test_epub.py`. AC-1/AC-2 are covered by the engine tests (stable 3-page reflow, metadata, outline range, raster aspect ratio, dark-mode pixel change, marker search). AC-3 through AC-6 are covered by the `MainWindow` tests (navigation, find, dark mode, zoom, bookmark/content-hash identity, session restore, CLI/dialog filtering, corrupt file, corrupt-session start, PDF renamed `.epub`). AC-8 is the full-suite run.
- **Manual smoke:** `QT_QPA_PLATFORM=offscreen .venv/bin/python` with the bundled Alice EPUB reported `is_epub: True`, `58` pages, `of 58` in the page bar, `7 of 58` after `set_page(6)`, `1 match on page 7` for `Alice`, and bookmark page `[6]`; the window closed cleanly.
- **Packaging checks:** `desktop-file-validate packaging/org.fallow.PdfReader.desktop` exited 0; `appstreamcli validate --no-net packaging/org.fallow.PdfReader.metainfo.xml` reported `Validation was successful` (only the pre-existing developer-info-missing info). `tarball/README.txt`, `README.md`, and `TASKS.md` were updated for EPUB.
- **Release payload:** `FALLOW_VERSION=0.15.0 bash appimage/build-appimage.sh` produced `dist/Fallow-0.15.0-x86_64.AppImage` (135 MB), and `FALLOW_VERSION=0.15.0 bash tarball/build-tarball.sh --payload build/appimage/Fallow.AppDir` produced `dist/Fallow-0.15.0-x86_64.tar.gz` (149 MB). The packaged interpreter opened the Alice EPUB and reported `True 58` with its title/author, and the payload desktop file carries `MimeType=application/pdf;application/epub+zip;`.
- **Flatpak payload:** `bash flatpak/build-flatpak.sh` built `build/flatpak/org.fallow.PdfReader.flatpak` (86 MB). The build uses `rofiles-fuse` when it is available and only falls back to `--disable-rofiles-fuse` on hosts without it. The exported payload contains the EPUB engine branches, the `Open Book` filter, `MimeType=application/pdf;application/epub+zip;`, and the EPUB AppStream media type. Installing the bundle for a runtime smoke test was not performed (the user-wide install was outside the build request).
