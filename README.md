# File Structure Builder

[Wersja polska](README.pl.md)

![File Structure Builder — main window with the structure tree, ASCII preview, and file content editor](pic.png)

> Visually design file structures, save them as templates, and create ready-to-use projects with a single click.

**File Structure Builder** is a desktop tool for developers, tool creators, teams, and individuals working with repetitive directory structures. Instead of manually creating folders, files, and configuration files, you build the structure in a clear tree editor, check the preview, and generate it on your disk or export it to multiple formats.

The application runs locally, does not require an account, and can be run as a single portable `.exe` file.

## Why Use It

- **Less manual work** - create entire project skeletons without repetitive clicking in Explorer.
- **Full control over the structure** - folders, files, content, descriptions, colors, and icons in one place.
- **Safe generation** - structure validation and protection against invalid paths.
- **Rapid prototyping** - ready-made presets for popular project types.
- **Repeatable workflow** - save your own templates and reuse them.
- **Offline work** - data and settings remain on the user's computer.
- **Flexible export** - JSON, TXT, YAML, XML, and a ready-to-use BAT script.
- **GUI and CLI** - a convenient editor for humans and automation for scripts and pipelines.
- **Portable for Windows** - a single executable file without installing Python on the target machine.

## Key Features

### Visual Tree Editor

- Add folders and files from a quick input field or a dialog.
- Rename, delete, duplicate, and move items.
- Drag and drop elements in the tree.
- Edit file content with a built-in editor.
- Preview the structure as an ASCII tree.
- Filter by name, description, and content.
- Expand and collapse the entire tree.
- Toolbar with the most common operations: Add, Rename, Delete, Up, Down, Clear.
- Structure statistics: number of folders, files, nesting levels, nodes with descriptions, content characters, and the list of template variables in use.

### Notepad
A built-in multi-tab notepad for keeping notes alongside the structure you are designing:

- multiple independent tabs that can be added, renamed, duplicated, closed, and dragged,
- automatic saving of tab content and names between application launches,
- text search in the current tab, wrapping from the beginning,
- save all tabs to a single TXT file,
- load a TXT or MD file as a new tab.

### Organization and Readability

- Descriptions and tags for folders and files.
- Individual color and icon for each node.
- Sort the entire tree by type and name or just by name.
- Hide selected items, all folders, or all files.
- Undo and redo changes.
- Dark and light theme.

### Data Saving and Exchange

Supported structure formats:

- `JSON` - full format for storing metadata and content.
- `TXT` - readable, indented text format.
- `YAML` - convenient for configuration and teamwork.
- `XML` - format for integration with other tools.
- `BAT` - a ready-to-use Windows script that creates the structure on disk.

Additionally, you can:

- automatically detect the format when opening a file,
- export a single node or selected subtrees to JSON,
- import a node from a JSON file,
- copy a path or subtree as JSON,
- paste nodes directly from the clipboard,
- create only the selected subtree on disk, without the rest of the structure.

### Templates and Presets

The template manager allows you to save, load, rename, and delete your own structures. Starter presets are also available:

- HTML website
- Flask app
- React app
- Vue app
- Go CLI app
- Rust CLI app
- C++ CMake app
- Python CLI app
- Node.js app
- Django app
- Python module
- Mini game
- Application
- FastAPI service
- Next.js app
- Vite frontend
- Python package
- Docker service
- GitHub Actions project

Templates support variables in the `{{variable_name}}` format, so one definition can be used to create multiple projects.

### Validation and Generation

Before creating a project, you can:

- check the structure for correctness,
- detect missing variables,
- preview the generation plan,
- generate only the selected subtree,
- run additional commands after generation,
- initialize a Git repository,
- perform a dry run without creating files.

### Languages

The interface can be switched between languages from the **🌐 Languages** menu in the menu bar. The menus, toolbar, panel titles, tabs and status bar update immediately, and the choice is remembered between sessions.

Language packs live in the `langs/` folder as UTF-8 JSON files — one per language (English, Polish, German, Spanish, French). The English source text is used as the lookup key, so any string that has not been translated yet simply falls back to English. Adding a new language is just a matter of dropping another `xx.json` file into `langs/`.

## Quick Start

### Running from Source Code

Requires Python 3.10+ and Windows with PyQt6.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python file_structure_builder.py
```

If you are using PowerShell and the script execution policy blocks environment activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### Running the Portable Version

After building the application, just copy one file:

```text
dist_portable\FileStructureBuilder.exe
```

You do not need to install Python or project libraries on the target machine.

## CLI Generator

The console generator is located in `fsb_cli.py`.

Display available presets:

```powershell
python fsb_cli.py list-presets
```

Generate a project from a preset:

```powershell
python fsb_cli.py generate `
  --preset python-cli `
  --output .\DemoProject `
  --set project_name=DemoProject
```

Validate a preset:

```powershell
python fsb_cli.py validate `
  --preset react `
  --set project_name=DemoReactApp
```

Preview the plan without creating files:

```powershell
python fsb_cli.py generate `
  --preset html `
  --output .\DemoWebsite `
  --set project_name=DemoWebsite `
  --dry-run
```

