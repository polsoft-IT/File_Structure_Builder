"""GUI-agnostic core for File Structure Builder.

Shared by the PyQt GUI (``file_structure_builder.py``) and the CLI
(``fsb_cli.py``): constants, template rendering, node-name validation, atomic
file I/O, structure serialization, on-disk generation, and logging.

This module must not import PyQt so that the CLI stays lightweight.
"""

import json
import logging
import logging.handlers
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml

    YAML_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    YAML_AVAILABLE = False

# ─── Constants ───────────────────────────────────────────────────────────────

#: Single source of truth for the application version.
__version__ = "1.5.0"

FOLDER_ICON = "📁"
FILE_ICON = "📄"
NODE_FOLDER = "folder"
NODE_FILE = "file"

VARIABLE_PATTERN = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")

#: Names that Windows reserves for devices and that cannot be used as file or
#: folder names (the bare name or the base name before the first dot).
WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)

#: Characters that are never allowed in a portable file or folder name.
INVALID_NAME_CHARS = frozenset('<>:"/\\|?*')

#: Supported structure formats keyed by file extension.
_EXTENSION_FORMATS = {
    ".json": "json",
    ".txt": "txt",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".xml": "xml",
}

#: Collision policies applied when a generated path already exists.
COLLISION_ERROR = "error"
COLLISION_FORCE = "force"
COLLISION_SKIP = "skip"
COLLISION_MERGE = "merge"
COLLISION_POLICIES = (
    COLLISION_ERROR,
    COLLISION_FORCE,
    COLLISION_SKIP,
    COLLISION_MERGE,
)

#: Maximum accepted absolute path length. Windows' classic ``MAX_PATH`` limit is
#: 260 characters (including the terminating null), so we stay just below it.
MAX_PATH_LENGTH = 259

#: Built-in variables that are filled in automatically when they are not
#: supplied explicitly.
_DEFAULT_VARIABLES = ("author", "year", "license")

logger = logging.getLogger("fsb")

# ─── Logging ─────────────────────────────────────────────────────────────────


