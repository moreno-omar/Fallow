# TASKS.md - Phase 15:
- [x] create flatpak
- [x] create appimage

# TASKS.md - Phase 16:
- [x] publish AppImage and Flatpak as GitHub Releases from CI

# TASKS.md - Phase 17:
- [x] ship a portable tarball with an `install.sh` that needs no build tools
- [x] pack the AppImage and the tarball from one staged payload
- [x] publish `SHA256SUMS` with every release
- [x] add `uninstall.sh` that keeps the reader's library, bookmarks and notes

# TASKS.md - Phase 16 (Testing):
- [x] add a pytest + pytest-qt harness with offscreen Qt, isolated XDG directories, and generated PDFs
- [x] test activating actions with the command palette
- [x] test tab search, including tabs hidden by the tab bar
- [x] test saving and restoring the session
- [x] test library storage and content-hash identity regressions
- [x] run the suite in CI on every push and pull request
