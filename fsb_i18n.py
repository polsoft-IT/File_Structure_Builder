"""
File Structure Builder — translation support (polsoft.ITS).
v1.5.0

A small, dependency-free translation layer shared by the desktop app and
reusable from the CLI. Language packs live in the ``langs/`` folder as UTF-8
JSON files, one file per language::

    {
      "meta":    {"code": "pl", "name": "Polish", "native": "Polski"},
      "strings": {"&File": "&Plik", "Add node": "Dodaj węzeł"}
    }

The English source text is used as the lookup key, so a missing entry simply
falls back to the original English string. New UI strings can therefore be
translated incrementally without touching the code — just wrap the literal in
``self._t(...)`` and add the key to the relevant pack.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

logger = logging.getLogger("fsb")

#: Language used when nothing else is configured and as the last-resort fallback.
DEFAULT_LANGUAGE = "en"


def package_dir() -> Path:
    """Return the folder that holds bundled data (``langs/``).

    Inside a frozen (PyInstaller) build the data lives in ``sys._MEIPASS``;
    when running from source it sits next to this module.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def langs_dir() -> Path:
    """Return the ``langs/`` folder that holds the language packs."""
    return package_dir() / "langs"


class LanguagePack:
    """A single language: its metadata and its source-text -> translation map."""

    def __init__(self, code, name, native, strings=None, path=None):
        self.code = code
        self.name = name or code
        self.native = native or self.name
        self.strings = strings or {}
        self.path = path

    def label(self) -> str:
        """Human-readable name shown in the language menu."""
        if self.native and self.name and self.native.lower() != self.name.lower():
            return f"{self.native} ({self.name})"
        return self.native or self.name or self.code


class Translator:
    """Loads the language packs from ``langs/`` and resolves source strings."""

    def __init__(self, directory=None, default=DEFAULT_LANGUAGE):
        self._dir = Path(directory) if directory is not None else langs_dir()
        self._default = default
        self._packs: dict[str, LanguagePack] = {}
        self._active = default
        self._listeners: list = []
        self.reload()

    # -- discovery -----------------------------------------------------------
    def reload(self) -> dict:
        """(Re)read every ``*.json`` pack from the language folder."""
        self._packs = {}
        if self._dir.is_dir():
            for path in sorted(self._dir.glob("*.json")):
                pack = self._read_pack(path)
                if pack is not None:
                    self._packs[pack.code] = pack
        # The default pack always exists so the app can never crash on lookup.
        if self._default not in self._packs:
            self._packs[self._default] = LanguagePack(
                self._default, "English", "English"
            )
        if self._active not in self._packs:
            self._active = self._default
        return self._packs

    @staticmethod
    def _read_pack(path: Path):
        try:
            with open(path, encoding="utf-8") as handle:
                raw = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.warning("Cannot read language pack %s: %s", path, exc)
            return None
        if not isinstance(raw, dict):
            logger.warning("Language pack %s is not a JSON object", path)
            return None
        meta = raw.get("meta") or {}
        strings = raw.get("strings")
        if not isinstance(strings, dict):
            strings = {}
        code = str(meta.get("code") or path.stem).strip().lower()
        name = str(meta.get("name") or code)
        native = str(meta.get("native") or name)
        return LanguagePack(code, name, native, strings, path)

    # -- access --------------------------------------------------------------
    def language_codes(self) -> list:
        return sorted(self._packs)

    def languages(self) -> list:
        return [self._packs[code] for code in self.language_codes()]

    def current(self) -> str:
        return self._active

    def pack(self, code=None) -> LanguagePack | None:
        return self._packs.get(code or self._active)

    def set_language(self, code, notify=True) -> bool:
        """Activate ``code``. Returns False when the language is unknown."""
        code = str(code or "").strip().lower()
        if code not in self._packs:
            return False
        if code == self._active:
            return True
        self._active = code
        if notify:
            self._notify()
        return True

    # -- listeners -----------------------------------------------------------
    def add_listener(self, callback):
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback):
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify(self):
        for callback in list(self._listeners):
            try:
                callback()
            except Exception:  # pragma: no cover - a listener must never break the UI
                logger.exception("Translation listener failed")

    # -- lookup --------------------------------------------------------------
    def t(self, text, **fmt) -> str:
        """Translate ``text`` (the English source string) for the active language."""
        if not text:
            return text
        value = None
        pack = self.pack()
        if pack is not None:
            value = pack.strings.get(text)
        if value is None:
            default_pack = self._packs.get(self._default)
            if default_pack is not None:
                value = default_pack.strings.get(text)
        if value is None:
            value = text
        if fmt:
            try:
                return value.format(**fmt)
            except (KeyError, IndexError):
                return value
        return value


_TRANSLATOR: Translator | None = None


def translator() -> Translator:
    """Return the process-wide :class:`Translator` (created on first use)."""
    global _TRANSLATOR
    if _TRANSLATOR is None:
        _TRANSLATOR = Translator()
    return _TRANSLATOR


def T(text, **fmt) -> str:
    """Module-level shortcut for :meth:`Translator.t`."""
    return translator().t(text, **fmt)
