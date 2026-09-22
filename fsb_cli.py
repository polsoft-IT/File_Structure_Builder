"""Command-line project generator for File Structure Builder."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from file_structure_builder import (
    NODE_FILE,
    NODE_FOLDER,
    VARIABLE_PATTERN,
    render_node,
)

PRESETS = {
    "html": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "index.html", "type": NODE_FILE,
             "content": "<!doctype html>\n<title>{{project_name}}</title>\n<h1>{{project_name}}</h1>\n"},
            {"name": "style.css", "type": NODE_FILE,
             "content": "body { font-family: sans-serif; }\n"},
            {"name": "script.js", "type": NODE_FILE,
             "content": "console.log('{{project_name}}');\n"},
        ],
    }],
    "flask": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "app.py", "type": NODE_FILE,
             "content": "from flask import Flask\n\napp = Flask(__name__)\n\n@app.get('/')\ndef index():\n    return '{{project_name}}'\n"},
            {"name": "requirements.txt", "type": NODE_FILE,
             "content": "Flask>=3.0\n"},
            {"name": ".gitignore", "type": NODE_FILE,
             "content": ".venv/\n__pycache__/\n"},
        ],
    }],
    "react": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "App.jsx", "type": NODE_FILE,
                 "content": "export default function App() {\n  return <h1>{{project_name}}</h1>;\n}\n"},
            ]},
            {"name": "package.json", "type": NODE_FILE,
             "content": '{"name": "{{project_name}}", "private": true}\n'},
        ],
    }],
    "vue": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "App.vue", "type": NODE_FILE,
                 "content": "<template><h1>{{project_name}}</h1></template>\n"},
            ]},
            {"name": "package.json", "type": NODE_FILE,
             "content": '{"name": "{{project_name}}", "private": true}\n'},
        ],
    }],
    "go": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "main.go", "type": NODE_FILE,
             "content": 'package main\n\nimport "fmt"\n\nfunc main() {\n    fmt.Println("{{project_name}}")\n}\n'},
            {"name": "go.mod", "type": NODE_FILE,
             "content": "module {{project_name}}\n\ngo 1.22\n"},
        ],
    }],
    "rust": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "main.rs", "type": NODE_FILE,
                 "content": 'fn main() {\n    println!("{{project_name}}");\n}\n'},
            ]},
            {"name": "Cargo.toml", "type": NODE_FILE,
             "content": "[package]\nname = \"{{project_name}}\"\nversion = \"0.1.0\"\nedition = \"2021\"\n"},
        ],
    }],
    "cpp-cmake": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "main.cpp", "type": NODE_FILE,
                 "content": '#include <iostream>\n\nint main() {\n    std::cout << "{{project_name}}\\n";\n}\n'},
            ]},
            {"name": "CMakeLists.txt", "type": NODE_FILE,
             "content": "cmake_minimum_required(VERSION 3.20)\nproject({{project_name}})\nadd_executable({{project_name}} src/main.cpp)\n"},
        ],
    }],
    "python-cli": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "main.py", "type": NODE_FILE,
             "content": "def main():\n    print('Hello from {{project_name}}')\n\nif __name__ == '__main__':\n    main()\n"},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n"},
            {"name": ".gitignore", "type": NODE_FILE,
             "content": ".venv/\n__pycache__/\n"},
        ],
    }],
    "node": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "index.js", "type": NODE_FILE,
                 "content": "console.log('Hello from {{project_name}}');\n"},
            ]},
            {"name": "package.json", "type": NODE_FILE,
             "content": '{\n  "name": "{{project_name}}",\n  "version": "1.0.0",\n  "private": true\n}\n'},
        ],
    }],
    "django": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "manage.py", "type": NODE_FILE,
             "content": "#!/usr/bin/env python\nimport os\n\nif __name__ == '__main__':\n    os.environ.setdefault('DJANGO_SETTINGS_MODULE', '{{project_name}}.settings')\n"},
            {"name": "requirements.txt", "type": NODE_FILE,
             "content": "Django>=5.0\n"},
            {"name": "{{project_name}}", "type": NODE_FOLDER, "children": [
                {"name": "__init__.py", "type": NODE_FILE},
                {"name": "settings.py", "type": NODE_FILE,
                 "content": "SECRET_KEY = 'change-me'\nDEBUG = True\n"},
            ]},
        ],
    }],
    "module": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "{{module_name}}.py", "type": NODE_FILE,
                 "content": "class {{class_name}}:\n    pass\n"},
            ]},
            {"name": "tests", "type": NODE_FOLDER, "children": [
                {"name": "test_{{module_name}}.py", "type": NODE_FILE,
                 "content": "from src.{{module_name}} import {{class_name}}\n\ndef test_import():\n    assert {{class_name}} is not None\n"},
            ]},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n\nModule: {{module_name}}\n"},
        ],
    }],
    "minigame": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "game.py", "type": NODE_FILE,
                 "content": "def run():\n    print('Starting {{project_name}}')\n\nif __name__ == '__main__':\n    run()\n"},
            ]},
            {"name": "assets", "type": NODE_FOLDER},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n\nA small game project.\n"},
        ],
    }],
    "app": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "app.py", "type": NODE_FILE,
                 "content": "def main():\n    print('{{project_name}}')\n\nif __name__ == '__main__':\n    main()\n"},
            ]},
            {"name": "config", "type": NODE_FOLDER},
            {"name": "docs", "type": NODE_FOLDER},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n"},
        ],
    }],
    "fastapi": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "app", "type": NODE_FOLDER, "children": [
                {"name": "__init__.py", "type": NODE_FILE},
                {"name": "main.py", "type": NODE_FILE,
                 "content": "from fastapi import FastAPI\n\napp = FastAPI(title='{{project_name}}')\n\n@app.get('/')\ndef read_root():\n    return {'project': '{{project_name}}'}\n"},
            ]},
            {"name": "tests", "type": NODE_FOLDER, "children": [
                {"name": "test_main.py", "type": NODE_FILE,
                 "content": "def test_placeholder():\n    assert True\n"},
            ]},
            {"name": "requirements.txt", "type": NODE_FILE,
             "content": "fastapi>=0.100\nuvicorn[standard]>=0.20\n"},
        ],
    }],
    "nextjs": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "app", "type": NODE_FOLDER, "children": [
                {"name": "layout.tsx", "type": NODE_FILE,
                 "content": "export default function RootLayout({ children }) {\n  return <html><body>{children}</body></html>;\n}\n"},
                {"name": "page.tsx", "type": NODE_FILE,
                 "content": "export default function Home() {\n  return <main><h1>{{project_name}}</h1></main>;\n}\n"},
            ]},
            {"name": "public", "type": NODE_FOLDER},
            {"name": "package.json", "type": NODE_FILE,
             "content": '{\n  "name": "{{project_name}}",\n  "private": true,\n  "scripts": {"dev": "next dev", "build": "next build", "start": "next start"}\n}\n'},
            {"name": "next.config.mjs", "type": NODE_FILE,
             "content": "/** @type {import('next').NextConfig} */\nconst nextConfig = {};\nexport default nextConfig;\n"},
        ],
    }],
    "vite": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "main.js", "type": NODE_FILE,
                 "content": "document.querySelector('#app').innerHTML = '<h1>{{project_name}}</h1>';\n"},
                {"name": "style.css", "type": NODE_FILE,
                 "content": "body { font-family: system-ui, sans-serif; margin: 2rem; }\n"},
            ]},
            {"name": "index.html", "type": NODE_FILE,
             "content": "<div id=\"app\"></div>\n<script type=\"module\" src=\"/src/main.js\"></script>\n"},
            {"name": "package.json", "type": NODE_FILE,
             "content": '{\n  "name": "{{project_name}}",\n  "private": true,\n  "scripts": {"dev": "vite", "build": "vite build", "preview": "vite preview"}\n}\n'},
        ],
    }],
    "python-package": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "{{project_name}}", "type": NODE_FOLDER, "children": [
                    {"name": "__init__.py", "type": NODE_FILE,
                     "content": "__version__ = '0.1.0'\n"},
                ]},
            ]},
            {"name": "tests", "type": NODE_FOLDER, "children": [
                {"name": "test_package.py", "type": NODE_FILE,
                 "content": "def test_package_import():\n    assert True\n"},
            ]},
            {"name": "pyproject.toml", "type": NODE_FILE,
             "content": "[build-system]\nrequires = ['setuptools>=68']\nbuild-backend = 'setuptools.build_meta'\n\n[project]\nname = '{{project_name}}'\nversion = '0.1.0'\ndependencies = []\n"},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n\nA Python package.\n"},
        ],
    }],
    "docker-service": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": "src", "type": NODE_FOLDER, "children": [
                {"name": "main.py", "type": NODE_FILE,
                 "content": "print('Starting {{project_name}}')\n"},
            ]},
            {"name": "Dockerfile", "type": NODE_FILE,
             "content": "FROM python:3.12-slim\nWORKDIR /app\nCOPY src/ ./src/\nCMD [\"python\", \"src/main.py\"]\n"},
            {"name": "docker-compose.yml", "type": NODE_FILE,
             "content": "services:\n  app:\n    build: .\n    container_name: {{project_name}}\n"},
            {"name": ".dockerignore", "type": NODE_FILE,
             "content": "__pycache__/\n.venv/\n.git/\n"},
        ],
    }],
    "github-action": [{
        "name": "{{project_name}}",
        "type": NODE_FOLDER,
        "children": [
            {"name": ".github", "type": NODE_FOLDER, "children": [
                {"name": "workflows", "type": NODE_FOLDER, "children": [
                    {"name": "ci.yml", "type": NODE_FILE,
                     "content": "name: CI\n\non:\n  push:\n  pull_request:\n\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - name: Project check\n        run: echo Testing {{project_name}}\n"},
                ]},
            ]},
            {"name": "README.md", "type": NODE_FILE,
             "content": "# {{project_name}}\n\nProject with GitHub Actions CI.\n"},
        ],
    }],
}


def generate(template_path: Path, output_path: Path, variables: dict[str, str],
             git_init: bool = False, post_commands: list[str] | None = None,
             dry_run: bool = False, force: bool = False) -> int:
    data = json.loads(template_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("The template root must be a list of nodes.")
    return generate_data(data, output_path, variables, git_init, post_commands, dry_run, force)


def generate_data(data: list[dict], output_path: Path, variables: dict[str, str],
                 git_init: bool = False, post_commands: list[str] | None = None,
                 dry_run: bool = False, force: bool = False) -> int:
    missing = sorted(find_variables(data) - variables.keys())
    if missing:
        raise ValueError("Missing template variables: " + ", ".join(missing))
    rendered = [render_node(node, variables) for node in data]
    if dry_run:
        for node in rendered:
            for path, kind in iter_paths(node, output_path):
                print(f"{kind}: {path}")
        return len(rendered)
    if output_path.exists() and any(output_path.iterdir()) and not force:
        raise FileExistsError(
            f"Output directory is not empty: {output_path}. Use --force to continue."
        )
    for node in rendered:
        write_node(node, output_path)
    run_post_actions(output_path, git_init, post_commands or [])
    return len(rendered)


def validate_data(data: list[dict], variables: dict[str, str] | None = None) -> None:
    """Validate template structure, variables, and all generated path parts."""
    if not isinstance(data, list):
        raise ValueError("The template root must be a list of nodes.")
    validate_nodes(data)
    variables = variables or {}
    missing = sorted(find_variables(data) - variables.keys())
    if missing:
        raise ValueError("Missing template variables: " + ", ".join(missing))
    rendered = [render_node(node, variables) for node in data]
    for node in rendered:
        for _path, _kind in iter_paths(node, Path(".")):
            pass


def validate_nodes(nodes: list[dict]) -> None:
    """Validate the node schema used by project templates."""
    if not isinstance(nodes, list):
        raise ValueError("Every children value must be a list.")
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("Every node must be a JSON object.")
        if not isinstance(node.get("name"), str) or not node["name"]:
            raise ValueError("Every node must have a non-empty string name.")
        if node.get("type") not in (NODE_FILE, NODE_FOLDER):
            raise ValueError("Every node type must be 'file' or 'folder'.")
        if "children" in node:
            if node.get("type") == NODE_FILE and node["children"]:
                raise ValueError("Files cannot contain children.")
            validate_nodes(node["children"])


def find_variables(nodes: list[dict]) -> set[str]:
    variables = set()
    for node in nodes:
        for key in ("name", "desc", "content"):
            variables.update(VARIABLE_PATTERN.findall(str(node.get(key, ""))))
        variables.update(find_variables(node.get("children", [])))
    return variables


def safe_child_path(parent: Path, name: str) -> Path:
    """Return a child path when name is a single safe path component."""
    if not name or name in (".", ".."):
        raise ValueError("Node names must be non-empty and cannot be '.' or '..'.")
    if Path(name).is_absolute() or "/" in name or "\\" in name or ":" in name:
        raise ValueError(f"Unsafe node path: {name!r}")
    return parent / name


def iter_paths(node: dict, parent: Path):
    path = safe_child_path(parent, node["name"])
    kind = "DIR" if node.get("type") == NODE_FOLDER else "FILE"
    yield path, kind
    for child in node.get("children", []):
        yield from iter_paths(child, path)


def run_post_actions(output_path: Path, git_init: bool, post_commands: list[str]) -> None:
    output_path.mkdir(parents=True, exist_ok=True)
    if git_init:
        subprocess.run(["git", "init"], cwd=output_path, check=True)
    for command in post_commands:
        subprocess.run(command, cwd=output_path, shell=True, check=True)


def load_variables(path: Path) -> dict[str, str]:
    """Load template variables from a JSON object."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The variables file must contain a JSON object.")
    return {str(name): str(value) for name, value in data.items()}


