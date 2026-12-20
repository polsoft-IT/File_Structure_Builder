# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- "🔍 Scan folder…" (Ctrl+Shift+S) scans a real directory into the tree and
  shows the resulting structure (folders first, then files).
- A "📄 Show files" toggle on the toolbar and in the View menu hides file nodes
  so the tree can be viewed with folders only.
- A "Description" toolbar button and the `Ctrl+E` shortcut for editing a node's
  description/tag (previously only in the right-click menu).
- "Copy structure for AI" copies the whole tree, with descriptions, as plain text.
- "Export structure as Markdown" writes the described tree to a `.md` file.
- A `langs/` folder with JSON language packs (English, Polish, German, Spanish,
  French) and the `fsb_i18n` module — a dependency-free translation layer that
  uses the English source text as the lookup key and falls back to the original
  string when an entry is missing. New strings can be translated incrementally.
- A "🌐 Languages" menu in the menu bar lists every language found in `langs/`
  and switches the UI immediately; the choice is remembered between sessions.

### Changed

- The window chrome (menus, toolbar, panel titles, tabs, status bar, window
  title) is now translated on the fly when the language is changed.
- The right panel (File Content + Notepad) is hidden on startup. Three toggle
  buttons at the right end of the toolbar — one per panel (file structure,
  preview, content & notes) — show and hide each panel independently to free
  up space.

### Fixed

- The "🎨 Node color and icon" menu action no longer receives `False` as the
  selected item, which previously made it return immediately.

## [1.5.0] - 2026-12-20

### Added

- `fsb_core` module: a GUI-agnostic core shared by the desktop app and the CLI.
- Declarative structure input from JSON/YAML/XML documents or a pasted ASCII
  tree (`├──`/`└──` connectors); the CLI also reads a structure from stdin (`-`).
- Collision policies (`error`, `force`, `skip`, `merge`) with explicit CLI flags
  (`--force`/`--overwrite`, `--skip`, `--merge`); the default refuses to touch
  a non-empty output directory.
- Dry-run preview that prints the planned CREATE/OVERWRITE/SKIP actions without
  writing to disk.
- Path validation: traversal protection, single-component name checks, Windows
  reserved-name handling, and a path-length limit (259 characters).
- Generation engine with atomic writes, rollback of created files/dirs on
  failure, and a partial report carried by `GenerationError.report`.
- Concise run summary (created/overwritten/skipped/reused) and CLI exit codes
  (0 success, 2 usage, 3 validation, 4 collision, 5 I/O).
- Rotating file log and a global exception hook that reports unexpected errors.
- Remembered window geometry, splitter sizes, and the last used directory.
- Search-match highlighting in the structure tree.
- Plain TXT tree mode (connector-only, no icons or metadata) for preview and export.
- `LICENSE` (MIT), `CHANGELOG.md`, CI workflow, and pre-commit configuration.

### Changed

- The desktop GUI reuses the shared generation engine, so the app and CLI share
  one collision/rollback implementation.
- YAML save moved to `Ctrl+Shift+Y` to resolve the shortcut clash with Redo (`Ctrl+Y`).
- Unified user-facing messages to English across the app and CLI.
- TXT output now mirrors the on-screen preview tree and round-trips correctly.

### Fixed

- Node names are validated against Windows reserved names and invalid characters.
- Post-generation commands now run without `shell=True`.
- Structure files are written atomically to avoid partially written output.

## [1.4.0]

### Added

- Visual tree editor with a built-in notepad, templates, presets, and validation.
- Structure import/export in JSON, TXT, YAML, XML, and BAT formats.
- CLI generator (`fsb_cli.py`) with presets, variables, and dry-run support.
