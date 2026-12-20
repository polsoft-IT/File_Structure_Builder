"""
File Structure Builder
polsoft.ITS — Sebastian Januchowski
v1.5.0
"""

import json
import logging
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import ClassVar

from PyQt6.QtCore import QObject, QSettings, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont, QIcon
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

# ─── Shared core (GUI-agnostic) ──────────────────────────────────────────────

from fsb_core import (  # noqa: E402
    COLLISION_ERROR,
    COLLISION_FORCE,
    COLLISION_MERGE,
    COLLISION_SKIP,
    FILE_ICON,
    FOLDER_ICON,
    __version__ as FSB_VERSION,
    INVALID_NAME_CHARS,
    NODE_FILE,
    NODE_FOLDER,
    VARIABLE_PATTERN,
    WINDOWS_RESERVED_NAMES,
    YAML_AVAILABLE,
    CollisionError,
    GenerationError,
    apply_plan,
    detect_format,
    format_plan,
    node_icon,
    plan_generation,
    read_structure,
    run_post_actions,
    scan_directory,
    setup_logging,
    validate_structure,
    write_structure,
)

from fsb_i18n import DEFAULT_LANGUAGE, translator  # noqa: E402

_YAML_OK = YAML_AVAILABLE

logger = logging.getLogger("fsb")



# ─── Add / Rename dialog ─────────────────────────────────────────────────────


class NodeDialog(QDialog):
    """Dialog for adding or renaming a node. OK is disabled when name is empty."""

    def __init__(self, parent=None, title="Add node", name="", ntype=NODE_FOLDER):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(400)
        self.setModal(True)

        layout = QFormLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("e.g. src, main.py, README.md")
        layout.addRow("Name:", self.name_edit)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["📁  Folder", "📄  File"])
        self.type_combo.setCurrentIndex(0 if ntype == NODE_FOLDER else 1)
        layout.addRow("Type:", self.type_combo)

        self._warn = QLabel("")
        self._warn.setStyleSheet("color: #ef9a9a; font-size: 11px;")
        layout.addRow(self._warn)

        self._btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._btns.accepted.connect(self._on_accept)
        self._btns.rejected.connect(self.reject)
        layout.addRow(self._btns)

        self.name_edit.textChanged.connect(self._validate)
        self._validate()
        self.name_edit.setFocus()

    def _validate(self):
        text = self.name_edit.text()
        ok_btn = self._btns.button(QDialogButtonBox.StandardButton.Ok)

        if not text.strip():
            ok_btn.setEnabled(False)
            self._warn.setText("Name cannot be empty.")
        elif any(c in text for c in INVALID_NAME_CHARS):
            ok_btn.setEnabled(False)
            self._warn.setText('Invalid characters:  \\ / : * ? " < > |')
        elif text.split(".")[0].strip().upper() in WINDOWS_RESERVED_NAMES:
            ok_btn.setEnabled(False)
            self._warn.setText("This name is reserved by the system.")
        elif text.endswith((" ", ".")):
            ok_btn.setEnabled(False)
            self._warn.setText("Name cannot end with a space or period.")
        else:
            ok_btn.setEnabled(True)
            self._warn.setText("")

    def _on_accept(self):
        if self._btns.button(QDialogButtonBox.StandardButton.Ok).isEnabled():
            self.accept()

    def result_data(self) -> tuple[str, str]:
        name = self.name_edit.text().strip()
        ntype = NODE_FOLDER if self.type_combo.currentIndex() == 0 else NODE_FILE
        return name, ntype


# ─── Description / tag dialog ────────────────────────────────────────────────


class DescriptionDialog(QDialog):
    """Dialog for editing a node description or tag."""

    def __init__(self, parent=None, name: str = "", desc: str = ""):
        super().__init__(parent)
        self.setWindowTitle(f"Node description: {name}")
        self.setMinimumWidth(480)
        self.setMinimumHeight(160)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        lbl = QLabel("Description / tag (e.g. 'main module', 'configuration', 'TODO'):")
        lbl.setStyleSheet("font-size: 11px; color: #B0BEC5;")
        layout.addWidget(lbl)

        self.desc_edit = QTextEdit()
        self.desc_edit.setPlainText(desc)
        self.desc_edit.setFixedHeight(80)
        self.desc_edit.setPlaceholderText("Optional description or tag…")
        layout.addWidget(self.desc_edit)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

        self.desc_edit.setFocus()

    def result_desc(self) -> str:
        return self.desc_edit.toPlainText().strip()


class VariablesDialog(QDialog):
    def __init__(self, variables: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Template variables")
        self.setMinimumWidth(460)
        self.setModal(True)
        layout = QFormLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        self.fields = {}
        self.warning = QLabel()
        self.warning.setStyleSheet("color: #ef9a9a; font-size: 11px;")
        for variable in variables:
            field = QLineEdit()
            field.setPlaceholderText(f"Value for {variable}")
            layout.addRow(f"{variable}:", field)
            self.fields[variable] = field
        layout.addRow(self.warning)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self) -> dict[str, str]:
        return {name: field.text() for name, field in self.fields.items()}

    def _accept_if_valid(self):
        missing = [
            name for name, field in self.fields.items() if not field.text().strip()
        ]
        if missing:
            self.warning.setText("Enter values for: " + ", ".join(missing))
            self.fields[missing[0]].setFocus()
            return
        self.accept()


class GenerationOptionsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Generation options")
        self.setMinimumWidth(580)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        self.git_init = QCheckBox("Initialize a Git repository")
        layout.addWidget(self.git_init)
        layout.addWidget(QLabel("If a file or folder already exists:"))
        self.policy = QComboBox()
        for label, value in (
            ("Abort and change nothing (default)", COLLISION_ERROR),
            ("Overwrite existing files", COLLISION_FORCE),
            ("Skip existing entries", COLLISION_SKIP),
            ("Merge into the existing tree", COLLISION_MERGE),
        ):
            self.policy.addItem(label, value)
        layout.addWidget(self.policy)
        layout.addWidget(QLabel("Post-generation commands (one per line):"))
        self.commands = QTextEdit()
        self.commands.setPlaceholderText("pip install -r requirements.txt\nnpm install")
        self.commands.setFixedHeight(100)
        layout.addWidget(self.commands)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[bool, list[str], str]:
        commands = [line.strip() for line in self.commands.toPlainText().splitlines()]
        policy = self.policy.currentData() or COLLISION_ERROR
        return (
            self.git_init.isChecked(),
            [line for line in commands if line],
            policy,
        )


# ─── Node Appearance dialog ──────────────────────────────────────────────────

# Predefined label colors (name: hex).
LABEL_COLORS: list[tuple[str, str]] = [
    ("default", ""),
    ("blue", "#4FC3F7"),
    ("green", "#81C784"),
    ("yellow", "#FFD54F"),
    ("orange", "#FFB74D"),
    ("red", "#EF9A9A"),
    ("pink", "#F48FB1"),
    ("purple", "#CE93D8"),
    ("turquoise", "#4DB6AC"),
    ("gray", "#90A4AE"),
    ("white", "#F5F5F5"),
]

# Zestawy ikon emoji pogrupowane tematycznie
ICON_GROUPS: dict[str, list[str]] = {
    "Files and folders": [
        "📁",
        "📂",
        "📄",
        "📃",
        "📑",
        "📊",
        "📈",
        "📉",
        "📋",
        "📌",
        "📍",
        "🗂",
        "🗃",
        "🗄",
        "📦",
        "📫",
    ],
    "Code and development": [
        "💻",
        "🖥",
        "⚙️",
        "🔧",
        "🔩",
        "🛠",
        "🔌",
        "🧩",
        "🐛",
        "🚀",
        "🧪",
        "🔬",
        "📡",
        "🖧",
        "🏗",
        "🔑",
    ],
    "Status and priorities": [
        "✅",
        "❌",
        "⚠️",
        "🚧",
        "🔴",
        "🟡",
        "🟢",
        "🔵",
        "⭐",
        "🔥",
        "💡",
        "📌",
        "🏷",
        "🔒",
        "🔓",
        "💬",
    ],
    "Miscellaneous": [
        "🏠",
        "📚",
        "🌐",
        "☁️",
        "🗺",
        "🎯",
        "🎨",
        "🧠",
        "📝",
        "✏️",
        "🖊",
        "🖋",
        "📮",
        "🗑",
        "♻️",
        "🔗",
    ],
}


class NodeAppearanceDialog(QDialog):
    """Dialog for assigning a node color and icon."""

    def __init__(
        self,
        parent=None,
        name: str = "",
        current_color: str = "",
        current_icon: str = "",
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Node appearance: {name}")
        self.setMinimumWidth(520)
        self._color = current_color
        self._icon = current_icon
        self._build_ui(current_color, current_icon)

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self, cur_color: str, cur_icon: str):
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # ── Preview ──────────────────────────────────────────────────────────
        prev_row = QHBoxLayout()
        prev_lbl = QLabel("Preview:")
        prev_lbl.setStyleSheet("font-size: 11px; color: #B0BEC5;")
        self._preview_lbl = QLabel()
        self._preview_lbl.setFont(
            QFont("Segoe UI Emoji, Apple Color Emoji, Noto Color Emoji", 13)
        )
        self._preview_lbl.setFixedHeight(32)
        prev_row.addWidget(prev_lbl)
        prev_row.addWidget(self._preview_lbl)
        prev_row.addStretch()
        root.addLayout(prev_row)

        # ── Color palette ─────────────────────────────────────────────────────
        color_box = QGroupBox("Label color")
        color_layout = QHBoxLayout(color_box)
        color_layout.setSpacing(6)
        self._color_btns: list[QPushButton] = []
        for label, hex_val in LABEL_COLORS:
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setToolTip(f"{label}  {hex_val or '(default)'}")
            btn.setCheckable(True)
            if hex_val:
                btn.setStyleSheet(
                    f"QPushButton {{ background:{hex_val}; border:2px solid transparent;"
                    f"border-radius:14px; }}"
                    f"QPushButton:checked {{ border:2px solid white; }}"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background:#555; border:2px solid transparent;"
                    "border-radius:14px; }"
                    "QPushButton:checked { border:2px solid white; }"
                )
            btn.setProperty("hex_val", hex_val)
            btn.clicked.connect(lambda checked, h=hex_val: self._pick_color(h))
            self._color_btns.append(btn)
            color_layout.addWidget(btn)

        # Custom color picker button
        self._btn_custom = QPushButton("🎨")
        self._btn_custom.setFixedSize(28, 28)
        self._btn_custom.setToolTip("Custom color…")
        self._btn_custom.clicked.connect(self._pick_custom_color)
        color_layout.addWidget(self._btn_custom)
        color_layout.addStretch()
        root.addWidget(color_box)

        # ── Icon picker ───────────────────────────────────────────────────────
        icon_box = QGroupBox("Node icon")
        icon_v = QVBoxLayout(icon_box)

        # Group tabs — use a simple combo instead of QTabWidget (streaming safe)
        group_row = QHBoxLayout()
        self._group_combo = QComboBox()
        self._group_combo.addItems(list(ICON_GROUPS.keys()))
        self._group_combo.addItem("(default)")
        self._group_combo.currentIndexChanged.connect(self._refresh_icon_grid)
        group_row.addWidget(QLabel("Group:"))
        group_row.addWidget(self._group_combo, stretch=1)

        btn_clear_icon = QPushButton("✕ Default")
        btn_clear_icon.setFixedWidth(100)
        btn_clear_icon.setToolTip("Restore the default node icon")
        btn_clear_icon.clicked.connect(lambda: self._pick_icon(""))
        group_row.addWidget(btn_clear_icon)
        icon_v.addLayout(group_row)

        self._icon_grid = QHBoxLayout()
        self._icon_grid.setSpacing(4)
        self._icon_container = QWidget()
        self._icon_container.setLayout(self._icon_grid)
        icon_v.addWidget(self._icon_container)
        root.addWidget(icon_box)

        # ── Buttons ───────────────────────────────────────────────────────────
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)

        # Init state
        self._set_color_checked(cur_color)
        self._refresh_icon_grid(0)
        self._update_preview()

    # ── Color logic ───────────────────────────────────────────────────────────

    def _pick_color(self, hex_val: str):
        self._color = hex_val
        self._set_color_checked(hex_val)
        self._update_preview()

    def _pick_custom_color(self):
        from PyQt6.QtWidgets import QColorDialog

        init = QColor(self._color) if self._color else QColor("#4FC3F7")
        col = QColorDialog.getColor(init, self, "Choose color")
        if col.isValid() and col.name() != self._color:
            self._color = col.name()
            self._set_color_checked("")  # Clear predefined selection.
            self._btn_custom.setStyleSheet(
                f"QPushButton {{ background:{self._color}; border:2px solid white;"
                f"border-radius:14px; }}"
            )
            self._update_preview()

    def _set_color_checked(self, hex_val: str):
        for btn in self._color_btns:
            btn.setChecked(btn.property("hex_val") == hex_val)

    # ── Icon logic ────────────────────────────────────────────────────────────

    def _refresh_icon_grid(self, _idx: int = 0):
        # Clear previous buttons
        while self._icon_grid.count():
            w = self._icon_grid.takeAt(0).widget()
            if w:
                w.deleteLater()

        group = self._group_combo.currentText()
        icons = ICON_GROUPS.get(group, [])

        # Wrap into two rows via nested layout
        wrap = QVBoxLayout()
        row1 = QHBoxLayout()
        row2 = QHBoxLayout()
        half = (len(icons) + 1) // 2
        for i, emoji in enumerate(icons):
            btn = QPushButton(emoji)
            btn.setFixedSize(32, 32)
            btn.setFont(QFont("Segoe UI Emoji", 14))
            btn.setCheckable(True)
            btn.setChecked(emoji == self._icon)
            btn.setToolTip(emoji)
            btn.clicked.connect(lambda checked, e=emoji: self._pick_icon(e))
            (row1 if i < half else row2).addWidget(btn)
        row1.addStretch()
        row2.addStretch()
        wrap.addLayout(row1)
        wrap.addLayout(row2)

        container = QWidget()
        container.setLayout(wrap)
        self._icon_grid.addWidget(container)

    def _pick_icon(self, emoji: str):
        self._icon = emoji
        # Uncheck all, check matching
        container = self._icon_grid.itemAt(0)
        if container and container.widget():
            for btn in container.widget().findChildren(QPushButton):
                btn.setChecked(btn.text() == emoji)
        self._update_preview()

    # ── Preview ───────────────────────────────────────────────────────────────

    def _update_preview(self):
        icon = self._icon if self._icon else "📁"
        color = self._color or "#4FC3F7"
        self._preview_lbl.setText(f"  {icon}  example node")
        self._preview_lbl.setStyleSheet(f"color: {color};")

    # ── Result ────────────────────────────────────────────────────────────────

    def result_appearance(self) -> tuple[str, str]:
        """Return (hex_color, icon_emoji). An empty string means default."""
        return self._color, self._icon


