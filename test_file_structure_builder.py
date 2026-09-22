import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QMenu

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


if __name__ == "__main__":
    unittest.main()