Variables can also be loaded from a JSON file:

```json
{
  "project_name": "MyProject",
  "module_name": "core",
  "class_name": "CoreService"
}
```

```powershell
python fsb_cli.py generate `
  --preset module `
  --output .\MyProject `
  --variables-file .\variables.json
```

Useful CLI options:

- `--set NAME=VALUE` - set a variable, the option can be repeated,
- `--variables-file FILE` - load variables from a JSON file,
- `--dry-run` - preview paths without writing,
- `--force` - allow generation into a non-empty directory,
- `--git-init` - execute `git init` in the output directory,
- `--post COMMAND` - a command to run after generation,
- `variables --preset NAME` - list of variables required by the preset,
- `validate` - validation without generating files.

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ins` | Add Node |
| `F2` | Rename |
| `Del` | Delete Node |
| `Ctrl+D` | Duplicate Node |
| `Ctrl+S` | Save as JSON |
| `Ctrl+O` | Open JSON |
| `Ctrl+Shift+O` | Open and Detect Format |
| `Ctrl+T` | Save as TXT |
| `Ctrl+Shift+Y` | Save as YAML |
| `Ctrl+B` | Export BAT |
| `Ctrl+W` | Clear Structure |
| `Ctrl+Z` | Undo |
| `Ctrl+F` | Find Node |
| `Ctrl+Return` | Create Structure on Disk |
| `Ctrl+Up` / `Ctrl+Down` | Move Node Up/Down |
| `Ctrl+Shift+A` | Change Color and Icon |
| `Ctrl+Shift+T` | Open Template Manager |
| `Ctrl+Shift+C` | Copy Node Path |
| `Ctrl+Alt+V` | Paste Node from JSON |
| `F5` | Refresh Preview |
| `Alt+F4` | Close Application |

> **Note:** `Ctrl+Y` is reserved for Redo, so YAML is saved with `Ctrl+Shift+Y`.

## Building the Application
All build files live in the `builder/` directory. Each script runs from the project root (it changes to its own parent folder), installs the dependencies from `requirements-build.txt`, and writes its output to the project root — so you can invoke them from anywhere.

Requirements: the development dependencies from `requirements-build.txt`.

### Portable one-file EXE
```bat
builder\build_exe_portable.bat
```

Result:

```text
dist_portable\FileStructureBuilder.exe
```

### Directory version, faster start
```bat
builder\build_exe_fast.bat
```

The result is in:

```text
dist_fast\FileStructureBuilder\FileStructureBuilder.exe
```

### Default one-file version
```bat
builder\build_exe.bat
```

Result:

```text
dist\FileStructureBuilder.exe
```

The `builder/build_exe.ps1` script is the PowerShell equivalent of `build_exe.bat`:

```powershell
.\builder\build_exe.ps1
```

PyInstaller and the spec files in `builder/` are used for building: `file_structure_builder.spec` (one-file) and `file_structure_builder_fast.spec` (directory). Version metadata comes from `builder/file_structure_builder_version.txt`. An optional `icon.ico` in the project root is included automatically.

### Build file layout
```text
builder/
├─ build_exe.bat                   one-file build
├─ build_exe.ps1                   one-file build (PowerShell)
├─ build_exe_fast.bat              directory build
├─ build_exe_portable.bat          portable one-file build
├─ file_structure_builder.spec     PyInstaller spec, one-file
├─ file_structure_builder_fast.spec PyInstaller spec, directory
└─ file_structure_builder_version.txt  Windows version metadata
```

## Tests
Tests use PyQt6 in offscreen mode, so they do not need an open display. Run all tests:

```powershell
.\.venv\Scripts\python.exe -m pytest test_file_structure_builder.py -v
```

Or without pytest:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Check syntax:

```powershell
.\.venv\Scripts\python.exe -m py_compile file_structure_builder.py fsb_cli.py fsb_core.py fsb_i18n.py
```

> The `test_post_generation_command_runs_in_output_directory` test shells out to `python ...`, so it requires `python` to be available on `PATH` (for example after activating `.venv`).

## Requirements

- Windows 10 or newer,
- Python 3.10+ when running from source,
- PyQt6,
- PyYAML for YAML support,
- PyInstaller only for building the executable.

## Privacy and Security

- The application does not require login or a server connection.
- Files are read and written locally.
- The generator rejects unsafe path names, such as `..`, absolute paths, and paths containing separators.
- Disk creation operations require explicit user initiation.
- `--post` commands are executed locally at the user's request and should come from a trusted source.

## About the Program

**File Structure Builder v1.5.0**<br>
Author: Sebastian Januchowski<br>
polsoft.ITS Dev<br>
Email: [polsoft.its@mail.com](mailto:polsoft.its@mail.com)<br>
GitHub: [polsoft-it](https://github.com/polsoft-it)

## License

Released under the [MIT License](LICENSE).<br>
Copyright (c) 2026 Sebastian Januchowski (polsoft.ITS).

---

## Dark theme

The same workspace with the dark theme enabled (`View → Theme → Dark`):

![File Structure Builder — main window in dark theme](pic1.png)