# ─── Template Manager dialog ─────────────────────────────────────────────────


class TemplateManagerDialog(QDialog):
    """Dialog for managing structure templates stored in QSettings."""

    def __init__(
        self, parent=None, settings: QSettings = None, current_tree_data: list | None = None
    ):
        super().__init__(parent)
        self.setWindowTitle("Template manager")
        self.setMinimumSize(680, 460)
        self._settings = settings
        self._current_data = current_tree_data or []
        self._selected_data = None  # Data selected for loading.
        self._selected_name = None
        self._build_ui()
        self._refresh_list()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(8)

        top_label = QLabel("Saved file structure templates:")
        top_label.setStyleSheet("font-size: 11px; color: #B0BEC5;")
        root.addWidget(top_label)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left — list
        left_w = QWidget()
        lv = QVBoxLayout(left_w)
        lv.setContentsMargins(0, 0, 0, 0)

        self._list = QListWidget()
        self._list.setFont(QFont("Consolas", 10))
        self._list.currentItemChanged.connect(self._on_select)
        self._list.itemDoubleClicked.connect(self._load_selected)
        lv.addWidget(self._list)

        btn_row = QHBoxLayout()
        self._btn_load = QPushButton("✅ Load")
        self._btn_rename = QPushButton("✏️ Rename")
        self._btn_del = QPushButton("🗑️ Delete")
        for b in (self._btn_load, self._btn_rename, self._btn_del):
            b.setEnabled(False)
            btn_row.addWidget(b)
        self._btn_load.clicked.connect(self._load_selected)
        self._btn_rename.clicked.connect(self._rename_selected)
        self._btn_del.clicked.connect(self._delete_selected)
        lv.addLayout(btn_row)

        splitter.addWidget(left_w)

        # Right — ASCII preview
        right_w = QWidget()
        rv = QVBoxLayout(right_w)
        rv.setContentsMargins(0, 0, 0, 0)
        prev_lbl = QLabel("Preview:")
        prev_lbl.setStyleSheet("font-size: 11px; color: #B0BEC5;")
        rv.addWidget(prev_lbl)
        self._preview = QTextEdit()
        self._preview.setReadOnly(True)
        self._preview.setFont(QFont("Consolas", 9))
        rv.addWidget(self._preview)
        splitter.addWidget(right_w)

        splitter.setSizes([260, 380])
        root.addWidget(splitter, stretch=1)

        # Bottom — save current
        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: #333;")
        root.addWidget(sep)

        save_row = QHBoxLayout()
        save_lbl = QLabel("Save the current structure as a template:")
        save_lbl.setStyleSheet("font-size: 11px; color: #B0BEC5;")
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("Template name…")
        self._name_edit.setFixedWidth(220)
        self._name_edit.returnPressed.connect(self._save_current)
        self._btn_save = QPushButton("💾 Save template")
        self._btn_save.clicked.connect(self._save_current)
        self._btn_save.setEnabled(bool(self._current_data))
        save_row.addWidget(save_lbl)
        save_row.addWidget(self._name_edit)
        save_row.addWidget(self._btn_save)
        save_row.addStretch()
        root.addLayout(save_row)

        close_btn = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_btn.rejected.connect(self.reject)
        root.addWidget(close_btn)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _template_keys(self) -> list[str]:
        """Return sorted template keys from QSettings."""
        raw = self._settings.value("templates_index", "[]")
        try:
            keys = json.loads(raw)
            # Verify consistency with QSettings.
            all_keys = self._settings.allKeys()
            return [k for k in keys if f"template:{k}" in all_keys]
        except json.JSONDecodeError:
            QMessageBox.critical(
                self,
                "Critical error",
                "The template index is corrupted and will be reset.",
            )
            self._settings.remove("templates_index")
            return []
        except (TypeError, AttributeError):
            return []

    def _save_index(self, keys: list[str]):
        self._settings.setValue("templates_index", json.dumps(keys))

    def _refresh_list(self):
        current_text = (
            self._list.currentItem().text() if self._list.currentItem() else None
        )
        self._list.clear()
        for key in self._template_keys():
            item = QListWidgetItem(key)
            self._list.addItem(item)
        # Restore selection.
        if current_text:
            items = self._list.findItems(current_text, Qt.MatchFlag.MatchExactly)
            if items:
                self._list.setCurrentItem(items[0])
        self._update_buttons()

    def _update_buttons(self):
        has = self._list.currentItem() is not None
        self._btn_load.setEnabled(has)
        self._btn_rename.setEnabled(has)
        self._btn_del.setEnabled(has)

    def _on_select(self, current, _previous):
        if not current:
            self._preview.clear()
            self._update_buttons()
            return
        key = current.text()
        raw = self._settings.value(f"template:{key}", "[]")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            data = []
        self._preview.setPlainText(self._ascii_tree(data))
        self._update_buttons()

    @staticmethod
    def _ascii_tree(
        nodes: list, prefix: str = "", level: int = 0, max_level: int = 20
    ) -> str:
        if level > max_level:
            return f"{prefix}└── ... (too deep)"
        lines = []

        def walk(node, pfx, last):
            conn = "└── " if last else "├── "
            icon = FOLDER_ICON if node.get("type") == NODE_FOLDER else FILE_ICON
            desc = f"  # {node['desc']}" if node.get("desc") else ""
            lines.append(f"{pfx}{conn}{icon} {node.get('name', '?')}{desc}")
            children = node.get("children", [])
            child_pfx = pfx + ("    " if last else "│   ")
            for i, ch in enumerate(children):
                walk(ch, child_pfx, i == len(children) - 1)

        for i, n in enumerate(nodes):
            walk(n, prefix, i == len(nodes) - 1)
        return "\n".join(lines)

    # ── Actions ───────────────────────────────────────────────────────────────

    def _save_current(self):
        name = self._name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "Error", "Enter a template name.")
            self._name_edit.setFocus()
            return
        if any(c in name for c in r'\/:*?"<>|'):
            QMessageBox.warning(self, "Error", "Invalid characters in name.")
            return
        keys = self._template_keys()
        if name in keys:
            reply = QMessageBox.question(
                self,
                "Overwrite?",
                f"Template [{name}] already exists. Overwrite it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        else:
            keys.append(name)
            self._save_index(keys)
        self._settings.setValue("version", FSB_VERSION)
        self._settings.setValue(
            f"template:{name}", json.dumps(self._current_data, ensure_ascii=False)
        )
        self._name_edit.clear()
        self._refresh_list()
        # Zaznacz nowo zapisany
        items = self._list.findItems(name, Qt.MatchFlag.MatchExactly)
        if items:
            self._list.setCurrentItem(items[0])
        QMessageBox.information(self, "Saved", f"Template [{name}] was saved.")

    def _load_selected(self, *_):
        item = self._list.currentItem()
        if not item:
            return
        key = item.text()
        raw = self._settings.value(f"template:{key}", "[]")
        version = self._settings.value("version", "1.0.0")

        if version < FSB_VERSION:
            reply = QMessageBox.question(
                self,
                "Outdated format",
                "This template was saved by an older version and may not be fully compatible. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        try:
            self._selected_data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            self._selected_data = []
        self._selected_name = key
        self.accept()

    def _rename_selected(self):
        item = self._list.currentItem()
        if not item:
            return
        old = item.text()
        new, ok = QInputDialog.getText(self, "Rename template", "New name:", text=old)
        if not ok or not new.strip() or new.strip() == old:
            return
        new = new.strip()
        if any(c in new for c in r'\/:*?"<>|'):
            QMessageBox.warning(self, "Error", "Invalid characters in name.")
            return
        keys = self._template_keys()
        if new in keys:
            QMessageBox.warning(self, "Error", f"Template [{new}] already exists.")
            return
        data = self._settings.value(f"template:{old}", "[]")
        self._settings.setValue(f"template:{new}", data)
        self._settings.remove(f"template:{old}")
        idx = keys.index(old)
        keys[idx] = new
        self._save_index(keys)
        self._refresh_list()

    def _delete_selected(self):
        item = self._list.currentItem()
        if not item:
            return
        key = item.text()
        reply = QMessageBox.question(
            self,
            "Delete template",
            f"Delete template [{key}]?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        keys = self._template_keys()
        if key in keys:
            keys.remove(key)
            self._save_index(keys)
        self._settings.remove(f"template:{key}")
        self._refresh_list()
        self._preview.clear()


class DiskCreationWorker(QObject):
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(list)

    def __init__(
        self,
        nodes: list[dict],
        root_path: Path,
        variables: dict[str, str] | None = None,
        git_init: bool = False,
        post_commands: list[str] | None = None,
        policy: str = COLLISION_ERROR,
    ):
        super().__init__()
        self.nodes = nodes
        self.root_path = root_path
        self.variables = variables or {}
        self.git_init = git_init
        self.post_commands = post_commands or []
        self.policy = policy
        self.cancelled = False
        self._total = 1
        self._done = 0

    def run(self):
        errors = []
        try:
            plan = plan_generation(
                self.nodes, self.root_path, self.variables, self.policy
            )
        except ValueError as error:
            logger.error("Generation plan rejected: %s", error)
            self.finished.emit([str(error)])
            return
        self._total = max(len(plan), 1)
        self._done = 0
        try:
            apply_plan(
                plan,
                self.root_path,
                self.policy,
                progress=self._on_entry,
                cancel=lambda: self.cancelled,
            )
        except CollisionError as error:
            self.finished.emit([f"Collision detected: {error}"])
            return
        except GenerationError as error:
            logger.error("Disk creation failed: %s", error)
            self.finished.emit([str(error)])
            return
        if not self.cancelled:
            try:
                run_post_actions(self.root_path, self.git_init, self.post_commands)
            except (OSError, subprocess.CalledProcessError) as error:
                errors.append(f"Post-generation command failed: {error}")
                logger.exception("Post-generation command failed")
        self.finished.emit(errors)

    def _on_entry(self, path, kind, result):
        self._done += 1
        self.progress.emit(int(self._done * 100 / self._total), str(path))

    def cancel(self):
        self.cancelled = True


# ─── About dialog ────────────────────────────────────────────────────────────


class AboutDialog(QDialog):
    """Branded About dialog for the application."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About File Structure Builder")
        self.setMinimumWidth(520)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)

        mark = QLabel()
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(72, 72)
        logo = QIcon(str(Path(__file__).with_name("icon.ico"))).pixmap(QSize(72, 72))
        if not logo.isNull():
            mark.setObjectName("aboutLogo")
            mark.setPixmap(logo)
        else:
            mark.setObjectName("aboutMark")
            mark.setText("FSB")
        header.addWidget(mark)

        title_box = QVBoxLayout()
        title_box.setSpacing(3)
        title = QLabel("File Structure Builder")
        title.setObjectName("aboutTitle")
        subtitle = QLabel("Design project structures with clarity")
        subtitle.setObjectName("aboutSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        root.addLayout(header)

        intro = QLabel(
            "A focused workspace for building, editing, validating, "
            "and exporting file structures."
        )
        intro.setObjectName("aboutIntro")
        intro.setWordWrap(True)
        root.addWidget(intro)

        details = QGroupBox("APPLICATION")
        details_layout = QFormLayout(details)
        details_layout.setContentsMargins(16, 14, 16, 14)
        details_layout.setHorizontalSpacing(28)
        details_layout.setVerticalSpacing(8)
        details_layout.addRow("Version", QLabel(FSB_VERSION))
        details_layout.addRow("Formats", QLabel("JSON  ·  TXT  ·  YAML  ·  XML  ·  BAT"))
        details_layout.addRow("Shortcuts", QLabel("Ins  ·  F2  ·  Del  ·  Ctrl+E  ·  Ctrl+↑/↓"))
        root.addWidget(details)

        credits = QLabel(
            "Created by <b>Sebastian Januchowski</b><br>"
            "polsoft.ITS™ Dev  ·  polsoft.its@mail.com<br>"
            "github.com/polsoft-it"
        )
        credits.setObjectName("aboutCredits")
        credits.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(credits)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self.setStyleSheet(
            """
            QDialog { background: #20252b; }
            QLabel#aboutMark { background: #156f8f; color: #ffffff;
                border-radius: 12px; font-size: 22px; font-weight: 700; }
            QLabel#aboutTitle { color: #f2f7fa; font-size: 22px; font-weight: 700; }
            QLabel#aboutSubtitle { color: #80c9e6; font-size: 12px; }
            QLabel#aboutIntro { color: #c5d0d6; font-size: 13px; }
            QGroupBox { color: #80c9e6; border: 1px solid #46515a;
                border-radius: 6px; margin-top: 8px; padding: 14px 10px 10px; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px;
                padding: 0 5px; }
            QGroupBox QLabel { color: #e1e8ec; }
            QLabel#aboutCredits { color: #aebbc2; }
            QDialogButtonBox QPushButton { min-width: 92px; padding: 6px 18px;
                border: 1px solid #4fc3f7; border-radius: 4px; color: #e8f7fc; }
            QDialogButtonBox QPushButton:hover { background: #185a78; }
            """
        )


# ─── Main window ─────────────────────────────────────────────────────────────


class FileStructureBuilder(QMainWindow):
    #: Set in ``__init__``; kept here so helpers are safe on bare instances.
    _settings = None

    def __init__(self):
        super().__init__()
        self._unsaved = False
        self._settings = QSettings("polsoft.ITS", "FileStructureBuilder")
        # Translation layer: pick the saved language before building any UI.
        self._i18n = translator()
        self._i18n.set_language(
            self._settings.value("language", DEFAULT_LANGUAGE), notify=False
        )
        self.setWindowTitle(self._t("File Structure Builder — polsoft.ITS"))
        self.resize(1260, 640)
        self.setMinimumSize(1040, 580)
        self._build_ui()
        self._restore_window_state()
        self._history = []
        self._history_index = -1
        self._saved_history_index = 0
        self._history_restoring = False
        self._record_history()
        self._build_menubar()
        self._build_toolbar()
        self._i18n.add_listener(self._retranslate)
        self._update_status()
        # Restore the last theme.
        saved_theme = self._settings.value("theme", "dark")
        self._apply_theme(saved_theme)

    # ── Translation ───────────────────────────────────────────────────────────

    def _t(self, text, **fmt):
        """Translate an English source string for the active language."""
        return self._i18n.t(text, **fmt)

    def _set_language(self, code: str):
        """Switch language, keep the choice, and refresh the window chrome."""
        if not self._i18n.set_language(code):
            return
        self._settings.setValue("language", code)

    def _retranslate(self):
        """Rebuild the chrome (menu, toolbar, panel labels) in the new language."""
        menubar = self.menuBar()
        for action in list(menubar.actions()):
            menubar.removeAction(action)
            submenu = action.menu()
            if submenu is not None:
                submenu.setParent(None)
                submenu.deleteLater()
            else:
                action.deleteLater()
        for toolbar in self.findChildren(QToolBar):
            self.removeToolBar(toolbar)
            toolbar.deleteLater()
        self._build_menubar()
        self._build_toolbar()
        self._retranslate_panels()
        self._update_title()
        self._update_status()

    def _retranslate_panels(self):
        self.left_panel.setTitle(self._t("File structure"))
        self.mid_panel.setTitle(self._t("Preview (ASCII tree)"))
        self.tree.setHeaderLabel(self._t("Nodes"))
        self.search_edit.setPlaceholderText(
            self._t("Filter nodes by name, description, or content")
        )
        self.quick_edit.setPlaceholderText(self._t("Quick name (Enter = add)"))
        self.quick_combo.setItemText(0, self._t("📁  Folder"))
        self.quick_combo.setItemText(1, self._t("📄  File"))
        self.btn_add.setText(self._t("Add"))
        self.tabs.setTabText(0, self._t("📄 File Content"))
        self.tabs.setTabText(1, self._t("📓 Notepad"))
        self.content_edit.setPlaceholderText(
            self._t("Select a file to view or edit its content.")
        )

    # ── Unsaved-changes tracking ──────────────────────────────────────────────

    def _restore_window_state(self):
        geometry = self._settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)
        state = self._settings.value("window/splitter")
        if state:
            self.splitter.restoreState(state)
        # restoreState also restores the per-child collapsible flags; keep panes
        # non-collapsible so the toolbar toggles behave predictably.
        self.splitter.setChildrenCollapsible(False)

    def _save_window_state(self):
        self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.setValue("window/splitter", self.splitter.saveState())

    def _mark_changed(self):
        self._unsaved = True
        if not self._history_restoring:
            self._record_history()
        self._update_title()
        self._refresh_preview()
        self._update_status()
        self._update_history_actions()

    def _record_history(self):
        snapshot = [
            self._tree_to_dict(self.tree.topLevelItem(index))
            for index in range(self.tree.topLevelItemCount())
        ]
        if self._history_index < len(self._history) - 1:
            self._history = self._history[: self._history_index + 1]
        self._history.append(deepcopy(snapshot))
        self._history_index = len(self._history) - 1

    def _update_history_actions(self):
        if hasattr(self, "_undo_action"):
            self._undo_action.setEnabled(self._history_index > 0)
            self._redo_action.setEnabled(
                self._history_index < len(self._history) - 1
            )

    def _restore_history(self, index: int):
        if not 0 <= index < len(self._history):
            return
        self._history_restoring = True
        try:
            self.tree.clear()
            for node in self._history[index]:
                self.tree.addTopLevelItem(self._dict_to_item(node))
        finally:
            self._history_restoring = False
        self._history_index = index
        self._unsaved = index != self._saved_history_index
        self._update_title()
        self._refresh_preview()
        self._update_status()
        self._update_history_actions()

    def _undo(self):
        self._restore_history(self._history_index - 1)

    def _redo(self):
        self._restore_history(self._history_index + 1)

    def _mark_saved(self):
        self._unsaved = False
        self._saved_history_index = self._history_index
        self._update_title()

    def _reset_history(self):
        self._history = []
        self._history_index = -1
        self._record_history()
        self._saved_history_index = self._history_index
        self._unsaved = False
        self._update_title()
        self._update_history_actions()

    def _update_title(self):
        marker = " •" if self._unsaved else ""
        self.setWindowTitle(self._t("File Structure Builder — polsoft.ITS") + marker)

    def _update_status(self):
        count = self._count_nodes()
        self.statusBar().showMessage(
            self._t(
                "Nodes: {total}  (📁 {folders}  📄 {files})",
                total=count["total"],
                folders=count["folders"],
                files=count["files"],
            )
        )

    def _count_nodes(self, max_depth=50) -> dict:
        folders = files = 0

        def walk(item, depth):
            if depth > max_depth:
                return
            nonlocal folders, files
            d = self._item_data(item)
            if d.get("type") == NODE_FOLDER:
                folders += 1
            else:
                files += 1
            for i in range(item.childCount()):
                walk(item.child(i), depth + 1)

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i), 0)

        return {"folders": folders, "files": files, "total": folders + files}

    def closeEvent(self, event):
        if self._unsaved:
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                "You have unsaved changes. Exit anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._save_window_state()
        self._i18n.remove_listener(self._retranslate)
        event.accept()

    # ── Menu bar ─────────────────────────────────────────────────────────────

    def _build_menubar(self):
        mb = self.menuBar()

        def act(label, slot, tip="", shortcut=""):
            a = QAction(self._t(label), self)
            if tip:
                a.setStatusTip(tip)
            if shortcut:
                a.setShortcut(shortcut)
            a.triggered.connect(slot)
            return a

        # File
        m_file = mb.addMenu(self._t("&File"))

        m_save = m_file.addMenu(self._t("💾 Save structure"))
        m_save.addAction(
            act("JSON (.json)", lambda: self._save("json"), "Save as JSON", "Ctrl+S")
        )
        m_save.addAction(
            act(
                "Text (.txt)",
                lambda: self._save("txt"),
                "Save as indented TXT",
                "Ctrl+T",
            )
        )
        m_save.addAction(
            act(
                "YAML (.yaml)",
                lambda: self._save("yaml") if _YAML_OK else self._yaml_not_found(),
                "Save as YAML",
                "Ctrl+Shift+Y",
            )
        )
        m_save.addAction(act("XML  (.xml)", lambda: self._save("xml"), "Save as XML"))

        m_load = m_file.addMenu(self._t("📂 Load structure"))
        m_load.addAction(
            act("JSON (.json)", lambda: self._load("json"), "Load from JSON", "Ctrl+O")
        )
        m_load.addAction(
            act("Text (.txt)", lambda: self._load("txt"), "Load indented TXT")
        )
        m_load.addAction(
            act("YAML (.yaml)", lambda: self._load("yaml"), "Load from YAML")
        )
        m_load.addAction(act("XML  (.xml)", lambda: self._load("xml"), "Load from XML"))
        m_load.addAction(
            act(
                "Any…",
                lambda: self._load("any"),
                "Detect format automatically",
                "Ctrl+Shift+O",
            )
        )

        m_file.addSeparator()
        m_file.addAction(
            act(
                "🔍 Scan folder…",
                self._scan_folder,
                "Scan a real folder and load its file structure",
                "Ctrl+Shift+S",
            )
        )
        m_file.addAction(
            act("🖥️ Export BAT", self._export_bat, "Save a .bat script", "Ctrl+B")
        )
        m_file.addAction(
            act(
                "🏗️ Create on disk",
                self._create_on_disk,
                "Create structure on disk",
                "Ctrl+Return",
            )
        )
        m_file.addAction(
            act(
                "📌 Create selected node on disk",
                self._create_selected_on_disk,
                "Create only the selected subtree",
            )
        )
        m_file.addAction(
            act(
                "📤 Export selected node JSON",
                self._export_selected_json,
                "Save the selected subtree as JSON",
            )
        )
        m_file.addAction(
            act(
                "📤 Export selected nodes JSON",
                self._export_selected_nodes_json,
                "Save all selected subtrees as JSON",
            )
        )
        m_file.addAction(
            act(
                "📥 Import node JSON",
                self._import_node_json,
                "Add a node from a JSON file",
            )
        )
        m_file.addAction(
            act(
                "📝 Export structure as Markdown",
                self._export_structure_markdown,
                "Save the whole tree with descriptions as a .md file",
            )
        )
        m_file.addSeparator()
        m_file.addAction(
            act(
                "🧹 Clear structure",
                self._clear,
                "Clear the entire structure",
                "Ctrl+W",
            )
        )
        m_file.addSeparator()
        m_file.addAction(act("❌ Exit", self.close, "Close the application", "Alt+F4"))

        # Edit
        m_edit = mb.addMenu(self._t("&Edit"))
        self._undo_action = act("↶ Undo", self._undo, "Undo last change", "Ctrl+Z")
        self._redo_action = act("↷ Redo", self._redo, "Redo last change", "Ctrl+Y")
        m_edit.addAction(self._undo_action)
        m_edit.addAction(self._redo_action)
        self._update_history_actions()
        m_edit.addSeparator()
        m_edit.addAction(
            act("➕ Add node", self._add_node, "Add a node to the selected item", "Ins")
        )
        m_edit.addAction(act("✏️ Rename", self._rename_node, "Rename the node", "F2"))
        m_edit.addAction(
            act("🗑️ Delete node", self._delete_node, "Delete the node", "Del")
        )
        m_edit.addAction(
            act(
                "📝 Edit description",
                lambda: self._edit_desc(),
                "Add or edit the node description/tag used for AI hand-off",
                "Ctrl+E",
            )
        )
        m_edit.addAction(
            act(
                "📋 Duplicate node",
                self._duplicate_node,
                "Duplicate the selected node and its children",
                "Ctrl+D",
            )
        )
        copy_menu = m_edit.addMenu(self._t("📎 Copy"))
        copy_menu.addAction(
            act(
                "Copy node path",
                self._copy_selected_path,
                "Copy the selected node path",
                "Ctrl+Shift+C",
            )
        )
        copy_menu.addAction(
            act(
                "Copy node as JSON",
                self._copy_selected_json,
                "Copy the selected subtree as JSON",
            )
        )
        copy_menu.addAction(
            act(
                "Copy structure for AI",
                self._copy_structure_for_ai,
                "Copy the whole tree with descriptions as plain text",
            )
        )
        copy_menu.addAction(
            act(
                "Paste node from JSON",
                self._paste_node_json,
                "Paste a node from clipboard JSON",
                "Ctrl+Alt+V",
            )
        )
        m_edit.addSeparator()
        m_edit.addAction(act("⬆️ Move up", self._move_up, "Move the node up", "Ctrl+Up"))
        m_edit.addAction(
            act("⬇️ Move down", self._move_down, "Move the node down", "Ctrl+Down")
        )
        m_edit.addSeparator()
        m_edit.addAction(
            act(
                "🎨 Node color and icon",
                lambda: self._edit_appearance(),
                "Change the selected node's color and icon",
                "Ctrl+Shift+A",
            )
        )
        m_edit.addSeparator()
        m_sort = m_edit.addMenu(self._t("🔀 Sort tree"))
        m_sort.addAction(
            act(
                "Type + name (entire tree)",
                lambda: self._sort_all("type_name"),
                "Folders before files, then alphabetically",
            )
        )
        m_sort.addAction(
            act(
                "Name only (entire tree)",
                lambda: self._sort_all("name"),
                "Sort alphabetically only",
            )
        )
        m_edit.addAction(
            act("📂 Expand all", self._expand_all, "Expand the entire tree")
        )
        m_edit.addAction(
            act("📁 Collapse all", self._collapse_all, "Collapse the entire tree")
        )

        # Actions
        m_act = mb.addMenu(self._t("&Actions"))
        m_act.addAction(
            act(
                "🔄 Refresh preview",
                self._refresh_preview,
                "Refresh the text preview",
                "F5",
            )
        )
        m_act.addAction(
            act(
                "✓ Validate structure",
                self._validate_current_structure,
                "Check the current structure before generation",
            )
        )
        m_act.addAction(
            act(
                "🔎 Preview generation plan",
                self._preview_generation_plan,
                "Preview rendered paths and file contents",
            )
        )
        m_act.addAction(
            act(
                "📌 Preview selected generation plan",
                self._preview_selected_generation_plan,
                "Preview only the selected subtree",
            )
        )
        m_act.addAction(
            act(
                "📊 Structure statistics",
                self._show_structure_stats,
                "Show statistics for the current structure",
            )
        )
        visibility_menu = m_act.addMenu(self._t("Visibility"))
        visibility_menu.addAction(
            self._t("Hide selected item"), self._toggle_selected_visibility
        )
        visibility_menu.addAction(
            self._t("Show all folders"),
            lambda: self._set_nodes_visibility("folder", False),
        )
        visibility_menu.addAction(
            self._t("Hide all folders"),
            lambda: self._set_nodes_visibility("folder", True),
        )
        visibility_menu.addAction(
            self._t("Show all files"),
            lambda: self._set_nodes_visibility("file", False),
        )
        visibility_menu.addAction(
            self._t("Hide all files"),
            lambda: self._set_nodes_visibility("file", True),
        )
        visibility_menu.addAction(
            self._t("Show everything"), lambda: self._set_nodes_visibility(None, False)
        )

        # Templates
        m_tpl = mb.addMenu(self._t("&Templates"))
        m_tpl.addAction(
            act(
                "📐 Template manager…",
                self._open_template_manager,
                "Save, load, or delete a structure template",
                "Ctrl+Shift+T",
            )
        )
        m_tpl.addSeparator()
        preset_menu = m_tpl.addMenu(self._t("Built-in presets"))
        preset_labels = {
            "html": "HTML website",
            "flask": "Flask app",
            "react": "React app",
            "vue": "Vue app",
            "go": "Go CLI app",
            "rust": "Rust CLI app",
            "cpp-cmake": "C++ CMake app",
            "python-cli": "Python CLI app",
            "node": "Node.js app",
            "django": "Django app",
            "module": "Python module",
            "minigame": "Mini game",
            "app": "Application",
            "fastapi": "FastAPI service",
            "nextjs": "Next.js app",
            "vite": "Vite frontend",
            "python-package": "Python package",
            "docker-service": "Docker service",
            "github-action": "GitHub Actions project",
        }
        from fsb_cli import PRESETS

        for preset_key in sorted(PRESETS):
            preset_menu.addAction(
                self._t(preset_labels.get(preset_key, preset_key)),
                lambda checked=False, key=preset_key: self._load_preset(key),
            )
        m_tpl.addSeparator()
        self._m_tpl_load = m_tpl.addMenu(self._t("⚡ Quick load"))
        self._m_tpl_load.aboutToShow.connect(self._populate_quick_load)

        # Widok
        m_view = mb.addMenu(self._t("&View"))
        m_theme = m_view.addMenu(self._t("🎨 Theme"))
        self._act_dark = QAction(self._t("🌙  Dark"), self, checkable=True)
        self._act_light = QAction(self._t("☀️  Light"), self, checkable=True)
        self._act_dark.setChecked(True)
        self._act_dark.triggered.connect(lambda: self._apply_theme("dark"))
        self._act_light.triggered.connect(lambda: self._apply_theme("light"))
        m_theme.addAction(self._act_dark)
        m_theme.addAction(self._act_light)
        m_view.addAction(
            act("🔎 Find node", self._focus_search, "Filter the tree", "Ctrl+F")
        )
        self._act_plain_txt = QAction(
            self._t("🌿  Plain TXT tree"), self, checkable=True
        )
        self._act_plain_txt.setChecked(self._plain_txt())
        self._act_plain_txt.setStatusTip(
            "Preview and save TXT as a clean tree without icons or metadata"
        )
        self._act_plain_txt.triggered.connect(self._toggle_plain_txt)
        m_view.addAction(self._act_plain_txt)

        self._act_show_files = QAction(self._t("📄  Show files"), self, checkable=True)
        self._act_show_files.setChecked(self._show_files())
        self._act_show_files.setStatusTip(
            "Show or hide file nodes to view folders only"
        )
        self._act_show_files.toggled.connect(self._toggle_files)
        m_view.addAction(self._act_show_files)

        # Languages — one entry per pack found in the langs/ folder.
        m_lang = mb.addMenu(self._t("🌐 Languages"))
        for pack in self._i18n.languages():
            lang_action = QAction(pack.label(), self, checkable=True)
            lang_action.setChecked(pack.code == self._i18n.current())
            lang_action.triggered.connect(
                lambda checked=False, code=pack.code: self._set_language(code)
            )
            m_lang.addAction(lang_action)

        # Pomoc
        m_help = mb.addMenu(self._t("&Help"))
        m_help.addAction(act("ℹ️ About", self._about))

    # ── Toolbar ───────────────────────────────────────────────────────────────

    def _build_toolbar(self):
        tb = QToolBar("Tools")
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        def act(label, slot, tip=""):
            a = QAction(self._t(label), self)
            a.setToolTip(self._t(tip))
            a.triggered.connect(slot)
            tb.addAction(a)

        act("➕ Add", self._add_node, "Ins — add node")
        act("✏️ Rename", self._rename_node, "F2 — rename node")
        act("📝 Description", lambda: self._edit_desc(), "Ctrl+E — edit node description")
        act("🗑️ Delete", self._delete_node, "Del — delete node")
        tb.addSeparator()
        act("⬆️", self._move_up, "Ctrl+↑ — move up")
        act("⬇️", self._move_down, "Ctrl+↓ — move down")
        tb.addSeparator()
        act("🧹 Clear", self._clear, "Clear structure")
        tb.addSeparator()
        tb.addAction(self._act_show_files)

        # Right-aligned toggles: one button per panel (left, middle, right).
        tb.addSeparator()
        spacer = QWidget()
        spacer.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        tb.addWidget(spacer)

        self.btn_left_panel = self._make_panel_toggle(
            "🗂",
            self._t("Show or hide the file structure panel"),
            self.left_panel,
            not self.left_panel.isHidden(),
        )
        self.btn_mid_panel = self._make_panel_toggle(
            "👁",
            self._t("Show or hide the preview panel"),
            self.mid_panel,
            not self.mid_panel.isHidden(),
        )
        self.btn_right_panel = self._make_panel_toggle(
            "🗒",
            self._t("Show or hide the content & notes panel"),
            self.right_panel,
            not self.right_panel.isHidden(),
        )
        tb.addWidget(self.btn_left_panel)
        tb.addWidget(self.btn_mid_panel)
        tb.addWidget(self.btn_right_panel)

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter = splitter
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)

        # Left panel — file tree
        left = QGroupBox(self._t("File structure"))
        lv = QVBoxLayout(left)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(
            self._t("Filter nodes by name, description, or content")
        )
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._filter_tree)
        lv.addWidget(self.search_edit)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabel(self._t("Nodes"))
        self.tree.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.tree.setAlternatingRowColors(True)
        self.tree.setIndentation(20)
        self.tree.setUniformRowHeights(True)
        self.tree.setFont(QFont("Consolas", 10))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._ctx_menu)
        self.tree.itemSelectionChanged.connect(self._on_select)
        self.tree.itemDoubleClicked.connect(self._rename_node)
        self.tree.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.tree.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.tree.model().rowsMoved.connect(self._mark_changed)
        lv.addWidget(self.tree)

        # Quick-add bar
        row = QHBoxLayout()
        self.quick_edit = QLineEdit()
        self.quick_edit.setPlaceholderText(self._t("Quick name (Enter = add)"))
        self.quick_edit.returnPressed.connect(self._quick_add)
        self.quick_combo = QComboBox()
        self.quick_combo.addItems([self._t("📁  Folder"), self._t("📄  File")])
        btn_add = QPushButton(self._t("Add"))
        self.btn_add = btn_add
        btn_add.clicked.connect(self._quick_add)
        row.addWidget(self.quick_edit, stretch=3)
        row.addWidget(self.quick_combo, stretch=1)
        row.addWidget(btn_add)
        lv.addLayout(row)

        splitter.addWidget(left)
        self.left_panel = left

        # Middle panel — ASCII preview
        mid = QGroupBox(self._t("Preview (ASCII tree)"))
        mv = QVBoxLayout(mid)
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFont("Consolas", 10))
        mv.addWidget(self.preview)

        splitter.addWidget(mid)
        self.mid_panel = mid

        # Right panel — details
        self._build_right_panel(splitter)

        # The right panel starts hidden, so give its space to the other panes.
        splitter.setSizes([560, 440, 0])
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 4)
        splitter.setStretchFactor(2, 4)

    def _on_select(self):
        item = self.tree.currentItem()
        if not item:
            self.content_edit.clear()
            self.content_edit.setEnabled(False)
            return

        data = self._item_data(item)
        is_file = data.get("type") == NODE_FILE

        self.content_edit.setEnabled(is_file)
        if is_file:
            self.content_edit.setPlainText(data.get("content", ""))
            self.tabs.setCurrentIndex(0)  # Switch to content tab
        else:
            self.content_edit.clear()

    def _focus_search(self):
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def _filter_tree(self, query: str):
        self._apply_tree_visibility(query)

    def _apply_tree_visibility(self, query: str | None = None):
        """Hide nodes based on the search query and the files/folders toggle."""
        if query is None:
            query = self.search_edit.text()
        needle = query.strip().casefold()
        show_files = self._show_files()
        theme = self._settings.value("theme", "dark")
        highlight = QBrush(QColor("#3a4a22" if theme == "dark" else "#fff3c4"))
        default_brush = QBrush()

        def walk(item: QTreeWidgetItem) -> bool:
            data = self._item_data(item)
            values = (
                data.get("name", ""),
                data.get("desc", ""),
                data.get("content", ""),
            )
            own_match = not needle or any(
                needle in str(value).casefold() for value in values
            )
            name_match = bool(needle) and needle in str(
                data.get("name", "")
            ).casefold()
            item.setBackground(0, highlight if name_match else default_brush)
            child_match = False
            for index in range(item.childCount()):
                child_match = walk(item.child(index)) or child_match
            visible = own_match or child_match
            if data.get("type") == NODE_FILE and not show_files:
                visible = False
            item.setHidden(not visible)
            if child_match and needle:
                item.setExpanded(True)
            return own_match or child_match

        for index in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(index))

    # ── Right panel (Notepad & Content) ───────────────────────────────────────

    def _build_right_panel(self, parent_splitter: QSplitter):
        right_panel = QWidget()
        rp_layout = QVBoxLayout(right_panel)
        rp_layout.setContentsMargins(0, 0, 0, 0)
        rp_layout.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.tabs.setMovable(True)

        # Content editor tab
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(4, 8, 4, 4)
        self.content_edit = QTextEdit()
        self.content_edit.setPlaceholderText(
            self._t("Select a file to view or edit its content.")
        )
        self.content_edit.setFont(QFont("Consolas", 10))
        self.content_edit.textChanged.connect(self._content_changed)
        content_layout.addWidget(self.content_edit)
        self.tabs.addTab(content_widget, self._t("📄 File Content"))

        # Notepad tab
        self.tabs.addTab(self._build_notepad_widget(), self._t("📓 Notepad"))

        rp_layout.addWidget(self.tabs)

        parent_splitter.addWidget(right_panel)
        self.right_panel = right_panel
        # Hidden on startup; the toolbar button shows it.
        right_panel.setVisible(False)

    def _toggle_panel(self, widget: QWidget, visible: bool):
        """Show or hide a splitter panel; QSplitter collapses hidden panes."""
        widget.setVisible(visible)

    def _make_panel_toggle(self, label, tip, panel, visible):
        btn = QToolButton()
        btn.setText(label)
        btn.setCheckable(True)
        btn.setChecked(visible)
        btn.setToolTip(tip)
        btn.toggled.connect(lambda checked, w=panel: self._toggle_panel(w, checked))
        return btn

    def _build_notepad_widget(self) -> QWidget:
        notepad_widget = QWidget()
        rv = QVBoxLayout(notepad_widget)
        rv.setContentsMargins(4, 8, 4, 4)

        # Tab bar toolbar
        tab_bar_row = QHBoxLayout()

        btn_new_tab = QPushButton("＋ Tab")
        btn_new_tab.setToolTip("Add a new tab")
        btn_new_tab.clicked.connect(self._notepad_add_tab)

        btn_rename_tab = QPushButton("✏️")
        btn_rename_tab.setToolTip("Rename tab")
        btn_rename_tab.setFixedWidth(34)
        btn_rename_tab.clicked.connect(self._notepad_rename_tab)

        btn_close_tab = QPushButton("✕")
        btn_close_tab.setToolTip("Close tab")
        btn_close_tab.setFixedWidth(34)
        btn_close_tab.clicked.connect(self._notepad_close_tab)

        btn_duplicate_tab = QPushButton("⧉")
        btn_duplicate_tab.setToolTip("Duplicate current tab")
        btn_duplicate_tab.setFixedWidth(34)
        btn_duplicate_tab.clicked.connect(self._notepad_duplicate_tab)

        btn_find = QPushButton("🔎")
        btn_find.setToolTip("Find text in current tab")
        btn_find.setFixedWidth(34)
        btn_find.clicked.connect(self._notepad_find)

        btn_save_notes = QPushButton("💾")
        btn_save_notes.setToolTip("Save notes to a TXT file")
        btn_save_notes.setFixedWidth(34)
        btn_save_notes.clicked.connect(self._notepad_save)

        btn_load_notes = QPushButton("📂")
        btn_load_notes.setToolTip("Load notes from a TXT file")
        btn_load_notes.setFixedWidth(34)
        btn_load_notes.clicked.connect(self._notepad_load)

        tab_bar_row.addWidget(btn_new_tab)
        tab_bar_row.addWidget(btn_rename_tab)
        tab_bar_row.addWidget(btn_close_tab)
        tab_bar_row.addWidget(btn_duplicate_tab)
        tab_bar_row.addWidget(btn_find)
        tab_bar_row.addStretch()
        tab_bar_row.addWidget(btn_save_notes)
        tab_bar_row.addWidget(btn_load_notes)
        rv.addLayout(tab_bar_row)

        # Tab widget
        self.notepad_tabs = QTabWidget()
        self.notepad_tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.notepad_tabs.setMovable(True)
        rv.addWidget(self.notepad_tabs)

        # Restore tabs from settings
        self._notepad_restore()

        # If nothing restored, add a default tab
        if self.notepad_tabs.count() == 0:
            self._notepad_add_tab("Notes")

        return notepad_widget

    def _notepad_make_editor(self) -> QTextEdit:
        ed = QTextEdit()
        ed.setFont(QFont("Consolas", 10))
        ed.setPlaceholderText("Enter your notes here…")
        ed.textChanged.connect(self._notepad_autosave)
        return ed

    def _notepad_add_tab(self, name: str | None = None):
        if name is None or name is False:
            name, ok = QInputDialog.getText(
                self,
                "New tab",
                "Tab name:",
                text=f"Tab {self.notepad_tabs.count() + 1}",
            )
            if not ok or not name.strip():
                return
            name = name.strip()
        ed = self._notepad_make_editor()
        idx = self.notepad_tabs.addTab(ed, name)
        self.notepad_tabs.setCurrentIndex(idx)

    def _notepad_rename_tab(self):
        idx = self.notepad_tabs.currentIndex()
        if idx < 0:
            return
        old = self.notepad_tabs.tabText(idx)
        name, ok = QInputDialog.getText(self, "Rename", "New name:", text=old)
        if ok and name.strip():
            self.notepad_tabs.setTabText(idx, name.strip())
            self._notepad_autosave()

    def _notepad_close_tab(self):
        if self.notepad_tabs.count() <= 1:
            QMessageBox.information(self, "Info", "At least one tab must remain.")
            return
        idx = self.notepad_tabs.currentIndex()
        ed = self.notepad_tabs.widget(idx)
        text = ed.toPlainText().strip() if ed else ""
        if text:
            reply = QMessageBox.question(
                self,
                "Close tab",
                "This tab contains text. Close it anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.notepad_tabs.removeTab(idx)
        self._notepad_autosave()

    def _notepad_current_editor(self) -> QTextEdit | None:
        editor = self.notepad_tabs.currentWidget()
        return editor if isinstance(editor, QTextEdit) else None

    def _notepad_find_text(self, query: str) -> bool:
        editor = self._notepad_current_editor()
        query = query.strip()
        if not editor or not query:
            return False
        if editor.find(query):
            return True
        cursor = editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.Start)
        editor.setTextCursor(cursor)
        return editor.find(query)

    def _notepad_find(self):
        editor = self._notepad_current_editor()
        if not editor:
            return
        query, ok = QInputDialog.getText(
            self,
            "Find in notes",
            "Text:",
            text=editor.textCursor().selectedText(),
        )
        if not ok or not query.strip():
            return
        if not self._notepad_find_text(query):
            self.statusBar().showMessage("Text not found in current tab.", 3000)
        else:
            self.statusBar().showMessage(f"Found: {query}", 3000)

    def _notepad_duplicate_tab(self):
        editor = self._notepad_current_editor()
        if not editor:
            return
        base_name = self.notepad_tabs.tabText(self.notepad_tabs.currentIndex())
        name = f"{base_name} copy"
        existing = {
            self.notepad_tabs.tabText(index)
            for index in range(self.notepad_tabs.count())
        }
        suffix = 2
        while name in existing:
            name = f"{base_name} copy {suffix}"
            suffix += 1
        duplicate = self._notepad_make_editor()
        duplicate.blockSignals(True)
        duplicate.setPlainText(editor.toPlainText())
        duplicate.blockSignals(False)
        index = self.notepad_tabs.addTab(duplicate, name)
        self.notepad_tabs.setCurrentIndex(index)
        self._notepad_autosave()

    def _notepad_autosave(self):
        """Persist notepad content to QSettings."""
        tabs = []
        for i in range(self.notepad_tabs.count()):
            ed = self.notepad_tabs.widget(i)
            tabs.append(
                {
                    "name": self.notepad_tabs.tabText(i),
                    "text": ed.toPlainText() if ed else "",
                }
            )
        self._settings.setValue("notepad_tabs", json.dumps(tabs, ensure_ascii=False))

    def _notepad_restore(self):
        """Restore notepad tabs from QSettings."""
        raw = self._settings.value("notepad_tabs", None)
        if not raw:
            return
        try:
            tabs = json.loads(raw)
            for tab in tabs:
                ed = self._notepad_make_editor()
                ed.setPlainText(tab.get("text", ""))
                self.notepad_tabs.addTab(ed, tab.get("name", "Notes"))
        except (json.JSONDecodeError, TypeError, AttributeError):
            return

    def _notepad_save(self):
        """Save all tabs to a single TXT file."""
        path = self._ask_save("Save notes", "notes.txt", "Text file (*.txt)")
        if not path:
            return
        lines = []
        for i in range(self.notepad_tabs.count()):
            ed = self.notepad_tabs.widget(i)
            lines.append(f"=== {self.notepad_tabs.tabText(i)} ===")
            lines.append(ed.toPlainText() if ed else "")
            lines.append("")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            self.statusBar().showMessage(f"Notes saved: {path}")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Error", str(error))

    def _notepad_load(self):
        """Load a TXT file into a new tab."""
        path = self._ask_open("Load notes", "Text file (*.txt *.md);;All files (*)")
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
            name = Path(path).stem[:20]
            ed = self._notepad_make_editor()
            ed.setPlainText(text)
            idx = self.notepad_tabs.addTab(ed, name)
            self.notepad_tabs.setCurrentIndex(idx)
            self._notepad_autosave()
            self.statusBar().showMessage(f"Notes loaded: {path}")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Error", str(error))

    # ── Tree helpers ──────────────────────────────────────────────────────────

    def _default_color(self, ntype: str) -> str:
        theme = self._settings.value("theme", "dark")
        if ntype == NODE_FOLDER:
            return "#4FC3F7" if theme == "dark" else "#1565C0"
        return "#E0E0E0" if theme == "dark" else "#212121"

    def _make_item(
        self,
        name: str,
        ntype: str,
        desc: str = "",
        color: str = "",
        icon: str = "",
        content: str = "",
    ) -> QTreeWidgetItem:
        display_icon = icon if icon else node_icon(ntype)
        item = QTreeWidgetItem([f"{display_icon}  {name}"])
        item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {
                "name": name,
                "type": ntype,
                "desc": desc,
                "color": color,
                "icon": icon,
                "content": content,
            },
        )
        item.setForeground(0, QColor(color if color else self._default_color(ntype)))
        tooltip_parts = []
        if desc:
            tooltip_parts.append(desc)
        if color or icon:
            tooltip_parts.append(
                f"color: {color or 'default'}  icon: {icon or 'default'}"
            )
        if tooltip_parts:
            item.setToolTip(0, "\n".join(tooltip_parts))
        return item

    def _item_data(self, item: QTreeWidgetItem) -> dict:
        return item.data(0, Qt.ItemDataRole.UserRole) or {}

    def _set_item_data(
        self,
        item: QTreeWidgetItem,
        name: str,
        ntype: str,
        desc: str | None = None,
        color: str | None = None,
        icon: str | None = None,
    ):
        old = self._item_data(item)
        if desc is None:
            desc = old.get("desc", "")
        if color is None:
            color = old.get("color", "")
        if icon is None:
            icon = old.get("icon", "")
        content = old.get("content", "")
        item.setData(
            0,
            Qt.ItemDataRole.UserRole,
            {
                "name": name,
                "type": ntype,
                "desc": desc,
                "color": color,
                "icon": icon,
                "content": content,
            },
        )
        display_icon = icon if icon else node_icon(ntype)
        item.setText(0, f"{display_icon}  {name}")
        item.setForeground(0, QColor(color if color else self._default_color(ntype)))
        tooltip_parts = []
        if desc:
            tooltip_parts.append(desc)
        if color or icon:
            tooltip_parts.append(
                f"color: {color or 'default'}  icon: {icon or 'default'}"
            )
        item.setToolTip(0, "\n".join(tooltip_parts))

    def _selected(self) -> QTreeWidgetItem | None:
        sel = self.tree.selectedItems()
        return sel[0] if sel else None

    def _selected_roots(self) -> list[QTreeWidgetItem]:
        selected = self.tree.selectedItems()
        roots = []
        for item in selected:
            parent = item.parent()
            has_selected_parent = False
            while parent:
                if any(parent is selected_item for selected_item in selected):
                    has_selected_parent = True
                    break
                parent = parent.parent()
            if not has_selected_parent:
                roots.append(item)
        return roots

    def _insert_item(self, new_item: QTreeWidgetItem):
        """Insert new_item as child of selected folder, sibling of selected file,
        or top-level if nothing selected."""
        parent = self._selected()
        if parent:
            if self._item_data(parent).get("type") == NODE_FOLDER:
                parent.addChild(new_item)
                parent.setExpanded(True)
            else:
                pp = parent.parent()
                if pp:
                    idx = pp.indexOfChild(parent)
                    pp.insertChild(idx + 1, new_item)
                else:
                    idx = self.tree.indexOfTopLevelItem(parent)
                    self.tree.insertTopLevelItem(idx + 1, new_item)
        else:
            self.tree.addTopLevelItem(new_item)
        self.tree.setCurrentItem(new_item)

    # ── Node actions ──────────────────────────────────────────────────────────

    def _add_node(self):
        dlg = NodeDialog(self, title="Add node")
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name, ntype = dlg.result_data()
        self._insert_item(self._make_item(name, ntype))
        self._mark_changed()
        self.statusBar().showMessage(f"Dodano: {name}")
        self._update_status()

    def _quick_add(self):
        name = self.quick_edit.text().strip()
        if not name:
            self.quick_edit.setFocus()
            return
        # Basic name validation
        if any(c in name for c in r'\/:*?"<>|'):
            QMessageBox.warning(
                self, "Error", 'Invalid characters in name: \\ / : * ? " < > |'
            )
            return
        ntype = NODE_FOLDER if self.quick_combo.currentIndex() == 0 else NODE_FILE
        self._insert_item(self._make_item(name, ntype))
        self.quick_edit.clear()
        self.quick_edit.setFocus()
        self._mark_changed()
        self.statusBar().showMessage(f"Dodano: {name}")
        self._update_status()

    def _rename_node(self, *_):
        item = self._selected()
        if not item:
            return
        d = self._item_data(item)
        dlg = NodeDialog(
            self, title="Rename", name=d.get("name", ""), ntype=d.get("type", NODE_FILE)
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        name, ntype = dlg.result_data()
        self._set_item_data(item, name, ntype)
        self._mark_changed()
        self.statusBar().showMessage(f"Zmieniono na: {name}")
        self._update_status()

    def _delete_node(self):
        item = self._selected()
        if not item:
            return
        name = self._item_data(item).get("name", "?")
        has_children = item.childCount() > 0
        # Skip confirm dialog for leaf nodes
        if has_children:
            reply = QMessageBox.question(
                self,
                "Delete",
                f"Delete '{name}' with {item.childCount()} children?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        parent = item.parent()
        if parent:
            parent.removeChild(item)
        else:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
        self._mark_changed()
        self.statusBar().showMessage(f"Deleted: {name}")
        self._update_status()

    def _duplicate_node(self):
        item = self._selected()
        if not item:
            return
        source_data = self._item_data(item)
        parent = item.parent()
        siblings = parent.takeChildren() if parent else []
        if parent:
            for sibling in siblings:
                parent.addChild(sibling)
        else:
            siblings = [
                self.tree.takeTopLevelItem(0)
                for _ in range(self.tree.topLevelItemCount())
            ]
            for sibling in siblings:
                self.tree.addTopLevelItem(sibling)
        existing = {self._item_data(sibling).get("name") for sibling in siblings}
        base_name = source_data.get("name", "node")
        copy_name = f"{base_name} copy"
        index = 2
        while copy_name in existing:
            copy_name = f"{base_name} copy {index}"
            index += 1

        def clone(source: QTreeWidgetItem, name: str | None = None):
            data = self._item_data(source)
            cloned = self._make_item(
                name or data.get("name", "node"),
                data.get("type", NODE_FILE),
                data.get("desc", ""),
                data.get("color", ""),
                data.get("icon", ""),
                data.get("content", ""),
            )
            for child_index in range(source.childCount()):
                cloned.addChild(clone(source.child(child_index)))
            return cloned

        duplicate = clone(item, copy_name)
        if parent:
            parent.insertChild(parent.indexOfChild(item) + 1, duplicate)
        else:
            self.tree.insertTopLevelItem(self.tree.indexOfTopLevelItem(item) + 1, duplicate)
        self.tree.setCurrentItem(duplicate)
        self._mark_changed()
        self.statusBar().showMessage(f"Duplicated: {copy_name}")
        self._update_status()

    def _node_path(self, item: QTreeWidgetItem) -> str:
        names = []
        current = item
        while current:
            names.append(self._item_data(current).get("name", ""))
            current = current.parent()
        return "/".join(reversed(names))

    def _copy_selected_path(self):
        item = self._selected()
        if not item:
            return
        path = self._node_path(item)
        QApplication.clipboard().setText(path)
        self.statusBar().showMessage(f"Copied path: {path}", 3000)

    def _copy_selected_json(self):
        item = self._selected()
        if not item:
            return
        payload = json.dumps(self._tree_to_dict(item), indent=2, ensure_ascii=False)
        QApplication.clipboard().setText(payload)
        self.statusBar().showMessage("Copied node JSON", 3000)

    def _insert_node_json(self, raw: str) -> bool:
        try:
            node = json.loads(raw)
            if not self._validate_data_structure([node]):
                raise ValueError("JSON is not a valid node.")
        except (json.JSONDecodeError, TypeError, ValueError) as error:
            QMessageBox.warning(self, "Import error", str(error))
            return False
        self._insert_item(self._dict_to_item(node))
        self._mark_changed()
        self.statusBar().showMessage(f"Imported: {node['name']}", 3000)
        self._update_status()
        return True

    def _paste_node_json(self):
        raw = QApplication.clipboard().text().strip()
        self._insert_node_json(raw)

    def _export_selected_json(self):
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Info", "Select a node first.")
            return
        path = self._ask_save("Export node", "node.json", "JSON (*.json)")
        if not path:
            return
        try:
            self._write_fmt(path, [self._tree_to_dict(item)], "json")
        except (OSError, TypeError, ValueError) as error:
            QMessageBox.critical(self, "Export error", str(error))
            return
        self.statusBar().showMessage(f"Exported: {path}", 3000)

    def _export_selected_nodes_json(self):
        items = self._selected_roots()
        if not items:
            QMessageBox.information(self, "Info", "Select at least one node.")
            return
        path = self._ask_save("Export nodes", "nodes.json", "JSON (*.json)")
        if not path:
            return
        data = [self._tree_to_dict(item) for item in items]
        try:
            self._write_fmt(path, data, "json")
        except (OSError, TypeError, ValueError) as error:
            QMessageBox.critical(self, "Export error", str(error))
            return
        self.statusBar().showMessage(f"Exported {len(data)} nodes: {path}", 3000)

    def _import_node_json(self):
        path = self._ask_open("Import node", "JSON (*.json);;All files (*)")
        if not path:
            return
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(self, "Import error", str(error))
            return
        self._insert_node_json(raw)

    def _move_up(self):
        self._shift_item(-1)

    def _move_down(self):
        self._shift_item(1)

    def _shift_item(self, delta: int):
        item = self._selected()
        if not item:
            return
        parent = item.parent()
        if parent:
            idx = parent.indexOfChild(item)
            new_idx = idx + delta
            if 0 <= new_idx < parent.childCount():
                parent.takeChild(idx)
                parent.insertChild(new_idx, item)
        else:
            idx = self.tree.indexOfTopLevelItem(item)
            new_idx = idx + delta
            if 0 <= new_idx < self.tree.topLevelItemCount():
                self.tree.takeTopLevelItem(idx)
                self.tree.insertTopLevelItem(new_idx, item)
        self.tree.setCurrentItem(item)
        self._mark_changed()

    def _clear(self):
        if self.tree.topLevelItemCount() == 0:
            return
        reply = QMessageBox.question(
            self,
            "Clear",
            "Clear the entire structure?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.tree.clear()
            self.preview.clear()
            self._unsaved = False
            self._update_title()
            self._update_status()

    def _expand_all(self):
        self.tree.expandAll()

    def _collapse_all(self):
        self.tree.collapseAll()

    # ── Description ──────────────────────────────────────────────────────────

    def _edit_desc(self, item: QTreeWidgetItem | None = None):
        if item is None:
            item = self._selected()
        if not item:
            return
        d = self._item_data(item)
        dlg = DescriptionDialog(self, name=d.get("name", ""), desc=d.get("desc", ""))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new_desc = dlg.result_desc()
        self._set_item_data(item, d["name"], d["type"], new_desc)
        self._mark_changed()
        self.statusBar().showMessage(
            f"Description saved: {d['name']}"
            if new_desc
            else f"Description removed: {d['name']}"
        )

    def _edit_appearance(self, item: QTreeWidgetItem | None = None):
        if item is None:
            item = self._selected()
        if not item:
            return
        d = self._item_data(item)
        dlg = NodeAppearanceDialog(
            self,
            name=d.get("name", ""),
            current_color=d.get("color", ""),
            current_icon=d.get("icon", ""),
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        color, icon = dlg.result_appearance()
        self._set_item_data(item, d["name"], d["type"], color=color, icon=icon)
        self._mark_changed()
        self.statusBar().showMessage(f"Appearance updated: {d['name']}")

    def _sort_subtree(self, parent_item: QTreeWidgetItem | None, key: str):
        """Sort direct children of parent_item (or top-level) by key."""
        if parent_item is not None:
            children = [
                parent_item.takeChild(0) for _ in range(parent_item.childCount())
            ]
        else:
            children = [
                self.tree.takeTopLevelItem(0)
                for _ in range(self.tree.topLevelItemCount())
            ]

        def sort_key(it):
            d = self._item_data(it)
            name = d.get("name", "").lower()
            is_file = 1 if d.get("type") == NODE_FILE else 0
            if key == "type_name" or key == "type_name_desc":
                return (is_file, name)
            elif key == "name":
                return name
            return name

        children.sort(key=sort_key)

        if parent_item is not None:
            for ch in children:
                parent_item.addChild(ch)
        else:
            for ch in children:
                self.tree.addTopLevelItem(ch)

    def _sort_all(self, key: str, recursive: bool = True):
        """Sort the whole tree (all levels) by key."""

        def recurse(item: QTreeWidgetItem | None):
            self._sort_subtree(item, key)
            src = item if item is not None else None
            count = src.childCount() if src else self.tree.topLevelItemCount()
            for i in range(count):
                child = src.child(i) if src else self.tree.topLevelItem(i)
                if child.childCount() > 0:
                    recurse(child)

        if recursive:
            recurse(None)
        else:
            self._sort_subtree(None, key)

        self._mark_changed()
        self.statusBar().showMessage("Structure sorted.")

    def _sort_selected_children(self, key: str):
        """Sort only direct children of the selected node."""
        item = self._selected()
        if not item:
            self._sort_subtree(None, key)
        else:
            self._sort_subtree(item, key)
        self._mark_changed()
        self.statusBar().showMessage("Node children sorted.")

    # ── Context menu ──────────────────────────────────────────────────────────

    def _ctx_menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self)
        if item:
            menu.addAction("➕ Add node", self._add_node)
            menu.addAction("✏️ Rename", self._rename_node)
            menu.addAction("🗑️ Delete", self._delete_node)
            menu.addSeparator()
            menu.addAction("📝 Edit description/tag", lambda: self._edit_desc(item))
            menu.addAction("🎨 Color and icon", lambda: self._edit_appearance(item))
            menu.addSeparator()
            menu.addAction("⬆️ Move up", self._move_up)
            menu.addAction("⬇️ Move down", self._move_down)
            menu.addSeparator()
            # Sort submenu
            sort_menu = menu.addMenu("🔀 Sort")
            sort_menu.addAction(
                "Type + name (entire tree)", lambda: self._sort_all("type_name")
            )
            sort_menu.addAction(
                "Name only (entire tree)", lambda: self._sort_all("name")
            )
            sort_menu.addSeparator()
            sort_menu.addAction(
                "Type + name (children only)",
                lambda: self._sort_selected_children("type_name"),
            )
            sort_menu.addAction(
                "Name only (children only)",
                lambda: self._sort_selected_children("name"),
            )
            menu.addSeparator()
            menu.addAction("📂 Expand", lambda: item.setExpanded(True))
            menu.addAction("📁 Collapse", lambda: item.setExpanded(False))
        else:
            menu.addAction("➕ Add root node", self._add_node)
            menu.addSeparator()
            sort_menu = menu.addMenu("🔀 Sort entire tree")
            sort_menu.addAction("Type + name", lambda: self._sort_all("type_name"))
            sort_menu.addAction("Name only", lambda: self._sort_all("name"))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    # ── Preview ───────────────────────────────────────────────────────────────

    def _plain_txt(self) -> bool:
        if self._settings is None:
            return False
        return bool(self._settings.value("plain_txt", False, type=bool))

    def _toggle_plain_txt(self, checked: bool):
        self._settings.setValue("plain_txt", checked)
        self._refresh_preview()

    def _show_files(self) -> bool:
        if self._settings is None:
            return True
        return bool(self._settings.value("show_files", True, type=bool))

    def _toggle_files(self, checked: bool):
        self._settings.setValue("show_files", checked)
        self._apply_tree_visibility()

    def _structure_text(self, plain: bool | None = None) -> str:
        """Return the current structure as an ASCII tree (with descriptions)."""
        if plain is None:
            plain = self._plain_txt()
        lines = []

        def walk(item: QTreeWidgetItem, prefix: str, last: bool):
            d = self._item_data(item)
            name = d.get("name", "?")
            ntype = d.get("type", NODE_FILE)
            desc = d.get("desc", "")
            conn = "└── " if last else "├── "
            if plain:
                label = name
            else:
                suffix = f"  # {desc}" if desc else ""
                label = f"{node_icon(ntype)} {name}{suffix}"
            lines.append(f"{prefix}{conn}{label}")
            child_prefix = prefix + ("    " if last else "│   ")
            count = item.childCount()
            for i in range(count):
                walk(item.child(i), child_prefix, i == count - 1)

        n = self.tree.topLevelItemCount()
        for i in range(n):
            walk(self.tree.topLevelItem(i), "", i == n - 1)

        return "\n".join(lines)

    def _refresh_preview(self):
        self.preview.setPlainText(self._structure_text())

    def _copy_structure_for_ai(self):
        """Copy the whole tree, with descriptions, as plain text for AI prompts."""
        text = self._structure_text(plain=False)
        if not text:
            self.statusBar().showMessage("Nothing to copy — the structure is empty.")
            return
        QApplication.clipboard().setText(text)
        self.statusBar().showMessage(
            "Copied the structure with descriptions to the clipboard.", 4000
        )

    def _export_structure_markdown(self):
        """Save the whole tree, with descriptions, as a Markdown file."""
        text = self._structure_text(plain=False)
        if not text:
            QMessageBox.information(self, "Info", "The structure is empty.")
            return
        path = self._ask_save(
            "Export structure as Markdown", "structure.md", "Markdown (*.md)"
        )
        if not path:
            return
        content = f"# File structure\n\n```\n{text}\n```\n"
        try:
            Path(path).write_text(content, encoding="utf-8")
        except OSError as error:
            QMessageBox.critical(self, "Export error", str(error))
            return
        self.statusBar().showMessage(f"Exported to: {path}", 4000)

    # ── File dialogs (remember the last directory) ────────────────────────────

    def _last_dir(self) -> str:
        return str(self._settings.value("last_dir", "") or "")

    def _remember_dir(self, path: str) -> None:
        if path:
            self._settings.setValue("last_dir", str(Path(path).parent))

    def _ask_save(self, title: str, default_name: str, filters: str) -> str:
        start = self._last_dir()
        initial = str(Path(start) / default_name) if start else default_name
        path, _ = QFileDialog.getSaveFileName(self, title, initial, filters)
        self._remember_dir(path)
        return path

    def _ask_open(self, title: str, filters: str) -> str:
        path, _ = QFileDialog.getOpenFileName(self, title, self._last_dir(), filters)
        self._remember_dir(path)
        return path

    # ── Save / Load ───────────────────────────────────────────────────────────

    _FILTERS: ClassVar[dict[str, str]] = {
        "json": "JSON (*.json)",
        "txt": "Indented text (*.txt)",
        "yaml": "YAML (*.yaml *.yml)",
        "xml": "XML (*.xml)",
        "any": "All supported (*.json *.txt *.yaml *.yml *.xml)",
    }

    def _save(self, fmt: str):
        if self.tree.topLevelItemCount() == 0:
            QMessageBox.information(self, "Info", "The structure is empty.")
            return
        if fmt == "yaml" and not _YAML_OK:
            QMessageBox.warning(
                self, "Module missing", "Install PyYAML:\n  pip install pyyaml"
            )
            return
        ext = "yaml" if fmt == "yaml" else fmt
        path = self._ask_save("Save structure", f"structure.{ext}", self._FILTERS[fmt])
        if not path:
            return
        data = [
            self._tree_to_dict(self.tree.topLevelItem(i))
            for i in range(self.tree.topLevelItemCount())
        ]
        try:
            self._write_fmt(path, data, self._detect_fmt(path))
        except (OSError, ValueError, TypeError) as error:
            QMessageBox.critical(self, "Save error", str(error))
            return
        self._mark_saved()
        self.statusBar().showMessage(f"Saved: {path}")

    def _validate_data_structure(self, data: list) -> bool:
        """Recursively validate structure data loaded from a file."""
        return validate_structure(data)

    def _load(self, fmt: str):
        if self._unsaved:
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                "You have unsaved changes. Loading a new structure will discard them. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        if fmt == "yaml" and not _YAML_OK:
            QMessageBox.warning(
                self, "Module missing", "Install PyYAML:\n  pip install pyyaml"
            )
            return
        flt = self._FILTERS.get(fmt, "All files (*)")
        path = self._ask_open("Load structure", flt)
        if not path:
            return
        detected = self._detect_fmt(path)
        if detected == "yaml" and not _YAML_OK:
            QMessageBox.warning(
                self, "Module missing", "Install PyYAML:\n  pip install pyyaml"
            )
            return
        try:
            data = self._read_fmt(path, detected)
            if not self._validate_data_structure(data):
                raise ValueError(
                    "The file contains an invalid or corrupted data structure."
                )
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            QMessageBox.critical(self, "Load error", str(error))
            return
        self.tree.clear()
        for node in data:
            self.tree.addTopLevelItem(self._dict_to_item(node))
        self.tree.expandAll()
        self._reset_history()
        self._mark_saved()
        self._refresh_preview()
        self._update_status()
        self.statusBar().showMessage(f"Loaded: {path}")

    def _scan_folder(self):
        if self._unsaved:
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                "You have unsaved changes. Scanning a folder will discard them. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        directory = QFileDialog.getExistingDirectory(
            self, "Scan folder", self._last_dir()
        )
        if not directory:
            return
        try:
            data = scan_directory(directory)
        except OSError as error:
            QMessageBox.critical(self, "Scan error", str(error))
            return
        self.tree.clear()
        for node in data:
            self.tree.addTopLevelItem(self._dict_to_item(node))
        self.tree.expandAll()
        self._reset_history()
        self._mark_saved()
        self._apply_tree_visibility()
        self._refresh_preview()
        self._update_status()
        self.statusBar().showMessage(f"Scanned: {directory}")

    # ── Serialization helpers ─────────────────────────────────────────────────

    def _tree_to_dict(self, item: QTreeWidgetItem) -> dict:
        d = self._item_data(item)
        node = {"name": d.get("name", ""), "type": d.get("type", NODE_FILE)}
        if d.get("desc"):
            node["desc"] = d["desc"]
        if d.get("color"):
            node["color"] = d["color"]
        if d.get("icon"):
            node["icon"] = d["icon"]
        if d.get("content"):
            node["content"] = d["content"]
        if item.childCount():
            node["children"] = [
                self._tree_to_dict(item.child(i)) for i in range(item.childCount())
            ]
        return node

    def _dict_to_item(self, node: dict) -> QTreeWidgetItem:
        item = self._make_item(
            node["name"],
            node.get("type", NODE_FILE),
            node.get("desc", ""),
            node.get("color", ""),
            node.get("icon", ""),
            node.get("content", ""),
        )
        for child in node.get("children", []):
            item.addChild(self._dict_to_item(child))
        item.setExpanded(True)
        return item

    @staticmethod
    def _detect_fmt(path: str) -> str:
        return detect_format(path)

    def _write_fmt(self, path: str, data: list, fmt: str):
        plain = fmt == "txt" and self._plain_txt()
        write_structure(path, data, fmt, plain=plain)

    def _read_fmt(self, path: str, fmt: str) -> list:
        return read_structure(path, fmt)

    # ── Create on disk ────────────────────────────────────────────────────────

    def _create_on_disk(self):
        if self.tree.topLevelItemCount() == 0:
            QMessageBox.information(self, "Info", "The structure is empty.")
            return

        path = QFileDialog.getExistingDirectory(self, "Choose destination folder")
        if not path:
            return

        reply = QMessageBox.question(
            self,
            "Confirmation",
            f"Create the structure in:\n{path}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        nodes = [
            self._tree_to_dict(self.tree.topLevelItem(i))
            for i in range(self.tree.topLevelItemCount())
        ]
        self._start_disk_creation(nodes, Path(path))

    def _create_selected_on_disk(self):
        item = self._selected()
        if not item:
            QMessageBox.information(self, "Info", "Select a node first.")
            return
        path = QFileDialog.getExistingDirectory(self, "Choose destination folder")
        if not path:
            return
        name = self._item_data(item).get("name", "node")
        reply = QMessageBox.question(
            self,
            "Confirmation",
            f"Create '{name}' and its children in:\n{path}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._start_disk_creation(
                [self._tree_to_dict(item)], Path(path)
            )

    def _start_disk_creation(self, nodes: list[dict], path: Path):
        variables = sorted(
            {name for node in nodes for name in self._node_variables(node)}
        )
        values = {}
        if variables:
            dialog = VariablesDialog(variables, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            values = dialog.values()
        options = GenerationOptionsDialog(self)
        if options.exec() != QDialog.DialogCode.Accepted:
            return
        git_init, post_commands, policy = options.values()
        self._disk_thread = QThread(self)
        self._disk_worker = DiskCreationWorker(
            nodes, Path(path), values, git_init, post_commands, policy
        )
        self._disk_worker.moveToThread(self._disk_thread)
        self._disk_thread.started.connect(self._disk_worker.run)
        self._disk_worker.progress.connect(self._on_disk_progress)
        self._disk_worker.finished.connect(self._on_disk_finished)
        self._disk_worker.finished.connect(self._disk_thread.quit)
        self._disk_worker.finished.connect(self._disk_worker.deleteLater)
        self._disk_thread.finished.connect(self._disk_thread.deleteLater)
        self._disk_progress = QProgressDialog(
            "Creating structure…", "Cancel", 0, 100, self
        )
        self._disk_progress.setWindowTitle("Create on disk")
        self._disk_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self._disk_progress.canceled.connect(self._disk_worker.cancel)
        self._disk_progress.show()
        self._disk_thread.start()

    @staticmethod
    def _node_variables(node: dict) -> set[str]:
        values = set()
        for key in ("name", "desc", "content"):
            values.update(VARIABLE_PATTERN.findall(str(node.get(key, ""))))
        for child in node.get("children", []):
            values.update(FileStructureBuilder._node_variables(child))
        return values

    def _current_nodes(self) -> list[dict]:
        return [
            self._tree_to_dict(self.tree.topLevelItem(i))
            for i in range(self.tree.topLevelItemCount())
        ]

    def _toggle_selected_visibility(self):
        item = self._selected()
        if item:
            item.setHidden(not item.isHidden())

    def _set_nodes_visibility(self, node_type: str | None, hidden: bool):
        def visit(item: QTreeWidgetItem):
            if node_type is None or self._item_data(item).get("type") == node_type:
                item.setHidden(hidden)
            for index in range(item.childCount()):
                visit(item.child(index))

        for index in range(self.tree.topLevelItemCount()):
            visit(self.tree.topLevelItem(index))

    def _validate_current_structure(self):
        from fsb_cli import validate_data

        try:
            validate_data(self._current_nodes(), {})
        except ValueError as error:
            QMessageBox.warning(self, "Invalid structure", str(error))
            return
        QMessageBox.information(
            self, "Valid structure", "The current structure is valid."
        )

    def _structure_stats(self, nodes: list[dict] | None = None) -> dict:
        nodes = self._current_nodes() if nodes is None else nodes
        stats = {
            "total": 0,
            "folders": 0,
            "files": 0,
            "max_depth": 0,
            "described": 0,
            "content_chars": 0,
            "variables": set(),
        }

        def visit(node: dict, depth: int):
            stats["total"] += 1
            stats["max_depth"] = max(stats["max_depth"], depth)
            if node.get("type") == NODE_FOLDER:
                stats["folders"] += 1
            else:
                stats["files"] += 1
                stats["content_chars"] += len(str(node.get("content", "")))
            if node.get("desc"):
                stats["described"] += 1
            stats["variables"].update(self._node_variables(node))
            for child in node.get("children", []):
                visit(child, depth + 1)

        for node in nodes:
            visit(node, 1)
        return stats

    def _show_structure_stats(self):
        stats = self._structure_stats()
        variables = ", ".join(sorted(stats["variables"])) or "none"
        message = (
            f"Total nodes: {stats['total']}\n"
            f"Folders: {stats['folders']}\n"
            f"Files: {stats['files']}\n"
            f"Maximum depth: {stats['max_depth']}\n"
            f"Nodes with descriptions: {stats['described']}\n"
            f"File content: {stats['content_chars']} characters\n"
            f"Template variables: {variables}"
        )
        QMessageBox.information(self, "Structure statistics", message)

    def _preview_generation_plan(self):
        self._show_generation_plan(self._current_nodes())

    def _preview_selected_generation_plan(self):
        item = self._selected()
        if item:
            self._show_generation_plan([self._tree_to_dict(item)])
        else:
            QMessageBox.information(self, "Info", "Select a node first.")

    def _show_generation_plan(self, nodes: list[dict]):
        variables = sorted(
            {name for node in nodes for name in self._node_variables(node)}
        )
        values = {}
        if variables:
            dialog = VariablesDialog(variables, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            values = dialog.values()
        preview = QTextEdit()
        preview.setReadOnly(True)
        root = Path("<output>")
        try:
            plan = plan_generation(nodes, root, values, COLLISION_ERROR)
            lines = format_plan(plan, root)
        except ValueError as error:
            lines = [f"Cannot plan generation: {error}"]
        preview.setPlainText("\n".join(lines) or "(empty structure)")
        dialog = QDialog(self)
        dialog.setWindowTitle("Generation plan")
        dialog.resize(700, 450)
        layout = QVBoxLayout(dialog)
        layout.addWidget(preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def _on_disk_progress(self, value: int, path: str):
        self._disk_progress.setValue(value)
        self._disk_progress.setLabelText(f"Creating: {path}")

    def _on_disk_finished(self, errors: list):
        self._disk_progress.close()
        self._disk_progress.deleteLater()
        if errors:
            QMessageBox.critical(
                self, "Creation errors", "Errors occurred:\n\n" + "\n".join(errors)
            )
        elif not self._disk_worker.cancelled:
            QMessageBox.information(
                self, "Done", "The structure was created successfully."
            )

    # ── Export BAT ────────────────────────────────────────────────────────────

    def _export_bat(self):
        path = self._ask_save(
            "Export BAT", "create_structure.bat", "Batch script (*.bat)"
        )
        if not path:
            return

        lines = ["@echo off", "setlocal"]

        def esc(name: str) -> str:
            # In batch files '%' always expands, even inside double quotes.
            return name.replace("%", "%%")

        def walk(item, current_path=""):
            d = self._item_data(item)
            name = esc(d["name"])
            new_path = f"{current_path}\\{name}" if current_path else name
            if d["type"] == NODE_FOLDER:
                # 'if not exist' avoids the "already exists" prompt of 'md'.
                lines.append(f'if not exist "{new_path}" md "{new_path}"')
                for i in range(item.childCount()):
                    walk(item.child(i), new_path)
            else:
                lines.append(f'if not exist "{new_path}" echo. > "{new_path}"')

        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

        lines.append("endlocal")
        lines.append("echo Structure created.")
        lines.append("pause")

        try:
            with open(path, "w", encoding="cp852", errors="ignore") as f:
                f.write("\n".join(lines))
            self.statusBar().showMessage(f"Exported to: {path}", 5000)
        except (OSError, UnicodeError) as error:
            QMessageBox.critical(
                self, "Export error", f"Could not save the .bat file:\n{error}"
            )

    # ── Misc ──────────────────────────────────────────────────────────────────

    def _on_select(self):
        item = self._selected()
        if item:
            d = self._item_data(item)
            self.content_edit.blockSignals(True)
            is_file = d.get("type") == NODE_FILE
            self.content_edit.setEnabled(is_file)
            self.content_edit.setPlainText(d.get("content", "") if is_file else "")
            self.content_edit.blockSignals(False)
            desc = d.get("desc", "")
            desc_part = f"  —  {desc}" if desc else ""
            self.statusBar().showMessage(
                f"  {node_icon(d.get('type', ''))}  {d.get('name', '?')}{desc_part}"
            )
        else:
            self.content_edit.blockSignals(True)
            self.content_edit.clear()
            self.content_edit.setEnabled(False)
            self.content_edit.blockSignals(False)

    def _content_changed(self):
        item = self._selected()
        if not item or self._item_data(item).get("type") != NODE_FILE:
            return
        data = self._item_data(item)
        data["content"] = self.content_edit.toPlainText()
        item.setData(0, Qt.ItemDataRole.UserRole, data)
        self._mark_changed()

    def _apply_theme(self, theme: str):
        from PyQt6.QtGui import QPalette

        app = QApplication.instance()
        p = QPalette()

        if theme == "dark":
            p.setColor(QPalette.ColorRole.Window, QColor(28, 28, 28))
            p.setColor(QPalette.ColorRole.WindowText, QColor(220, 220, 220))
            p.setColor(QPalette.ColorRole.Base, QColor(20, 20, 20))
            p.setColor(QPalette.ColorRole.AlternateBase, QColor(36, 36, 36))
            p.setColor(QPalette.ColorRole.ToolTipBase, QColor(50, 50, 50))
            p.setColor(QPalette.ColorRole.ToolTipText, QColor(220, 220, 220))
            p.setColor(QPalette.ColorRole.Text, QColor(220, 220, 220))
            p.setColor(QPalette.ColorRole.Button, QColor(48, 48, 48))
            p.setColor(QPalette.ColorRole.ButtonText, QColor(220, 220, 220))
            p.setColor(QPalette.ColorRole.BrightText, QColor(255, 80, 80))
            p.setColor(QPalette.ColorRole.Link, QColor(79, 195, 247))
            p.setColor(QPalette.ColorRole.Highlight, QColor(0, 120, 215))
            p.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
            folder_color = "#4FC3F7"
            file_color = "#E0E0E0"
        else:
            p = app.style().standardPalette()
            folder_color = "#1565C0"
            file_color = "#212121"

        app.setPalette(p)
        if theme == "dark":
            app.setStyleSheet(
                """
                QGroupBox { border: 1px solid #4a4a4a; border-radius: 6px;
                    margin-top: 10px; padding: 12px 8px 8px; }
                QGroupBox::title { subcontrol-origin: margin; left: 12px;
                    padding: 0 5px; color: #9edcf5; }
                QLineEdit, QTextEdit, QComboBox { border: 1px solid #555;
                    border-radius: 4px; padding: 5px; }
                QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
                    border: 1px solid #4fc3f7; }
                QTreeWidget { border: 1px solid #444; border-radius: 4px;
                    outline: 0; }
                QTreeWidget::item { padding: 3px 2px; }
                QTreeWidget::item:selected { background: #185a78;
                    color: #ffffff; }
                QToolBar { spacing: 5px; padding: 4px; }
                QStatusBar { border-top: 1px solid #444; }
                """
            )
        else:
            app.setStyleSheet(
                """
                QGroupBox { border: 1px solid #c8c8c8; border-radius: 6px;
                    margin-top: 10px; padding: 12px 8px 8px; }
                QGroupBox::title { subcontrol-origin: margin; left: 12px;
                    padding: 0 5px; color: #155a7a; }
                QLineEdit, QTextEdit, QComboBox { border: 1px solid #b7b7b7;
                    border-radius: 4px; padding: 5px; }
                QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
                    border: 1px solid #1565c0; }
                QTreeWidget { border: 1px solid #b7b7b7; border-radius: 4px;
                    outline: 0; }
                QTreeWidget::item { padding: 3px 2px; }
                QTreeWidget::item:selected { background: #c6e4f5;
                    color: #102a43; }
                QToolBar { spacing: 5px; padding: 4px; }
                QStatusBar { border-top: 1px solid #c8c8c8; }
                """
            )

        # Refresh tree node colors.
        def recolor(item):
            d = self._item_data(item)
            custom = d.get("color", "")
            if custom:
                item.setForeground(0, QColor(custom))
            else:
                color = folder_color if d.get("type") == NODE_FOLDER else file_color
                item.setForeground(0, QColor(color))
            for i in range(item.childCount()):
                recolor(item.child(i))

        for i in range(self.tree.topLevelItemCount()):
            recolor(self.tree.topLevelItem(i))

        self._act_dark.setChecked(theme == "dark")
        self._act_light.setChecked(theme == "light")
        self._settings.setValue("theme", theme)
        self.statusBar().showMessage(f"Theme: {'Dark' if theme == 'dark' else 'Light'}")

    # ── Template management ───────────────────────────────────────────────────

    def _current_tree_data(self) -> list:
        """Serialize the entire tree to a list of dictionaries."""
        return [
            self._tree_to_dict(self.tree.topLevelItem(i))
            for i in range(self.tree.topLevelItemCount())
        ]

    def _open_template_manager(self):
        data = self._current_tree_data()
        dlg = TemplateManagerDialog(
            self, settings=self._settings, current_tree_data=data
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg._selected_data is not None:
            self._load_tree_from_data(dlg._selected_data)
            self.statusBar().showMessage(f"Loaded template: {dlg._selected_name}")

    def _load_tree_from_data(self, data: list):
        self.tree.clear()
        for node in data:
            self.tree.addTopLevelItem(self._dict_to_item(node))
        self.tree.expandAll()
        self._mark_changed()
        self._refresh_preview()
        self._update_status()

    def _load_preset(self, preset_name: str):
        from fsb_cli import PRESETS

        if self._unsaved:
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                "Loading a preset will discard unsaved changes. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self._load_tree_from_data(PRESETS[preset_name])
        self.statusBar().showMessage(f"Loaded preset: {preset_name}")

    def _populate_quick_load(self):
        """Populate the quick-load submenu with current templates."""
        self._m_tpl_load.clear()
        keys = json.loads(self._settings.value("templates_index", "[]") or "[]")
        if not keys:
            empty = QAction("(no saved templates)", self)
            empty.setEnabled(False)
            self._m_tpl_load.addAction(empty)
            return
        for key in keys:
            a = QAction(key, self)
            a.triggered.connect(lambda checked, k=key: self._quick_load_template(k))
            self._m_tpl_load.addAction(a)

    def _quick_load_template(self, key: str):
        raw = self._settings.value(f"template:{key}", "[]")
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            QMessageBox.warning(self, "Error", f"Could not load template [{key}].")
            return
        if self._unsaved:
            reply = QMessageBox.question(
                self,
                "Unsaved changes",
                f"Load template [{key}]? Unsaved changes will be lost.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        self._load_tree_from_data(data)
        self.statusBar().showMessage(f"Loaded template: {key}")

    def _yaml_not_found(self):
        QMessageBox.warning(
            self, "Module missing", "Install PyYAML:\n  pip install pyyaml"
        )

    def _about(self):
        AboutDialog(self).exec()


# ─── Entry point ─────────────────────────────────────────────────────────────


def _install_excepthook():
    """Log uncaught exceptions and surface them to the user."""

    def hook(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.error(
            "Unhandled exception", exc_info=(exc_type, exc_value, exc_tb)
        )
        QMessageBox.critical(
            None,
            "Unexpected error",
            f"{exc_type.__name__}: {exc_value}\n\nSee the log file for details.",
        )

    sys.excepthook = hook


if __name__ == "__main__":
    setup_logging()
    logger.info("File Structure Builder %s starting", FSB_VERSION)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    _install_excepthook()

    icon_path = Path(__file__).with_name("icon.ico")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    win = FileStructureBuilder()
    if icon_path.is_file():
        win.setWindowIcon(QIcon(str(icon_path)))
    win.show()
    exit_code = app.exec()
    logger.info("File Structure Builder stopped (code %s)", exit_code)
    sys.exit(exit_code)