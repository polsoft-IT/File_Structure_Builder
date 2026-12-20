"""Command-line project generator for File Structure Builder."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from fsb_core import (
    COLLISION_POLICIES,
    NODE_FILE,
    NODE_FOLDER,
    VARIABLE_PATTERN,
    CollisionError,
    GenerationError,
    detect_format,
    format_plan,
    generate_structure,
    iter_paths,
    parse_structure_text,
    read_structure,
    render_node,
    resolve_policy,
)

try:  # pragma: no cover - depends on the environment
    import yaml

    _YAML_ERRORS: tuple = (yaml.YAMLError,)
except ImportError:  # pragma: no cover
    _YAML_ERRORS = ()

#: Exit codes used by the CLI (0 success, non-zero for validation/I-O errors).
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_VALIDATION = 3
EXIT_COLLISION = 4
EXIT_IO = 5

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


def load_structure_file(path: Path, fmt: str = "auto") -> list:
    """Load a structure from *path* using an explicit or detected format."""
    path = Path(path)
    if fmt in (None, "", "auto"):
        fmt = detect_format(str(path))
    return read_structure(str(path), fmt)


def load_structure_source(source, fmt: str = "auto") -> list:
    """Load a structure from a file path, or from stdin when *source* is "-"."""
    if str(source) == "-":
        return parse_structure_text(sys.stdin.read(), fmt)
    return load_structure_file(source, fmt)


def default_variables() -> dict[str, str]:
    """Return the built-in variable values (only ``year`` has a default)."""
    return {"year": str(date.today().year)}


def generate(template_path: Path, output_path: Path, variables: dict[str, str],
             git_init: bool = False, post_commands: list[str] | None = None,
             dry_run: bool = False, force: bool = False, *,
             policy: str | None = None, skip: bool = False, merge: bool = False,
             fmt: str = "auto"):
    data = load_structure_source(template_path, fmt)
    if not isinstance(data, list):
        raise ValueError("The template root must be a list of nodes.")
    return generate_data(data, output_path, variables, git_init, post_commands,
                         dry_run, force, policy=policy, skip=skip, merge=merge)


def generate_data(data: list[dict], output_path: Path, variables: dict[str, str],
                  git_init: bool = False, post_commands: list[str] | None = None,
                  dry_run: bool = False, force: bool = False, *,
                  policy: str | None = None, skip: bool = False,
                  merge: bool = False):
    """Generate *data* under *output_path* and return a ``GenerationResult``.

    ``force``/``skip``/``merge`` are convenience flags that map onto the single
    collision ``policy`` (which takes precedence when given).
    """
    if policy is None:
        policy = resolve_policy(force=force, skip=skip, merge=merge)
    if policy not in COLLISION_POLICIES:
        raise ValueError(f"Unknown collision policy: {policy!r}")
    missing = sorted(find_variables(data) - variables.keys())
    if missing:
        raise ValueError("Missing template variables: " + ", ".join(missing))
    validate_nodes(data)
    return generate_structure(
        data, output_path, variables,
        policy=policy, dry_run=dry_run,
        git_init=git_init, post_commands=post_commands,
    )


def print_plan(result, output_path: Path, dry_run: bool) -> None:
    """Print the per-path plan (dry-run) or the run summary."""
    if dry_run:
        for line in format_plan(result.plan, output_path):
            print(line)
        print(f"Dry run — nothing was written. {result.summary()}")
    else:
        print(result.summary())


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


def load_variables(path: Path) -> dict[str, str]:
    """Load template variables from a JSON object."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("The variables file must contain a JSON object.")
    return {str(name): str(value) for name, value in data.items()}


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--template", type=Path, metavar="FILE",
        help="Structure file (JSON/YAML/XML/text tree), or '-' for stdin.",
    )
    group.add_argument("--preset", choices=sorted(PRESETS))
    parser.add_argument(
        "--input-format", dest="input_format", default="auto",
        choices=("auto", "json", "yaml", "xml", "txt"),
        help="Input format (default: auto).",
    )


