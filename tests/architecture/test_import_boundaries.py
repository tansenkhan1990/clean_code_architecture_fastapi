"""Fail CI when a layer reaches in the wrong direction."""

from __future__ import annotations

import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
APP_ROOT = PROJECT_ROOT / "app"

THIRD_PARTY_FORBIDDEN = {
    "domain": {
        "fastapi",
        "pydantic",
        "pydantic_settings",
        "sqlalchemy",
        "asyncpg",
        "redis",
        "aiokafka",
        "jwt",
        "argon2",
        "prometheus_client",
        "opentelemetry",
        "os",
        "uuid",
        "dotenv",
    },
    "application": {
        "fastapi",
        "pydantic",
        "pydantic_settings",
        "sqlalchemy",
        "asyncpg",
        "redis",
        "aiokafka",
        "jwt",
        "argon2",
        "prometheus_client",
        "opentelemetry",
        "os",
        "uuid",
        "dotenv",
    },
    "infrastructure": set(),
    "main": set(),
}

APP_FORBIDDEN = {
    "domain": {"app.application", "app.infrastructure", "app.main"},
    "application": {"app.infrastructure", "app.main"},
    "infrastructure": {"app.main"},
    "main": set(),
}


def _layer_files(layer: str) -> list[Path]:
    return sorted((APP_ROOT / layer).rglob("*.py"))


def _module_name(path: Path) -> str:
    relative = path.relative_to(PROJECT_ROOT).with_suffix("")
    parts = list(relative.parts)

    if parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def _resolved_imports(path: Path) -> set[str]:
    module = _module_name(path)
    package = (
        module.split(".") if path.name == "__init__.py" else module.split(".")[:-1]
    )
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                if node.module:
                    imports.add(node.module)
                continue

            base = list(package)

            for _ in range(node.level - 1):
                if base:
                    base.pop()

            if node.module:
                base.extend(node.module.split("."))

            imports.add(".".join(base))

    return imports


def _violations(layer: str) -> list[str]:
    found: list[str] = []

    for path in _layer_files(layer):
        for imported in _resolved_imports(path):
            if imported in APP_FORBIDDEN[layer] or any(
                imported.startswith(prefix + ".") for prefix in APP_FORBIDDEN[layer]
            ):
                found.append(f"{path.relative_to(PROJECT_ROOT)} imports {imported}")
                continue

            top_level = imported.split(".")[0]

            if top_level in THIRD_PARTY_FORBIDDEN[layer]:
                found.append(f"{path.relative_to(PROJECT_ROOT)} imports {imported}")

    return found


def test_domain_imports_only_itself() -> None:
    assert _layer_files("domain"), "domain layer is missing"
    assert _violations("domain") == []


def test_application_does_not_import_infrastructure_or_frameworks() -> None:
    assert _layer_files("application"), "application layer is missing"
    assert _violations("application") == []


def test_infrastructure_does_not_import_bootstrap() -> None:
    assert _layer_files("infrastructure"), "infrastructure layer is missing"
    assert _violations("infrastructure") == []


def test_main_is_the_only_composition_root() -> None:
    assert _layer_files("main")
    assert _violations("main") == []