def write_node(node: dict, parent: Path) -> None:
    path = safe_child_path(parent, node["name"])
    if node.get("type") == NODE_FOLDER:
        path.mkdir(parents=True, exist_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(node.get("content", ""), encoding="utf-8")
    for child in node.get("children", []):
        write_node(child, path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a project from a JSON template.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate_parser = subparsers.add_parser("generate", help="Generate a project")
    source = generate_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--template", type=Path)
    source.add_argument("--preset", choices=sorted(PRESETS))
    generate_parser.add_argument("--output", required=True, type=Path)
    generate_parser.add_argument(
        "--set", dest="variables", action="append", default=[], metavar="NAME=VALUE",
        help="Set a template variable; may be repeated.",
    )
    validate_parser = subparsers.add_parser("validate", help="Validate a template without generating files")
    validate_source = validate_parser.add_mutually_exclusive_group(required=True)
    validate_source.add_argument("--template", type=Path)
    validate_source.add_argument("--preset", choices=sorted(PRESETS))
    validate_parser.add_argument("--set", dest="validate_variables", action="append", default=[], metavar="NAME=VALUE")
    validate_parser.add_argument("--variables-file", type=Path, metavar="FILE")
    generate_parser.add_argument(
        "--variables-file", type=Path, metavar="FILE",
        help="Load template variables from a JSON object.",
    )
    generate_parser.add_argument("--git-init", action="store_true", help="Run git init in the output directory.")
    generate_parser.add_argument("--dry-run", action="store_true", help="Print planned paths without creating files.")
    generate_parser.add_argument("--force", action="store_true", help="Allow generation in a non-empty output directory.")
    generate_parser.add_argument(
        "--post", dest="post_commands", action="append", default=[], metavar="COMMAND",
        help="Run a command after generation; may be repeated.",
    )
    subparsers.add_parser("list-presets", help="List built-in project presets")
    variables_parser = subparsers.add_parser(
        "variables", help="List variables required by a template"
    )
    variables_source = variables_parser.add_mutually_exclusive_group(required=True)
    variables_source.add_argument("--template", type=Path)
    variables_source.add_argument("--preset", choices=sorted(PRESETS))
    variables_parser.add_argument(
        "--json", action="store_true", help="Print variables as a JSON array"
    )
    args = parser.parse_args()
    if args.command == "list-presets":
        for name in sorted(PRESETS):
            print(name)
        return 0
    if args.command == "variables":
        data = PRESETS[args.preset] if args.preset else json.loads(
            args.template.read_text(encoding="utf-8")
        )
        validate_nodes(data)
        variables = sorted(find_variables(data))
        if args.json:
            print(json.dumps(variables))
        else:
            for variable in variables:
                print(variable)
        return 0
    if args.command == "validate":
        variables = load_variables(args.variables_file) if args.variables_file else {}
        for assignment in args.validate_variables:
            if "=" not in assignment:
                parser.error(f"Invalid variable assignment: {assignment!r}")
            name, value = assignment.split("=", 1)
            variables[name] = value
        data = PRESETS[args.preset] if args.preset else json.loads(
            args.template.read_text(encoding="utf-8")
        )
        validate_data(data, variables)
        print("Template is valid.")
        return 0
    variables = load_variables(args.variables_file) if args.variables_file else {}
    for assignment in args.variables:
        if "=" not in assignment:
            parser.error(f"Invalid variable assignment: {assignment!r}")
        name, value = assignment.split("=", 1)
        variables[name] = value
    if args.preset:
        count = generate_data(PRESETS[args.preset], args.output, variables,
                              args.git_init, args.post_commands, args.dry_run, args.force)
    else:
        count = generate(args.template, args.output, variables,
                         args.git_init, args.post_commands, args.dry_run, args.force)
    print(f"Generated {count} root node(s) in {args.output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(2)