def _add_variable_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--set", dest="assignments", action="append", default=[],
        metavar="NAME=VALUE", help="Set a template variable; may be repeated.",
    )
    parser.add_argument(
        "--variables-file", type=Path, metavar="FILE",
        help="Load template variables from a JSON object.",
    )
    parser.add_argument("--project-name", metavar="NAME", help="Value for {{project_name}}.")
    parser.add_argument("--author", metavar="NAME", help="Value for {{author}}.")
    parser.add_argument("--license", metavar="NAME", help="Value for {{license}}.")
    parser.add_argument("--year", metavar="YYYY", help="Value for {{year}}.")


def _add_policy_arguments(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--force", "--overwrite", dest="force", action="store_true",
        help="Overwrite existing files (collision policy: force).",
    )
    group.add_argument(
        "--skip", dest="skip", action="store_true",
        help="Keep existing entries and create only the missing ones.",
    )
    group.add_argument(
        "--merge", dest="merge", action="store_true",
        help="Reuse existing folders and fill in missing files.",
    )


def _collect_variables(parser: argparse.ArgumentParser, args) -> dict[str, str]:
    variables = default_variables()
    for name in ("project_name", "author", "license", "year"):
        value = getattr(args, name, None)
        if value:
            variables[name] = str(value)
    if getattr(args, "variables_file", None):
        variables.update(load_variables(args.variables_file))
    for assignment in getattr(args, "assignments", []) or []:
        if "=" not in assignment:
            parser.error(f"Invalid variable assignment: {assignment!r}")
        name, value = assignment.split("=", 1)
        variables[name] = value
    return variables


def _load_data(args) -> list:
    if getattr(args, "preset", None):
        return PRESETS[args.preset]
    fmt = getattr(args, "input_format", "auto") or "auto"
    return load_structure_source(args.template, fmt)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a project from a declarative structure "
                    "(JSON/YAML/XML or a pasted text tree)."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser("generate", help="Generate a project")
    _add_source_arguments(generate_parser)
    generate_parser.add_argument("--output", required=True, type=Path)
    _add_variable_arguments(generate_parser)
    _add_policy_arguments(generate_parser)
    generate_parser.add_argument(
        "--dry-run", action="store_true",
        help="Print the plan (created/overwritten paths) without touching disk.",
    )
    generate_parser.add_argument(
        "--git-init", action="store_true",
        help="Run git init in the output directory.",
    )
    generate_parser.add_argument(
        "--post", dest="post_commands", action="append", default=[],
        metavar="COMMAND", help="Run a command after generation; may be repeated.",
    )

    validate_parser = subparsers.add_parser(
        "validate", help="Validate a structure without generating files"
    )
    _add_source_arguments(validate_parser)
    _add_variable_arguments(validate_parser)

    subparsers.add_parser("list-presets", help="List built-in project presets")

    variables_parser = subparsers.add_parser(
        "variables", help="List variables required by a structure"
    )
    _add_source_arguments(variables_parser)
    variables_parser.add_argument(
        "--json", action="store_true", help="Print variables as a JSON array"
    )

    args = parser.parse_args()

    if args.command == "list-presets":
        for name in sorted(PRESETS):
            print(name)
        return EXIT_OK

    if args.command == "variables":
        data = _load_data(args)
        validate_nodes(data)
        variables = sorted(find_variables(data))
        print(json.dumps(variables) if args.json else "\n".join(variables))
        return EXIT_OK

    variables = _collect_variables(parser, args)
    data = _load_data(args)

    if args.command == "validate":
        validate_data(data, variables)
        print("Structure is valid.")
        return EXIT_OK

    policy = resolve_policy(force=args.force, skip=args.skip, merge=args.merge)
    result = generate_data(
        data, args.output, variables,
        git_init=args.git_init, post_commands=args.post_commands,
        dry_run=args.dry_run, policy=policy,
    )
    print_plan(result, args.output, args.dry_run)
    if not args.dry_run:
        print(f"Generated {len(data)} root node(s) in {args.output}")
    return EXIT_OK


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CollisionError as error:
        print(f"Collision error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_COLLISION)
    except FileExistsError as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_COLLISION)
    except GenerationError as error:
        print(f"Generation failed: {error}", file=sys.stderr)
        raise SystemExit(EXIT_IO)
    except (ValueError, json.JSONDecodeError, *_YAML_ERRORS) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_VALIDATION)
    except OSError as error:
        print(f"I/O error: {error}", file=sys.stderr)
        raise SystemExit(EXIT_IO)
