import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import fsb_core
from PyQt6.QtWidgets import QApplication, QMenu, QToolBar

from file_structure_builder import (
    NODE_FILE,
    NODE_FOLDER,
    DiskCreationWorker,
    FileStructureBuilder,
    NodeDialog,
    TemplateManagerDialog,
    VariablesDialog,
)
from fsb_cli import PRESETS, generate
from fsb_core import (
    COLLISION_ERROR,
    COLLISION_FORCE,
    COLLISION_MERGE,
    COLLISION_SKIP,
    CollisionError,
    GenerationError,
    detect_format,
    format_plan,
    generate_structure,
    is_valid_node_name,
    parse_structure_text,
    parse_text_tree,
    plan_generation,
    render_template,
    resolve_policy,
    write_structure,
)


class FileStructureBuilderLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.builder = FileStructureBuilder.__new__(FileStructureBuilder)

    def test_detect_format_from_extension(self):
        self.assertEqual(self.builder._detect_fmt("structure.json"), "json")
        self.assertEqual(self.builder._detect_fmt("structure.yml"), "yaml")
        self.assertEqual(self.builder._detect_fmt("structure.xml"), "xml")
        self.assertEqual(self.builder._detect_fmt("structure.unknown"), "json")

    def test_json_round_trip_preserves_node_metadata(self):
        data = [{
            "name": "src",
            "type": NODE_FOLDER,
            "desc": "main module",
            "color": "#4FC3F7",
            "icon": "💻",
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "structure.json")
            self.builder._write_fmt(path, data, "json")
            self.assertEqual(self.builder._read_fmt(path, "json"), data)

    def test_txt_round_trip_preserves_structure_and_metadata(self):
        data = [{
            "name": "src",
            "type": NODE_FOLDER,
            "desc": "main module",
            "color": "#4FC3F7",
            "icon": "💻",
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "structure.txt")
            self.builder._write_fmt(path, data, "txt")
            self.assertEqual(self.builder._read_fmt(path, "txt"), data)

    def test_xml_round_trip_preserves_structure_and_description(self):
        data = [{
            "name": "src",
            "type": NODE_FOLDER,
            "desc": "main module",
            "children": [{
                "name": "main.py",
                "type": NODE_FILE,
                "content": "def main():\n    return True\n",
            }],
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "structure.xml")
            self.builder._write_fmt(path, data, "xml")
            self.assertEqual(self.builder._read_fmt(path, "xml"), data)

    def test_data_validation_rejects_invalid_nodes(self):
        self.assertTrue(self.builder._validate_data_structure([
            {"name": "src", "type": NODE_FOLDER, "children": []}
        ]))
        self.assertFalse(self.builder._validate_data_structure([
            {"name": "src", "type": "invalid"}
        ]))
        self.assertFalse(self.builder._validate_data_structure([
            {"name": "src", "type": NODE_FOLDER, "children": {}}
        ]))
        self.assertFalse(self.builder._validate_data_structure("not a list"))
        self.assertFalse(self.builder._validate_data_structure([
            {
                "name": "main.py",
                "type": NODE_FILE,
                "children": [{"name": "nested.txt", "type": NODE_FILE}],
            }
        ]))
        self.assertFalse(self.builder._validate_data_structure([
            {"name": "..\\outside", "type": NODE_FOLDER}
        ]))

    def test_template_ascii_tree_contains_nodes_and_descriptions(self):
        data = [{
            "name": "src",
            "type": NODE_FOLDER,
            "desc": "main module",
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        preview = TemplateManagerDialog._ascii_tree(data)
        self.assertIn("src", preview)
        self.assertIn("main.py", preview)
        self.assertIn("main module", preview)

    def test_disk_worker_creates_nodes_and_reports_progress(self):
        nodes = [{
            "name": "src",
            "type": NODE_FOLDER,
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            progress = []
            errors = []
            worker = DiskCreationWorker(nodes, Path(directory))
            worker.progress.connect(lambda value, path: progress.append((value, path)))
            worker.finished.connect(lambda result: errors.extend(result))
            worker.run()
            self.assertTrue((Path(directory) / "src").is_dir())
            self.assertTrue((Path(directory) / "src" / "main.py").is_file())
            self.assertEqual(progress[-1][0], 100)
            self.assertEqual(errors, [])

    def test_disk_worker_runs_post_generation_command(self):
        with tempfile.TemporaryDirectory() as directory:
            worker = DiskCreationWorker(
                [], Path(directory), post_commands=["cmd /c echo ok>post.txt"]
            )
            errors = []
            worker.finished.connect(lambda result: errors.extend(result))
            worker.run()
            self.assertEqual((Path(directory) / "post.txt").read_text().strip(), "ok")
            self.assertEqual(errors, [])

    def test_variables_render_in_names_and_file_content(self):
        data = [{
            "name": "{{project_name}}",
            "type": NODE_FOLDER,
            "children": [{
                "name": "main.py",
                "type": NODE_FILE,
                "content": "print('{{project_name}}')\n",
            }],
        }]
        with tempfile.TemporaryDirectory() as directory:
            template = Path(directory) / "template.json"
            output = Path(directory) / "output"
            template.write_text(json.dumps(data), encoding="utf-8")
            generate(template, output, {"project_name": "DemoApp"})
            generated = output / "DemoApp" / "main.py"
            self.assertEqual(generated.read_text(encoding="utf-8"), "print('DemoApp')\n")

    def test_missing_template_variables_are_rejected(self):
        from fsb_cli import generate_data
        with self.assertRaisesRegex(ValueError, "project_name"):
            generate_data(
                [{"name": "{{project_name}}", "type": NODE_FOLDER}],
                Path("unused"),
                {},
            )

    def test_variables_file_loads_json_values(self):
        from fsb_cli import load_variables
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "variables.json"
            path.write_text(json.dumps({"project_name": "Demo", "port": 8080}), encoding="utf-8")
            self.assertEqual(
                load_variables(path),
                {"project_name": "Demo", "port": "8080"},
            )

    def test_variables_file_must_contain_an_object(self):
        from fsb_cli import load_variables
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "variables.json"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "JSON object"):
                load_variables(path)

    def test_dry_run_does_not_create_output(self):
        from fsb_cli import generate_data
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            generate_data(
                [{"name": "Demo", "type": NODE_FOLDER}],
                output,
                {},
                dry_run=True,
            )
            self.assertFalse(output.exists())

    def test_unsafe_rendered_path_is_rejected(self):
        from fsb_cli import generate_data
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(
            ValueError, "Node names"
        ):
            generate_data(
                [{"name": "..", "type": NODE_FOLDER}],
                Path(directory) / "output",
                {},
            )

    def test_non_empty_output_requires_force(self):
        from fsb_cli import generate_data
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            output.mkdir()
            (output / "existing.txt").write_text("keep")
            with self.assertRaisesRegex(FileExistsError, "not empty"):
                generate_data([{"name": "Demo", "type": NODE_FOLDER}], output, {})
            generate_data(
                [{"name": "Demo", "type": NODE_FOLDER}], output, {}, force=True
            )
            self.assertTrue((output / "existing.txt").is_file())
            self.assertTrue((output / "Demo").is_dir())

    def test_validate_accepts_preset_with_required_variables(self):
        from fsb_cli import validate_data
        validate_data(PRESETS["html"], {"project_name": "Demo"})

    def test_validate_rejects_missing_variables_and_bad_schema(self):
        from fsb_cli import validate_data
        with self.assertRaisesRegex(ValueError, "Missing template variables"):
            validate_data(PRESETS["html"], {})
        with self.assertRaisesRegex(ValueError, "node type"):
            validate_data([{"name": "demo", "type": "unknown"}], {})
        with self.assertRaisesRegex(ValueError, "cannot contain children"):
            validate_data([
                {
                    "name": "main.py",
                    "type": NODE_FILE,
                    "children": [{"name": "nested.txt", "type": NODE_FILE}],
                }
            ], {})

    def test_html_preset_generates_project_files(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            from fsb_cli import generate_data
            generate_data(PRESETS["html"], output, {"project_name": "Site"})
            self.assertTrue((output / "Site" / "index.html").is_file())
            self.assertIn("<h1>Site</h1>", (output / "Site" / "index.html").read_text())

    def test_cpp_cmake_preset_generates_build_files(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            from fsb_cli import generate_data
            generate_data(PRESETS["cpp-cmake"], output, {"project_name": "Demo"})
            project = output / "Demo"
            self.assertTrue((project / "src" / "main.cpp").is_file())
            self.assertIn("project(Demo)", (project / "CMakeLists.txt").read_text())

    def test_python_cli_preset_generates_entrypoint(self):
        with tempfile.TemporaryDirectory() as directory:
            from fsb_cli import generate_data
            output = Path(directory) / "output"
            generate_data(PRESETS["python-cli"], output, {"project_name": "Demo"})
            self.assertTrue((output / "Demo" / "main.py").is_file())

    def test_node_and_django_presets_generate_expected_files(self):
        with tempfile.TemporaryDirectory() as directory:
            from fsb_cli import generate_data
            root = Path(directory)
            node_output = root / "node"
            django_output = root / "django"
            generate_data(PRESETS["node"], node_output, {"project_name": "Demo"})
            generate_data(PRESETS["django"], django_output, {"project_name": "Demo"})
            self.assertTrue((node_output / "Demo" / "package.json").is_file())
            self.assertTrue((django_output / "Demo" / "manage.py").is_file())

    def test_new_profiles_generate_expected_structure(self):
        from fsb_cli import generate_data
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generate_data(PRESETS["module"], root / "module", {
                "project_name": "Demo", "module_name": "core", "class_name": "Engine"
            })
            generate_data(PRESETS["minigame"], root / "game", {"project_name": "Game"})
            generate_data(PRESETS["app"], root / "app", {"project_name": "Product"})
            self.assertTrue((root / "module" / "Demo" / "src" / "core.py").is_file())
            self.assertTrue((root / "game" / "Game" / "assets").is_dir())
            self.assertTrue((root / "app" / "Product" / "config").is_dir())

    def test_visibility_controls_do_not_change_node_data(self):
        window = FileStructureBuilder()
        folder = window._make_item("src", NODE_FOLDER)
        file_item = window._make_item("main.py", NODE_FILE, content="print(1)")
        folder.addChild(file_item)
        window.tree.addTopLevelItem(folder)
        window._set_nodes_visibility("file", True)
        self.assertTrue(file_item.isHidden())
        self.assertEqual(window._item_data(file_item)["content"], "print(1)")
        window._set_nodes_visibility("file", False)
        self.assertFalse(file_item.isHidden())
        window._set_nodes_visibility("folder", True)
        self.assertTrue(folder.isHidden())
        window._set_nodes_visibility(None, False)
        self.assertFalse(folder.isHidden())
        self.assertFalse(file_item.isHidden())
        window.close()

    def test_duplicate_node_copies_metadata_and_children(self):
        window = FileStructureBuilder()
        source = window._make_item(
            "src", NODE_FOLDER, desc="source", color="#4FC3F7"
        )
        source.addChild(window._make_item("main.py", NODE_FILE, content="print(1)"))
        window.tree.addTopLevelItem(source)
        window.tree.setCurrentItem(source)

        window._duplicate_node()

        duplicate = window.tree.topLevelItem(1)
        self.assertEqual(window._item_data(duplicate)["name"], "src copy")
        self.assertEqual(window._item_data(duplicate)["desc"], "source")
        self.assertEqual(duplicate.childCount(), 1)
        self.assertEqual(
            window._item_data(duplicate.child(0))["content"], "print(1)"
        )
        window._unsaved = False
        window.close()

    def test_tree_filter_keeps_matching_ancestors_visible(self):
        window = FileStructureBuilder()
        source = window._make_item("src", NODE_FOLDER)
        source.addChild(
            window._make_item("main.py", NODE_FILE, content="important marker")
        )
        source.addChild(window._make_item("README.md", NODE_FILE))
        window.tree.addTopLevelItem(source)
        source.setExpanded(True)
        window.show()
        QApplication.processEvents()

        window._filter_tree("important marker")

        self.assertFalse(source.isHidden())
        self.assertFalse(source.child(0).isHidden())
        self.assertTrue(source.child(1).isHidden())
        window._filter_tree("")
        self.assertFalse(source.child(1).isHidden())
        window._unsaved = False
        window.close()

    def test_copy_actions_export_selected_path_and_json(self):
        window = FileStructureBuilder()
        source = window._make_item("src", NODE_FOLDER)
        source.addChild(window._make_item("main.py", NODE_FILE, content="print(1)"))
        window.tree.addTopLevelItem(source)
        selected = source.child(0)
        window.tree.setCurrentItem(selected)

        window._copy_selected_path()
        self.assertEqual(QApplication.clipboard().text(), "src/main.py")
        window._copy_selected_json()
        copied = json.loads(QApplication.clipboard().text())
        self.assertEqual(copied["name"], "main.py")
        self.assertEqual(copied["content"], "print(1)")
        window._unsaved = False
        window.close()

    def test_paste_node_from_clipboard_json_adds_subtree(self):
        window = FileStructureBuilder()
        QApplication.clipboard().setText(
            json.dumps({
                "name": "docs",
                "type": NODE_FOLDER,
                "children": [{
                    "name": "README.md",
                    "type": NODE_FILE,
                    "content": "# Demo",
                }],
            })
        )

        window._paste_node_json()

        pasted = window.tree.topLevelItem(0)
        self.assertEqual(window._item_data(pasted)["name"], "docs")
        self.assertEqual(
            window._item_data(pasted.child(0))["content"], "# Demo"
        )
        window._unsaved = False
        window.close()

    def test_import_node_json_adds_valid_subtree(self):
        window = FileStructureBuilder()
        imported = window._insert_node_json(
            json.dumps({
                "name": "config",
                "type": NODE_FOLDER,
                "children": [{"name": "app.ini", "type": NODE_FILE}],
            })
        )

        self.assertTrue(imported)
        self.assertEqual(window._item_data(window.tree.topLevelItem(0))["name"], "config")
        self.assertEqual(window.tree.topLevelItem(0).childCount(), 1)
        window._unsaved = False
        window.close()

    def test_structure_stats_count_nested_nodes_and_variables(self):
        window = FileStructureBuilder()
        nodes = [{
            "name": "{{project_name}}",
            "type": NODE_FOLDER,
            "children": [{
                "name": "main.py",
                "type": NODE_FILE,
                "desc": "entry point",
                "content": "print('{{project_name}}')",
            }],
        }]

        stats = window._structure_stats(nodes)

        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["folders"], 1)
        self.assertEqual(stats["files"], 1)
        self.assertEqual(stats["max_depth"], 2)
        self.assertEqual(stats["described"], 1)
        self.assertEqual(stats["content_chars"], 25)
        self.assertEqual(stats["variables"], {"project_name"})
        window._unsaved = False
        window.close()

    def test_selected_roots_exclude_descendants_of_selected_parent(self):
        window = FileStructureBuilder()
        parent = window._make_item("src", NODE_FOLDER)
        child = window._make_item("main.py", NODE_FILE)
        parent.addChild(child)
        sibling = window._make_item("README.md", NODE_FILE)
        window.tree.addTopLevelItem(parent)
        window.tree.addTopLevelItem(sibling)
        parent.setSelected(True)
        child.setSelected(True)
        sibling.setSelected(True)

        roots = window._selected_roots()

        self.assertEqual(roots, [parent, sibling])
        window._unsaved = False
        window.close()

    def test_undo_and_redo_restore_tree_snapshots(self):
        window = FileStructureBuilder()
        window.tree.addTopLevelItem(window._make_item("src", NODE_FOLDER))
        window._mark_changed()
        self.assertEqual(window.tree.topLevelItemCount(), 1)

        window._undo()
        self.assertEqual(window.tree.topLevelItemCount(), 0)
        self.assertFalse(window._undo_action.isEnabled())
        self.assertTrue(window._redo_action.isEnabled())

        window._redo()
        self.assertEqual(
            window._item_data(window.tree.topLevelItem(0))["name"], "src"
        )
        window._unsaved = False
        window.close()

    def test_undo_returns_to_saved_snapshot_without_unsaved_marker(self):
        window = FileStructureBuilder()
        window.tree.addTopLevelItem(window._make_item("src", NODE_FOLDER))
        window._mark_changed()
        window._mark_saved()
        window.tree.addTopLevelItem(window._make_item("docs", NODE_FOLDER))
        window._mark_changed()

        window._undo()

        self.assertFalse(window._unsaved)
        self.assertEqual(window.tree.topLevelItemCount(), 1)
        window._unsaved = False
        window.close()

    def test_undo_restores_previous_file_content(self):
        window = FileStructureBuilder()
        item = window._make_item("main.py", NODE_FILE, content="old")
        window.tree.addTopLevelItem(item)
        window._mark_changed()
        window.tree.setCurrentItem(item)
        window.content_edit.blockSignals(True)
        window.content_edit.setPlainText("new")
        window.content_edit.blockSignals(False)
        window._content_changed()

        window._undo()

        self.assertEqual(window._item_data(window.tree.topLevelItem(0))["content"], "old")
        window._unsaved = False
        window.close()

    def test_notepad_duplicate_copies_text_with_unique_name(self):
        window = FileStructureBuilder()
        editor = window._notepad_current_editor()
        editor.setPlainText("release notes")
        original_name = window.notepad_tabs.tabText(window.notepad_tabs.currentIndex())

        window._notepad_duplicate_tab()

        duplicate = window._notepad_current_editor()
        self.assertEqual(duplicate.toPlainText(), "release notes")
        self.assertEqual(
            window.notepad_tabs.tabText(window.notepad_tabs.currentIndex()),
            f"{original_name} copy",
        )
        window._unsaved = False
        window.close()

    def test_notepad_find_wraps_to_the_start(self):
        window = FileStructureBuilder()
        editor = window._notepad_current_editor()
        editor.setPlainText("first marker\nsecond marker")
        editor.moveCursor(editor.textCursor().MoveOperation.End)

        self.assertTrue(window._notepad_find_text("first"))
        self.assertEqual(editor.textCursor().selectedText(), "first")
        window._unsaved = False
        window.close()

    def test_right_panel_is_hidden_on_startup(self):
        window = FileStructureBuilder()
        self.assertTrue(window.btn_right_panel.isCheckable())
        self.assertFalse(window.btn_right_panel.isChecked())
        self.assertTrue(window.right_panel.isHidden())
        window._unsaved = False
        window.close()

    def test_each_panel_has_its_own_toggle_button(self):
        window = FileStructureBuilder()
        self.assertTrue(window.btn_left_panel.isChecked())
        self.assertTrue(window.btn_mid_panel.isChecked())
        self.assertFalse(window.left_panel.isHidden())
        self.assertFalse(window.mid_panel.isHidden())

        window.btn_left_panel.setChecked(False)
        self.assertTrue(window.left_panel.isHidden())
        window.btn_left_panel.setChecked(True)
        self.assertFalse(window.left_panel.isHidden())

        window.btn_mid_panel.setChecked(False)
        self.assertTrue(window.mid_panel.isHidden())
        window.btn_mid_panel.setChecked(True)
        self.assertFalse(window.mid_panel.isHidden())
        window._unsaved = False
        window.close()

    def test_right_panel_toggle_shows_and_hides_the_content(self):
        window = FileStructureBuilder()

        window.btn_right_panel.setChecked(True)
        self.assertFalse(window.right_panel.isHidden())

        window.btn_right_panel.setChecked(False)
        self.assertTrue(window.right_panel.isHidden())
        window._unsaved = False
        window.close()

    def test_post_generation_command_runs_in_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            from fsb_cli import generate_data
            generate_data([], output, {}, post_commands=[
                "python -c \"from pathlib import Path; Path('post.txt').write_text('ok')\""
            ])
            self.assertEqual((output / "post.txt").read_text(), "ok")

    def test_cli_variables_lists_required_preset_variables(self):
        result = subprocess.run(
            [
                sys.executable,
                "fsb_cli.py",
                "variables",
                "--preset",
                "module",
                "--json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(
            json.loads(result.stdout), ["class_name", "module_name", "project_name"]
        )


class NodeDialogValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_reserved_and_invalid_names_are_rejected(self):
        dialog = NodeDialog()
        for name in ("CON", "folder.", "file ", "bad:name"):
            dialog.name_edit.setText(name)
            self.assertFalse(
                dialog._btns.button(dialog._btns.StandardButton.Ok).isEnabled(),
                name,
            )

    def test_valid_name_is_accepted(self):
        dialog = NodeDialog()
        dialog.name_edit.setText("project")
        self.assertTrue(
            dialog._btns.button(dialog._btns.StandardButton.Ok).isEnabled()
        )

    def test_template_variables_require_values(self):
        dialog = VariablesDialog(["project_name", "author"])
        dialog._accept_if_valid()
        self.assertNotEqual(dialog.result(), dialog.DialogCode.Accepted)
        dialog.fields["project_name"].setText("Demo")
        dialog.fields["author"].setText("Max")
        dialog._accept_if_valid()
        self.assertEqual(dialog.result(), dialog.DialogCode.Accepted)

    def test_gui_exposes_generation_actions_in_actions_menu(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        actions_menu = next(
            menu for menu in window.menuBar().findChildren(QMenu)
            if menu.title() == "&Actions"
        )
        labels = {action.text() for action in actions_menu.actions()}
        self.assertIn("✓ Validate structure", labels)
        self.assertIn("🔎 Preview generation plan", labels)
        self.assertTrue(any(action.menu() and action.text() == "Visibility"
                            for action in actions_menu.actions()))
        templates_menu = next(
            menu for menu in window.menuBar().findChildren(QMenu)
            if menu.title() == "&Templates"
        )
        self.assertTrue(any(action.menu() and action.text() == "Built-in presets"
                            for action in templates_menu.actions()))
        window.close()

    def test_description_action_is_available_on_toolbar_and_menu(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        toolbar_labels = {
            action.text()
            for toolbar in window.findChildren(QToolBar)
            for action in toolbar.actions()
        }
        self.assertIn("📝 Description", toolbar_labels)
        edit_menu = next(
            menu for menu in window.menuBar().findChildren(QMenu)
            if menu.title() == "&Edit"
        )
        edit_actions = {action.text(): action for action in edit_menu.actions()}
        self.assertIn("📝 Edit description", edit_actions)
        self.assertEqual(
            edit_actions["📝 Edit description"].shortcut().toString(), "Ctrl+E"
        )
        self.assertIn("🎨 Node color and icon", edit_actions)
        window._unsaved = False
        window.close()

    def test_copy_structure_for_ai_includes_descriptions(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        parent = window._make_item("src", NODE_FOLDER, desc="kod źródłowy")
        parent.addChild(window._make_item("main.py", NODE_FILE, desc="punkt wejścia"))
        window.tree.addTopLevelItem(parent)

        window._copy_structure_for_ai()

        text = QApplication.clipboard().text()
        self.assertIn("src", text)
        self.assertIn("# kod źródłowy", text)
        self.assertIn("# punkt wejścia", text)
        window._unsaved = False
        window.close()

    def test_export_structure_markdown_writes_described_tree(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        window.tree.addTopLevelItem(
            window._make_item("src", NODE_FOLDER, desc="moduł")
        )
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "structure.md"
            with mock.patch.object(window, "_ask_save", return_value=str(target)):
                window._export_structure_markdown()
            self.assertTrue(target.is_file())
            content = target.read_text(encoding="utf-8")
        self.assertIn("# File structure", content)
        self.assertIn("```", content)
        self.assertIn("# moduł", content)
        window._unsaved = False
        window.close()

    def test_files_toggle_hides_file_nodes_but_keeps_folders(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        parent = window._make_item("src", NODE_FOLDER)
        child = window._make_item("main.py", NODE_FILE)
        parent.addChild(child)
        window.tree.addTopLevelItem(parent)

        window._toggle_files(False)
        self.assertFalse(parent.isHidden())
        self.assertTrue(child.isHidden())
        window._toggle_files(True)
        self.assertFalse(child.isHidden())
        window._unsaved = False
        window.close()

    def test_show_files_view_action_is_available(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        view_menu = next(
            menu for menu in window.menuBar().findChildren(QMenu)
            if menu.title() == "&View"
        )
        labels = {action.text() for action in view_menu.actions()}
        self.assertIn("📄  Show files", labels)
        toolbar_labels = {
            action.text()
            for toolbar in window.findChildren(QToolBar)
            for action in toolbar.actions()
        }
        self.assertIn("📄  Show files", toolbar_labels)
        window._unsaved = False
        window.close()

    def test_scan_folder_loads_disk_tree_into_view(self):
        from file_structure_builder import FileStructureBuilder
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "proj"
            (root / "src").mkdir(parents=True)
            (root / "src" / "main.py").write_text("x", encoding="utf-8")
            (root / "README.md").write_text("d", encoding="utf-8")

            window = FileStructureBuilder()
            with mock.patch(
                "file_structure_builder.QFileDialog.getExistingDirectory",
                return_value=str(root),
            ):
                window._scan_folder()

            self.assertEqual(window.tree.topLevelItemCount(), 1)
            top = window.tree.topLevelItem(0)
            self.assertEqual(window._item_data(top)["name"], "proj")
            self.assertEqual(
                {window._item_data(top.child(i))["name"]
                 for i in range(top.childCount())},
                {"src", "README.md"},
            )
            window._unsaved = False
            window.close()


class CoreModuleTests(unittest.TestCase):
    def test_is_valid_node_name_accepts_and_rejects(self):
        for name in ("src", "main.py", "README.md", ".gitignore", "folder name"):
            self.assertTrue(is_valid_node_name(name), name)
        for name in (
            "",
            "   ",
            ".",
            "..",
            "CON",
            "nul.txt",
            "com1",
            "a:b",
            "a/b",
            "a\\b",
            "name.",
            "name ",
            "C:\\abs",
            "bad|name",
        ):
            self.assertFalse(is_valid_node_name(name), name)

    def test_plain_txt_drops_icons_and_metadata(self):
        data = [{
            "name": "src",
            "type": NODE_FOLDER,
            "desc": "main module",
            "color": "#4FC3F7",
            "icon": "💻",
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            plain = Path(directory) / "plain.txt"
            full = Path(directory) / "full.txt"
            write_structure(str(plain), data, "txt", plain=True)
            write_structure(str(full), data, "txt")

            plain_text = plain.read_text(encoding="utf-8")
            full_text = full.read_text(encoding="utf-8")

        self.assertNotIn("📁", plain_text)
        self.assertNotIn("# main module", plain_text)
        self.assertNotIn("[color=", plain_text)
        self.assertIn("└── src", plain_text)
        self.assertIn("main.py", plain_text)
        self.assertIn("📁", full_text)
        self.assertIn("# main module", full_text)

    def test_render_template_only_replaces_known_variables(self):
        self.assertEqual(render_template("{{a}}-{{b}}", {"a": "1"}), "1-{{b}}")

    def test_detect_format_by_extension(self):
        self.assertEqual(detect_format("s.txt"), "txt")
        self.assertEqual(detect_format("S.XML"), "xml")
        self.assertEqual(detect_format("s.yml"), "yaml")
        self.assertEqual(detect_format("s.bin"), "json")

    def test_plain_txt_defaults_to_false_without_settings(self):
        builder = FileStructureBuilder.__new__(FileStructureBuilder)
        self.assertFalse(builder._plain_txt())

    # ── Element 1: declarative structure in several input formats ────────────

    def test_parse_text_tree_supports_writer_and_classic_styles(self):
        writer_style = parse_text_tree("└── src\n    └── main.py")
        self.assertEqual(writer_style[0]["name"], "src")
        self.assertEqual(writer_style[0]["type"], NODE_FOLDER)
        self.assertEqual(writer_style[0]["children"][0]["name"], "main.py")
        self.assertEqual(writer_style[0]["children"][0]["type"], NODE_FILE)

        classic_style = parse_text_tree(
            "myapp\n├── src\n│   └── main.py\n└── README.md"
        )
        self.assertEqual(classic_style[0]["name"], "myapp")
        self.assertEqual(classic_style[0]["type"], NODE_FOLDER)
        self.assertEqual(
            [child["name"] for child in classic_style[0]["children"]],
            ["src", "README.md"],
        )
        self.assertEqual(
            classic_style[0]["children"][0]["children"][0]["name"], "main.py"
        )

    def test_parse_text_tree_reads_icons_metadata_and_descriptions(self):
        parsed = parse_text_tree(
            "└── 📁 src\n    └── 📄 main.py  # entry point [color=#fff]"
        )
        child = parsed[0]["children"][0]
        self.assertEqual(parsed[0]["type"], NODE_FOLDER)
        self.assertEqual(child["name"], "main.py")
        self.assertEqual(child["type"], NODE_FILE)
        self.assertEqual(child["desc"], "entry point")
        self.assertEqual(child["color"], "#fff")

    def test_parse_structure_text_autodetects_json_and_tree(self):
        parsed_json = parse_structure_text('[{"name": "a", "type": "folder"}]')
        self.assertEqual(parsed_json[0]["name"], "a")
        parsed_tree = parse_structure_text("└── a\n    └── b.txt")
        self.assertEqual(parsed_tree[0]["name"], "a")
        parsed_explicit = parse_structure_text(
            '[{"name": "x", "type": "file"}]', "json"
        )
        self.assertEqual(parsed_explicit[0]["name"], "x")

    def test_parse_structure_text_reads_yaml_when_available(self):
        if not fsb_core.YAML_AVAILABLE:
            self.skipTest("PyYAML is not installed")
        parsed = parse_structure_text("- name: src\n  type: folder\n", "yaml")
        self.assertEqual(parsed[0]["name"], "src")

    # ── Directory scanning ───────────────────────────────────────────────────

    def test_scan_directory_orders_folders_first_then_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "proj"
            (root / "src").mkdir(parents=True)
            (root / "src" / "main.py").write_text("x", encoding="utf-8")
            (root / "README.md").write_text("d", encoding="utf-8")

            nodes = fsb_core.scan_directory(str(root))

        self.assertEqual(len(nodes), 1)
        node = nodes[0]
        self.assertEqual(node["name"], "proj")
        self.assertEqual(node["type"], NODE_FOLDER)
        self.assertEqual(
            [child["name"] for child in node["children"]], ["src", "README.md"]
        )
        self.assertEqual(node["children"][0]["type"], NODE_FOLDER)
        self.assertEqual(node["children"][1]["type"], NODE_FILE)
        self.assertEqual(node["children"][0]["children"][0]["name"], "main.py")

    def test_scan_directory_rejects_non_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "file.txt"
            target.write_text("x", encoding="utf-8")
            with self.assertRaises(NotADirectoryError):
                fsb_core.scan_directory(str(target))

    # ── Element 2: preview / dry-run ─────────────────────────────────────────

    def test_generate_structure_dry_run_reports_plan_without_writing(self):
        nodes = [{
            "name": "src",
            "type": NODE_FOLDER,
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            result = generate_structure(nodes, root, {}, dry_run=True)
            self.assertFalse(root.exists())
            self.assertEqual(len(result.created_dirs), 1)
            self.assertEqual(len(result.created_files), 1)
            self.assertTrue(result.plan)
            self.assertIn("directories created", result.summary())

    def test_plan_generation_and_format_plan(self):
        nodes = [{
            "name": "src",
            "type": NODE_FOLDER,
            "children": [{"name": "main.py", "type": NODE_FILE}],
        }]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            plan = plan_generation(nodes, root, {}, COLLISION_ERROR)
            self.assertEqual([entry.action for entry in plan], ["create", "create"])
            self.assertEqual([entry.kind for entry in plan], ["DIR", "FILE"])
            lines = format_plan(plan, root)
            self.assertIn("CREATE", lines[0])
            self.assertIn("src", lines[0])
            self.assertIn("main.py", lines[1])

    # ── Element 3: collision and overwrite policy ────────────────────────────

    def test_resolve_policy_maps_mutually_exclusive_flags(self):
        self.assertEqual(resolve_policy(), COLLISION_ERROR)
        self.assertEqual(resolve_policy(force=True), COLLISION_FORCE)
        self.assertEqual(resolve_policy(skip=True), COLLISION_SKIP)
        self.assertEqual(resolve_policy(merge=True), COLLISION_MERGE)

    def test_generate_structure_default_policy_refuses_non_empty_output(self):
        nodes = [{"name": "a.txt", "type": NODE_FILE, "content": "v1"}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            generate_structure(nodes, root, {}, policy=COLLISION_ERROR)
            with self.assertRaisesRegex(FileExistsError, "not empty"):
                generate_structure(nodes, root, {}, policy=COLLISION_ERROR)

    def test_apply_plan_raises_collision_error_for_conflicting_paths(self):
        nodes = [{"name": "a.txt", "type": NODE_FILE, "content": "v1"}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            root.mkdir()
            (root / "a.txt").write_text("existing", encoding="utf-8")
            plan = plan_generation(nodes, root, {}, COLLISION_ERROR)
            self.assertEqual(plan[0].action, "conflict")
            with self.assertRaises(CollisionError):
                fsb_core.apply_plan(plan, root, COLLISION_ERROR)

    def test_generate_structure_force_overwrites_file(self):
        nodes = [{"name": "a.txt", "type": NODE_FILE, "content": "v2"}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            generate_structure(nodes, root, {}, policy=COLLISION_ERROR)
            result = generate_structure(nodes, root, {}, policy=COLLISION_FORCE)
            self.assertEqual((root / "a.txt").read_text(encoding="utf-8"), "v2")
            self.assertEqual(len(result.overwritten), 1)

    def test_generate_structure_skip_keeps_existing_entries(self):
        nodes = [
            {"name": "a.txt", "type": NODE_FILE, "content": "original"},
            {"name": "b.txt", "type": NODE_FILE, "content": "new"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            generate_structure(
                [{"name": "a.txt", "type": NODE_FILE, "content": "original"}],
                root, {}, policy=COLLISION_ERROR,
            )
            result = generate_structure(nodes, root, {}, policy=COLLISION_SKIP)
            self.assertEqual((root / "a.txt").read_text(encoding="utf-8"), "original")
            self.assertTrue((root / "b.txt").is_file())
            self.assertEqual(len(result.skipped), 1)
            self.assertEqual(len(result.created_files), 1)

    def test_generate_structure_merge_keeps_files_and_reuses_dirs(self):
        existing = [{
            "name": "src",
            "type": NODE_FOLDER,
            "children": [{"name": "main.py", "type": NODE_FILE, "content": "keep me"}],
        }]
        incoming = [{
            "name": "src",
            "type": NODE_FOLDER,
            "children": [
                {"name": "main.py", "type": NODE_FILE, "content": "replace me"},
                {"name": "extra.py", "type": NODE_FILE, "content": "add me"},
            ],
        }]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            generate_structure(existing, root, {}, policy=COLLISION_ERROR)
            result = generate_structure(incoming, root, {}, policy=COLLISION_MERGE)
            self.assertEqual(
                (root / "src" / "main.py").read_text(encoding="utf-8"), "keep me"
            )
            self.assertTrue((root / "src" / "extra.py").is_file())
            self.assertEqual(len(result.kept), 1)
            self.assertEqual(len(result.reused), 1)

    # ── Element 4: templates and variables ───────────────────────────────────

    def test_variables_render_in_paths_and_content(self):
        nodes = [{
            "name": "{{project_name}}",
            "type": NODE_FOLDER,
            "children": [{
                "name": "{{author}}.txt",
                "type": NODE_FILE,
                "content": "© {{year}} {{author}} — {{license}}\n",
            }],
        }]
        variables = {
            "project_name": "Demo",
            "author": "Sebastian",
            "year": "2026",
            "license": "MIT",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            generate_structure(nodes, root, variables, policy=COLLISION_ERROR)
            generated = root / "Demo" / "Sebastian.txt"
            self.assertTrue(generated.is_file())
            self.assertEqual(
                generated.read_text(encoding="utf-8"), "© 2026 Sebastian — MIT\n"
            )

    # ── Element 5: path validation and sanitisation ──────────────────────────

    def test_safe_child_path_rejects_traversal_and_bad_names(self):
        with self.assertRaisesRegex(ValueError, "Node names"):
            fsb_core.safe_child_path(Path("out"), "../evil")
        with self.assertRaisesRegex(ValueError, "Node names"):
            fsb_core.safe_child_path(Path("out"), "a/b")
        with self.assertRaisesRegex(ValueError, "Node names"):
            fsb_core.safe_child_path(Path("out"), "CON")

    def test_plan_generation_rejects_path_traversal(self):
        with self.assertRaisesRegex(ValueError, "Node names"):
            plan_generation(
                [{"name": "../evil", "type": NODE_FOLDER}], Path("out")
            )

    def test_check_path_length_rejects_overlong_paths(self):
        with self.assertRaisesRegex(ValueError, "too long"):
            fsb_core.check_path_length("x" * 400)
        fsb_core.check_path_length("short.txt")

    # ── Element 6: atomicity, rollback and error reporting ───────────────────

    def test_generate_structure_rolls_back_on_io_error(self):
        nodes = [
            {"name": "a.txt", "type": NODE_FILE, "content": "1"},
            {"name": "b.txt", "type": NODE_FILE, "content": "2"},
        ]
        real_write = fsb_core.atomic_write_text

        def flaky(path, text):
            if Path(path).name == "b.txt":
                raise OSError("disk full")
            return real_write(path, text)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "out"
            with mock.patch.object(
                fsb_core, "atomic_write_text", side_effect=flaky
            ):
                with self.assertRaises(GenerationError) as ctx:
                    generate_structure(nodes, root, {}, policy=COLLISION_ERROR)
            self.assertTrue(ctx.exception.report.rolled_back)
            self.assertIn("rolled back", str(ctx.exception))
            self.assertFalse((root / "a.txt").exists())

    # ── Element 7: summary, logs and CLI exit codes ──────────────────────────

    def test_generation_result_summary_counts(self):
        from fsb_core import GenerationResult
        result = GenerationResult()
        result.created_dirs.append("d")
        result.created_files.extend(["a", "b"])
        result.overwritten.append("c")
        result.skipped.append("e")
        counts = result.counts()
        self.assertEqual(counts["dirs"], 1)
        self.assertEqual(counts["files"], 2)
        self.assertEqual(counts["overwritten"], 1)
        self.assertEqual(counts["skipped"], 1)
        self.assertIn("2 files created", result.summary())

    def test_cli_dry_run_prints_plan_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            result = subprocess.run(
                [
                    sys.executable, "fsb_cli.py", "generate",
                    "--preset", "html", "--project-name", "Demo",
                    "--output", str(output), "--dry-run",
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("CREATE", result.stdout)
            self.assertIn("Dry run", result.stdout)
            self.assertFalse(output.exists())

    def test_cli_collision_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            args = [
                sys.executable, "fsb_cli.py", "generate",
                "--preset", "html", "--project-name", "Demo",
                "--output", str(output),
            ]
            first = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(second.returncode, 4)
            self.assertIn("not empty", second.stderr)

    def test_cli_validation_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            template = Path(directory) / "template.json"
            template.write_text(
                '[{"name": "{{project_name}}", "type": "folder"}]',
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    sys.executable, "fsb_cli.py", "generate",
                    "--template", str(template),
                    "--output", str(Path(directory) / "out"),
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 3)
            self.assertIn("project_name", result.stderr)


class TranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from PyQt6.QtCore import QSettings
        self.settings = QSettings("polsoft.ITS", "FileStructureBuilder")
        self._saved_language = self.settings.value("language")
        self.settings.setValue("language", "en")

    def tearDown(self):
        from fsb_i18n import translator
        translator().set_language("en", notify=False)
        if self._saved_language is None:
            self.settings.remove("language")
        else:
            self.settings.setValue("language", self._saved_language)

    def test_translator_loads_packs_from_langs_folder(self):
        from fsb_i18n import Translator
        trans = Translator()
        codes = trans.language_codes()
        self.assertIn("en", codes)
        self.assertIn("pl", codes)
        self.assertGreaterEqual(len(codes), 5)
        labels = {pack.code: pack.label() for pack in trans.languages()}
        self.assertTrue(labels["pl"])

    def test_translator_falls_back_to_source_text(self):
        from fsb_i18n import Translator
        trans = Translator()
        self.assertEqual(trans.t("An unknown string"), "An unknown string")
        trans.set_language("pl")
        self.assertEqual(trans.t("&File"), "&Plik")
        # A key missing from the active pack falls back to the English original.
        self.assertEqual(trans.t("Not in the pack at all"), "Not in the pack at all")

    def test_set_language_notifies_registered_listeners(self):
        from fsb_i18n import Translator
        trans = Translator()
        calls = []
        trans.add_listener(lambda: calls.append(trans.current()))
        self.assertTrue(trans.set_language("de"))
        self.assertEqual(calls, ["de"])
        trans.remove_listener(trans._listeners[0])
        trans.set_language("fr")
        self.assertEqual(calls, ["de"])

    def test_builder_exposes_languages_menu(self):
        from file_structure_builder import FileStructureBuilder
        window = FileStructureBuilder()
        languages_menu = next(
            menu for menu in window.menuBar().findChildren(QMenu)
            if menu.title() == "🌐 Languages"
        )
        labels = [action.text() for action in languages_menu.actions()]
        self.assertTrue(labels)
        # Switching language rebuilds the menu title.
        window._set_language("pl")
        titles = {menu.title() for menu in window.menuBar().findChildren(QMenu)}
        self.assertIn("🌐 Języki", titles)
        window._unsaved = False
        window.close()


if __name__ == "__main__":
    unittest.main()
