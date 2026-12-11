"""Machine-checkable architecture rules for the backend."""

import ast
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[3]
SRC = BACKEND_ROOT / "src"
API = SRC / "api"
CORE = SRC / "core"


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def _python_files(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def test_core_does_not_import_api() -> None:
    violations: list[str] = []
    for path in _python_files(CORE):
        if "di" in path.relative_to(CORE).parts:
            continue
        for module in _imports(path):
            if module == "src.api" or module.startswith("src.api."):
                violations.append(f"{path.relative_to(BACKEND_ROOT)}: {module}")
    assert not violations, "\n".join(violations)


def test_api_domains_do_not_import_each_other() -> None:
    domains = sorted(path.name for path in API.iterdir() if path.is_dir())
    violations: list[str] = []
    for domain in domains:
        for path in _python_files(API / domain):
            for module in _imports(path):
                for other in domains:
                    if other in {domain, "exc"}:
                        continue
                    prefix = f"src.api.{other}"
                    if module == prefix or module.startswith(f"{prefix}."):
                        violations.append(f"{path.relative_to(BACKEND_ROOT)}: {module}")
    assert not violations, "\n".join(violations)


def test_routers_do_not_touch_database_layers() -> None:
    forbidden = (
        "src.core.db.models",
        "src.core.db.repositories",
        "src.core.db.uow",
        "src.core.db.db",
    )
    violations: list[str] = []
    for path in _python_files(API):
        if path.name != "router.py":
            continue
        for module in _imports(path):
            if module.startswith(forbidden):
                violations.append(f"{path.relative_to(BACKEND_ROOT)}: {module}")
    assert not violations, "\n".join(violations)


def test_source_uses_absolute_imports_only() -> None:
    violations: list[str] = []
    for path in _python_files(SRC):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                violations.append(f"{path.relative_to(BACKEND_ROOT)}: relative import")
    assert not violations, "\n".join(violations)


def test_services_do_not_import_http_framework() -> None:
    forbidden = ("fastapi", "starlette")
    violations: list[str] = []
    for path in _python_files(API):
        if path.name != "service.py":
            continue
        for module in _imports(path):
            if module.startswith(forbidden):
                violations.append(f"{path.relative_to(BACKEND_ROOT)}: {module}")
    assert not violations, "\n".join(violations)
