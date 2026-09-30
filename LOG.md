# LOG

Append each session's commands + key output, dated. Raw outputs go in `logs/`.

## 2026-09-30 — Session 1 (cloud, no device access)
- Linux cloud container; cannot reach the Mac or USB. No device commands run.
- No write/flash/erase/partition commands run.
- Scaffolded dumps/, logs/, tools/, .gitignore, LOG.md; added CLAUDE.md.
- Researched untocodes/lenovo-cube-hacking notes (USB, Flashing, AVB, Basics). XDA thread blocked by proxy; partial info via web search only.
- TODO (on Mac): check `uname -m`, brew, python3; install android-platform-tools, libusb, mtkclient venv in tools/mtkclient.

## 2026-09-30 — Mac environment (reported by Chris)
- `uname -m` → arm64 (Apple Silicon, MacBook Air)
- `brew --version` → command not found (Homebrew not installed)
- `python3 --version` → Python 3.9.6 (system)
- Plan: install Homebrew, android-platform-tools, libusb, python@3.12; mtkclient venv in tools/mtkclient/venv.

## Phase 3 results table
| Test | Result |
|------|--------|