def default_log_path() -> Path:
    """Return a per-user path for the rotating log file."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / "polsoft.ITS" / "FileStructureBuilder" / "fsb.log"


def setup_logging(log_path: Path | None = None, level: int = logging.INFO):
    """Configure the ``fsb`` logger once and return it.

    Falls back gracefully to a stderr-only logger when the log file cannot be
    created, so logging never breaks the application.
    """
    log_path = Path(log_path) if log_path else default_log_path()
    logger.setLevel(level)
    if logger.handlers:
        return logger
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_path, maxBytes=512 * 1024, backupCount=2, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        pass
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    return logger


# ─── Template rendering ──────────────────────────────────────────────────────


def render_template(value: str, variables: dict[str, str]) -> str:
    """Replace {{variable}} placeholders with supplied values."""
    return VARIABLE_PATTERN.sub(
        lambda match: variables.get(match.group(1), match.group(0)), value
    )


def render_node(node: dict, variables: dict[str, str]) -> dict:
    """Render names, descriptions, and file content in a node tree."""
    rendered = dict(node)
    for key in ("name", "desc", "content"):
        if key in rendered:
            rendered[key] = render_template(str(rendered[key]), variables)
    rendered["children"] = [
        render_node(child, variables) for child in node.get("children", [])
    ]
    return rendered


def node_icon(ntype: str) -> str:
    return FOLDER_ICON if ntype == NODE_FOLDER else FILE_ICON


# ─── Name validation ─────────────────────────────────────────────────────────


def is_valid_node_name(name: str) -> bool:
    """Return True when *name* is a safe, portable file/folder name."""
    if not isinstance(name, str) or not name.strip():
        return False
    if name in (".", ".."):
        return False
    if Path(name).is_absolute():
        return False
    if any(ch in INVALID_NAME_CHARS for ch in name):
        return False
    if any(ord(ch) < 32 for ch in name):
        return False
    # Windows strips trailing dots/spaces, which silently changes the name.
    if name != name.rstrip(" ."):
        return False
    # Reserved device names apply to the base name before the first dot.
    if name.split(".")[0].upper() in WINDOWS_RESERVED_NAMES:
        return False
    return True


# ─── Atomic file I/O ─────────────────────────────────────────────────────────


def _atomic_write(path, write_fn):
    """Write via a temporary file in the same directory, then replace."""
    path = Path(path)
    directory = path.parent if str(path.parent) else Path(".")
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=".fsb-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            write_fn(handle)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_text(path, text: str, encoding: str = "utf-8", errors="strict"):
    """Write *text* atomically (temp file + ``os.replace``)."""

    def _write(handle):
        handle.write(text.encode(encoding, errors))

    _atomic_write(path, _write)


def atomic_write_bytes(path, data: bytes):
    """Write *data* atomically (temp file + ``os.replace``)."""
    _atomic_write(path, lambda handle: handle.write(data))


# ─── External commands ───────────────────────────────────────────────────────


def run_post_command(command: str, cwd) -> None:
    """Run a user-supplied post-generation command without ``shell=True``.

    On Windows the command is written to a temporary ``.cmd`` file that is then
    executed by ``cmd.exe`` (so redirection and shell built-ins keep working);
    elsewhere the command is split into an argument vector with :mod:`shlex`.
    """
    if sys.platform == "win32":
        import locale

        encoding = locale.getpreferredencoding(False)
        fd, script = tempfile.mkstemp(suffix=".cmd")
        try:
            with os.fdopen(
                fd, "w", encoding=encoding, errors="replace", newline="\r\n"
            ) as handle:
                handle.write("@echo off\r\n")
                handle.write(command + "\r\n")
            subprocess.run(
                ["cmd", "/c", script],
                cwd=cwd,
                shell=False,
                check=True,
                capture_output=True,
                text=True,
            )
        finally:
            try:
                os.unlink(script)
            except OSError:
                pass
    else:
        subprocess.run(
            shlex.split(command),
            cwd=cwd,
            shell=False,
            check=True,
            capture_output=True,
            text=True,
        )


# ─── Structure serialization ─────────────────────────────────────────────────


def detect_format(path: str) -> str:
    """Return the structure format implied by a file extension."""
    return _EXTENSION_FORMATS.get(Path(path).suffix.lower(), "json")


def validate_structure(data: list) -> bool:
    """Recursively validate structure data loaded from a file."""
    if not isinstance(data, list):
        return False
    for item in data:
        if not isinstance(item, dict):
            return False
        if not all(key in item for key in ("name", "type")):
            return False
        if item.get("type") not in (NODE_FOLDER, NODE_FILE):
            return False
        if not is_valid_node_name(item["name"]):
            return False
        if item["type"] == NODE_FILE and item.get("children"):
            return False
        if "children" in item and (
            not isinstance(item["children"], list)
            or not validate_structure(item["children"])
        ):
            return False
    return True


def write_structure(path: str, data: list, fmt: str, plain: bool = False) -> None:
    """Serialize *data* to *path* in the requested format.

    For ``txt``, *plain* drops icons and metadata so the file is a clean
    connector-only tree.
    """
    if fmt == "json":
        atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))

    elif fmt == "txt":
        lines: list[str] = []

        def _write_txt(node, prefix, last):
            name = node["name"]

            if plain:
                meta_str = ""
                icon = ""
            else:
                icon = node_icon(node["type"])
                meta_str = ""
                if node.get("desc"):
                    meta_str += f"  # {node['desc']}"

                suffix_parts = []
                if node.get("color"):
                    suffix_parts.append(f"[color={node['color']}]")
                if node.get("icon"):
                    suffix_parts.append(f"[icon={node['icon']}]")

                if suffix_parts:
                    meta_str += " " + " ".join(suffix_parts)

            conn = "└── " if last else "├── "
            label = f"{icon} {name}{meta_str}" if icon else name
            lines.append(f"{prefix}{conn}{label}")

            children = node.get("children", [])
            child_prefix = prefix + ("    " if last else "│   ")
            for index, child in enumerate(children):
                _write_txt(child, child_prefix, index == len(children) - 1)

        for index, node in enumerate(data):
            _write_txt(node, "", index == len(data) - 1)
        atomic_write_text(path, "\n".join(lines) + "\n")

    elif fmt == "yaml":
        if not YAML_AVAILABLE:
            raise ValueError("PyYAML is not installed.")
        atomic_write_text(
            path,
            yaml.dump(
                data,
                allow_unicode=True,
                default_flow_style=False,
                sort_keys=False,
            ),
        )

    elif fmt == "xml":
        root_element = ET.Element("structure")

        def _write_xml(node, parent):
            tag = "folder" if node["type"] == NODE_FOLDER else "file"
            attrs = {"name": node["name"]}
            if node.get("desc"):
                attrs["desc"] = node["desc"]
            element = ET.SubElement(parent, tag, **attrs)
            if node.get("content"):
                ET.SubElement(element, "content").text = node["content"]
            for child in node.get("children", []):
                _write_xml(child, element)

        for node in data:
            _write_xml(node, root_element)
        element_tree = ET.ElementTree(root_element)
        ET.indent(element_tree, space="  ")
        atomic_write_bytes(
            path, ET.tostring(root_element, encoding="utf-8", xml_declaration=True)
        )

    else:
        raise ValueError(f"Unknown format: {fmt}")


def read_structure(path: str, fmt: str) -> list:
    """Deserialize structure data from *path* in the requested format."""
    if fmt == "json":
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    elif fmt == "txt":
        return parse_text_tree(Path(path).read_text(encoding="utf-8"))

    elif fmt == "yaml":
        if not YAML_AVAILABLE:
            raise ValueError("PyYAML is not installed.")
        with open(path, encoding="utf-8") as handle:
            return yaml.safe_load(handle) or []

    elif fmt == "xml":
        root_element = ET.parse(path).getroot()

        def _read_xml(element) -> dict:
            ntype = NODE_FOLDER if element.tag == "folder" else NODE_FILE
            node: dict = {"name": element.get("name", ""), "type": ntype}
            desc = element.get("desc", "")
            if desc:
                node["desc"] = desc
            content = element.find("content")
            if content is not None and content.text:
                node["content"] = content.text
            children = [
                _read_xml(child)
                for child in element
                if child.tag in ("folder", "file")
            ]
            if children:
                node["children"] = children
            return node

        return [_read_xml(child) for child in root_element]

    raise ValueError(f"Unknown format: {fmt}")


# ─── Text-tree parsing ───────────────────────────────────────────────────────

#: Matches a line whose leading part is an ASCII tree connector (``├── ``/
#: ``└── ``), capturing the 4-character prefix units before the connector.
_CONNECTOR_LINE = re.compile(r"^([│\s]*)[├└]──\s(.*)$")

#: Matches a trailing ``[key=value]`` metadata token written by write_structure.
_META_TOKEN = re.compile(r"\s*\[(color|icon)=([^\[\]]*)\]\s*$")

#: Matches a trailing ``  # description`` comment.
_DESC_TOKEN = re.compile(r"\s+#\s+(.*)$")


def _parse_label(label: str) -> dict | None:
    """Turn a single tree label into a node dict (``type`` may be absent)."""
    rest = label.strip()
    if not rest:
        return None
    meta: dict[str, str] = {}
    while True:
        match = _META_TOKEN.search(rest)
        if not match:
            break
        meta[match.group(1)] = match.group(2)
        rest = rest[: match.start()].rstrip()
    desc = None
    match = _DESC_TOKEN.search(rest)
    if match:
        desc = match.group(1).strip()
        rest = rest[: match.start()].rstrip()
    ntype = None
    if rest.startswith(FOLDER_ICON):
        ntype = NODE_FOLDER
        rest = rest[len(FOLDER_ICON):].lstrip()
    elif rest.startswith(FILE_ICON):
        ntype = NODE_FILE
        rest = rest[len(FILE_ICON):].lstrip()
    name = rest.strip()
    if not name:
        return None
    node: dict = {"name": name}
    if ntype:
        node["type"] = ntype
    if desc:
        node["desc"] = desc
    if meta.get("color"):
        node["color"] = meta["color"]
    if meta.get("icon"):
        node["icon"] = meta["icon"]
    return node


def _finalize_tree(nodes: list[dict]) -> list[dict]:
    """Infer missing types and drop empty ``children`` keys in place."""
    for node in nodes:
        children = node.get("children") or []
        if children:
            if node.get("type") not in (NODE_FOLDER, NODE_FILE):
                node["type"] = NODE_FOLDER
            _finalize_tree(children)
        else:
            node.pop("children", None)
            if node.get("type") not in (NODE_FOLDER, NODE_FILE):
                node["type"] = NODE_FILE
    return nodes


def parse_text_tree(text: str) -> list:
    """Parse an ASCII tree (``├──``/``└──`` connectors or 2-space indent).

    Icons (``📁``/``📄``) and metadata (``[color=...]``, ``[icon=...]``,
    ``  # description``) written by :func:`write_structure` are read back, and
    node types are inferred when no icon is present. Both the writer's style
    (every root carries a connector) and the classic ``tree`` style (a plain
    root name followed by connector children) are supported.
    """
    lines = [raw.rstrip() for raw in text.splitlines()]
    # When the first non-empty line has no connector, its children are indented
    # by one connector unit, so connector depths are shifted by one level.
    offset = 0
    for line in lines:
        if line.strip():
            offset = 0 if _CONNECTOR_LINE.match(line) else 1
            break
    nodes: list[dict] = []
    stack: list[tuple[int, dict]] = []
    for line in lines:
        if not line.strip():
            continue
        match = _CONNECTOR_LINE.match(line)
        if match:
            depth = len(match.group(1)) // 4 + offset
            label = match.group(2)
        else:
            stripped = line.lstrip()
            depth = (len(line) - len(stripped)) // 2
            label = stripped
        node = _parse_label(label)
        if node is None:
            continue
        node["children"] = []
        while stack and stack[-1][0] >= depth:
            stack.pop()
        if stack:
            stack[-1][1]["children"].append(node)
        else:
            nodes.append(node)
        stack.append((depth, node))
    return _finalize_tree(nodes)


def parse_structure_text(text: str, fmt: str = "auto") -> list:
    """Parse structure *text* in an explicit format or auto-detecting it."""
    if fmt == "txt":
        return parse_text_tree(text)
    if fmt == "json":
        return json.loads(text)
    if fmt == "yaml":
        if not YAML_AVAILABLE:
            raise ValueError("PyYAML is not installed.")
        return yaml.safe_load(text) or []
    if fmt == "xml":
        root_element = ET.fromstring(text)

        def _read(element) -> dict:
            ntype = NODE_FOLDER if element.tag == "folder" else NODE_FILE
            node: dict = {"name": element.get("name", ""), "type": ntype}
            desc = element.get("desc", "")
            if desc:
                node["desc"] = desc
            content = element.find("content")
            if content is not None and content.text:
                node["content"] = content.text
            children = [
                _read(child) for child in element if child.tag in ("folder", "file")
            ]
            if children:
                node["children"] = children
            return node

        return [_read(child) for child in root_element]

    # Auto-detect: JSON/YAML documents are structured; anything else is a tree.
    stripped = text.lstrip()
    if stripped[:1] in "[{":
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    if YAML_AVAILABLE:
        try:
            loaded = yaml.safe_load(text)
        except yaml.YAMLError:
            loaded = None
        if isinstance(loaded, list):
            return loaded
        if isinstance(loaded, dict):
            return [loaded]
    return parse_text_tree(text)


# ─── Directory scanning ──────────────────────────────────────────────────────


def scan_directory(path: str) -> list:
    """Scan a real directory into a builder node list.

    The scanned folder becomes the single root node; its contents are ordered
    with folders first, then files (each group sorted case-insensitively).
    Unreadable sub-folders are skipped instead of aborting the whole scan.
    """
    root = Path(path)
    if not root.is_dir():
        raise NotADirectoryError(str(root))

    def _children(directory: Path) -> list:
        try:
            entries = sorted(
                directory.iterdir(),
                key=lambda entry: (entry.is_file(), entry.name.casefold()),
            )
        except OSError:
            return []
        nodes = []
        for entry in entries:
            try:
                is_dir = entry.is_dir()
            except OSError:
                continue
            if is_dir:
                node = {"name": entry.name, "type": NODE_FOLDER}
                grandchildren = _children(entry)
                if grandchildren:
                    node["children"] = grandchildren
                nodes.append(node)
            else:
                nodes.append({"name": entry.name, "type": NODE_FILE})
        return nodes

    node = {"name": root.name or str(root), "type": NODE_FOLDER}
    children = _children(root)
    if children:
        node["children"] = children
    return [node]


# ─── On-disk generation ──────────────────────────────────────────────────────


def safe_child_path(parent: Path, name: str) -> Path:
    """Return a child path when *name* is a single safe path component."""
    if not is_valid_node_name(name):
        raise ValueError(
            "Node names must be non-empty, must not be '.' or '..', and must "
            f"not contain path separators or reserved characters: {name!r}"
        )
    return parent / name


def iter_paths(node: dict, parent: Path):
    """Yield ``(path, kind)`` for a node and its descendants."""
    path = safe_child_path(parent, node["name"])
    kind = "DIR" if node.get("type") == NODE_FOLDER else "FILE"
    yield path, kind
    for child in node.get("children", []):
        yield from iter_paths(child, path)


def collect_entries(
    nodes: list[dict], parent: Path, variables: dict[str, str] | None = None
) -> list[tuple[dict, Path]]:
    """Return ``(rendered_node, path)`` pairs for the whole tree, in order."""
    variables = variables or {}
    entries: list[tuple[dict, Path]] = []
    for node in nodes:
        rendered = render_node(node, variables)
        path = parent / rendered["name"]
        entries.append((rendered, path))
        entries.extend(collect_entries(rendered.get("children", []), path, variables))
    return entries


def write_node(node: dict, parent: Path) -> None:
    """Create a node and its children on disk."""
    path = safe_child_path(parent, node["name"])
    if node.get("type") == NODE_FOLDER:
        path.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(node.get("content", ""), encoding="utf-8")
    for child in node.get("children", []):
        write_node(child, path)


def write_tree(nodes: list[dict], parent: Path) -> None:
    """Create every node of a forest on disk."""
    for node in nodes:
        write_node(node, parent)


def run_post_actions(cwd: Path, git_init: bool, post_commands: list[str]) -> None:
    """Initialize git and run the post-generation commands in *cwd*."""
    cwd = Path(cwd)
    cwd.mkdir(parents=True, exist_ok=True)
    if git_init:
        subprocess.run(["git", "init"], cwd=cwd, check=True)
    for command in post_commands:
        run_post_command(command, cwd)


# ─── Generation engine (collision policy, preview, rollback) ─────────────────


class CollisionError(Exception):
    """Raised when a target path already exists and the policy forbids it."""

    def __init__(self, path, message: str | None = None):
        self.path = Path(path)
        super().__init__(message or f"Target already exists: {self.path}")


class GenerationError(Exception):
    """Raised when generation fails partway through.

    Carries ``report`` — a :class:`GenerationResult` describing what had been
    created or overwritten before the failure (and what was rolled back).
    """

    def __init__(self, message: str, report=None):
        self.report = report
        super().__init__(message)


@dataclass
class PlanEntry:
    """A single planned filesystem operation."""

    node: dict
    path: Path
    kind: str
    action: str


@dataclass
class GenerationResult:
    """Counts and paths produced by a generation run."""

    created_dirs: list = field(default_factory=list)
    created_files: list = field(default_factory=list)
    overwritten: list = field(default_factory=list)
    skipped: list = field(default_factory=list)
    kept: list = field(default_factory=list)
    reused: list = field(default_factory=list)
    rolled_back: list = field(default_factory=list)
    plan: list = field(default_factory=list)

    @property
    def created(self) -> list:
        return self.created_dirs + self.created_files

    def counts(self) -> dict:
        return {
            "dirs": len(self.created_dirs),
            "files": len(self.created_files),
            "overwritten": len(self.overwritten),
            "skipped": len(self.skipped),
            "kept": len(self.kept),
            "reused": len(self.reused),
        }

    def summary(self) -> str:
        c = self.counts()
        return (
            f"{c['dirs']} directories created, {c['files']} files created, "
            f"{c['overwritten']} overwritten, {c['skipped']} skipped, "
            f"{c['kept']} kept, {c['reused']} reused"
        )


def check_path_length(path, limit: int = MAX_PATH_LENGTH) -> None:
    """Raise ``ValueError`` when the absolute *path* exceeds the limit."""
    text = os.path.abspath(path)
    if len(text) > limit:
        raise ValueError(
            f"Path is too long ({len(text)} > {limit} characters): {text}"
        )


def resolve_policy(*, force: bool = False, skip: bool = False,
                   merge: bool = False) -> str:
    """Map mutually exclusive CLI flags onto a single collision policy."""
    if force:
        return COLLISION_FORCE
    if skip:
        return COLLISION_SKIP
    if merge:
        return COLLISION_MERGE
    return COLLISION_ERROR


def ensure_writable_root(root, policy: str = COLLISION_ERROR) -> None:
    """Fail early when *root* is non-empty and the policy is ``error``."""
    root = Path(root)
    if policy != COLLISION_ERROR or not root.exists():
        return
    if root.is_dir() and any(root.iterdir()):
        raise FileExistsError(
            f"Output directory is not empty: {root}. Use --force to overwrite, "
            "--skip to keep existing files, or --merge to fill in the gaps."
        )


def _decide_action(path: Path, kind: str, policy: str) -> str:
    """Classify what should happen to *path* under *policy*."""
    if not path.exists():
        return "create"
    if policy == COLLISION_FORCE:
        if kind == "DIR" and path.is_dir():
            return "reuse"
        return "overwrite"
    if policy == COLLISION_SKIP:
        return "skip"
    if policy == COLLISION_MERGE:
        if kind == "DIR":
            return "reuse" if path.is_dir() else "conflict"
        return "keep" if path.is_file() else "conflict"
    return "conflict"


def plan_generation(
    nodes: list[dict],
    root,
    variables: dict[str, str] | None = None,
    policy: str = COLLISION_ERROR,
) -> list[PlanEntry]:
    """Build the ordered list of operations needed to materialize *nodes*.

    No filesystem changes are made; every path is validated (safe name, inside
    *root*, within the length limit) while planning.
    """
    variables = variables or {}
    root = Path(root)
    root_absolute = Path(os.path.abspath(root))
    plan: list[PlanEntry] = []

    def walk(node: dict, parent_path: Path) -> None:
        if node.get("type") not in (NODE_FOLDER, NODE_FILE):
            raise ValueError("Every node type must be 'file' or 'folder'.")
        path = safe_child_path(parent_path, node["name"])
        check_path_length(path, MAX_PATH_LENGTH)
        try:
            Path(os.path.abspath(path)).relative_to(root_absolute)
        except ValueError:
            raise ValueError(
                f"Refusing to write outside the output directory: {path}"
            ) from None
        kind = "DIR" if node.get("type") == NODE_FOLDER else "FILE"
        action = _decide_action(path, kind, policy)
        plan.append(PlanEntry(node=node, path=path, kind=kind, action=action))
        if action == "skip":
            return
        for child in node.get("children", []):
            walk(child, path)

    for node in nodes:
        walk(render_node(node, variables), root)
    return plan


def format_plan(plan: list[PlanEntry], root) -> list[str]:
    """Render a human-readable ``ACTION  PATH`` preview of a generation plan."""
    verbs = {
        "create": "CREATE",
        "overwrite": "OVERWRITE",
        "reuse": "REUSE-DIR",
        "keep": "KEEP",
        "skip": "SKIP",
        "conflict": "CONFLICT",
    }
    root = Path(root)
    lines = []
    for entry in plan:
        try:
            display = entry.path.relative_to(root)
        except ValueError:
            display = entry.path
        verb = verbs.get(entry.action, entry.action.upper())
        lines.append(f"{verb:<10} {entry.kind:<4} {display}")
    return lines


def _rollback(undo: list[tuple]) -> list:
    """Undo recorded operations in reverse order; return paths restored."""
    restored = []
    for kind, path, backup in reversed(undo):
        try:
            if kind == "file":
                if backup is None:
                    if path.exists():
                        path.unlink()
                        restored.append(path)
                else:
                    atomic_write_bytes(path, backup)
                    restored.append(path)
            elif kind == "dir":
                if path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
                    restored.append(path)
            # "rmtree" entries cannot be restored; they are reported instead.
        except OSError:
            logger.warning("Rollback could not restore %s", path)
    return restored


def apply_plan(plan: list[PlanEntry], root, policy: str = COLLISION_ERROR,
               progress=None, cancel=None) -> GenerationResult:
    """Execute *plan*, rolling back created files/dirs on failure.

    ``progress(path, kind, result)`` is called after each entry and ``cancel()``
    is polled before each one (returning True stops early). Raises
    :class:`CollisionError` before touching disk when the plan contains
    conflicts, and :class:`GenerationError` (with a partial report) when an I/O
    error occurs partway through.
    """
    plan = list(plan)
    result = GenerationResult(plan=plan)
    conflicts = [entry for entry in plan if entry.action == "conflict"]
    if conflicts:
        preview = ", ".join(str(entry.path) for entry in conflicts[:5])
        raise CollisionError(
            conflicts[0].path,
            f"{len(conflicts)} path(s) already exist and cannot be written "
            f"with the '{policy}' policy (use force/skip/merge): {preview}",
        )

    root = Path(root)
    undo: list[tuple] = []
    if not root.exists():
        root.mkdir(parents=True)
        undo.append(("dir", root, None))
        result.created_dirs.append(root)

    try:
        for entry in plan:
            if cancel is not None and cancel():
                break
            _apply_entry(entry, undo, result)
            if progress is not None:
                progress(entry.path, entry.kind, result)
    except OSError as exc:
        result.rolled_back = _rollback(undo)
        logger.error("Generation failed: %s", exc)
        raise GenerationError(
            f"{exc}\nPartial report before failure: {result.summary()}; "
            f"{len(result.rolled_back)} path(s) rolled back.",
            report=result,
        ) from exc
    return result


def _apply_entry(entry: PlanEntry, undo: list, result: GenerationResult) -> None:
    path = entry.path
    action = entry.action
    if action == "skip":
        result.skipped.append(path)
        return
    if action == "keep":
        result.kept.append(path)
        return
    if action == "reuse":
        result.reused.append(path)
        return

    if entry.kind == "DIR":
        if path.is_dir():
            result.reused.append(path)
            return
        if path.exists():
            undo.append(("file", path, path.read_bytes()))
            path.unlink()
        path.mkdir(parents=True, exist_ok=True)
        undo.append(("dir", path, None))
        result.created_dirs.append(path)
        return

    existed = path.exists()
    if existed and path.is_dir():
        undo.append(("rmtree", path, None))
        shutil.rmtree(path)
    elif existed:
        undo.append(("file", path, path.read_bytes()))
    else:
        undo.append(("file", path, None))
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, entry.node.get("content") or "")
    if existed:
        result.overwritten.append(path)
    else:
        result.created_files.append(path)


def generate_structure(
    data: list[dict],
    output_path,
    variables: dict[str, str] | None = None,
    *,
    policy: str = COLLISION_ERROR,
    dry_run: bool = False,
    git_init: bool = False,
    post_commands: list[str] | None = None,
) -> GenerationResult:
    """Plan and (unless *dry_run*) apply a structure to disk.

    Returns a :class:`GenerationResult`; in dry-run mode it only contains the
    planned ``reused``/``overwritten``/``skipped`` classifications plus the
    ``plan`` attribute set by the caller through :func:`plan_generation`.
    """
    variables = variables or {}
    if not isinstance(data, list):
        raise ValueError("The template root must be a list of nodes.")
    preview = plan_generation(data, output_path, variables, policy)
    if dry_run:
        result = GenerationResult(plan=preview)
        for entry in preview:
            if entry.action == "create":
                if entry.kind == "DIR":
                    result.created_dirs.append(entry.path)
                else:
                    result.created_files.append(entry.path)
            elif entry.action == "overwrite":
                result.overwritten.append(entry.path)
            elif entry.action == "skip":
                result.skipped.append(entry.path)
            elif entry.action == "keep":
                result.kept.append(entry.path)
            elif entry.action == "reuse":
                result.reused.append(entry.path)
        return result
    ensure_writable_root(output_path, policy)
    result = apply_plan(preview, output_path, policy)
    result.plan = preview
    run_post_actions(Path(output_path), git_init, post_commands or [])
    return result
